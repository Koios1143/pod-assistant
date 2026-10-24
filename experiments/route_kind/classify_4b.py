"""4B Instruct 的三類分類（agent.Agent.classify，和 daemon 同一個提示）在 eval/route-kind.jsonl 上的準確率。

  uv run --project daemon python experiments/route_kind/classify_4b.py OUT.jsonl [RUNS]

每句跑 RUNS 次（預設 3；temperature 0，但 llama-server 的批次會讓結果有一點不同）。輸出每句每次的結果。
"""

import asyncio
import json
import sys
import time
from pathlib import Path

from pod_assistant import agent, lint, tools
from pod_assistant.executor import ProcessExecutor

ROOT = lint.find_repo_root()


async def main(out: str, runs: int) -> None:
    async def search(q, k):
        return []

    a = agent.Agent(tools.Toolbox(search, ProcessExecutor()))
    rows = [json.loads(line) for line in (ROOT / "eval" / "route-kind.jsonl").read_text().splitlines()]
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            got = []
            for _ in range(runs):
                t0 = time.perf_counter()
                got.append((await a.classify(r["query"]), round((time.perf_counter() - t0) * 1000)))
            f.write(json.dumps(r | {"got": [g for g, _ in got], "ms": [m for _, m in got]}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3))
