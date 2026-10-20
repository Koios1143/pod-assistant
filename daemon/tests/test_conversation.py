import json

import pytest
from test_brain import DIRECT, UNSURE, FakeExecutor, FakeJudge, Harness, say_of, texts
from test_fallback import completion

from pod_assistant import conversation as conv
from pod_assistant import fallback as fb
from pod_assistant.judge import Verdict
from pod_assistant.protocol import Segment
from pod_assistant.router import Thresholds


def chat(*lines: str) -> dict:
    return {"kind": "chat", "say": [{"tag": "report", "text": t} for t in lines]}


class ScriptedServer:
    """llama-server's side: one reply per call, in order; records every request body."""

    def __init__(self, *replies: dict):
        self.replies = list(replies)
        self.bodies: list[dict] = []

    def __call__(self, body: dict) -> dict:
        self.bodies.append(body)
        return completion(self.replies[len(self.bodies) - 1])

    def history(self, call: int) -> list[tuple[str, str]]:
        """(role, content) between the system prompt and the current sentence."""
        return [(m["role"], m["content"]) for m in self.bodies[call]["messages"][1:-1]]


def harness(tmp_path, server, thresholds=DIRECT, judge=None) -> Harness:
    return Harness(tmp_path, FakeExecutor(), thresholds, judge=judge, fallback=fb.FallbackLeg(fb.HttpModel(transport=server)))


def ex(user: str, text: str, kind: conv.Kind = "chat") -> conv.Exchange:
    return conv.Exchange(user, (Segment(tag="report", text=text),), kind)


def test_cjk_is_estimated_at_least_one_token_per_character():
    assert conv.estimate_tokens("最近有點累") == 5
    assert conv.estimate_tokens("ls -la") == 2
    assert conv.estimate_tokens("") == 0


def test_history_keeps_the_newest_whole_exchanges_that_fit():
    turns = [ex("一" * 100, "舊"), ex("二", "中"), ex("三", "新")]
    msgs = conv.history_messages(turns, budget=120)
    assert [m["content"] for m in msgs if m["role"] == "user"] == ["使用者的句子：「二」", "使用者的句子：「三」"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
    assert conv.history_messages(turns, budget=0) == []


def test_history_assistant_turns_are_in_the_reply_format():
    msgs = conv.history_messages([ex("你好", "你好。", "chat"), ex("截圖", "按 Print。", "answer")], budget=10_000)
    assert json.loads(msgs[1]["content"]) == {"kind": "chat", "say": [{"tag": "report", "text": "你好。"}]}
    assert json.loads(msgs[3]["content"])["kind"] == "answer"


def test_extend_last_adds_to_the_same_exchange():
    c = conv.Conversation().add("q", [Segment(tag="proposal", text="執行 ls")], "model-propose")
    c = c.extend_last([Segment(tag="report", text="已執行完成。")])
    assert len(c.turns) == 1 and [s.text for s in c.turns[0].reply] == ["執行 ls", "已執行完成。"]
    assert conv.Conversation().extend_last([Segment(tag="report", text="x")]).turns == ()


def test_follows_chat_only_after_chat_and_when_stage_one_is_unsure():
    assert conv.follows_chat("chat", unsure=True)
    assert not conv.follows_chat("chat", unsure=False)
    assert not conv.follows_chat("model-answer", unsure=True)
    assert not conv.follows_chat(None, unsure=True)


@pytest.mark.asyncio
async def test_fallback_sees_the_earlier_exchanges_of_this_session(tmp_path):
    server = ScriptedServer(chat("你好。Pod 待命中。"), chat("已記錄：使用者近期疲勞。"))
    h = harness(tmp_path, server)
    await h.query("Hi")
    await h.query("最近有點累")
    assert server.history(0) == []
    role, content = server.history(1)[0]
    assert (role, content) == ("user", "使用者的句子：「Hi」")
    assert json.loads(server.history(1)[1][1])["say"][0]["text"] == "你好。Pod 待命中。"


@pytest.mark.asyncio
async def test_recipe_turns_are_part_of_the_history(tmp_path):
    server = ScriptedServer(chat("不客氣。"))
    h = harness(tmp_path, server)
    await h.query("截圖")
    await h.query("謝謝 你")
    assert server.history(0)[0] == ("user", "使用者的句子：「截圖」")
    assert "截圖要按 Print。" in server.history(0)[1][1]


@pytest.mark.asyncio
async def test_dismiss_forgets_the_conversation(tmp_path):
    server = ScriptedServer(chat("你好。"), chat("你好。"))
    h = harness(tmp_path, server)
    await h.query("Hi")
    await h.brain.on_dismiss()
    await h.query("Hi")
    assert server.history(1) == []


@pytest.mark.asyncio
async def test_an_unsure_reply_right_after_chat_continues_the_chat(tmp_path):
    judge = FakeJudge(Verdict("demo-convert", {}))
    server = ScriptedServer(chat("你好。"), chat("收到。"))
    h = harness(tmp_path, server, UNSURE, judge)
    await h.query("Hi")
    say = say_of(await h.query("轉檔 狀態"))
    assert texts(say) == ["report:收到。"]
    assert judge.calls == []
    assert "參考" not in server.bodies[1]["messages"][-1]["content"]
    assert h.routing()[1]["outcome"] == {"kind": "nomatch", "follows_chat": True}


@pytest.mark.asyncio
async def test_the_same_sentence_without_a_chat_before_goes_to_the_judge(tmp_path):
    judge = FakeJudge(Verdict(None))
    server = ScriptedServer(chat("收到。"))
    h = harness(tmp_path, server, UNSURE, judge)
    await h.query("轉檔 狀態")
    assert len(judge.calls) == 1
    assert h.routing()[0]["outcome"] == {"kind": "nomatch"}


@pytest.mark.asyncio
async def test_a_confident_match_after_chat_still_runs_the_recipe(tmp_path):
    server = ScriptedServer(chat("你好。"))
    h = harness(tmp_path, server)
    await h.query("Hi")
    assert texts(say_of(await h.query("截圖")))[0] == "report:截圖要按 Print。"
    assert len(server.bodies) == 1


@pytest.mark.asyncio
async def test_a_no_match_after_chat_keeps_its_references(tmp_path):
    server = ScriptedServer(chat("你好。"), chat("收到。"))
    h = harness(tmp_path, server, Thresholds(t_abs=1e9, ratio=1e9, t_min=1e9))
    await h.query("Hi")
    await h.query("截圖")
    assert "參考" in server.bodies[1]["messages"][-1]["content"]
    assert h.routing()[1]["outcome"] == {"kind": "nomatch"}
