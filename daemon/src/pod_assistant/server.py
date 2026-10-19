"""Unix-socket JSON-lines server. The brain only supplies steps; this file moves bytes."""

import asyncio
import contextlib
import logging
import os
from pathlib import Path

from . import fake_brain
from .protocol import Ack, Choose, ClientMessage, Dismiss, Error, Hello, Query, Say, ServerMessage, State, parse_line, serialize

log = logging.getLogger("pod.server")


def default_socket_path() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/pod-{os.getuid()}"
    return Path(runtime) / "pod" / "daemon.sock"


class FakeBrain:
    """Plays scripted turns. Replace with the real router behind the same two methods."""

    def __init__(self) -> None:
        self._count = 0
        self._pending: dict[str, fake_brain.Script] = {}

    async def on_query(self, text: str, play) -> None:
        self._count += 1
        turn = f"t{self._count}"
        script = fake_brain.pick_script(text)
        if script and script.choices:
            self._pending[turn] = script
        await play(turn, script.opening if script else fake_brain.FALLBACK)

    async def on_choose(self, turn: str, option: str, play) -> None:
        script = self._pending.get(turn)
        steps = script.choices.get(option) if script else None
        if steps is None:
            return
        if option in ("run", "cancel"):
            del self._pending[turn]
        await play(turn, steps)


class Server:
    def __init__(self, path: Path, brain: FakeBrain | None = None, delay_scale: float = 1.0) -> None:
        self.delay_scale = delay_scale
        self.path = path
        self.brain = brain or FakeBrain()
        self._clients: set[asyncio.StreamWriter] = set()
        self._tasks: set[asyncio.Task] = set()
        self._server: asyncio.Server | None = None
        self.pod_state = State(pod="idle")

    async def start(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.unlink(missing_ok=True)
        self._server = await asyncio.start_unix_server(self._serve_client, path=str(self.path))

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            await self._server.wait_closed()
        for task in list(self._tasks):
            task.cancel()
        for w in list(self._clients):
            w.close()
        self.path.unlink(missing_ok=True)

    async def broadcast(self, msg: ServerMessage) -> None:
        if isinstance(msg, State):
            self.pod_state = msg
        data = serialize(msg)
        for w in list(self._clients):
            try:
                w.write(data)
                await w.drain()
            except ConnectionError:
                self._clients.discard(w)

    async def _play(self, turn: str, steps: list[fake_brain.Step]) -> None:
        for step in steps:
            if isinstance(step, float):
                await asyncio.sleep(step * self.delay_scale)
            elif isinstance(step, Say):
                await self.broadcast(step.model_copy(update={"turn": turn}))
            else:
                await self.broadcast(step)

    def _spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _handle(self, msg: ClientMessage, writer: asyncio.StreamWriter) -> None:
        match msg:
            case Hello():
                await self.broadcast_to(writer, self.pod_state)
            case Query(text=text):
                self._spawn(self.brain.on_query(text, self._play))
            case Choose(turn=turn, option=option):
                self._spawn(self.brain.on_choose(turn, option, self._play))
            case Ack() | Dismiss():
                pass

    async def _serve_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._clients.add(writer)
        try:
            async for line in reader:
                try:
                    msg = parse_line(line)
                except ValueError as e:
                    await self.broadcast_to(writer, Error(message=str(e)))
                    continue
                if msg is not None and not isinstance(msg, (Say, State, Error)):
                    await self._handle(msg, writer)
        except ConnectionError:
            pass
        finally:
            self._clients.discard(writer)
            writer.close()

    async def broadcast_to(self, writer: asyncio.StreamWriter, msg: ServerMessage) -> None:
        writer.write(serialize(msg))
        await writer.drain()


async def serve(path: Path, brain: FakeBrain | None = None) -> None:
    server = Server(path, brain)
    await server.start()
    log.info("listening on %s", path)
    try:
        await asyncio.Event().wait()
    finally:
        await server.stop()


def run(path: Path | None = None) -> None:
    logging.basicConfig(level=logging.INFO)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(serve(path or default_socket_path()))
