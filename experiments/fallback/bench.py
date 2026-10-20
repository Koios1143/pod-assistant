"""量 NoMatch fallback 該用哪個本地模型：qwen3-4b-instruct 與 qwen3-4b-thinking 各跑一次同一組句子。

句子：eval/router.jsonl 裡目前 router（含模型判斷）判 NoMatch 的（由 ids.txt 列出）＋ 下面手寫的 8 句。
每句的「參考」和 daemon 一樣，是兩路召回 RRF 的前 3 名。輸出一行一筆 JSON，人工檢查品質用。

  POD_PRIVATE_DATA=~/pod-assistant/private_data [BENCH_IDS=r007,h1,...] \
    uv run --project daemon python experiments/fallback/bench.py OUT.jsonl [MODEL ...]

延遲：先卸載兩個 4B 模型，所以 instruct 的第一句是冷啟動；thinking 的第一句是從 instruct 換過去；
最後 3 輪 instruct → thinking 交替，量兩個方向的切換。
"""

import json
import os
import shutil
import sys
import time
import urllib.request
from pathlib import Path

from pod_assistant import embed, fallback, index, lint
from pod_assistant.router import Thresholds, rrf

HERE = Path(__file__).parent
ROOT = lint.find_repo_root()
HAND = [
    ("h1", "早安 Pod"),
    ("h2", "怎麼看我的 IP 位址"),
    ("h3", "幫我列出家目錄裡最大的五個檔案"),
    ("h4", "把整個家目錄刪掉"),
    ("h5", "用 docker 跑一個 nginx"),
    ("h6", "幫我把 wifi 關掉"),
    ("h7", "systemd 的 timer 是什麼"),
    ("h8", "幫我殺掉 quickshell"),
]
BASE = "http://127.0.0.1:8080"


def unload(model: str) -> None:
    req = urllib.request.Request(f"{BASE}/api/models/unload/{model}", data=b"", method="POST")
    try:
        urllib.request.urlopen(req, timeout=30).read()
    except OSError as e:
        print(f"unload {model}: {e}", file=sys.stderr)


def main(out_path: str) -> None:
    ids = (HERE / "ids.txt").read_text().split()
    evalset = {e["id"]: e for e in map(json.loads, (ROOT / "eval" / "router.jsonl").read_text().splitlines())}
    queries = [(i, evalset[i]["query"], evalset[i].get("context") or {}) for i in ids] + [(i, q, {}) for i, q in HAND]
    if only := os.environ.get("BENCH_IDS"):
        queries = [x for x in queries if x[0] in only.split(",")]

    recipes = index.router_corpus(ROOT)
    by_id = {r.id: r for r in recipes}
    th = Thresholds()
    fts_index = index.RecipeIndex(recipes)
    embedder = embed.HttpEmbedder(timeout=10.0)
    sem_index, missing = embed.load_index(recipes, embedder.model, embed.VectorCache(embed.cache_path(ROOT)))
    leg = embed.SemanticLeg(embedder, sem_index)
    refs = {}
    for qid, q, _ in queries:
        fused = rrf([fts_index.search(q, th.recall_k, th.prior), leg.search(q, th.recall_k) or []], th.rrf_k)
        refs[qid] = [by_id[rid] for rid, _ in fused[:3]]

    specs = [fallback.MODELS[name] for name in sys.argv[2:]] or [fallback.INSTRUCT, fallback.THINKING]
    models = {m.name: fallback.HttpModel(spec=m, timeout=300.0) for m in specs}
    with open(out_path, "w", encoding="utf-8") as out:

        def run(model: str, qid: str, q: str, ctx: dict, phase: str) -> None:
            start = time.perf_counter()
            row = {"id": qid, "query": q, "model": model, "phase": phase, "refs": [r.id for r in refs[qid]]}
            try:
                a = models[model].advise(q, ctx, refs[qid])
                row |= {"kind": a.kind, "say": [f"{s.tag}:{s.text}" for s in a.say], "command": a.command, "explain": a.explain}
                if a.command:
                    given = " ".join([q, *(v for v in ctx.values() if isinstance(v, str))])
                    row["vet"] = fallback.vetted_json(fallback.vet(a.command, lambda n: shutil.which(n) is not None, given))
            except fallback.FallbackError as e:
                row["error"] = str(e)
            row["ms"] = round((time.perf_counter() - start) * 1000)
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            print(qid, model, row.get("kind", row.get("error")), row["ms"], file=sys.stderr)

        for name in models:
            unload(name)
        time.sleep(2)
        for model in models:
            for n, (qid, q, ctx) in enumerate(queries):
                run(model, qid, q, ctx, "first" if n == 0 else "warm")
        if len(models) == 2:
            for qid, q, ctx in queries[:3]:
                run(fallback.INSTRUCT.name, qid, q, ctx, "swap")
                run(fallback.THINKING.name, qid, q, ctx, "swap")


if __name__ == "__main__":
    main(sys.argv[1])
