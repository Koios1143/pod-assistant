"""把真實使用變成評估資料（§12「真實資料」）：逐筆標 private_data/history/routing.jsonl。

標好的放 private_data/eval/real.jsonl，格式同 eval/router.jsonl（多 `also`、`source_ts`）。
`source_ts` 指回 routing 紀錄，所以重跑會跳過標過的，`u` 復原就是刪掉那一行。
"""

import hashlib
import json
import os
import re
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .evalset import EvalEntry, Intent
from .recipe import ID_PATTERN

MAX_CANDIDATES = 9
INTENT_KEYS: dict[str, Intent] = {"f": "fact", "h": "howto", "d": "do", "g": "diagnose", "c": "chat"}
_KIND_INTENT: dict[str, Intent] = {"answer": "fact", "command": "do", "playbook": "diagnose"}
_ID = re.compile(ID_PATTERN)


@dataclass(frozen=True)
class RecipeInfo:
    title: str
    kind: str


Corpus = Mapping[str, RecipeInfo]


@dataclass(frozen=True)
class Candidate:
    id: str
    title: str
    fts: float | None
    sem: float | None


@dataclass(frozen=True)
class Card:
    ts: str
    query: str
    outcome: str
    final: str | None
    final_is_clear: bool
    candidates: tuple[Candidate, ...]


@dataclass(frozen=True)
class Label:
    expect: str
    also: tuple[str, ...] = ()
    intent: Intent | None = None


def _title(corpus: Corpus, rid: str) -> str:
    info = corpus.get(rid)
    return info.title if info else "（不在語料）"


def build_card(rec: Mapping[str, Any], corpus: Corpus) -> Card:
    stage1 = rec.get("stage1") or {}
    outcome = rec.get("outcome") or {}
    judge = rec.get("judge") or {}
    fts = {rid: s for rid, s in rec.get("fts") or []}
    sem = {rid: s for rid, s in rec.get("sem") or []}
    final = outcome.get("recipe") if outcome.get("kind") == "direct" else None
    ordered = [final, *(stage1.get("pool") or []), *(stage1.get("candidates") or []), *sem, *fts]
    ids = list(dict.fromkeys(i for i in ordered if i))[:MAX_CANDIDATES]
    cands = tuple(Candidate(i, _title(corpus, i), fts.get(i), sem.get(i)) for i in ids)
    match outcome.get("kind"):
        case "direct":
            how = "模型判斷選了" if judge.get("choice") else "規則直接採用"
            text = f"{how}「{_title(corpus, final)}」（{final}）"
        case "clarify":
            text = "反問使用者要哪一個（最後選了什麼沒有紀錄）"
        case _:
            text = "沒有符合的 recipe" + (f"（模型失敗：{judge['error']}）" if judge.get("error") else "")
    return Card(rec["ts"], rec["query"], text, final, outcome.get("kind") != "clarify", cands)


def guess_intent(label_expect: str, corpus: Corpus) -> Intent:
    info = corpus.get(label_expect)
    return _KIND_INTENT.get(info.kind, "do") if info else ("chat" if label_expect == "none" else "do")


def render_card(card: Card, position: str) -> list[str]:
    lines = [f"[{position}] {card.ts}  {card.query}", f"  Pod：{card.outcome}"]
    for n, c in enumerate(card.candidates, start=1):
        scores = " ".join(f"{k} {v:.2f}" for k, v in (("fts", c.fts), ("sem", c.sem)) if v is not None)
        lines.append(f"  {n}. {c.title[:40]}  {c.id}" + (f"  ({scores})" if scores else ""))
    return lines


HELP = "y=Pod 的答案對 n=該是沒有 recipe 1-9=候選 /=輸入 id s=跳過 u=復原 q=離開 ?=說明"


def entry_id(source_ts: str, query: str) -> str:
    return "u" + hashlib.sha1(f"{source_ts}\n{query}".encode()).hexdigest()[:8]


def make_entry(card: Card, label: Label) -> EvalEntry:
    assert label.intent is not None
    return EvalEntry(
        id=entry_id(card.ts, card.query), query=card.query, intent=label.intent, expect=label.expect,
        also=list(label.also) or None, source_ts=card.ts,
    )


class EntryStore:
    """real.jsonl。追加用單一 O_APPEND write（一行不會寫一半就被別的寫入插進來）；復原整檔換新。"""

    def __init__(self, path: Path) -> None:
        self.path = path

    def entries(self) -> list[EvalEntry]:
        if not self.path.is_file():
            return []
        out = []
        for raw in self.path.read_text(encoding="utf-8").splitlines():
            if raw.strip():
                out.append(EvalEntry.model_validate(json.loads(raw)))
        return out

    def append(self, entry: EvalEntry) -> None:
        line = entry.model_dump_json(exclude_none=True) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())

    def remove(self, entry_id_: str) -> None:
        kept = [e for e in self.entries() if e.id != entry_id_]
        tmp = self.path.with_name(self.path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.writelines(e.model_dump_json(exclude_none=True) + "\n" for e in kept)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)


def read_routing(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(rec, dict) and isinstance(rec.get("ts"), str) and isinstance(rec.get("query"), str):
            if (rec.get("outcome") or {}).get("kind") == "bunker":  # 送出到地堡的紀錄，不是一句話（brain._log_bunker）
                continue
            out.append(rec)
    return out


def unlabelled(records: list[dict[str, Any]], done: list[EvalEntry]) -> list[dict[str, Any]]:
    seen = {e.source_ts for e in done}
    return [r for r in records if r["ts"] not in seen]


Input = Callable[[str], str]
Output = Callable[[str], None]


@dataclass
class Session:
    store: EntryStore
    corpus: Corpus
    ask: Input
    say: Output

    def resolve(self, card: Card, text: str) -> str | None:
        """主提示的一個回答換成 expect；不能用或要重問時回 None（說明已輸出）。"""
        if text == "y":
            if not card.final_is_clear:
                self.say("  Pod 當時是反問，沒有單一的答案可以確認；請選編號或 n。")
                return None
            return card.final or "none"
        if text == "n":
            return "none"
        if text.isdigit() and 1 <= int(text) <= len(card.candidates):
            return card.candidates[int(text) - 1].id
        if text == "/":
            return self.ask_id("  recipe id：")
        self.say("  看不懂。" + HELP)
        return None

    def ask_id(self, prompt: str) -> str | None:
        rid = self.ask(prompt).strip()
        if rid.isdigit():
            self.say("  請輸入 recipe id；編號請在主提示輸入。")
            return None
        if not _ID.match(rid):
            self.say(f"  「{rid}」不是合法的 recipe id。")
            return None
        if rid not in self.corpus and self.ask(f"  語料裡沒有「{rid}」。當成還沒寫的 recipe？[y/N] ").strip().lower() != "y":
            return None
        return rid

    def finish(self, card: Card, expect: str) -> Label | None:
        """intent 與替代答案；Enter 採用猜的 intent。回 None 代表取消這筆。"""
        also: list[str] = []
        default = guess_intent(expect, self.corpus)
        while True:
            alt = "，a=加替代答案" if expect != "none" else ""
            ans = self.ask(f"  意圖 Enter={default}｜f 事實 h 做法 d 執行 g 診斷 c 閒聊{alt}，x=取消：").strip().lower()
            if ans == "":
                return Label(expect, tuple(also), default)
            if ans in INTENT_KEYS:
                return Label(expect, tuple(also), INTENT_KEYS[ans])
            if ans == "x":
                return None
            if ans == "a" and expect != "none":
                rid = self.ask_alt(card)
                if rid is None:
                    continue
                if rid == expect or rid in also:
                    self.say("  已經在答案裡了。")
                    continue
                also.append(rid)
                self.say(f"  也算對：{', '.join(also)}")
                continue
            self.say("  看不懂。")

    def ask_alt(self, card: Card) -> str | None:
        text = self.ask("  替代答案（編號或 id）：").strip()
        if text.isdigit() and 1 <= int(text) <= len(card.candidates):
            return card.candidates[int(text) - 1].id
        if text.isdigit():
            self.say("  沒有這個編號。")
            return None
        rid = text
        if not _ID.match(rid):
            self.say(f"  「{rid}」不是合法的 recipe id。")
            return None
        if rid not in self.corpus:
            self.say(f"  語料裡沒有「{rid}」；替代答案必須是已有的 recipe。")
            return None
        return rid


def run(records: list[dict[str, Any]], session: Session) -> int:
    """回傳這次新標的筆數。輸入結束（EOF）當作 q；每筆標完就已寫檔，所以中途結束不會丟東西。"""
    stats = [0]
    try:
        _loop(records, session, stats)
    except EOFError:
        session.say(f"輸入結束，這次標了 {stats[0]} 筆。")
    return stats[0]


def _loop(records: list[dict[str, Any]], session: Session, stats: list[int]) -> None:
    todo = deque(unlabelled(records, session.store.entries()))
    total = len(todo)
    undo: list[tuple[dict[str, Any], EvalEntry]] = []
    session.say(f"{total} 筆還沒標。{HELP}")
    while todo:
        rec = todo.popleft()
        card = build_card(rec, session.corpus)
        previous = next((e for e in reversed(session.store.entries()) if e.query == card.query), None)
        for line in render_card(card, f"{total - len(todo)}/{total}"):
            session.say(line)
        if previous is not None and _reuse(session, previous):
            entry = previous.model_copy(update={"id": entry_id(card.ts, card.query), "source_ts": card.ts})
            session.store.append(entry)
            undo.append((rec, entry))
            stats[0] += 1
            continue
        while True:
            text = session.ask("標記> ").strip().lower()
            if text == "q":
                session.say(f"結束，這次標了 {stats[0]} 筆。")
                return
            if text == "s":
                break
            if text == "?":
                session.say("  " + HELP)
                continue
            if text == "u":
                if not undo:
                    session.say("  這次還沒標過任何一筆。")
                    continue
                last_rec, last_entry = undo.pop()
                session.store.remove(last_entry.id)
                stats[0] -= 1
                todo.appendleft(rec)
                todo.appendleft(last_rec)
                session.say(f"  已復原「{last_entry.query}」。")
                break
            expect = session.resolve(card, text)
            if expect is None:
                continue
            label = session.finish(card, expect)
            if label is None:
                continue
            entry = make_entry(card, label)
            session.store.append(entry)
            undo.append((rec, entry))
            stats[0] += 1
            break
    session.say(f"都標完了，這次標了 {stats[0]} 筆。")


def _reuse(session: Session, previous: EvalEntry) -> bool:
    also = f" 另 {', '.join(previous.also)}" if previous.also else ""
    ans = session.ask(f"  同一句標過：{previous.expect}{also}（{previous.intent}）。沿用？[Y/n] ").strip().lower()
    return ans in ("", "y")
