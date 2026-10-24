"""Laya 的是非題（noul）能不能分 local／knowledge：只看標記成這兩類、不是 unsure 的句子，算 P(true) 的 AUC 與最好的門檻。

  CUDA_VISIBLE_DEVICES= experiments/laya/.venv/bin/python experiments/route_kind/laya_noul.py
"""

import json
from pathlib import Path

import laya

ROOT = Path(__file__).resolve().parents[2]
ASK = {
    "zh": "要回答這句話，需要知道這台電腦的狀態、設定或上面裝了什麼",
    "en": "Answering this requires knowing this particular computer's state, settings or installed software",
}


def auc(pos: list[float], neg: list[float]) -> float:
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


rows = [json.loads(line) for line in (ROOT / "eval" / "route-kind.jsonl").read_text().splitlines()]
rows = [r for r in rows if r["kind"] in ("local", "knowledge") and not r.get("unsure")]
agent = laya.load("convaiinnovations/laya-multilingual", device="cpu")
for lang, text in ASK.items():
    scores = []
    for r in rows:
        a = agent.predict({"query": r["query"]}, {"q": {"type": "noul", "instructions": text}})["answers"]["q"]
        scores.append((r["kind"], float(a["noul"]["true"] if isinstance(a.get("noul"), dict) else a.get("noul", 0.0))))
    pos = [s for k, s in scores if k == "local"]
    neg = [s for k, s in scores if k == "knowledge"]
    best = max(((sum(s >= t for s in pos) + sum(s < t for s in neg)) / len(scores), t) for t in sorted({s for _, s in scores}))
    print(f"{lang}: AUC {auc(pos, neg):.2f}；最好的門檻 {best[1]:.3f} 準確率 {best[0]:.1%}（全部判 local 是 {len(pos) / len(scores):.1%}）")
