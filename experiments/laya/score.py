"""Score every Laya variant with route_eval's cost function and outcome categories.

  uv run --project daemon python experiments/laya/score.py experiments/laya/out/stage1.json experiments/laya/out/laya.json

Placements: (i) Laya replaces the 4B judge only where stage 1 said Clarify; (ii) Laya decides every query
from the top-k candidates. Thresholds are gridded in-sample (60 queries), so each gridded variant also gets
a leave-one-out cost: the threshold is picked on the other 59 queries and applied to the held-out one.
"""

import json
import statistics
import sys
from collections import Counter
from itertools import product

from pod_assistant.route_eval import COST, Outcome, classify
from pod_assistant.router import Clarify, Direct, NoMatch

T1 = [round(0.05 * i, 2) for i in range(20)]  # 0.00 … 0.95
NONE_LABELS = {"都不是", "none of these", "X"}


def stage1_decision(row):
    s = row["stage1"]
    return {"direct": lambda: Direct(s["id"]), "clarify": lambda: Clarify(tuple(s["candidates"])), "nomatch": NoMatch}[s["kind"]]()


def judge_decision(row):
    d = stage1_decision(row)
    if isinstance(d, Clarify) and "choice" in row["judge"]:
        c = row["judge"]["choice"]
        return Direct(c) if c else NoMatch()
    return d


def laya_pick(row, rec, variant):
    """(recipe id or None for 'none of these', probability) from one Laya question."""
    kind, k, lang = variant
    ids = [c["id"] for c in row["candidates"]][:k]
    if kind in "CP":
        scores = [rec[f"{kind}_{lang}_{i}"] for i in range(len(ids))]
        i = max(range(len(ids)), key=scores.__getitem__)
        return ids[i], scores[i]
    probs = rec[f"{kind}{k}_{lang}"]
    keys = rec["names"] if kind in "AB" else ["A", "B", "C", "D", "E"]
    by_name = dict(zip(keys, [c["id"] for c in row["candidates"]]))
    label, p = max(probs.items(), key=lambda kv: kv[1])
    return (None if label in NONE_LABELS else by_name[label]), p


def laya_decision(row, rec, variant, lo, hi):
    """p >= hi → Direct; p < lo or 'none of these' → NoMatch; otherwise Clarify with stage 1's top 3."""
    if rec is None:
        return NoMatch()
    rid, p = laya_pick(row, rec, variant)
    if rid is None or p < lo:
        return NoMatch()
    if p >= hi:
        return Direct(rid)
    return Clarify(tuple(c["id"] for c in row["candidates"][:3]))


def cost(row, d):
    answers = frozenset(row["answers"])
    return COST[("hit" if answers else "none", classify(answers, d))]


def handled(row, placement):
    """i: stage-1 Clarify only; iii: Clarify and NoMatch (stage-1 Direct kept); ii: every query."""
    return {"i": (Clarify,), "iii": (Clarify, NoMatch), "ii": (Clarify, NoMatch, Direct)}[placement]


def judge_on(row, placement):
    d = stage1_decision(row)
    if not isinstance(d, handled(row, placement)) or "choice" not in row["judge"]:
        return d
    c = row["judge"]["choice"]
    return Direct(c) if c else NoMatch()


def veto_decision(row, rec, variant, lo, hi):
    """Complement: on stage-1 Clarify the judge decides alone; elsewhere its pick needs Laya's noul P(true) >= hi."""
    _, _, lang = variant
    c = row["judge"].get("choice")
    ids = [x["id"] for x in row["candidates"]]
    if not c or rec is None or c not in ids or isinstance(stage1_decision(row), Clarify):
        return Direct(c) if c else NoMatch()
    return Direct(c) if rec[f"C_{lang}_{ids.index(c)}"] >= hi else NoMatch()


def place(row, rec, variant, lo, hi, placement):
    if not isinstance(stage1_decision(row), handled(row, placement)):
        return stage1_decision(row)
    if variant[0] == "V":
        return veto_decision(row, rec, variant, lo, hi)
    return laya_decision(row, rec, variant, lo, hi)


def total(rows, laya, variant, lo, hi, placement, subset=None):
    return sum(cost(r, place(r, laya[r["id"]], variant, lo, hi, placement)) for r in (subset or rows))


def grid_points(three_way):
    if three_way:
        return [(lo, hi) for lo, hi in product(T1, T1 + [1.01]) if lo <= hi]
    return [(t, t) for t in T1]


def best(rows, laya, variant, placement, three_way, subset=None):
    pts = grid_points(three_way)
    scored = [(total(rows, laya, variant, lo, hi, placement, subset), lo, hi) for lo, hi in pts]
    m = min(s for s, _, _ in scored)
    tied = [(lo, hi) for s, lo, hi in scored if s == m]
    return m, tied[len(tied) // 2], len(tied)


def loo(rows, laya, variant, placement, three_way):
    out = 0
    for i, r in enumerate(rows):
        rest = rows[:i] + rows[i + 1:]
        _, (lo, hi), _ = best(rows, laya, variant, placement, three_way, rest)
        out += cost(r, place(r, laya[r["id"]], variant, lo, hi, placement))
    return out


def summary(rows, decide):
    ds = [decide(r) for r in rows]
    outcomes = Counter(classify(frozenset(r["answers"]), d) for r, d in zip(rows, ds))
    eager = sum(1 for r, d in zip(rows, ds) if not r["answers"] and isinstance(d, Direct))
    return sum(cost(r, d) for r, d in zip(rows, ds)), outcomes, eager, ds


def fmt_d(d):
    match d:
        case Direct(recipe_id=rid):
            return f"Direct {rid}"
        case Clarify(candidates=c):
            return f"Clarify[{len(c)}]"
        case NoMatch():
            return "NoMatch"


def main():
    rows = json.load(open(sys.argv[1]))
    laya = json.load(open(sys.argv[2]))["rows"]
    n_neg = sum(1 for r in rows if not r["answers"])
    print(f"{len(rows)} queries, {len(rows) - n_neg} with a correct recipe, {n_neg} whose answer is NoMatch")
    print(f"stage 1: {Counter(r['stage1']['kind'] for r in rows)}\n")

    heads = (Outcome.DIRECT_CORRECT, Outcome.DIRECT_WRONG, Outcome.CLARIFY_HIT, Outcome.CLARIFY_MISS, Outcome.NOMATCH_CORRECT, Outcome.NOMATCH_WRONG)
    print("variant | placement | thresholds | cost | LOO cost | " + " | ".join(o.value for o in heads) + " | wrong picks on NoMatch queries")
    base = {}
    for name, fn in (("stage 1 only", stage1_decision), ("stage 1 + 4B judge (k=3)", judge_decision),
                     ("4B judge placement iii", lambda r: judge_on(r, "iii")), ("4B judge placement ii", lambda r: judge_on(r, "ii"))):
        c, oc, eager, ds = summary(rows, fn)
        base[name] = ds
        print(f"{name} | - | default | {c} | - | " + " | ".join(str(oc[o]) for o in heads) + f" | {eager}")

    variants = [(kind, k, lang) for kind in "ABNMCP" for k in (3, 5) for lang in ("zh", "en")]
    results = []
    for variant, placement, three_way in [*product(variants, ("i", "iii", "ii"), (False, True)), (("V", 3, "zh"), "iii", False), (("V", 3, "en"), "iii", False), (("V", 3, "zh"), "ii", False), (("V", 3, "en"), "ii", False)]:
        if placement != "ii" and three_way:
            continue  # Clarify in placement (i) would hand the same query back to the user; not a judge
        m, (lo, hi), ties = best(rows, laya, variant, placement, three_way)
        l = loo(rows, laya, variant, placement, three_way)
        c, oc, eager, ds = summary(rows, lambda r: place(r, laya[r["id"]], variant, lo, hi, placement))
        fixed = total(rows, laya, variant, 0.0, 0.0, placement)
        label = f"{variant[0]}{variant[1]}_{variant[2]}{'±' if three_way else ''}"
        th = f"lo={lo:g} hi={hi:g}" if three_way else f"t={lo:g}"
        results.append((label, placement, th, c, l, oc, eager, ds, fixed, ties))
    for label, placement, th, c, l, oc, eager, ds, fixed, ties in sorted(results, key=lambda x: (x[1], x[4], x[3])):
        print(f"{label} | {placement} | {th} ({ties} tied; t=0 cost {fixed}) | {c} | {l} | " + " | ".join(str(oc[o]) for o in heads) + f" | {eager}")

    print("\nOver-eagerness, every query handed to stage 2 with no threshold (t=0): wrong picks among the NoMatch queries")
    _, _, eager, _ = summary(rows, lambda r: judge_on(r, "ii"))
    print(f"  4B judge (top 3): {eager}/{n_neg}")
    for v in variants:
        _, _, eager, _ = summary(rows, lambda r: place(r, laya[r["id"]], v, 0.0, 0.0, "ii"))
        print(f"  {v[0]}{v[1]}_{v[2]}: {eager}/{n_neg}")
    judge_ds = base["stage 1 + 4B judge (k=3)"]
    focus = {"r004", "r010", "r012", "r046", "r058"}
    print("\nPer-entry: best placement-(i) and placement-(ii) variant by LOO cost, against stage 1 + 4B judge")
    for placement in ("i", "iii", "ii"):
        label, _, th, c, l, *_rest = min((x for x in results if x[1] == placement), key=lambda x: (x[4], x[3]))
        ds = next(x[7] for x in results if x[0] == label and x[1] == placement)
        print(f"\n[{label} placement {placement}, {th}, cost {c}, LOO {l}]")
        for r, jd, d in zip(rows, judge_ds, ds):
            delta = cost(r, d) - cost(r, jd)
            if delta or r["id"] in focus:
                print(f"  {r['id']} {delta:+d} {r['query']!r} answers={r['answers'] or 'NoMatch'}: judge {fmt_d(jd)} -> laya {fmt_d(d)}")
    print("\nFocus entries, every variant at t=0 (pure argmax), placement ii:")
    for r in rows:
        if r["id"] not in focus:
            continue
        rec = laya[r["id"]]
        picks = {f"{v[0]}{v[1]}_{v[2]}": laya_pick(r, rec, v) for v in variants} if rec else {}
        print(f"     4B judge (top 3): {r['judge'].get('choice') or 'none'}")
        print(f"  {r['id']} {r['query']!r} answers={r['answers'] or 'NoMatch'}")
        for k, (rid, p) in picks.items():
            print(f"     {k}: {rid or 'none'} {p:.3f}")


if __name__ == "__main__":
    main()
