import asyncio
import json

import pytest
import pytest_asyncio

from pod_assistant.protocol import Ack, Choose, Hello, Query, Say, State, parse_line, serialize
from pod_assistant.fake_brain import FakeBrain
from pod_assistant.server import Server

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def server(tmp_path):
    s = Server(tmp_path / "pod" / "daemon.sock", FakeBrain(delay_scale=0.0))
    await s.start()
    yield s
    for w in list(s._clients):
        w.close()
    await asyncio.sleep(0.05)
    await s.stop()


class Client:
    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer

    @classmethod
    async def connect(cls, server):
        c = cls(*await asyncio.open_unix_connection(str(server.path)))
        await c.send(Hello(client="ui"))
        c.initial = await c.recv()
        return c

    async def send(self, msg):
        self.writer.write(serialize(msg))
        await self.writer.drain()

    async def recv(self):
        return parse_line(await asyncio.wait_for(self.reader.readline(), 2))

    async def until_say(self):
        while True:
            m = await self.recv()
            if isinstance(m, Say):
                return m


async def test_proposal_run_flow(server):
    c = await Client.connect(server)
    await c.send(Query(text="把這個轉成 png"))
    first = await c.recv()
    assert first == State(pod="thinking")
    proposal = await c.until_say()
    assert [s.tag for s in proposal.segments] == ["report", "proposal"]
    assert [o.id for o in proposal.options] == ["run", "explain", "cancel"]

    await c.send(Ack(turn=proposal.turn, index=0))
    await c.send(Choose(turn=proposal.turn, option="run"))
    assert await c.recv() == State(pod="report")
    assert await c.recv() == State(pod="working")
    done = await c.until_say()
    assert done.turn == proposal.turn and done.options is None
    assert await c.recv() == State(pod="idle")


async def test_explain_then_cancel(server):
    c = await Client.connect(server)
    await c.send(Query(text="png"))
    proposal = await c.until_say()
    await c.send(Choose(turn=proposal.turn, option="explain"))
    explained = await c.until_say()
    assert len(explained.segments) >= 2
    assert [o.id for o in explained.options] == ["run", "cancel"]
    await c.send(Choose(turn=proposal.turn, option="cancel"))
    assert (await c.until_say()).segments[0].text == "已取消。"


async def test_fallback_and_chat(server):
    c = await Client.connect(server)
    await c.send(Query(text="隨便亂打"))
    assert (await c.until_say()).segments[0].tag == "query"
    await c.send(Query(text="今天好累"))
    chat = await c.until_say()
    assert [s.tag for s in chat.segments] == ["report", "proposal"]


async def test_say_is_broadcast_to_every_client(server):
    a, b = await Client.connect(server), await Client.connect(server)
    await a.send(Query(text="累"))
    assert (await a.until_say()).turn == (await b.until_say()).turn


async def test_unknown_type_ignored_bad_json_reported(server):
    c = await Client.connect(server)
    c.writer.write(b'{"type":"from-the-future"}\n')
    c.writer.write(b"not json\n")
    await c.writer.drain()
    m = await c.recv()
    assert m.type == "error"
    await c.send(Query(text="累"))
    assert isinstance(await c.until_say(), Say)


async def test_stale_socket_replaced(tmp_path):
    path = tmp_path / "pod" / "daemon.sock"
    path.parent.mkdir()
    path.write_text("stale")
    s = Server(path, FakeBrain())
    await s.start()
    reader, writer = await asyncio.open_unix_connection(str(path))
    writer.close()
    await s.stop()
    assert not path.exists()


async def test_hello_gets_current_state(server):
    a = await Client.connect(server)
    assert a.initial == State(pod="idle")
    await a.send(Query(text="png"))
    await a.until_say()
    late = await Client.connect(server)
    assert late.initial == State(pod="report")


async def test_router_brain_over_the_socket(tmp_path):
    from pod_assistant.actionlog import ActionLog
    from pod_assistant.brain import RouterBrain
    from pod_assistant.executor import ProcessExecutor

    brain = RouterBrain([], ProcessExecutor(), ActionLog(tmp_path / "actions.jsonl"))
    s = Server(tmp_path / "pod" / "daemon.sock", brain)
    await s.start()
    try:
        c = await Client.connect(s)
        await c.send(Query(text="Pod，今天好累"))
        assert await c.recv() == State(pod="thinking")
        assert await c.recv() == State(pod="report")
        said = await c.recv()
        assert isinstance(said, Say) and said.options is None
        assert await c.recv() == State(pod="idle")
        await c.send(Choose(turn="t99", option="run"))
        assert await c.recv() == State(pod="idle")
        c.writer.close()
    finally:
        await s.stop()
