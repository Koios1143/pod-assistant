"""Dump stage-1 results, the 4B judge's cached verdicts and the top-5 candidates for every eval query.

Run from the worktree root:
  POD_PRIVATE_DATA=/home/koios/pod-assistant/private_data \
    uv run --project daemon python experiments/laya/stage1_dump.py > experiments/laya/out/stage1.json

Reads the judge cache read-only: a cache miss is recorded as a judge failure, never sent to the model.
"""

import json
import sys
from dataclasses import replace
from pathlib import Path

from pod_assistant import embed, evalset, index, judge, lint, route_eval, router

ROOT = Path(__file__).resolve().parents[2]
TOP_K = 5


def decision_json(d: router.Decision) -> dict:
    match d:
        case router.Direct(recipe_id=rid):
            return {"kind": "direct", "id": rid}
        case router.Clarify(candidates=c):
            return {"kind": "clarify", "candidates": list(c)}
        case router.NoMatch():
            return {"kind": "nomatch"}


def main() -> int:
    entries = evalset.check_file(ROOT / "eval" / "router.jsonl").entries
    accept = json.loads((ROOT / "eval" / "router-accept.json").read_text())
    recipes = index.router_corpus(ROOT)
    by_id = {r.id: r for r in recipes}
    known = set(by_id)
    idx = index.RecipeIndex(recipes)
    th = router.Thresholds()

    embedder = embed.HttpEmbedder()
    sem, missing = embed.load_index(recipes, embedder.model, embed.VectorCache(embed.cache_path(ROOT)))
    if missing:
        print(f"{len(missing)} recipes lack vectors", file=sys.stderr)
    leg = embed.SemanticLeg(embedder, sem)

    cache_file = lint.private_data_dir(ROOT) / "index" / "judge-cache.json"
    cache = json.loads(cache_file.read_text())

    def transport(body: dict) -> dict:
        key = judge.body_key(body)
        if key not in cache:
            raise judge.JudgeError("cache miss")
        return cache[key]

    j = judge.HttpJudge(transport=transport)
    recalls = route_eval.rank_all(entries, idx, th, leg.search)
    th5 = replace(th, judge_k=TOP_K)
    out = []
    for e, rc in zip(entries, recalls, strict=True):
        pool3 = route_eval.pool_for("hybrid", rc, th)
        pool5 = route_eval.pool_for("hybrid", rc, th5)
        try:
            v = j.judge(e.query, e.context or {}, [by_id[i] for i in pool3]) if pool3 else judge.Verdict(None)
            verdict = {"choice": v.choice, "latency_ms": v.latency_ms}
        except judge.JudgeError as err:
            verdict = {"failure": str(err)}
        out.append({
            "id": e.id,
            "query": e.query,
            "context": e.context or {},
            "expect": e.expect,
            "group": route_eval.group_of(e, known),
            "answers": sorted(route_eval.answers_of(e, known, accept)),
            "stage1": decision_json(route_eval.decide_as("hybrid", rc, th)),
            "judge_pool": list(pool3),
            "judge": verdict,
            "fts_top": rc.fts[:3],
            "sem_top": (rc.sem or [])[:3],
            "candidates": [
                {
                    "id": rid,
                    "title": by_id[rid].title,
                    "summary": by_id[rid].summary,
                    "examples": by_id[rid].match.examples[:3],
                    "trust": by_id[rid].trust,
                }
                for rid in pool5
            ],
        })
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
