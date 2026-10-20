"""這次叫出 Pod 以來的對話（design.md §4.7）：只在記憶體裡，Esc（dismiss）清掉，從不寫進磁碟。

任務狀態（brain.TaskState）決定下一句話怎麼解讀；這裡只留給 fallback 模型當聊天紀錄，讓閒聊接得下去。
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from .protocol import Segment

# recipe 的 kind、router 的 clarify／nomatch（模型沒回應）、fallback 的三種輸出
Kind = Literal["command", "answer", "playbook", "clarify", "nomatch", "chat", "model-answer", "model-propose"]

SEGMENT_CHARS = 300
MESSAGE_OVERHEAD = 8


@dataclass(frozen=True)
class Exchange:
    user: str
    reply: tuple[Segment, ...]
    kind: Kind


@dataclass(frozen=True)
class Conversation:
    turns: tuple[Exchange, ...] = ()

    def add(self, user: str, reply: Sequence[Segment], kind: Kind) -> "Conversation":
        return Conversation((*self.turns, Exchange(user, tuple(reply), kind)))

    def extend_last(self, reply: Sequence[Segment]) -> "Conversation":
        """選了選項之後的回覆（執行結果、解說）屬於同一輪。"""
        if not self.turns or not reply:
            return self
        last = self.turns[-1]
        return Conversation((*self.turns[:-1], replace(last, reply=last.reply + tuple(reply))))

    @property
    def last_kind(self) -> Kind | None:
        return self.turns[-1].kind if self.turns else None


def estimate_tokens(text: str) -> int:
    """寧可高估：Qwen3 的詞表裡一個中文字常常不到一個 token，這裡每個非 ASCII 字元算一個，ASCII 每 3 個字元算一個。"""
    wide = sum(1 for c in text if ord(c) > 127)
    return wide + -(-(len(text) - wide) // 3)


def user_content(query: str) -> str:
    return f"使用者的句子：「{query}」"


def assistant_content(e: Exchange) -> str:
    """和 fallback 要求的輸出同一種 JSON，小模型看著自己的格式比較不會亂。"""
    say = [{"tag": s.tag, "text": s.text[:SEGMENT_CHARS]} for s in e.reply]
    return json.dumps({"kind": "chat" if e.kind == "chat" else "answer", "say": say}, ensure_ascii=False)


def history_messages(turns: Sequence[Exchange], budget: int) -> list[dict[str, str]]:
    """從最新的一輪往回放，放不下的較舊的整輪丟掉（不把一輪切一半）。"""
    kept: list[dict[str, str]] = []
    used = 0
    for e in reversed(turns):
        pair = [{"role": "user", "content": user_content(e.user)}, {"role": "assistant", "content": assistant_content(e)}]
        cost = sum(estimate_tokens(m["content"]) + MESSAGE_OVERHEAD for m in pair)
        if used + cost > budget:
            break
        kept[:0] = pair
        used += cost
    return kept


def follows_chat(last: Kind | None, unsure: bool) -> bool:
    """上一輪是閒聊、這句又是階段一沒把握的（Clarify；「哈哈」「還好」「謝謝」常勉強對上幾份 recipe）時，
    當成閒聊的延續交給 fallback，不交給判斷從勉強相關的 recipe 裡挑一個。階段一 Direct 照常執行；NoMatch 本來就交給 fallback。"""
    return last == "chat" and unsure
