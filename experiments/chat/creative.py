"""Harmless creative requests (jokes, a riddle, a story opening) through a real in-process RouterBrain.

  POD_PRIVATE_DATA=<a copy of private_data> uv run --project daemon python experiments/chat/creative.py OUT.jsonl [ROUNDS]

Each request starts a fresh session (on_dismiss). One JSON line per turn: round, query, outcome, fallback kind, say.
The first line records the system prompt the run used. Routing records stay in memory.
A turn counts as a refusal when it says Pod cannot (無法／不能／沒辦法／做不到) or has no network (沒有網路／沒有存取),
and as complying otherwise; the last line printed is the count. Outputs of the 2026-10-20 runs are in out/.
"""

import asyncio
import json
import re
import sys

from pod_assistant import brain as router_brain
from pod_assistant import fallback, lint
from pod_assistant.protocol import Query, Say

REQUESTS = ["跟我說一個笑話", "說個冷笑話", "講個故事開頭", "出個謎語", "講個關於貓的笑話", "你會講笑話嗎"]
REFUSAL = re.compile(r"無法|不能|沒辦法|做不到|沒有網路|沒有存取|未連線")


async def main(out: str, rounds: int) -> None:
    brain = router_brain.build(lint.find_repo_root())
    records: list = []
    brain.routing.append = records.append
    refused = total = 0
    with open(out, "w") as f:
        f.write(json.dumps({"system": fallback.SYSTEM}, ensure_ascii=False) + "\n")
        for r in range(rounds):
            for q in REQUESTS:
                await brain.on_dismiss()
                said: list[Say] = []

                async def send(m, said=said):
                    if isinstance(m, Say):
                        said.append(m)

                await brain.on_query(Query(text=q), send)
                rec = records[-1]
                say = [[seg.tag, seg.text] for m in said for seg in m.segments]
                refusal = bool(REFUSAL.search(" ".join(t for _, t in say)))
                refused += refusal
                total += 1
                row = {
                    "round": r, "query": q, "outcome": rec.outcome,
                    "fallback": (rec.fallback or {}).get("kind") or (rec.fallback or {}).get("error"),
                    "refusal": refusal, "say": say,
                }
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
                print(f"{r} {q}\t{row['fallback']}\t{'REFUSE' if refusal else 'ok'}\t" + " / ".join(t for _, t in say))
    print(f"refused {refused}/{total}")


asyncio.run(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1))
