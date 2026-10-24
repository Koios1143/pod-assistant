"""分類結果（classify_4b.py、laya_kind.py 的輸出）的準確率與混淆矩陣。

  python3 experiments/route_kind/score.py OUT.jsonl [...]

每句每次都算一筆；unsure 的句子另外列，不算進主要的數字。
"""

import json
import statistics
import sys
from collections import Counter

KINDS = ("chat", "local", "knowledge")


def report(path: str) -> None:
    rows = [json.loads(line) for line in open(path, encoding="utf-8")]
    sure = [r for r in rows if not r.get("unsure")]
    pairs = [(r["kind"], g) for r in sure for g in r["got"]]
    ok = sum(k == g for k, g in pairs)
    print(f"== {path}: {ok}/{len(pairs)} = {ok / len(pairs):.1%}（unsure 以外）")
    m = Counter(pairs)
    print("  標記 \\ 結果  " + "  ".join(f"{k:>9}" for k in KINDS))
    for k in KINDS:
        print(f"  {k:>12}  " + "  ".join(f"{m[(k, g)]:>9}" for g in KINDS))
    flip = [r for r in sure if len(set(r["got"])) > 1]
    print(f"  每次結果不同的句子：{len(flip)}")
    if "ms" in rows[0]:
        print(f"  延遲中位數 {statistics.median([x for r in rows for x in r['ms']])} ms")
    print("  錯的：")
    for r in sure:
        wrong = [g for g in r["got"] if g != r["kind"]]
        if wrong:
            print(f"    {r['kind']:>9} → {'/'.join(r['got'])}  {r['query']}")
    print("  unsure：")
    for r in rows:
        if r.get("unsure"):
            print(f"    標 {r['kind']:>9}，得 {'/'.join(r['got'])}  {r['query']}")


for p in sys.argv[1:]:
    report(p)
