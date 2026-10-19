"""CPU latency of one Laya call per query, per question shape, after warmup.

  CUDA_VISIBLE_DEVICES= .venv/bin/python -I bench.py out/stage1.json out/bench.json

Rounds alternate the shapes query by query, so warmup and drift favour none of them.
"""
import json
import resource
import statistics
import sys
import time

import torch

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import laya  # noqa: E402
from laya_run import CHECKPOINT, questions, state  # noqa: E402

ROUNDS = 5
SHAPES = {
    "A5_zh (1 choice, 6 options)": lambda qs: {"q": qs["A5_zh"]},
    "B3_zh (1 choice, 3 options)": lambda qs: {"q": qs["B3_zh"]},
    "C5_zh (5 noul)": lambda qs: {k: v for k, v in qs.items() if k.startswith("C_zh_")},
}


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(p * (len(xs) - 1)))]


rows = [r for r in json.load(open(sys.argv[1])) if r["candidates"]]
rss0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
t0 = time.perf_counter()
agent = laya.load(CHECKPOINT, device="cpu")
load_s = time.perf_counter() - t0
rss_load = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
for r in rows[:5]:
    for f in SHAPES.values():
        agent.predict(state(r), f(questions(r)))
times = {name: [] for name in SHAPES}
tokens = {name: [] for name in SHAPES}
for _ in range(ROUNDS):
    for r in rows:
        qs = questions(r)
        for name, f in SHAPES.items():
            q = f(qs)
            s = time.perf_counter()
            res = agent.predict(state(r), q)
            times[name].append((time.perf_counter() - s) * 1000)
            tokens[name].append(res["usage"]["input_tokens"])
            assert all(a is not None for a in res["answers"].values()), "every question answered"
out = {
    "threads": torch.get_num_threads(),
    "load_s": load_s,
    "maxrss_before_load_mib": rss0 / 1024,
    "maxrss_after_load_mib": rss_load / 1024,
    "maxrss_end_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    "rounds": ROUNDS,
    "queries": len(rows),
}
for name in SHAPES:
    xs = times[name]
    per_round = [statistics.median(xs[i::ROUNDS]) for i in range(ROUNDS)]
    out[name] = {
        "n": len(xs), "median_ms": statistics.median(xs), "p90_ms": pct(xs, 0.9), "max_ms": max(xs),
        "round_medians_ms": [round(x, 1) for x in per_round], "median_input_tokens": statistics.median(tokens[name]),
    }
json.dump(out, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
print(json.dumps(out, indent=1, ensure_ascii=False))
