"""Unix-socket JSON-lines server. The brain decides what to say; this file moves bytes."""

import asyncio
import contextlib
import logging
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Protocol

from .protocol import (
    Ack, Choose, ClientMessage, Dismiss, Error, Hello, Indicator, Panel, PanelCancel, PanelSubmit, Query, Say, ServerMessage, State, parse_line,
    serialize,
)

log = logging.getLogger("pod.server")


def default_socket_path() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/pod-{os.getuid()}"
    return Path(runtime) / "pod" / "daemon.sock"


Send = Callable[[ServerMessage], Awaitable[None]]


class Brain(Protocol):
    """Every query and choose must end in a `say` or `state: idle` sent through `send` (protocol.md)."""

    async def on_query(self, q: Query, send: Send) -> None: ...

    async def on_choose(self, c: Choose, send: Send) -> None: ...

    async def on_dismiss(self) -> None: ...

    async def on_panel(self, msg: PanelSubmit | PanelCancel, send: Send) -> None: ...


class Server:
    def __init__(self, path: Path, brain: Brain) -> None:
        self.path = path
        self.brain = brain
        # One task state, one writer: brain calls never interleave.
        self._brain_lock = asyncio.Lock()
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

    def _spawn(self, call: Callable[[], Awaitable[None]]) -> None:
        async def serialized() -> None:
            async with self._brain_lock:
                try:
                    await call()
                except Exception:
                    log.exception("brain failed")
                    await self.broadcast(Error(message="brain failed; see daemon log"))
                    await self.broadcast(State(pod="idle"))

        task = asyncio.create_task(serialized())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _handle(self, msg: ClientMessage, writer: asyncio.StreamWriter) -> None:
        match msg:
            case Hello():
                await self.broadcast_to(writer, self.pod_state)
            case Query():
                self._spawn(lambda: self.brain.on_query(msg, self.broadcast))
            case Choose():
                self._spawn(lambda: self.brain.on_choose(msg, self.broadcast))
            case Dismiss():
                self._spawn(self.brain.on_dismiss)
            case PanelSubmit() | PanelCancel():
                self._spawn(lambda: self.brain.on_panel(msg, self.broadcast))
            case Ack():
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
                if msg is not None and not isinstance(msg, (Say, State, Error, Indicator, Panel)):
                    await self._handle(msg, writer)
        except ConnectionError:
            pass
        finally:
            self._clients.discard(writer)
            writer.close()

    async def broadcast_to(self, writer: asyncio.StreamWriter, msg: ServerMessage) -> None:
        writer.write(serialize(msg))
        await writer.drain()


async def serve(path: Path, brain: Brain) -> None:
    server = Server(path, brain)
    await server.start()
    log.info("listening on %s", path)
    try:
        await asyncio.Event().wait()
    finally:
        await server.stop()


def run(brain: Brain, path: Path | None = None) -> None:
    logging.basicConfig(level=logging.INFO)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(serve(path or default_socket_path(), brain))
