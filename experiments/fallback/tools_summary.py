"""tools_bench.py 的輸出 → 摘要（延遲、工具呼叫數、回答種類）與逐句對照（人工評分用）。

  python3 experiments/fallback/tools_summary.py OUT.jsonl [--pairs]
"""

import json
import statistics
import sys
from collections import Counter


def pct(xs: list[int], p: float) -> int:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))]


def main(path: str, pairs: bool) -> None:
    rows = [json.loads(line) for line in open(path, encoding="utf-8")]
    for mode in ("single", "tools"):
        rs = [r for r in rows if r["mode"] == mode]
        for label, sub in (("all", rs), ("task", [r for r in rs if r.get("route") != "chat" and not r["id"].startswith("c")]),
                           ("chat", [r for r in rs if r["id"].startswith("c")])):
            ms = [r["ms"] for r in sub]
            if not ms:
                continue
            n_tools = [len(r.get("tools", [])) for r in sub]
            print(f"{mode:6} {label:4} n={len(sub):2} median={statistics.median(ms) / 1000:.1f}s p90={pct(ms, 0.9) / 1000:.1f}s "
                  f"max={max(ms) / 1000:.1f}s tools/q={statistics.mean(n_tools):.1f} kinds={dict(Counter(r.get('kind', 'error') for r in sub))} "
                  f"vet={dict(Counter((r.get('vet') or {}).get('gate', '-') for r in sub))}")
        print("  tool names:", dict(Counter(t["name"] for r in rs for t in r.get("tools", []))),
              "routes:", dict(Counter(r.get("route") for r in rs)), "errors:", sum("error" in r for r in rs))
    if pairs:
        by = {}
        for r in rows:
            by.setdefault(r["id"], {})[r["mode"]] = r
        for qid, m in by.items():
            print(f"\n== {qid} {m['single']['query']}")
            for mode in ("single", "tools"):
                r = m.get(mode, {})
                tools = " ".join(f"{t['name']}({t['args'][:50]})" for t in r.get("tools", []))
                print(f"[{mode} {r.get('kind')} {r.get('ms')}ms] cmd={r.get('command')!r} {tools}")
                print("   " + " / ".join(r.get("say", []))[:400])
                if r.get("explain"):
                    print("   explain: " + r["explain"][:300].replace("\n", " "))


if __name__ == "__main__":
    main(sys.argv[1], "--pairs" in sys.argv)
