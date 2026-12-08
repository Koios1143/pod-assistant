from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _no_personal_recipes(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("POD_PRIVATE_DATA", str(tmp_path_factory.mktemp("private_data")))

COMMAND = """\
schema  = 1
id      = "demo-convert"
kind    = "command"
title   = "示範轉檔"
summary = "示範用的指令 recipe"
trust   = "curated"

[source]
type = "manual"

[match]
examples = ["轉檔", "幫我轉檔", "convert it"]
keywords = ["convert"]

[slots.input]
type     = "path"
required = true
ask      = "要轉哪個檔？"

[slots.width]
type = "int"

[slots.output]
type    = "path"
default = "{input|dir}/{input|stem}.png"

[run]
argv = ["tool", { if = "width", argv = ["-w", "{width}"] }, "-o", "{output}", "{input}"]

[risk]
level = "write"

[explain]
args = { "-w" = "寬度", "-o" = "輸出" }
"""

PLAYBOOK = """\
schema  = 1
id      = "demo-diagnose"
kind    = "playbook"
title   = "示範診斷"
summary = "示範用的 playbook"
trust   = "curated"

[source]
type = "manual"

[match]
examples = ["壞了", "幫我看看", "診斷一下"]
keywords = ["diagnose"]

[slots.name]
type = "string"
ask  = "哪一個？"

[[steps]]
do   = "collect"
var  = "status"
argv = ["tool", "status"]

[[steps]]
do = "ask"
slot = "name"

[[steps]]
do = "rule"
cases = [
  { var = "status", match = "^{name}\\\\s", goto = "found" },
  { all = [{ var = "status", match = "ok{2,3}" }, { var = "status", field = "n", equals = 1 }], goto = "found" },
]

[[steps]]
do     = "interpret"
model  = "instruct"
inputs = ["status"]
focus  = "看看 {name} 怎麼了"

[conclusions.found]
say = [{ tag = "report", text = "找到 {name}。" }]
fix = { argv = ["tool", "fix", "{name}"], risk = "system" }
"""

ANSWER = """\
schema  = 1
id      = "demo-answer"
kind    = "answer"
title   = "示範回答"
summary = "示範用的 answer recipe"
trust   = "curated"

[source]
type = "manual"

[match]
examples = ["快捷鍵", "按什麼", "怎麼按"]
keywords = ["key"]

[answer]
data = { keys = "Print" }
say  = [{ tag = "report", text = "按 {keys}。" }]

[answer.offer]
label = "現在做"
run   = { argv = ["tool", "go"], risk = "read" }
"""


def mutate(text: str, old: str, new: str) -> str:
    assert old in text, f"fixture 裡找不到 {old!r}"
    return text.replace(old, new, 1)


@pytest.fixture
def write(tmp_path: Path):
    def _write(name: str, text: str) -> Path:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    return _write


import opencc as _opencc

_T2S = _opencc.OpenCC("t2s")


def simp(text: str) -> str:
    """測試要的簡體輸入：原始碼裡只寫繁體字，執行時才轉成簡體（#286，使用者：程式碼裡也不能有簡體字）。"""
    return _T2S.convert(text)
