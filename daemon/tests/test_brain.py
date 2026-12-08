import json
import os
import stat
import threading
from pathlib import Path

import pytest
from fake_embed import FakeEmbedder

from pod_assistant import embed, lint
from pod_assistant.actionlog import JsonlLog
from pod_assistant.brain import RouterBrain
from pod_assistant.executor import Result
from pod_assistant.judge import HttpJudge, JudgeError, JudgeLeg, Verdict
from pod_assistant.protocol import Choose, Query, Say, State
from pod_assistant.router import Thresholds

pytestmark = pytest.mark.asyncio

HEADER = """\
schema  = 1
id      = "{id}"
kind    = "{kind}"
title   = "{title}"
summary = "{title}"
trust   = "{trust}"

[source]
type = "{source}"

[match]
examples = ["{word}", "{word} 一下", "幫我 {word}"]
keywords = ["{word}"]
"""


def recipe(id, kind, word, body, trust="curated", title=None):
    source = {"curated": "manual", "config": "hyprland-binds", "imported": "tldr"}[trust]
    return HEADER.format(id=id, kind=kind, title=title or id, trust=trust, source=source, word=word) + body


ANSWER = recipe("demo-shot", "answer", "截圖", """
[answer]
data = { keys = "Print" }
say  = [{ tag = "report", text = "截圖要按 {keys}。" }]

[answer.offer]
label = "現在截圖"
run   = { argv = ["shooter", "area"], risk = "write" }
""", trust="config")

CONVERT = recipe("demo-convert", "command", "轉檔", """
[slots.input]
type     = "path"
required = true
glob     = "*.svg"
from     = ["selection.file", "window.cwd_pick"]
ask      = "要轉哪個 SVG 檔？"

[slots.width]
type = "int"

[slots.output]
type    = "path"
default = "{input|dir}/{input|stem}.png"

[run]
argv = ["converter", { if = "width", argv = ["-w", "{width}"] }, "-o", "{output}", "{input}"]

[risk]
level = "write"
undo  = ["rm", "--", "{output}"]

[explain]
concept = "向量圖要先點陣化。"
args = { "-w" = "寬度", "-o" = "輸出檔名" }
alternatives = [{ tool = "inkscape", when = "字型畫不對時" }]

[after]
check = { exists = "{output}" }
say   = [{ tag = "report", text = "已輸出 {output|name}。" }]
""")

IMPORTED_READ = recipe("tldr/lister/list", "command", "列出", """
[run]
argv = ["lister", "--all"]

[risk]
level = "read"
""", trust="imported")

EXPLAINED_READ = recipe("demo-probe", "command", "探測", """
[run]
argv = ["prober", "-q"]

[risk]
level = "read"

[explain]
concept = "探測會讀取硬體狀態。"
args = { "-q" = "安靜模式" }
""")

CURATED_READ = recipe("demo-status", "command", "狀態", """
[run]
argv = ["statuser"]

[risk]
level = "read"
""")

SUDO = recipe("demo-root", "command", "升級", """
[run]
argv = ["pacman", "-Syu"]

[risk]
level = "sudo"
""")

NEEDS = recipe("demo-needs", "command", "需要工具", """
[requires]
cmd = ["not-installed-tool"]
pkg = ["some-pkg"]

[run]
argv = ["not-installed-tool"]

[risk]
level = "read"
""")

PLAYBOOK = recipe("demo-diag", "playbook", "連不上", r"""
[slots.ssid]
type        = "enum"
choices_cmd = ["scanner", "-g"]
ask         = "是哪一個 WiFi？"

[[steps]]
do   = "collect"
var  = "block"
argv = ["blocker"]

[[steps]]
do = "rule"
cases = [{ var = "block", match = "Soft blocked: yes", goto = "soft" }]

[[steps]]
do   = "collect"
var  = "scan"
argv = ["scanner", "list"]

[[steps]]
do = "ask"
slot = "ssid"

[[steps]]
do   = "collect"
var  = "log"
argv = ["logger"]
trim = { grep = "(?i)error", tail = 5 }

[[steps]]
do = "rule"
cases = [
  { var = "scan", match = "(?m)^{ssid}\\s", negate = true, goto = "absent" },
  { var = "log", match = "handshake", goto = "password" },
]

[[steps]]
do     = "interpret"
model  = "thinking"
inputs = ["scan", "log"]
focus  = "{ssid} 怎麼了"

[[steps]]
do = "escalate"

[conclusions.soft]
say = [{ tag = "report", text = "被軟體關閉了。" }, { tag = "proposal", text = "解除封鎖。" }]
fix = { argv = ["unblocker", "wifi"], risk = "system" }

[conclusions.absent]
say = [{ tag = "report", text = "掃描結果中沒有「{ssid}」。" }]

[conclusions.password]
say = [{ tag = "alert", text = "認證失敗。" }]
fix = { recipe = "demo-not-written" }
""")

ALL = [ANSWER, CONVERT, IMPORTED_READ, CURATED_READ, EXPLAINED_READ, SUDO, NEEDS, PLAYBOOK]


class FakeExecutor:
    def __init__(self, outputs=None, missing=("not-installed-tool",)):
        self.calls: list[list[str]] = []
        self.outputs = outputs or {}
        self.missing = set(missing)

    async def run(self, cmd, cwd, timeout=60.0):
        argv = cmd.argv()
        self.calls.append(argv)
        out = self.outputs.get(argv[0], "")
        if callable(out):
            return out(argv)
        return out if isinstance(out, Result) else Result(0, out, "")

    def has_command(self, name):
        return name not in self.missing


class Harness:
    def __init__(self, tmp_path: Path, executor: FakeExecutor, thresholds: Thresholds, texts=ALL, embedder=None, judge=None, fallback=None):
        for i, text in enumerate(texts):
            (tmp_path / "recipes" / f"r{i}.toml").parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / "recipes" / f"r{i}.toml").write_text(text, encoding="utf-8")
        loaded = lint.load_files(lint.toml_files([tmp_path / "recipes"]))
        assert not loaded.findings, loaded.findings
        self.log_path = tmp_path / "private" / "history" / "actions.jsonl"
        self.executor = executor
        recipes = [i.recipe for i in loaded.loaded]
        semantic = None
        if embedder is not None:
            cache = embed.VectorCache(tmp_path / "private" / "index" / "embeddings.sqlite")
            embed.fill_missing(recipes, embedder, cache)
            semantic = embed.SemanticLeg(embedder, embed.load_index(recipes, embedder.model, cache)[0])
        self.routing_path = tmp_path / "private" / "history" / "routing.jsonl"
        leg = JudgeLeg(judge) if judge is not None else None
        self.brain = RouterBrain(recipes, executor, JsonlLog(self.log_path), thresholds, semantic, leg, JsonlLog(self.routing_path), fallback)
        self.sent: list = []

    async def send(self, msg):
        self.sent.append(msg)

    async def query(self, text, context=None) -> list:
        start = len(self.sent)
        await self.brain.on_query(Query(text=text, context=context), self.send)
        return self.sent[start:]

    async def choose(self, turn, option) -> list:
        start = len(self.sent)
        await self.brain.on_choose(Choose(turn=turn, option=option), self.send)
        return self.sent[start:]

    def routing(self) -> list[dict]:
        return [json.loads(line) for line in self.routing_path.read_text().splitlines()]

    def actions(self) -> list[dict]:
        if not self.log_path.exists():
            return []
        return [json.loads(line) for line in self.log_path.read_text().splitlines()]


def say_of(msgs) -> Say:
    says = [m for m in msgs if isinstance(m, Say)]
    assert len(says) == 1, msgs
    return says[0]


def texts(say: Say) -> list[str]:
    return [f"{s.tag}:{s.text}" for s in say.segments]


def option_ids(say: Say) -> list[str] | None:
    return [o.id for o in say.options] if say.options else None


DIRECT = Thresholds(t_abs=0.0, ratio=1.0, t_min=0.0)


@pytest.fixture
def svg(tmp_path):
    path = tmp_path / "work" / "logo file.svg"
    path.parent.mkdir()
    path.write_text("<svg/>")
    return path


def writes_output(argv):
    Path(argv[argv.index("-o") + 1]).write_bytes(b"png")
    return Result(0, "", "")


async def test_answer_says_the_fact_and_runs_the_offer_only_on_run(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    msgs = await h.query("截圖")
    say = say_of(msgs)
    assert texts(say) == ["report:截圖要按 Print。", "proposal:要現在截圖嗎？"]
    assert option_ids(say) == ["run", "cancel"]
    assert h.executor.calls == []

    done = await h.choose(say.turn, "run")
    assert h.executor.calls == [["shooter", "area"]]
    assert State(pod="working") in done and done[-1] == State(pod="idle")
    assert [a["argv"] for a in h.actions()] == [["shooter", "area"]]


NOTE = recipe("demo-swap", "answer", "交換", """
[answer]
data = { keys = "Super + Ctrl + 方向鍵" }
say  = [{ tag = "report", text = "交換視窗要按 {keys}。" }]

[explain]
concept = "寫在 hyprland.lua 第 352 行。"
""", trust="config")


async def test_answer_keeps_context_behind_explain(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT, texts=[NOTE])
    say = say_of(await h.query("交換"))
    assert texts(say) == ["report:交換視窗要按 Super + Ctrl + 方向鍵。"]
    assert option_ids(say) == ["ok", "explain"]
    assert texts(say_of(await h.choose(say.turn, "explain"))) == ["report:寫在 hyprland.lua 第 352 行。"]

    again = say_of(await h.query("交換"))
    assert await h.choose(again.turn, "ok") == [State(pod="idle")]


async def test_command_asks_then_proposes_explains_runs_and_checks(tmp_path, svg):
    h = Harness(tmp_path, FakeExecutor({"converter": writes_output}), DIRECT)
    asked = await h.query("轉檔")
    assert texts(say_of(asked)) == ["query:要轉哪個 SVG 檔？"]
    assert option_ids(say_of(asked)) is None and asked[-1] == State(pod="idle")

    proposal = say_of(await h.query(str(svg)))
    png = svg.with_suffix(".png")
    assert texts(proposal) == [f"proposal:執行 converter -o '{png}' '{svg}'"]
    assert option_ids(proposal) == ["run", "explain", "cancel"]

    explained = say_of(await h.choose(proposal.turn, "explain"))
    assert "report:向量圖要先點陣化。" in texts(explained)
    # 原理 → 參數（一段，只列指令裡有的）→ 替代方案與參考（一段）；提案已經顯示過指令，不再重複
    assert texts(explained)[1:3] == ["report:參數：\n-o：輸出檔名", "report:替代方案 inkscape：字型畫不對時"]
    assert not any("完整指令" in t for t in texts(explained))
    assert option_ids(explained) == ["run", "cancel"]

    done = say_of(await h.choose(proposal.turn, "run"))
    assert texts(done) == ["report:已輸出 logo file.png。"]
    assert h.executor.calls == [["converter", "-o", str(png), str(svg)]]
    [record] = h.actions()
    assert record["recipe"] == "demo-convert" and record["query"] == "轉檔" and record["exit"] == 0
    assert record["undo"] == ["rm", "--", str(png)] and record["risk"] == "write"


async def test_bad_slot_reply_is_reported_and_asked_again(tmp_path, svg):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    await h.query("轉檔")
    again = say_of(await h.query(str(tmp_path / "nope.svg")))
    assert texts(again)[0].startswith("alert:找不到") and texts(again)[1] == "query:要轉哪個 SVG 檔？"
    assert option_ids(say_of(await h.query(str(svg)))) == ["run", "explain", "cancel"]


async def test_a_reply_that_is_clearly_not_a_path_drops_the_question_and_is_routed(tmp_path, svg):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    await h.query("轉檔")
    say = say_of(await h.query("截圖"))
    assert texts(say)[:2] == ["report:這句不像是剛才那個問題的回答，先放下那個問題，當成新的要求處理。", "report:截圖要按 Print。"]
    assert option_ids(say_of(await h.query(str(svg)))) != ["run", "explain", "cancel"]


@pytest.mark.parametrize("reply", ["logo.svgg", "~/work/logo", "./logo"])
async def test_a_mistyped_path_is_asked_again(tmp_path, svg, reply):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    await h.query("轉檔")
    again = say_of(await h.query(reply))
    assert texts(again)[0].startswith("alert:") and texts(again)[-1] == "query:要轉哪個 SVG 檔？"


async def test_slots_come_from_the_sentence_and_the_terminal_cwd(tmp_path, svg):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    say = say_of(await h.query("轉檔 'logo file.svg' 給我 512 寬", context={"window.cwd": str(svg.parent)}))
    assert texts(say)[-1] == f"proposal:執行 converter -w 512 -o '{svg.with_suffix('.png')}' '{svg}'"


async def test_cwd_pick_fills_a_path_when_exactly_one_file_matches(tmp_path, svg):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    say = say_of(await h.query("轉檔", context={"window.cwd": str(svg.parent)}))
    assert texts(say)[-1].endswith(f"'{svg}'")


async def test_imported_read_needs_confirmation_but_curated_read_runs_directly(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"statuser": "all good\n"}), DIRECT)
    imported = say_of(await h.query("列出"))
    assert any("tldr 的範例指令" in t or "Pod 沒有檢查過參數" in t for t in texts(imported))
    assert option_ids(imported) == ["run", "cancel"] and h.executor.calls == []

    direct = say_of(await h.query("狀態"))
    assert h.executor.calls == [["statuser"]]
    assert texts(direct) == ["report:all good"]  # 唯讀的查詢：輸出就是答案
    assert h.actions() == []  # read 沒有副作用，不記錄


async def test_auto_read_shows_the_result_first_and_keeps_the_concept_behind_explain(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"prober": "awake\n"}), DIRECT)
    say = say_of(await h.query("探測"))
    assert texts(say) == ["report:awake"]
    assert option_ids(say) == ["ok", "explain"]
    explained = texts(say_of(await h.choose(say.turn, "explain")))
    assert explained == ["report:探測會讀取硬體狀態。", "report:參數：\n-q：安靜模式", "report:完整指令：prober -q"]


async def test_sudo_is_never_executed(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    msgs = await h.query("升級")
    say = say_of(msgs)
    assert texts(say)[0] == "alert:這個指令需要 root 權限，Pod 不會代為執行。完整指令：pacman -Syu"
    assert option_ids(say) is None and h.executor.calls == []
    assert State(pod="alert") in msgs


async def test_missing_requirement_names_the_package(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    say = say_of(await h.query("需要工具"))
    assert texts(say)[0].startswith("report:需要先安裝 some-pkg")
    assert h.executor.calls == []


async def test_clarify_lists_candidates_and_handles_the_pick(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), Thresholds(t_abs=0.0, ratio=1e9, t_min=0.0))
    say = say_of(await h.query("截圖 狀態"))
    assert texts(say) == ["query:你是指哪一個？"]
    ids = option_ids(say)
    assert ids[-1] == "none" and len(ids) == 3
    labels = [o.label for o in say.options]
    picked = say_of(await h.choose(say.turn, ids[labels.index("demo-shot")]))
    assert texts(picked)[0] == "report:截圖要按 Print。"

    again = say_of(await h.query("截圖 狀態"))
    none = say_of(await h.choose(again.turn, "none"))
    assert texts(none)[0] == "report:沒有找到符合這個需求的 recipe。"


async def test_no_match_says_the_local_model_is_missing(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), Thresholds())
    msgs = await h.query("Pod，今天好累")
    assert msgs[0] == State(pod="thinking") and msgs[-1] == State(pod="idle")
    assert "本地模型還沒有接上這個功能" in texts(say_of(msgs))[1]


async def test_choose_on_a_stale_turn_only_returns_idle(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    say = say_of(await h.query("截圖"))
    await h.query("狀態")
    assert await h.choose(say.turn, "run") == [State(pod="idle")]
    assert h.executor.calls == [["statuser"]]


async def test_playbook_rule_hits_a_conclusion_and_proposes_the_fix(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"blocker": "phy0: Wireless LAN\n\tSoft blocked: yes\n"}), DIRECT)
    say = say_of(await h.query("連不上"))
    assert texts(say) == ["report:被軟體關閉了。", "proposal:解除封鎖。", "proposal:指令：unblocker wifi"]
    assert option_ids(say) == ["run", "cancel"]
    assert h.executor.calls == [["blocker"]]


async def test_playbook_suspends_on_ask_and_resumes_where_it_stopped(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"scanner": "HomeNet  80\nLab  40\n"}), DIRECT)
    asked = say_of(await h.query("連不上"))
    assert texts(asked) == ["query:是哪一個 WiFi？"]
    assert h.executor.calls == [["blocker"], ["scanner", "list"]]

    concluded = say_of(await h.query("MyNet"))
    assert texts(concluded) == ["report:掃描結果中沒有「MyNet」。"]
    assert h.executor.calls == [["blocker"], ["scanner", "list"], ["logger"]]


async def test_playbook_without_a_matching_rule_escalates_with_trimmed_evidence(tmp_path):
    log = "10:00 ok\n10:01 error: dhcp lease lost\n10:02 fine\n"
    h = Harness(tmp_path, FakeExecutor({"scanner": "Lab  40\n", "logger": log}), DIRECT)
    await h.query("連不上")
    say = say_of(await h.query("Lab"))
    assert texts(say)[0] == "report:規則沒有找到已知的原因。"
    assert "report:「log」裡最相關的幾行：\n10:01 error: dhcp lease lost" in texts(say)
    assert "地堡" in texts(say)[-1]


async def test_fix_pointing_at_an_unwritten_recipe_says_so(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"scanner": "Lab  40\n", "logger": "4-way handshake timeout"}), DIRECT)
    await h.query("連不上")
    say = say_of(await h.query("Lab"))
    assert texts(say) == ["alert:認證失敗。", "report:修正用的 recipe「demo-not-written」還沒有寫，目前只能說明到這裡。"]


async def test_failed_command_reports_exit_and_stderr(tmp_path, svg):
    failing = Result(1, "", "line one\nconverter: cannot parse file\n")
    h = Harness(tmp_path, FakeExecutor({"converter": failing}), DIRECT)
    await h.query("轉檔")
    proposal = say_of(await h.query(str(svg)))
    done = say_of(await h.choose(proposal.turn, "run"))
    assert texts(done)[0] == "alert:執行失敗（exit 1）。"
    assert "converter: cannot parse file" in texts(done)[1]
    assert "本地模型還沒有接上這個功能" in texts(done)[2]
    assert h.actions()[0]["exit"] == 1


async def test_clarify_labels_disambiguate_titles_that_truncate_alike():
    from pod_assistant.brain import clarify_labels

    a = "tar：Extract a (compressed) archive file into the current directory verbosely"
    b = "tar：Extract a (compressed) archive file into the target directory"
    labels = clarify_labels([a, b, "短的"])
    assert labels[0] != labels[1] and labels[2] == "短的"
    assert labels[1] == "…target directory"


async def test_dismiss_drops_a_pending_slot_question(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    assert texts(say_of(await h.query("轉檔"))) == ["query:要轉哪個 SVG 檔？"]
    await h.brain.on_dismiss()
    assert texts(say_of(await h.query("截圖")))[0] == "report:截圖要按 Print。"


SEMANTIC = Thresholds(t_abs=0.0, ratio=1.0, t_min=0.0, fusion="semantic", c_abs=0.6, c_margin=0.05, c_min=0.3)


async def test_semantic_leg_finds_a_recipe_the_keywords_miss(tmp_path):
    fts_only = Harness(tmp_path / "a", FakeExecutor(), SEMANTIC)
    assert texts(say_of(await fts_only.query("截一張圖")))[0] == "report:沒有找到符合這個需求的 recipe。"
    h = Harness(tmp_path / "b", FakeExecutor(), SEMANTIC, embedder=FakeEmbedder())
    assert texts(say_of(await h.query("截一張圖")))[0] == "report:截圖要按 Print。"


async def test_embedder_failure_falls_back_to_keywords(tmp_path):
    emb = FakeEmbedder()
    h = Harness(tmp_path, FakeExecutor(), SEMANTIC, embedder=emb)
    emb.fail = True
    assert texts(say_of(await h.query("截圖")))[0] == "report:截圖要按 Print。"
    assert texts(say_of(await h.query("截一張圖")))[0] == "report:沒有找到符合這個需求的 recipe。"


class FakeJudge:
    """The model's side of judge.py: returns a fixed verdict (or raises) and records what it was shown."""

    def __init__(self, verdict=None, error=None):
        self.verdict = verdict
        self.error = error
        self.calls: list[tuple[str, list[str]]] = []

    def judge(self, query, context, candidates, allow_none=True):
        self.calls.append((query, [r.id for r in candidates]))
        if self.error:
            raise JudgeError(self.error)
        return self.verdict


UNSURE = Thresholds(t_abs=0.0, ratio=1e9, t_min=0.0)


async def test_judge_pick_is_handled_as_direct_with_its_checked_slots(tmp_path, svg):
    judge = FakeJudge(Verdict("demo-convert", {"input": str(svg), "width": 64}, latency_ms=300, prompt_tokens=400))
    h = Harness(tmp_path, FakeExecutor(), UNSURE, judge=judge)
    say = say_of(await h.query(f"把 {svg} 轉檔 一下 狀態 64"))
    assert judge.calls and "demo-convert" in judge.calls[0][1] and len(judge.calls[0][1]) == 3
    png = svg.with_suffix(".png")
    assert texts(say) == [
        f"proposal:執行 converter -w 64 -o '{png}' '{svg}'",
    ]
    [line] = h.routing()
    assert line["query"] == f"把 {svg} 轉檔 一下 狀態 64" and line["stage1"]["kind"] == "clarify"
    assert line["judge"]["choice"] == "demo-convert" and line["judge"]["latency_ms"] == 300 and line["judge"]["dropped"] == {}
    assert line["outcome"] == {"kind": "direct", "recipe": "demo-convert"}
    assert line["fts"] and line["sem"] is None


async def test_judge_slot_that_fails_the_checks_is_dropped_and_asked(tmp_path):
    judge = FakeJudge(Verdict("demo-convert", {"input": str(tmp_path / "missing.svg")}))
    h = Harness(tmp_path, FakeExecutor(), UNSURE, judge=judge)
    say = say_of(await h.query("轉檔 狀態"))
    assert texts(say) == ["query:要轉哪個 SVG 檔？"] and say.segments[0].note == "判斷：demo-convert"
    assert "input" in h.routing()[0]["judge"]["dropped"]


async def test_judge_none_is_no_match(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), UNSURE, judge=FakeJudge(Verdict(None)))
    say = say_of(await h.query("轉檔 狀態"))
    assert texts(say)[0] == "report:沒有找到符合這個需求的 recipe。"
    assert h.routing()[0]["outcome"] == {"kind": "nomatch"}


async def test_judge_failure_falls_back_to_asking_and_waits_before_retrying(tmp_path):
    judge = FakeJudge(error="connection refused")
    h = Harness(tmp_path, FakeExecutor(), UNSURE, judge=judge)
    msgs = await h.query("轉檔 狀態")
    assert msgs[0] == State(pod="thinking")
    say = say_of(msgs)
    assert texts(say) == ["query:你是指哪一個？"] and option_ids(say)[-1] == "none"
    assert h.routing()[0]["judge"] == {"error": "connection refused"}
    await h.query("轉檔 狀態")
    assert len(judge.calls) == 1


async def test_confident_stage_one_does_not_call_the_judge(tmp_path):
    judge = FakeJudge(Verdict(None))
    h = Harness(tmp_path, FakeExecutor(), DIRECT, judge=judge)
    assert texts(say_of(await h.query("截圖")))[0] == "report:截圖要按 Print。"
    assert judge.calls == [] and h.routing()[0]["judge"] is None


async def test_judge_slot_wins_over_the_whitespace_extractor(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "logo.svg").write_text("<svg/>")
    (work / "my logo.svg").write_text("<svg/>")
    judge = FakeJudge(Verdict("demo-convert", {"input": "my logo.svg"}))
    h = Harness(tmp_path, FakeExecutor(), UNSURE, judge=judge)
    say = say_of(await h.query("把 my logo.svg 轉檔 狀態", {"window.cwd": str(work)}))
    assert texts(say)[-1] == f"proposal:執行 converter -o '{work / 'my logo.png'}' '{work / 'my logo.svg'}'"


@pytest.mark.parametrize(
    "response",
    [
        [1],
        {"choices": [{"message": {"content": None}, "finish_reason": "stop"}]},
        {"choices": [{"message": {"content": '{"choice": ["1"], "slots": {}}'}, "finish_reason": "stop"}]},
    ],
)
async def test_malformed_judge_reply_gives_the_clarify_list(tmp_path, response):
    h = Harness(tmp_path, FakeExecutor(), UNSURE, judge=HttpJudge(transport=lambda body: response))
    say = say_of(await h.query("轉檔 狀態"))
    assert texts(say) == ["query:你是指哪一個？"] and option_ids(say)[-1] == "none"
    assert "error" in h.routing()[0]["judge"]


async def test_stalled_judge_hits_the_total_deadline_and_the_user_gets_the_clarify_list(tmp_path):
    class Stalled:
        def judge(self, query, context, candidates, allow_none=True):
            release.wait(5)
            return Verdict("demo-convert")

    release = threading.Event()
    h = Harness(tmp_path, FakeExecutor(), UNSURE, judge=Stalled())
    h.brain.judge.deadline = 0.05
    say = say_of(await h.query("轉檔 狀態"))
    release.set()
    assert texts(say) == ["query:你是指哪一個？"] and "超過總時限" in h.routing()[0]["judge"]["error"]


async def test_unwritable_routing_log_does_not_abort_the_turn(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    h.routing_path.mkdir(parents=True)
    assert texts(say_of(await h.query("截圖")))[0] == "report:截圖要按 Print。"


async def test_unserializable_judge_value_does_not_abort_the_turn(tmp_path):
    judge = FakeJudge(Verdict("demo-convert", {"width": object()}))
    h = Harness(tmp_path, FakeExecutor(), UNSURE, judge=judge)
    say = say_of(await h.query("轉檔 狀態"))
    assert say.segments[0].note == "判斷：demo-convert"
    assert not h.routing_path.exists() or h.routing_path.read_text() == ""


async def test_routing_record_clips_long_values_and_is_private(tmp_path):
    long = "x" * 5000
    judge = FakeJudge(Verdict("demo-convert", {"input": long, "width": 64}))
    old = os.umask(0)
    try:
        h = Harness(tmp_path, FakeExecutor(), UNSURE, judge=judge)
        await h.query("轉檔 狀態 " + long)
    finally:
        os.umask(old)
    [line] = h.routing()
    assert len(line["query"]) == 500 and len(line["judge"]["slots"]["input"]) == 500 and line["judge"]["slots"]["width"] == 64
    assert all(len(v) <= 500 for v in line["judge"]["dropped"].values())
    assert stat.S_IMODE(h.routing_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(h.routing_path.parent.stat().st_mode) == 0o700


READ_WITH_SLOT = recipe("demo-peek", "command", "窺看", """
[slots.target]
type     = "string"
required = true
ask      = "看哪一個？"

[run]
argv = ["peeker", "{target}"]

[risk]
level = "read"
""")


async def test_judge_cannot_invent_a_path_the_user_never_mentioned(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "secret.svg").write_text("<svg/>")
    (work / "other.svg").write_text("<svg/>")
    judge = FakeJudge(Verdict("demo-convert", {"input": "secret.svg"}))
    h = Harness(tmp_path, FakeExecutor(), UNSURE, judge=judge)
    say = say_of(await h.query("轉檔 狀態", {"window.cwd": str(work)}))
    assert texts(say) == ["query:要轉哪個 SVG 檔？"] and say.segments[0].note == "判斷：demo-convert"
    assert "input" in h.routing()[0]["judge"]["dropped"]


async def test_judge_value_from_the_users_words_still_needs_confirmation_even_for_a_read(tmp_path):
    ex = FakeExecutor()
    judge = FakeJudge(Verdict("demo-peek", {"target": "alpha"}))
    h = Harness(tmp_path, ex, UNSURE, texts=[READ_WITH_SLOT, CURATED_READ], judge=judge)
    say = say_of(await h.query("窺看 alpha 狀態"))
    assert texts(say)[-1] == "proposal:執行 peeker alpha" and option_ids(say)[0] == "run" and ex.calls == []
    assert say_of(await h.choose(say.turn, "run")) and ex.calls == [["peeker", "alpha"]]


async def test_a_read_without_judged_values_still_runs_directly(tmp_path):
    ex = FakeExecutor()
    h = Harness(tmp_path, ex, DIRECT, texts=[READ_WITH_SLOT, CURATED_READ])
    await h.query("狀態")
    assert ex.calls == [["statuser"]]


async def test_users_explicit_path_beats_a_different_existing_file_from_the_judge(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "logo.svg").write_text("<svg/>")
    (work / "other.svg").write_text("<svg/>")
    judge = FakeJudge(Verdict("demo-convert", {"input": "other.svg"}))
    h = Harness(tmp_path, FakeExecutor(), UNSURE, judge=judge)
    ctx = {"window.cwd": str(work), "clipboard.text": "other.svg"}
    say = say_of(await h.query("把 logo.svg 轉檔 狀態", ctx))
    assert texts(say)[-1] == f"proposal:執行 converter -o {work / 'logo.png'} {work / 'logo.svg'}"
    assert h.routing()[0]["judge"]["slots"] == {"input": "other.svg"}


async def test_wifi_diagnose_not_in_range_shows_the_networks_it_did_see(tmp_path):
    """2026-12-07：原本問「要看目前掃得到的網路清單嗎？」卻沒有選項；改成直接列出已經收集到的掃描結果。"""
    real = (lint.find_repo_root() / "recipes" / "network" / "wifi-diagnose.toml").read_text(encoding="utf-8")
    scan = "SSID      SIGNAL  SECURITY  CHAN\nHomeNet   80      WPA2      6\nLab       40      WPA2      11\n"
    ex = FakeExecutor({"rfkill": "0: phy0: Wireless LAN\n\tSoft blocked: no\n\tHard blocked: no\n", "nmcli": scan})
    h = Harness(tmp_path, ex, DIRECT, texts=[real])
    assert texts(say_of(await h.query("我連不上 WiFi")))[-1] == "query:是哪一個 WiFi？"
    concluded = texts(say_of(await h.query("MyNet")))
    assert concluded[0] == "report:掃描結果中沒有「MyNet」。"
    assert concluded[-1].startswith("report:目前掃得到的網路：") and "HomeNet" in concluded[-1] and "Lab" in concluded[-1]
    assert not any(t.startswith("proposal:") for t in concluded)


async def test_long_read_output_shows_the_head_and_counts_the_rest(tmp_path):
    out = "".join(f"line {i}\n" for i in range(20))
    h = Harness(tmp_path, FakeExecutor({"statuser": out}), DIRECT)
    [text] = texts(say_of(await h.query("狀態")))
    assert text.startswith("report:line 0\n") and "line 14" in text and "line 15" not in text and text.endswith("（後面還有 5 行）")


async def test_empty_read_output_says_so(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"statuser": ""}), DIRECT)
    assert texts(say_of(await h.query("狀態"))) == ["report:查完了，沒有輸出。"]


VOLUME = recipe("demo-louder", "answer", "大聲", """
[answer]
data = { keys = "音量增加鍵" }
say  = [{ tag = "report", text = "調高音量的快捷鍵是 {keys}。" }]

[answer.offer]
label      = "調高音量"
on_request = true
run        = { argv = ["louder"], risk = "write" }
""", trust="config")


async def test_a_spoken_request_runs_an_on_request_offer_at_once(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT, texts=[VOLUME])
    done = say_of(await h.query("大聲一點"))
    assert texts(done) == ["report:已調高音量。（快捷鍵：音量增加鍵）"] and option_ids(done) is None
    assert h.executor.calls == [["louder"]] and h.actions()[0]["recipe"] == "demo-louder"


async def test_a_how_to_question_still_explains_and_asks(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT, texts=[VOLUME])
    say = say_of(await h.query("大聲要按什麼"))
    assert texts(say) == ["report:調高音量的快捷鍵是 音量增加鍵。", "proposal:要調高音量嗎？"] and h.executor.calls == []


@pytest.mark.parametrize("query", ["大聲是不是開著", "大聲有沒有開"])
async def test_a_status_question_does_not_press_the_key(tmp_path, query):
    # #127：「麥克風是不是靜音」直接按了麥克風靜音鍵（切換）
    h = Harness(tmp_path, FakeExecutor(), DIRECT, texts=[VOLUME])
    await h.query(query)
    assert h.executor.calls == []


async def test_without_on_request_a_request_is_still_a_proposal(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    say = say_of(await h.query("截圖"))
    assert "proposal:要現在截圖嗎？" in texts(say) and h.executor.calls == []


async def test_saying_wrong_excludes_that_recipe_for_the_same_sentence(tmp_path):
    """design.md §4.11 自我更新的第三步：「不對」之後，同一句話不再直接走那份 recipe。"""
    from pod_assistant import feedback
    h = Harness(tmp_path, FakeExecutor({"statuser": "ok\n"}), DIRECT)
    h.brain.feedback = feedback.Feedback(tmp_path / "private")
    assert texts(say_of(await h.query("狀態"))) == ["report:ok"]
    ack = texts(say_of(await h.query("不對")))
    assert ack[0].startswith("report:記下了：「狀態」不該用「demo-status」")
    again = texts(say_of(await h.query("狀態")))
    assert again[0] == "report:沒有找到符合這個需求的 recipe。"  # 沒有接上 fallback 的 harness：改走 NoMatch
    assert h.executor.calls == [["statuser"]]
    rec = [json.loads(line) for line in (tmp_path / "private" / "history" / "feedback.jsonl").read_text().splitlines()]
    assert rec[0]["kind"] == "wrong" and rec[0]["recipe"] == "demo-status"
    assert feedback.Feedback(tmp_path / "private").excluded("狀態。", "demo-status")  # 重新載入也記得；標點不影響


async def test_wrong_without_a_previous_turn_is_just_a_sentence(tmp_path):
    from pod_assistant import feedback
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    h.brain.feedback = feedback.Feedback(tmp_path / "private")
    await h.query("不對")
    assert not (tmp_path / "private" / "history" / "feedback.jsonl").exists()


async def test_a_short_followup_is_routed_as_the_rewritten_sentence(tmp_path):
    """2026-12-07 #64：「CPU 溫度」→「那硬碟呢」原本配不到，交給模型後回「無法讀取」。"""
    h = Harness(tmp_path, FakeExecutor({"statuser": "ok\n", "prober": "awake\n"}), DIRECT)
    calls = []
    h.brain.rewrite_followup = lambda prev, text: calls.append((prev, text)) or "探測"
    await h.query("狀態")
    say = say_of(await h.query("那探測呢"))
    assert calls == [("狀態", "那探測呢")]
    assert texts(say) == ["report:awake"] and say.segments[0].note == "當成「探測」"


async def test_a_followup_about_one_item_keeps_only_its_lines(tmp_path):
    """2026-12-08 #182：「CPU 溫度」→「那 GPU 呢」仍列出整張溫度表。"""
    table = "CPU：69°C\n獨顯：56°C\nNVMe 硬碟 nvme0：53°C\n風扇：3802 RPM\n"
    h = Harness(tmp_path, FakeExecutor({"statuser": table}), DIRECT)
    h.brain.rewrite_followup = lambda prev, text: "狀態"
    await h.query("狀態")
    assert texts(say_of(await h.query("那 GPU 呢"))) == ["report:獨顯：56°C"]
    assert texts(say_of(await h.query("那電池呢"))) == ["report:" + table.strip()]  # 一行都沒對上就照原樣


async def test_a_second_followup_builds_on_the_rewritten_sentence(tmp_path):
    """#182：「CPU 溫度」→「那 GPU 呢」→「那硬碟呢」：第二次改寫的依據要是「GPU 溫度」，不是「那 GPU 呢」。"""
    h = Harness(tmp_path, FakeExecutor({"statuser": "ok\n"}), DIRECT)
    calls = []
    h.brain.rewrite_followup = lambda prev, text: calls.append(prev) or "狀態"
    await h.query("狀態")
    await h.query("那 GPU 呢")
    await h.query("那硬碟呢")
    assert calls == ["狀態", "狀態"]
    await h.brain.on_dismiss()
    assert h.brain._last_asked is None


async def test_focus_lines():
    from pod_assistant.followup import focus_lines
    assert focus_lines("記憶體：夠用\nswap：用了 4 GB\n最吃記憶體的程式：", "swap") == "swap：用了 4 GB"
    assert focus_lines("a\nb", "a") is None  # 太短不動


async def test_no_rewrite_without_a_previous_turn_or_for_a_full_sentence(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"statuser": "ok\n"}), DIRECT)
    calls = []
    h.brain.rewrite_followup = lambda prev, text: calls.append(text) or "狀態"
    await h.query("那狀態呢")  # 沒有上一句
    await h.query("我想知道目前電腦整體的狀態怎麼樣")  # 不是短追問
    assert calls == []


async def test_dry_run_runs_reads_but_never_a_write(tmp_path, svg):
    """2026-12-07 #64：情境測試在測試 daemon 上改了使用者的音量。dry-run 的 daemon 不執行會改東西的指令、不記操作紀錄。"""
    h = Harness(tmp_path, FakeExecutor({"statuser": "ok\n", "converter": writes_output}), DIRECT)
    h.brain.dry_run = True
    assert texts(say_of(await h.query("狀態"))) == ["report:ok"]  # read 照常
    await h.query("轉檔")
    proposal = say_of(await h.query(str(svg)))
    done = say_of(await h.choose(proposal.turn, "run"))
    assert h.executor.calls == [["statuser"]] and h.actions() == []
    assert not any(t.startswith("alert:") for t in texts(done))



async def test_a_judged_imported_howto_without_its_values_goes_to_the_model(tmp_path):
    # #122：「怎麼讓 zsh 有自動補全」→ 判斷選了 pueue-completions，再問「要填什麼？（範例是 …）」
    from pod_assistant.brain import _judged_howto_needs_slots
    h = Harness(tmp_path, FakeExecutor(), UNSURE)
    curated = h.brain.recipes["demo-convert"]
    imported = curated.model_copy(update={"trust": "imported"})
    assert _judged_howto_needs_slots(imported, {}, "怎麼把 svg 轉成 png")
    assert not _judged_howto_needs_slots(imported, {}, "把 svg 轉成 png")  # 不是問作法：照舊問
    assert not _judged_howto_needs_slots(curated, {}, "怎麼把 svg 轉成 png")  # curated 的 ask 是寫好的問題
    assert not _judged_howto_needs_slots(imported, {"input": tmp_path / "a.svg"}, "怎麼把 a.svg 轉成 png")


async def test_a_short_result_of_a_write_is_the_report_itself():
    # #136：「幫我開 kitty」→「已執行完成。」「輸出的最後幾行：打開 kitty 了。」兩段客套
    from pod_assistant.brain import Reply, _report_output
    r = Reply()
    _report_output(r, "打開 kitty 了。\n", read=False)
    assert [s.text for s in r.segments] == ["打開 kitty 了。"]
    r = Reply()
    _report_output(r, "\n".join(f"line {i}" for i in range(5)), read=False)
    assert r.segments[0].text == "已執行完成。" and r.segments[1].text.startswith("輸出的最後幾行：")


async def test_a_conversion_the_other_way_is_not_this_recipe(tmp_path):
    # #140：「gif 轉 mp4」被 video-to-gif（影片轉 GIF）直接採用
    from pod_assistant.brain import _reversed_conversion
    h = Harness(tmp_path, FakeExecutor(), UNSURE)
    r = h.brain.recipes["demo-convert"]
    gif = r.model_copy(update={"title": "影片轉 GIF"})
    assert _reversed_conversion(gif, "gif 轉 mp4") and _reversed_conversion(gif, "把 GIF 轉成影片")
    assert not _reversed_conversion(gif, "mp4 轉 gif") and not _reversed_conversion(gif, "把這段影片轉成 gif")
    svg = r.model_copy(update={"title": "SVG 轉 PNG"})
    assert _reversed_conversion(svg, "png 轉 svg") and not _reversed_conversion(svg, "svg 轉 png")


@pytest.mark.parametrize("text, wrong", [
    ("不對", True), ("我要問的不是這個", True), ("不是這個，答非所問", True), ("你說的不對啦", True),
    ("不對稱加密是什麼", False), ("這個不是我要找的檔案嗎", False),
])
async def test_ways_of_saying_the_answer_was_wrong(text, wrong):
    """2026-12-08 #198：使用者實際說「我要問的不是這個」，被當成新問題交給模型。"""
    from pod_assistant.feedback import is_wrong
    assert is_wrong(text) is wrong


async def test_an_answer_that_restates_the_request_is_not_appended_again():
    """2026-12-08 #199：「今天天氣」問地點，回「台北天氣今天天氣」→ 變成「台北天氣今天天氣今天天氣」。"""
    from pod_assistant.brain import _restates
    assert _restates("台北天氣今天天氣", "今天天氣")
    assert not _restates("台北", "明天天氣如何") and not _restates("新竹", "今天天氣")


async def test_a_problem_statement_only_picks_a_diagnosis():
    """2026-12-08 #202：「滑鼠游標不見了」判斷挑了 mouse-speed、「螢幕一直閃」挑了 hdmi-extend-display。"""
    from pod_assistant.brain import PROBLEM
    assert PROBLEM.search("滑鼠游標不見了") and PROBLEM.search("螢幕一直閃") and PROBLEM.search("喇叭沒有聲音")
    assert not PROBLEM.search("游標太小了") and not PROBLEM.search("螢幕亮度調低")


@pytest.mark.parametrize("text, parts", [
    ("電池跟溫度狀況如何", ["電池狀況如何", "溫度狀況如何"]), ("音量調到 30 然後亮度調到 50", ["音量調到 30", "亮度調到 50"]),
    ("先靜音再鎖螢幕", ["靜音", "鎖螢幕"]), ("wayland 跟 x11 差在哪", None), ("再小聲一點", None),
])
async def test_compound_requests_are_split(text, parts):
    """2026-12-08 #214：「電池跟溫度狀況如何」交給模型，一個工具都沒呼叫就編了數字。"""
    from pod_assistant.brain import split_compound
    assert split_compound(text) == parts


async def test_each_part_of_a_compound_request_runs_its_recipe(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"statuser": "ok\n"}), DIRECT)
    h.brain._direct_target = lambda text: "demo-status" if "狀態" in text else ("demo-answer" if "說明" in text else None)
    assert h.brain._compound("看狀態然後看說明") == ["看狀態", "看說明"]
    assert h.brain._compound("看狀態然後看別的") is None  # 有一段對不到就不拆


async def test_a_summarized_proposal_still_names_what_it_will_act_on():
    from pod_assistant.brain import _proposal_text
    from pod_assistant.recipe import RECIPE_ADAPTER
    import tomllib
    from pathlib import Path as P
    root = P(__file__).resolve().parents[2]
    close = RECIPE_ADAPTER.validate_python(tomllib.loads((root / "recipes/desktop/close-app.toml").read_text()))
    assert _proposal_text(close, (), {"app": "zen"}) == "要執行「關掉某個程式的視窗」（zen）嗎？（完整指令在 ▸ 解說）"
    pdf = RECIPE_ADAPTER.validate_python(tomllib.loads((root / "recipes/convert/pdf-to-images.toml").read_text()))
    assert "a.pdf、png、150" in _proposal_text(pdf, (), {"file": "/x/y/a.pdf", "format": "png", "dpi": 150})


async def test_comparing_two_things_is_not_a_status_lookup():
    from pod_assistant.brain import COMPARE
    assert COMPARE.search("zsh 跟 bash 差在哪") and COMPARE.search("vim 還是 neovim 比較好")
    assert not COMPARE.search("電池跟溫度狀況如何") and not COMPARE.search("我的 shell 是哪個")


def test_commands_that_wake_the_dgpu_say_so():
    """#308：tldr 的 nvidia-smi --query 會叫醒休眠中的獨顯，提案時沒提。"""
    from pod_assistant import brain as b
    from pod_assistant.executor import Argv
    assert "叫醒" in b._wakes_dgpu_warning((Argv(("nvidia-smi", "--query")),))
    assert b._wakes_dgpu_warning((Argv(("ls", "-la")),)) is None
