"""Selection accuracy when the answer is among the candidates, and how well Laya's confidence separates
queries with a correct candidate from NoMatch queries (AUC; 0.5 = no separation).

  python3 probe_sep.py out/stage1.json out/laya.json
"""
import json
import sys

S = json.load(open(sys.argv[1]))
L = json.load(open(sys.argv[2]))["rows"]
NONE = {"都不是", "none of these", "X"}


def pick(r, rec, kind, k, lang):
    ids = [c["id"] for c in r["candidates"]][:k]
    if kind in "CP":
        sc = [rec[f"{kind}_{lang}_{i}"] for i in range(len(ids))]
        i = max(range(len(ids)), key=sc.__getitem__)
        return ids[i], sc[i]
    probs = rec[f"{kind}{k}_{lang}"]
    m = dict(zip(rec["names"] if kind in "AB" else "ABCDE", [c["id"] for c in r["candidates"]]))
    lab, p = max(probs.items(), key=lambda kv: kv[1])
    if lab in NONE:
        return None, 1 - p
    return m[lab], p


def auc(pos, neg):
    if not pos or not neg:
        return float("nan")
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


for k in (3, 5):
    inpool = [r for r in S if L[r["id"]] and set(r["answers"]) & {c["id"] for c in r["candidates"][:k]}]
    neg = [r for r in S if L[r["id"]] and not r["answers"]]
    print(f"top-{k}: {len(inpool)} queries have a correct candidate in the pool; {len(neg)} NoMatch queries")
    if k == 3:
        ok = sum(r["judge"].get("choice") in r["answers"] for r in inpool)
        print(f"  4B judge picks the correct one: {ok}/{len(inpool)} (says none on {sum(r['judge'].get('choice') is None for r in inpool)})")
    for kind in "ABNMCP":
        for lang in ("zh", "en"):
            res = [pick(r, L[r["id"]], kind, k, lang) for r in inpool]
            ok = sum(rid in r["answers"] for (rid, _), r in zip(res, inpool))
            pos_conf = [p if rid in r["answers"] else 0.0 for (rid, p), r in zip(res, inpool)]
            neg_conf = [p if rid else 0.0 for rid, p in (pick(r, L[r["id"]], kind, k, lang) for r in neg)]
            print(f"  {kind}{k}_{lang}: correct {ok}/{len(inpool)}; AUC(confidence of a correct pick vs NoMatch queries) {auc(pos_conf, neg_conf):.2f}")
