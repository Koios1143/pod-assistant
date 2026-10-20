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
    exit: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit == 0 and not self.timed_out


class Executor(Protocol):
    async def run(self, cmd: Command, cwd: Path, timeout: float = DEFAULT_TIMEOUT) -> Result: ...

    def has_command(self, name: str) -> bool: ...


class ProcessExecutor:
    """stdin 接 /dev/null、開新的 session，子行程拿不到終端機，要密碼的指令會直接失敗而不是卡住。"""

    async def run(self, cmd: Command, cwd: Path, timeout: float = DEFAULT_TIMEOUT) -> Result:
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd.argv(),
                cwd=cwd,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
            )
        except (FileNotFoundError, PermissionError, NotADirectoryError, ValueError) as exc:
            return Result(127, "", str(exc))
        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout)
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            out, err = await proc.communicate()
            return Result(proc.returncode or -9, _text(out), _text(err), timed_out=True)
        return Result(proc.returncode or 0, _text(out), _text(err))

    def has_command(self, name: str) -> bool:
        return shutil.which(name) is not None


def _text(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")
