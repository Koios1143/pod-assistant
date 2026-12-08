import json
import threading
import time
import tomllib
import urllib.request
from http.client import BadStatusLine, IncompleteRead, RemoteDisconnected

import pytest

from pod_assistant import judge, slots
from pod_assistant.judge import (
    HttpJudge,
    JudgeError,
    JudgeFailure,
    JudgeLeg,
    Verdict,
    resolve,
)
from pod_assistant.recipe import RECIPE_ADAPTER
from pod_assistant.router import Clarify, Direct, NoMatch, Recall, Thresholds, decide

CONVERT = """\
schema = 1
id = "conv"
kind = "command"
title = "SVG 轉 PNG"
summary = "點陣化"
trust = "curated"
[source]
type = "manual"
[match]
examples = ["svg 轉 png", "把 svg 輸出成圖片", "a", "b", "c"]
keywords = ["svg"]
negative = ["png 轉 svg"]
[slots.input]
type = "path"
required = true
glob = "*.svg"
ask = "要轉哪個 SVG 檔？"
[slots.width]
type = "int"
[slots.mode]
type = "enum"
choices = ["fast", "best"]
[slots.ssid]
type = "enum"
choices_cmd = ["scan"]
[run]
argv = ["tool", "{input}"]
"""

OTHER = """\
schema = 1
id = "other"
kind = "command"
title = "別的"
summary = "別的"
trust = "curated"
[source]
type = "manual"
[match]
examples = ["別的"]
keywords = ["別的"]
[slots.flag]
type = "bool"
[run]
argv = ["other"]
"""


def parse_recipe(text):
    return RECIPE_ADAPTER.validate_python(tomllib.loads(text))


@pytest.fixture
def cands():
    return [parse_recipe(CONVERT), parse_recipe(OTHER)]


def test_schema_has_one_branch_per_candidate_plus_none(cands):
    schema = judge.response_schema(cands)
    choices = [b["properties"]["choice"]["const"] for b in schema["anyOf"]]
    assert choices == ["1", "2", "none"]
    conv, other, none = (b["properties"]["slots"] for b in schema["anyOf"])
    assert conv["properties"] == {
        "input": {"type": "string", "minLength": 1},
        "width": {"type": "integer"},
        "mode": {"enum": ["fast", "best"]},
        "ssid": {"type": "string", "minLength": 1},
    }
    assert other["properties"] == {"flag": {"type": "boolean"}}
    assert none["properties"] == {}
    assert all(b["properties"]["slots"]["additionalProperties"] is False for b in schema["anyOf"])


def test_schema_without_none_for_slot_extraction(cands):
    schema = judge.response_schema(cands[:1], allow_none=False)
    assert [b["properties"]["choice"]["const"] for b in schema["anyOf"]] == ["1"]


def test_prompt_lists_candidates_negative_slots_and_context(cands):
    msgs = judge.messages("png 轉 svg", {"selection.file": "/x/a.png", "secret": "no"}, cands)
    user = msgs[1]["content"]
    assert "「png 轉 svg」" in user and "selection.file = /x/a.png" in user and "secret" not in user
    assert "[1] conv" in user and "不處理：png 轉 svg" in user
    assert "input（檔案路徑；*.svg；要轉哪個 SVG 檔？）" in user
    assert "例句：svg 轉 png；把 svg 輸出成圖片；a；b" in user  # at most 4 examples
    assert "方向相反" in msgs[0]["content"]


def reply(content, finish="stop", tokens=321):
    return {"choices": [{"message": {"content": content}, "finish_reason": finish}], "usage": {"prompt_tokens": tokens}}


def http(response):
    sent = []

    def transport(body):
        sent.append(body)
        if isinstance(response, Exception):
            raise response
        return response

    return HttpJudge(transport=transport), sent


def test_http_judge_parses_choice_and_keeps_only_that_recipes_slots(cands):
    j, sent = http(reply(json.dumps({"choice": "1", "slots": {"input": "a.svg", "width": 512, "flag": True}})))
    v = j.judge("q", {}, cands)
    assert (v.choice, dict(v.slots), v.prompt_tokens) == ("conv", {"input": "a.svg", "width": 512}, 321)
    body = sent[0]
    assert body["temperature"] == 0 and body["reasoning_format"] == "none"
    assert body["response_format"]["json_schema"]["schema"] == judge.response_schema(cands)


def test_http_judge_none(cands):
    j, _ = http(reply('{"choice": "none", "slots": {}}'))
    assert j.judge("q", {}, cands).choice is None


@pytest.mark.parametrize(
    "response",
    [
        reply("not json"),
        reply('{"choice": "made-up", "slots": {}}'),
        reply('{"choice": "3", "slots": {}}'),
        reply('{"choice": "1", "slots": {"input": "a.sv', finish="length"),
        {"error": "boom"},
        JudgeError("connection refused"),
    ],
)
def test_http_judge_errors(cands, response):
    j, _ = http(response)
    with pytest.raises(JudgeError):
        j.judge("q", {}, cands)


@pytest.mark.parametrize(
    "response",
    [
        [1, 2],
        "text",
        {"choices": [{"message": {"content": None}, "finish_reason": "stop"}]},
        {"choices": [{"message": {"content": ["x"]}, "finish_reason": "stop"}]},
        {"choices": ["x"]},
        {"choices": [None]},
        reply('{"choice": ["1"], "slots": {}}'),
        reply('{"choice": {"a": 1}, "slots": {}}'),
        reply('{"choice": null, "slots": {}}'),
        reply('{"choice": 1, "slots": {}}'),
        reply("[1]"),
        {**reply('{"choice": "none", "slots": {}}'), "usage": "x"},
        RuntimeError("boom"),
    ],
)
def test_any_malformed_reply_is_a_judge_error_not_a_crash(cands, response):
    j, _ = http(response)
    try:
        j.judge("q", {}, cands)
    except JudgeError:
        pass
    except Exception as e:  # a raw AttributeError/TypeError would reach the brain
        pytest.fail(f"leaked {type(e).__name__}: {e}")


@pytest.mark.parametrize("exc", [IncompleteRead(b"x"), BadStatusLine("x"), RemoteDisconnected("x")])
def test_http_exceptions_that_are_not_oserror_become_judge_errors(monkeypatch, cands, exc):
    def boom(*a, **k):
        raise exc

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    with pytest.raises(JudgeError):
        HttpJudge().judge("q", {}, cands)


@pytest.mark.asyncio
async def test_leg_returns_failure_and_opens_retry_window_for_malformed_replies(cands):
    now = [0.0]
    calls = []

    def transport(body):
        calls.append(1)
        return {"choices": [{"message": {"content": None}, "finish_reason": "stop"}]}

    leg = JudgeLeg(HttpJudge(transport=transport), retry_after=60, clock=lambda: now[0])
    assert isinstance(await leg.ask("q", {}, cands), JudgeFailure)
    assert isinstance(await leg.ask("q", {}, cands), JudgeFailure) and len(calls) == 1


def test_none_is_rejected_when_not_allowed(cands):
    j, _ = http(reply('{"choice": "none", "slots": {}}'))
    with pytest.raises(JudgeError):
        j.judge("q", {}, cands[:1], allow_none=False)


class Flaky:
    def __init__(self):
        self.fail = True
        self.calls = 0

    def judge(self, query, context, candidates, allow_none=True):
        self.calls += 1
        if self.fail:
            raise JudgeError("down")
        return Verdict("conv")


class Stalled:
    """A server that trickles bytes: each socket read is within the timeout, the call as a whole never ends."""

    def __init__(self):
        self.release = threading.Event()
        self.calls = 0

    def judge(self, query, context, candidates, allow_none=True):
        self.calls += 1
        self.release.wait(5)
        return Verdict("conv")


@pytest.mark.asyncio
async def test_total_deadline_turns_a_stalled_call_into_a_failure_and_a_retry_window(cands):
    inner = Stalled()
    leg = JudgeLeg(inner, retry_after=60, deadline=0.05)
    start = time.monotonic()
    assert isinstance(await leg.ask("q", {}, cands), JudgeFailure)
    assert time.monotonic() - start < 1
    assert isinstance(await leg.ask("q", {}, cands), JudgeFailure) and inner.calls == 1
    inner.release.set()


@pytest.mark.asyncio
async def test_leg_waits_before_retrying_after_a_failure(cands):
    now = [0.0]
    inner = Flaky()
    leg = JudgeLeg(inner, retry_after=60, clock=lambda: now[0])
    assert isinstance(await leg.ask("q", {}, cands), JudgeFailure)
    assert isinstance(await leg.ask("q", {}, cands), JudgeFailure) and inner.calls == 1
    inner.fail = False
    now[0] = 61
    assert await leg.ask("q", {}, cands) == Verdict("conv")


def test_resolve():
    c = Clarify(("a", "b"), ("a", "b", "c"))
    assert resolve(c, Verdict("c")) == Direct("c")
    assert resolve(c, Verdict(None)) == NoMatch()
    assert resolve(c, JudgeFailure("x")) == c
    assert resolve(c, None) == c
    assert resolve(Direct("a"), Verdict(None)) == Direct("a")


def test_clarify_pool_follows_judge_k():
    rc = Recall([("a", 25.0), ("b", 24.0), ("c", 23.0), ("d", 22.5), ("e", 22.1)])
    d = decide(rc, Thresholds(judge_k=5))
    assert isinstance(d, Clarify)
    assert (d.candidates, d.pool) == (("a", "b", "c"), ("a", "b", "c", "d", "e"))


def test_accept_runs_untrusted_values_through_the_user_reply_checks(tmp_path, cands):
    (tmp_path / "logo.svg").write_text("<svg/>")
    (tmp_path / "photo.png").write_text("")
    conv = cands[0]
    ok, dropped = slots.accept(conv.slots, {"input": "logo.svg", "width": 512, "mode": "best"}, tmp_path, ["轉 logo.svg，寬 512，品質 best"])
    assert ok == {"input": str(tmp_path / "logo.svg"), "width": 512, "mode": "best"} and dropped == {}
    ok, dropped = slots.accept(conv.slots, {"input": "logo.svg", "width": 512}, tmp_path, ["轉 logo.svg"])
    assert ok == {"input": str(tmp_path / "logo.svg")} and set(dropped) == {"width"}  # #179：句子裡沒有的數字是模型編的
    ok, _ = slots.accept(conv.slots, {"width": 300}, tmp_path, ["寬度三百"])
    assert ok == {"width": 300}
    ok, dropped = slots.accept(conv.slots, {"input": "photo.png", "mode": "slow", "width": "wide"}, tmp_path, ["photo.png"])
    assert ok == {} and set(dropped) == {"input", "mode", "width"}
    ok, _ = slots.accept(conv.slots, {"input": "missing.svg"}, tmp_path, ["missing.svg"])
    assert ok == {}


def test_accept_drops_a_path_the_filesystem_cannot_even_stat(tmp_path, cands):
    ok, dropped = slots.accept(cands[0].slots, {"input": "x" * 5000 + ".svg"}, tmp_path, ["x" * 5000 + ".svg"])
    assert ok == {} and set(dropped) == {"input"} and len(dropped["input"]) < 300


def test_accept_takes_free_text_values_only_from_the_users_words(tmp_path, cands):
    (tmp_path / "secret.svg").write_text("<svg/>")
    (tmp_path / "ctx.svg").write_text("<svg/>")
    conv = cands[0]
    words = slots.user_words("把 ctx.svg 轉成 512 寬，用 best", {"clipboard.text": "ssid-home", "window.cwd": str(tmp_path), "n": 3})
    ok, dropped = slots.accept(conv.slots, {"input": "secret.svg", "ssid": "ssid-evil"}, tmp_path, words)
    assert ok == {} and set(dropped) == {"input", "ssid"}
    ok, dropped = slots.accept(conv.slots, {"input": "ctx.svg", "ssid": "ssid-home", "width": 512, "mode": "best"}, tmp_path, words)
    assert ok == {"input": str(tmp_path / "ctx.svg"), "ssid": "ssid-home", "width": 512, "mode": "best"} and dropped == {}


def test_judged_values_force_a_confirmation():
    from pod_assistant.actions import Gate, gate

    assert gate("curated", "read", "auto") is Gate.AUTO
    assert gate("curated", "read", "auto", from_judge=True) is Gate.CONFIRM
    assert gate("config", "read", "never", from_judge=True) is Gate.CONFIRM
    assert gate("curated", "sudo", "auto", from_judge=True) is Gate.MANUAL


def test_prefill_prefers_the_deterministic_value_unless_the_judged_one_extends_it(tmp_path, cands):
    (tmp_path / "logo.svg").write_text("<svg/>")
    (tmp_path / "my logo.svg").write_text("<svg/>")
    (tmp_path / "other.svg").write_text("<svg/>")
    ctx = {"window.cwd": str(tmp_path)}
    conv = cands[0].slots
    logo, mine, other = (str(tmp_path / n) for n in ("logo.svg", "my logo.svg", "other.svg"))
    values, judged = slots.prefill(conv, {}, "把 logo.svg 轉一下", ctx, {"input": other})
    assert values["input"] == logo and judged == frozenset()
    values, judged = slots.prefill(conv, {}, "把 my logo.svg 轉一下", ctx, {"input": mine})
    assert values["input"] == mine and judged == {"input"}
    values, judged = slots.prefill(conv, {}, "把 other 轉一下", ctx, {"input": other})
    assert values["input"] == other and judged == {"input"}


def test_prefill_keeps_a_deterministic_number_over_a_longer_judged_one(tmp_path, cands):
    width = cands[0].slots
    values, judged = slots.prefill({"width": width["width"]}, {}, "寬 5", {}, {"width": 15})
    assert values == {"width": 5} and judged == frozenset()


RKHUNTER = """
schema = 1
id = "tldr/rkhunter/display-version"
kind = "command"
title = "rkhunter：Display version"
summary = "Display version"
trust = "imported"
[source]
type = "tldr"
[match]
examples = ["Display version"]
keywords = ["rkhunter"]
[run]
argv = ["sudo", "rkhunter", "--versioncheck"]
"""


def test_a_program_named_in_the_query_must_appear_in_an_imported_pick():
    """2026-12-07：「rust 最新版本是多少」→ rkhunter 的 Display version（真實紀錄裡的兩個錯選之一）。"""
    rk = parse_recipe(RKHUNTER)
    assert judge.unrelated_word("rust 最新版本是多少", rk) == "rust"
    assert judge.unrelated_word("rkhunter 的版本", rk) is None
    assert judge.unrelated_word("看一下版本", rk) is None  # 沒有英文詞就不檢查
    assert judge.unrelated_word("rust 最新版本是多少", parse_recipe(CONVERT)) is None  # curated 不檢查


def test_a_word_the_model_took_as_a_slot_value_is_the_users_data():
    """2026-12-08 #172：「把 git 使用者名稱改成 pod」的 pod 是要設定的值，不會出現在 recipe 裡。"""
    git = parse_recipe("""schema = 1
id = "navi/git/set-global-git-user-name"
kind = "command"
title = "Set global git user name"
summary = "Set global git user name"
trust = "imported"
[source]
type = "navi"
[match]
examples = ["Set global git user name"]
keywords = ["git"]
[slots.name]
type = "string"
[run]
argv = ["git", "config", "--global", "user.name", "{name}"]
""")
    assert judge.unrelated_word("把 git 使用者名稱改成 pod", git) == "pod"
    assert judge.unrelated_word("把 git 使用者名稱改成 pod", git, {"name": "pod"}) is None
    assert judge.unrelated_word("rust 最新版本是多少", parse_recipe(RKHUNTER), {}) == "rust"


def test_the_judge_drops_an_imported_pick_that_misses_the_named_program():
    j, _ = http(reply(json.dumps({"choice": "1", "slots": {}})))
    v = j.judge("rust 最新版本是多少", {}, [parse_recipe(RKHUNTER)])
    assert v.choice is None and "rust" in v.rejected


def test_a_judged_input_path_must_exist_but_an_output_path_need_not(tmp_path):
    """2026-12-07 #51：「把這個轉成 pdf」沒有選取檔案時，模型把「這個」當成檔名，提案轉換 ~/這個。"""
    office = parse_recipe("""
schema = 1
id = "office"
kind = "command"
title = "轉 PDF"
summary = "轉 PDF"
trust = "curated"
[source]
type = "manual"
[match]
examples = ["轉成 pdf"]
keywords = ["pdf"]
[slots.input]
type = "path"
required = true
ask = "要轉哪個文件？"
[slots.output]
type = "path"
default = "{input|dir}/{input|stem}.pdf"
[run]
argv = ["soffice", "{input}"]
""")
    ok, dropped = slots.accept(office.slots, {"input": "這個", "output": "out.pdf"}, tmp_path, ["把這個轉成 pdf 存成 out.pdf"])
    assert "input" not in ok and "找不到" in dropped["input"] and ok["output"] == str(tmp_path / "out.pdf")
    (tmp_path / "報告.docx").write_text("x")
    ok, _ = slots.accept(office.slots, {"input": "報告.docx"}, tmp_path, ["把報告.docx轉成 pdf"])
    assert ok["input"] == str(tmp_path / "報告.docx")


PKG = """
schema = 1
id = "pkg"
kind = "command"
title = "查套件"
summary = "查套件有沒有裝"
trust = "curated"
[source]
type = "manual"
[match]
examples = ["firefox 有裝嗎"]
keywords = ["套件"]
[slots.package]
type = "string"
required = true
pattern = "[A-Za-z0-9@._+-]+"
pattern_hint = "套件名稱"
[run]
argv = ["pacman", "-Qi", "{package}"]
[risk]
level = "read"
"""


def test_a_slot_that_misses_its_pattern_drops_the_pick():
    """2026-12-07 #75：「我現在用的是哪個核心版本」→ pacman-installed-check、package=「核心版本」。"""
    j, _ = http(reply(json.dumps({"choice": "1", "slots": {"package": "核心版本"}})))
    v = j.judge("我現在用的是哪個核心版本", {}, [parse_recipe(PKG)])
    assert v.choice is None and "核心版本" in v.rejected
    j, _ = http(reply(json.dumps({"choice": "1", "slots": {"package": "firefox"}})))
    assert j.judge("firefox 有裝嗎", {}, [parse_recipe(PKG)]).choice == "pkg"


def test_a_user_answer_that_misses_the_pattern_is_asked_again(tmp_path):
    slot = parse_recipe(PKG).slots["package"]
    assert isinstance(slots.parse_value(slot, "核心版本", tmp_path), slots.Invalid)
    assert slots.parse_value(slot, "linux-zen", tmp_path) == "linux-zen"


def test_a_stable_judge_breaks_order_disagreements_by_rank():
    # #144：同一組候選換順序，4B 的選擇會變（#135 [speed, activity, status] → none、反過來 → speed）
    from pod_assistant.judge import StableJudge, Verdict

    class Fickle:
        def __init__(self, picks):
            self.picks = picks

        def judge(self, query, context, candidates, allow_none=True):
            return Verdict(self.picks[candidates[0].id])

    rs = [type("R", (), {"id": i})() for i in ("a", "b", "c")]
    assert StableJudge(Fickle({"a": None, "c": "a"})).judge("q", {}, rs).choice == "a"  # none 不算選擇
    assert StableJudge(Fickle({"a": "b", "c": "a"})).judge("q", {}, rs).choice == "a"  # 取排名前的
    assert StableJudge(Fickle({"a": None, "c": None})).judge("q", {}, rs).choice is None
    assert StableJudge(Fickle({"a": "c", "c": "c"})).judge("q", {}, rs).choice == "c"


def test_a_switch_the_other_way_round_is_not_taken():
    from types import SimpleNamespace
    from pod_assistant.judge import opposite_switch
    on, off = SimpleNamespace(title="打開 Wi-Fi"), SimpleNamespace(title="關閉藍牙")
    assert opposite_switch("把 wifi 關掉", on)
    assert opposite_switch("打開藍牙", off)
    assert not opposite_switch("打開 wifi", on)
    assert not opposite_switch("wifi", on)  # 沒說開或關：不判斷
