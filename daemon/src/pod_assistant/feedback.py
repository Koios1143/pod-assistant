"""自我更新的第三步（design.md §4.11）：從失敗學。

- 記下來的失敗：使用者在「你是指哪一個？」選了都不是（none）、取消了 recipe 的提案（cancel）、
  緊接著說「不對／不是這個」（wrong）。寫到 private_data/history/feedback.jsonl（只有句子、Pod 走了哪份 recipe、哪一種）
- wrong 會立刻生效：同一句話（正規化後）之後不再直接走那份 recipe，改交給本地模型
- refresh 的摘要列出最近最常被說錯的 recipe；`pod-dev eval label` 可以把這些句子標成評估資料
"""

import json
import re
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

FILE = "feedback.jsonl"
# 2026-12-08 #198：使用者實際說的是「我要問的不是這個」（前面多了「我要問的」，就被當成新問題交給模型）
WRONG = re.compile(r"(?:(?:我|你)?(?:要問|問|想問|想要|要|說)的)?\s*(?:(?:不對|錯了|答錯了?|不是這個|不是這樣|不是我要的|不是我問的|不是啦|你搞錯了|弄錯了|答非所問)[，,\s]*)+[。！!啦喔]*")
_PUNCT = re.compile(r"[\s，。！？!?、,.]+")


def normalize(text: str) -> str:
    return _PUNCT.sub("", text).lower()


def is_wrong(text: str) -> bool:
    return WRONG.fullmatch(text.strip()) is not None


class Feedback:
    def __init__(self, private: Path, clock: Callable[[], datetime] = datetime.now) -> None:
        self.path = private / "history" / FILE
        self._clock = clock
        self.wrong: set[tuple[str, str]] = set()
        try:
            for line in self.path.read_text(encoding="utf-8").splitlines():
                rec = json.loads(line)
                if rec.get("kind") == "wrong" and rec.get("recipe"):
                    self.wrong.add((normalize(rec["query"]), rec["recipe"]))
        except (OSError, ValueError):
            pass

    def record(self, query: str, recipe: str | None, kind: str) -> None:
        rec = {"ts": self._clock().isoformat(timespec="seconds"), "query": query[:200], "recipe": recipe, "kind": kind}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            return
        if kind == "wrong" and recipe:
            self.wrong.add((normalize(query), recipe))

    def excluded(self, query: str, recipe: str) -> bool:
        return (normalize(query), recipe) in self.wrong


def worst(private: Path, since: str = "", n: int = 3) -> list[tuple[str, int]]:
    """since 之後最常被說錯（wrong、none、cancel）的 recipe。"""
    counts: Counter[str] = Counter()
    try:
        for line in (private / "history" / FILE).read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            if rec.get("ts", "") > since and rec.get("recipe"):
                counts[rec["recipe"]] += 1
    except (OSError, ValueError):
        return []
    return counts.most_common(n)
