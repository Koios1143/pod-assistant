"""Laya multilingual 的三類分類（choice）在 eval/route-kind.jsonl 上的結果；和 classify_4b.py 同一份資料、同一種輸出。

  CUDA_VISIBLE_DEVICES= experiments/laya/.venv/bin/python experiments/route_kind/laya_kind.py OUTDIR

變體：指示用中文或英文（zh／en）× 選項用有意義的鍵或中性的 A／B／C（name／neutral）× 選項順序正反（fwd／rev）。
Laya 是確定性的，每句每個變體跑一次；"got" 只有一個元素，score.py 照樣可以讀。
"""

import json
import sys
import time
from pathlib import Path

import laya

ROOT = Path(__file__).resolve().parents[2]
CHECKPOINT = "convaiinnovations/laya-multilingual"
INSTR = {
    "zh": "使用者對筆電上的助理 Pod 說了一句話（query）。這句話是哪一種？",
    "en": "The user said `query` to Pod, an assistant on their laptop. What kind of message is it?",
}
DESC = {
    "zh": {
        "chat": "閒聊、問候、道謝、情緒，或要求講笑話、謎語、故事",
        "local": "跟這台電腦本身有關：這台的狀態或設定、這台出了問題、要這台做事、在這台上怎麼做某件事或該用什麼程式、快捷鍵",
        "knowledge": "一般知識，答案不取決於這台電腦：某個概念、技術或程式是什麼、原理、差異比較",
    },
    "en": {
        "chat": "small talk, greetings, thanks, feelings, or asking for a joke, riddle or story",
        "local": "about this computer itself: its state or settings, a problem on it, asking it to do something, how to do something on it, which program or shortcut to use",
        "knowledge": "general knowledge whose answer does not depend on this computer: what a concept, technology or program is, how it works, comparisons",
    },
}
LETTERS = {"chat": "A", "local": "B", "knowledge": "C"}


def question(lang: str, keys: str, order: str) -> dict:
    kinds = ["chat", "local", "knowledge"]
    if order == "rev":
        kinds.reverse()
    if keys == "name":
        crit = {k: DESC[lang][k] for k in kinds}
    else:
        crit = {LETTERS[k]: DESC[lang][k] for k in kinds}
    return {"type": "choice", "instructions": INSTR[lang], "criteria": crit}


def main(outdir: str) -> None:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(line) for line in (ROOT / "eval" / "route-kind.jsonl").read_text().splitlines()]
    t0 = time.perf_counter()
    agent = laya.load(CHECKPOINT, device="cpu")
    print(f"load {time.perf_counter() - t0:.1f}s", file=sys.stderr)
    variants = {f"{lang}_{keys}_{order}": question(lang, keys, order) for lang in ("zh", "en") for keys in ("name", "neutral") for order in ("fwd", "rev")}
    back = {v: k for k, v in LETTERS.items()}
    files = {v: open(out / f"laya_{v}.jsonl", "w", encoding="utf-8") for v in variants}
    for r in rows:
        t = time.perf_counter()
        res = agent.predict({"query": r["query"]}, variants)
        ms = round((time.perf_counter() - t) * 1000 / len(variants))
        for v, a in res["answers"].items():
            probs = a.get("probabilities") or {}
            best = max(probs, key=probs.get) if probs else a.get("choice")
            got = back.get(best, best)
            files[v].write(json.dumps(r | {"got": [got], "ms": [ms], "p": round(probs.get(best, 0.0), 3)}, ensure_ascii=False) + "\n")
    for f in files.values():
        f.close()


if __name__ == "__main__":
    main(sys.argv[1])
