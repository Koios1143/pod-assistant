"""唯一會產生子行程的地方。大腦只透過 Executor 介面執行指令，測試換成假的。"""

import asyncio
import contextlib
import os
import shlex
import shutil
import signal
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

DEFAULT_TIMEOUT = 60.0
COLLECT_TIMEOUT = 15.0


@dataclass(frozen=True)
class Argv:
    args: tuple[str, ...]

    def argv(self) -> list[str]:
        return list(self.args)

    def display(self) -> str:
        return shlex.join(self.args)


@dataclass(frozen=True)
class Shell:
    script: str

    def argv(self) -> list[str]:
        return ["sh", "-c", self.script]

    def display(self) -> str:
        return self.script


Command = Argv | Shell


@dataclass(frozen=True)
class Result:
    """stdout／stderr 只留最後 TAIL_BYTES；flooded：輸出超過 OUTPUT_LIMIT，行程被中止。"""

    exit: int
    stdout: str
    stderr: str
    timed_out: bool = False
    flooded: bool = False

    @property
    def ok(self) -> bool:
        return self.exit == 0 and not self.timed_out and not self.flooded


class Executor(Protocol):
    async def run(self, cmd: Command, cwd: Path, timeout: float = DEFAULT_TIMEOUT) -> Result: ...

    def has_command(self, name: str) -> bool: ...


TAIL_BYTES = 64 * 1024
OUTPUT_LIMIT = 16 * 1024 * 1024  # 每個串流；tar -v 解開幾十萬個檔案也還不到，yes 不到一秒就超過
DRAIN_GRACE = 0.2


class _Tail:
    def __init__(self) -> None:
        self.data = bytearray()
        self.total = 0

    def add(self, chunk: bytes) -> None:
        self.total += len(chunk)
        self.data += chunk
        del self.data[:-TAIL_BYTES]

    def text(self) -> str:
        data = bytes(self.data)
        if self.total > len(data):  # 開頭被截掉：丟掉不完整的第一行；整段只有一行時改成丟掉被切斷的 UTF-8 字元
            head, newline, rest = data.partition(b"\n")
            data = rest if newline else head.lstrip(bytes(range(0x80, 0xC0)))
        return data.decode("utf-8", errors="replace")


class _Collect(asyncio.SubprocessProtocol):
    def __init__(self) -> None:
        self.tails = {1: _Tail(), 2: _Tail()}
        self.open = {1, 2}
        self.exited = asyncio.Event()
        self.flooded = asyncio.Event()
        self.drained = asyncio.Event()

    def pipe_data_received(self, fd: int, data: bytes) -> None:
        self.tails[fd].add(data)
        if self.tails[fd].total > OUTPUT_LIMIT:
            self.flooded.set()

    def pipe_connection_lost(self, fd: int, exc: Exception | None) -> None:
        self.open.discard(fd)
        if not self.open:
            self.drained.set()

    def process_exited(self) -> None:
        self.exited.set()


class ProcessExecutor:
    """stdin 接 /dev/null、開新的 session，子行程拿不到終端機，要密碼的指令會直接失敗而不是卡住。

    輸出從管線讀進記憶體，只留最後 TAIL_BYTES；超過 OUTPUT_LIMIT 就殺掉整個行程群組（`yes` 不會寫滿 tmpfs 或記憶體）。
    等的是行程結束、不是管線關閉：自己轉到背景的子行程（wl-copy 設好剪貼簿後 fork 出來服務貼上，沒有關 stderr）
    會一直握著管線，所以行程結束後只再等 DRAIN_GRACE 收完已經寫出的輸出，就關掉管線；等管線關閉會卡到逾時，
    逾時的 killpg 再把它殺掉、剪貼簿跟著清空。"""

    async def run(self, cmd: Command, cwd: Path, timeout: float = DEFAULT_TIMEOUT) -> Result:
        loop = asyncio.get_running_loop()
        try:
            transport, proto = await loop.subprocess_exec(
                _Collect, *cmd.argv(), cwd=cwd, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, start_new_session=True,
            )
        except (FileNotFoundError, PermissionError, NotADirectoryError, ValueError) as exc:
            return Result(127, "", str(exc))
        try:
            exited, flooded = asyncio.create_task(proto.exited.wait()), asyncio.create_task(proto.flooded.wait())
            done, pending = await asyncio.wait({exited, flooded}, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
            for t in pending:
                t.cancel()
            timed_out = not done
            stopped = timed_out or proto.flooded.is_set()
            if stopped:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(transport.get_pid(), signal.SIGKILL)
                await proto.exited.wait()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(proto.drained.wait(), DRAIN_GRACE)
            code = transport.get_returncode()
        finally:
            transport.close()
        out, err = proto.tails[1].text(), proto.tails[2].text()
        if stopped:
            return Result(code or -9, out, err, timed_out=timed_out, flooded=not timed_out)
        return Result(code or 0, out, err)

    def has_command(self, name: str) -> bool:
        return shutil.which(name) is not None
