"""Ask Laya multilingual every variant for every eval query; write all probabilities to JSON.

  .venv/bin/python laya_run.py out/stage1.json out/laya.json

Variants (question ids):
  A{k}_{lang}: choice over top-k candidates plus a "none of these" option
  B{k}_{lang}: choice over top-k candidates only
  C_{lang}_{i}: noul "the user wants <candidate i> (<description>)" for each of the top-5
  P_{lang}_{i}: the same noul with the title only
  N{k}_{lang} / M{k}_{lang}: A / B with neutral keys (A-E, X = none) and the title inside the description
"""

import json
import resource
import sys
import time

import laya

CHECKPOINT = "convaiinnovations/laya-multilingual"

INSTR = {
    "zh": "使用者在 query 說了一句話。哪一個選項能完成使用者要的事？注意方向：「A 轉 B」和「B 轉 A」是不同的事。",
    "en": "The user said `query`. Which option does what the user is asking for? Direction matters: converting A to B is not converting B to A.",
}
NONE_LABEL = {"zh": "都不是", "en": "none of these"}
NONE_DESC = {"zh": "沒有一個選項能完成使用者的要求，或只是閒聊", "en": "no option does what the user asks, or it is small talk"}
LETTERS = ["A", "B", "C", "D", "E", "X"]  # X is "none of these" in the neutral-key variants
NOUL_PLAIN = {"zh": "使用者要的是：{title}", "en": "What the user wants is: {title}"}
NOUL = {"zh": "使用者要的是：{title}（{desc}）", "en": "What the user wants is: {title} ({desc})"}


def describe(c: dict) -> str:
    parts = [c["summary"]] if c["summary"] != c["title"].split("：", 1)[-1] else []
    parts += [ex for ex in c["examples"][:2] if ex not in parts and ex != c["summary"]]
    return "；".join(parts)[:120] or c["summary"][:120]


def labels(cands: list[dict]) -> list[str]:
    out = []
    for c in cands:
        label = c["title"][:60]
        while label in out:
            label += "＊"
        out.append(label)
    return out


def questions(row: dict) -> dict:
    cands = row["candidates"]
    names = labels(cands)
    qs = {}
    for lang in ("zh", "en"):
        for k in (3, 5):
            crit = {names[i]: describe(cands[i]) for i in range(min(k, len(cands)))}
            qs[f"B{k}_{lang}"] = {"type": "choice", "instructions": INSTR[lang], "criteria": dict(crit)}
            crit[NONE_LABEL[lang]] = NONE_DESC[lang]
            qs[f"A{k}_{lang}"] = {"type": "choice", "instructions": INSTR[lang], "criteria": crit}
            neutral = {LETTERS[i]: f"{cands[i]['title'][:60]}：{describe(cands[i])}" for i in range(min(k, len(cands)))}
            qs[f"M{k}_{lang}"] = {"type": "choice", "instructions": INSTR[lang], "criteria": dict(neutral)}
            neutral[LETTERS[-1]] = f"{NONE_LABEL[lang]}：{NONE_DESC[lang]}"
            qs[f"N{k}_{lang}"] = {"type": "choice", "instructions": INSTR[lang], "criteria": neutral}
        for i, c in enumerate(cands):
            qs[f"P_{lang}_{i}"] = {"type": "noul", "instructions": NOUL_PLAIN[lang].format(title=c["title"])}
            qs[f"C_{lang}_{i}"] = {"type": "noul", "instructions": NOUL[lang].format(title=c["title"], desc=describe(c))}
    return qs


def state(row: dict) -> dict:
    s = {"query": row["query"]}
    if row["context"]:
        s["context"] = row["context"]
    return s


def main() -> int:
    rows = json.load(open(sys.argv[1]))
    t0 = time.perf_counter()
    agent = laya.load(CHECKPOINT, device="cpu")
    load_s = time.perf_counter() - t0
    out = {"checkpoint": CHECKPOINT, "load_s": load_s, "rows": {}}
    for row in rows:
        if not row["candidates"]:
            out["rows"][row["id"]] = None
            continue
        qs = questions(row)
        names = labels(row["candidates"])
        res = agent.predict(state(row), qs)
        ans = res["answers"]
        rec = {"names": names, "usage": res.get("usage")}
        for qid, a in ans.items():
            rec[qid] = a.get("probabilities") if qid[0] in "ABMN" else a.get("noul")
        out["rows"][row["id"]] = rec
    json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
    print(f"load {load_s:.1f}s, {len(rows)} rows, maxrss {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.0f} MiB", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
