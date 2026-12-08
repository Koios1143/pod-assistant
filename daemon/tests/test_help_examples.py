"""pod/help 列的例句都要真的能用（2026-12-08 #109）：規則層的（提醒、算術、換算）直接用規則驗證，
其餘要出現在 experiments/ux/help.jsonl，讓 `eval route --rules --file experiments/ux/help.jsonl` 驗證它們走到預期的 recipe。"""

import json
import re
import tomllib
from datetime import datetime
from pathlib import Path

from pod_assistant import agent, calc, reminders

ROOT = Path(__file__).resolve().parents[2]
NOT_CHECKED = {"明天台北會下雨嗎"}  # 天氣 plugin（連網），測試裡不跑


def _examples() -> list[str]:
    help_ = tomllib.loads((ROOT / "recipes" / "pod" / "help.toml").read_text(encoding="utf-8"))
    return [q for seg in help_["answer"]["say"] for q in re.findall(r"「([^」]+)」", seg["text"])]


def _goes_to_a_chart_or_media_tool(q: str) -> bool:
    """圖表、圖片、短片的例句（#294）由工具模式的預先呼叫接住（agent.py），不是 recipe。"""
    return (agent.asks_fx(q) or agent.asks_stock(q) or agent.asks_plot(q) or agent.wants_image(q) is not None
            or agent.wants_clip(q) is not None)


def test_every_help_example_is_checked():
    listed = {json.loads(line)["query"] for line in (ROOT / "experiments" / "ux" / "help.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()}
    now = datetime(2026, 12, 8, 10, 0)
    unchecked = [
        q for q in _examples()
        if q not in listed and q not in NOT_CHECKED
        and reminders.parse(q, now) is None and calc.answer(q) is None and calc.convert(q) is None
        and not _goes_to_a_chart_or_media_tool(q)
    ]
    assert not unchecked, f"pod/help 的這些例句沒有驗證：{unchecked}（加進 experiments/ux/help.jsonl 並跑 eval route --rules --file）"
