"""Count replies that copy prompt text: a reply sentence is a copy when its normalized edit distance to some prompt
sentence is below 0.2. Sentences are split on 。！？ and line breaks, quotes and → removed, and only sentences of
4+ characters count (so a bare 「晚安。」 answering 「晚安」 is not a copy).

  python3 experiments/chat/copies.py RUN.jsonl [OTHER_RUN.jsonl ...]   # also compare against the other runs' prompts
"""

import json
import re
import sys

SPLIT = re.compile(r"[。！？\n「」→]|(?<=\S)\s*(?:report|query|proposal|alert)(?=「)")
STRIP = re.compile(r"[\s，、：:,.!?「」（）()]")


def sentences(text: str) -> list[str]:
    out = []
    for piece in SPLIT.split(text):
        s = STRIP.sub("", piece)
        if len(s) >= 4:
            out.append(s)
    return out


def ned(a: str, b: str) -> float:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] / max(len(a), len(b))


def load(path: str) -> tuple[str, list[dict]]:
    lines = [json.loads(x) for x in open(path, encoding="utf-8")]
    return lines[0]["system"], lines[1:]


def main() -> None:
    system, rows = load(sys.argv[1])
    prompts = [system] + [load(p)[0] for p in sys.argv[2:]]
    ref = sorted({s for p in prompts for s in sentences(p)})
    chat_rows = [r for r in rows if r["fallback"] in ("chat", "answer", "propose")]
    copied = []
    for r in chat_rows:
        hits = []
        for _, text in r["say"]:
            for s in sentences(text):
                best = min(ref, key=lambda p: ned(s, p))
                if ned(s, best) < 0.2:
                    hits.append((s, best, round(ned(s, best), 2)))
        if hits:
            copied.append((r, hits))
    exact = sum(1 for _, h in copied if any(d == 0 for *_, d in h))
    print(f"{sys.argv[1]}: {len(rows)} turns, {len(chat_rows)} answered by the model, "
          f"{len(copied)} with a copied sentence ({exact} with an exact copy)")
    for r, hits in copied:
        print(f"  [{r['round']}] {r['query']}: " + "; ".join(f"{s} ~ {p} ({d})" for s, p, d in hits))
    others = [r for r in rows if r["fallback"] not in ("chat", "answer", "propose")]
    for r in others:
        print(f"  not the model: [{r['round']}] {r['query']} → {r['outcome']}")


main()


def drift() -> None:
    """Rough tallies for chat replies (heuristics, read the replies too): numbers, 'system is fine' claims,
    claimed actions, a segment that only echoes the user, 您, and segment count."""
    _, rows = load(sys.argv[1])
    chat = [r for r in rows if r["fallback"] == "chat"]
    texts = lambda r: [t for _, t in r["say"]]
    tally = {
        "numbers": sum(any(re.search(r"\d", t) for t in texts(r)) for r in chat),
        "system_ok": sum(any(re.search(r"(系統|環境|狀態).{0,6}(正常|穩定)|無異常", t) for t in texts(r)) for r in chat),
        "claimed_action": sum(any(re.search(r"已(啟動|記錄|記入|存入|調|關|開)|模式已", t) for t in texts(r)) for r in chat),
        "echo": sum(any(re.sub(r"[\W_]", "", t) == re.sub(r"[\W_]", "", r["query"]) for t in texts(r)) for r in chat),
        "push": sum(any(re.search(r"電量|磁碟|指令|終端機|快捷鍵|音量|亮度|`", t) for t in texts(r)) for r in chat if r["query"] not in ("你會做什麼", "你會講笑話嗎")),
        "nin": sum(any("您" in t for t in texts(r)) for r in chat),
    }
    segs = sum(len(r["say"]) for r in chat) / max(1, len(chat))
    print(f"  chat replies {len(chat)}: " + ", ".join(f"{k} {v}" for k, v in tally.items()) + f", segments/reply {segs:.2f}")


drift()
