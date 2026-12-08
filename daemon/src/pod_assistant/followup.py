"""短的追問改寫成完整的一句（2026-12-07 #64）。

「CPU 溫度」→「那硬碟呢」：路由只看這一句，「那硬碟呢」配不到 temperatures，交給模型後回「無法讀取」。
像「那 X 呢」「還有 X 呢」「X 呢」這種短句，而且上一句存在時，用本地 4B 依上一句改寫成完整的一句（「硬碟溫度」）再照常路由。
模型只輸出改寫後的句子（JSON 約束），而且改寫要包含追問裡的詞（不能換掉使用者說的東西）；失敗或不合格就用原句。
"""

import json
import re
from collections.abc import Callable
from typing import Any

from .judge import DEFAULT_MODEL, DEFAULT_URL, JudgeError, http_transport

FOLLOWUP = re.compile(r"(?:那|還有|另外|然後)?\s*(?P<x>[^，。？?！!]{1,12}?)\s*(?:呢|勒|咧)[？?。]?")
SYSTEM = (
    "使用者先問了一句，接著用很短的追問換了對象。把追問改寫成一句完整、獨立的問題：沿用上一句問的事，換成追問裡的對象。"
    "只用追問與上一句裡的詞，不要加別的；不要回答問題；不要照抄追問。"
    "例：上一句「電池還剩多少」、追問「那記憶體呢」→「記憶體還剩多少」；上一句「GPU 溫度」、追問「那風扇呢」→「風扇溫度」。只輸出 JSON。"
)
SCHEMA = {"type": "object", "properties": {"query": {"type": "string", "maxLength": 60}}, "required": ["query"], "additionalProperties": False}

Post = Callable[[dict[str, Any]], dict[str, Any]]


def candidate(text: str) -> str | None:
    """是短的追問就回追問的對象（「硬碟」），不是就 None。"""
    m = FOLLOWUP.fullmatch(text.strip())
    return m["x"].strip() if m and len(text.strip()) <= 14 else None


def rewrite(previous: str, text: str, post: Post | None = None, timeout: float = 8.0) -> str | None:
    target = candidate(text)
    if target is None or not previous.strip():
        return None
    body = {
        "model": DEFAULT_MODEL, "temperature": 0, "max_tokens": 60, "reasoning_format": "none",
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"上一句：「{previous.strip()[:80]}」\n追問：「{text.strip()}」"},
        ],
        "response_format": {"type": "json_schema", "json_schema": {"name": "rewrite", "schema": SCHEMA}},
    }
    try:
        resp = (post or http_transport(DEFAULT_URL, timeout))(body)
        query = json.loads(resp["choices"][0]["message"]["content"])["query"].strip()
    except (JudgeError, KeyError, IndexError, TypeError, ValueError):
        return None
    if not query or target not in query or query == text.strip():
        return None
    return query


# 「CPU 溫度」→「那 GPU 呢」：改寫成「GPU 溫度」後還是同一份 recipe，輸出整張溫度表（#182）。
# 追問只換了對象，所以多行的報告只留提到那個對象的行；一行都沒對上（或全部都對上）就照原樣
ALIASES: dict[str, tuple[str, ...]] = {
    "gpu": ("gpu", "獨顯", "顯卡", "nvidia", "內顯"), "顯卡": ("gpu", "獨顯", "顯卡", "nvidia", "內顯"),
    "獨顯": ("獨顯", "nvidia", "dgpu"), "內顯": ("內顯", "intel", "igpu"),
    "cpu": ("cpu", "處理器"), "處理器": ("cpu", "處理器"),
    "硬碟": ("硬碟", "nvme", "ssd", "sda", "磁碟"), "ssd": ("ssd", "nvme", "硬碟"), "nvme": ("nvme",),
    "風扇": ("風扇", "fan"), "記憶體": ("記憶體", "ram", "memory"), "swap": ("swap",),
}


def focus_lines(text: str, target: str) -> str | None:
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 3:
        return None
    words = ALIASES.get(target.lower(), (target.lower(),))
    kept = [line for line in lines if any(w in line.lower() for w in words)]
    return "\n".join(kept) if 0 < len(kept) < len(lines) else None
