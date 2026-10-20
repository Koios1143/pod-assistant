"""用目前的 fallback.vet 重新檢查 bench.py 存下來的指令，不呼叫模型。

  uv run --project daemon python experiments/fallback/revet.py experiments/fallback/out/v3-instruct.jsonl

每行印出 id、這次的 gate、bench 當時存下的 gate、指令；最後印出各 gate 的數量。
given 和 daemon 一樣是句子＋情境的字串值（情境從 eval/router.jsonl 依 id 取）。
"""

import json
import shutil
import sys
from collections import Counter

from pod_assistant import fallback, lint


def main(path: str) -> None:
    root = lint.find_repo_root()
    contexts = {e["id"]: e.get("context") or {} for e in map(json.loads, (root / "eval" / "router.jsonl").read_text().splitlines())}
    gates: Counter[str] = Counter()
    for line in open(path, encoding="utf-8"):
        row = json.loads(line)
        if not row.get("command"):
            continue
        ctx = contexts.get(row["id"], {})
        given = " ".join([row["query"], *(v for v in ctx.values() if isinstance(v, str))])
        now = fallback.vetted_json(fallback.vet(row["command"], lambda n: shutil.which(n) is not None, given))
        gates[now["gate"]] += 1
        stored = (row.get("vet") or {}).get("gate")
        print(f"{row['id']}\t{now['gate']}\t{stored}\t{row['command'].splitlines()[0][:100]}\t{now.get('reason') or now.get('program') or now.get('value') or ''}")
    print(dict(gates), file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
