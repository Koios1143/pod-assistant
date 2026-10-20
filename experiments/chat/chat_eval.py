"""Runs chit-chat sessions through a real in-process RouterBrain (FTS + embedding + judge + fallback over llama-swap).

  POD_PRIVATE_DATA=<a copy of private_data> uv run --project daemon python experiments/chat/chat_eval.py OUT.jsonl [ROUNDS]

Each session starts fresh (on_dismiss). One JSON line per turn: round, session, turn, query, stage1, outcome,
fallback kind, say. The first line records the system prompt the run used. Routing records stay in memory.
CHAT_LLM_URL points the judge and the fallback at another llama-server with the same model and flags
(2026-10-20: a stray server held the VRAM, so llama-swap could not start qwen3-4b-instruct).
CHAT_NO_REFS=1 sends the fallback no references (experiment).
Count copies with copies.py; outputs of the 2026-10-20 runs are in out/ (schema/recipe.md §12).
"""

import asyncio
import json
import os
import sys

from pod_assistant import brain as router_brain
from pod_assistant import fallback, lint
from pod_assistant.protocol import Query, Say

SINGLE = [
    "Hi", "嗨", "早安 Pod", "Pod 你在嗎", "你好呀", "在嗎", "晚安", "謝謝你", "今天好累", "好無聊",
    "你是誰", "你會做什麼", "哈哈", "好喔", "嗨 Pod", "哈囉", "午安", "我回來了", "肚子好餓", "心情不太好",
]
CONVERSATIONS = [
    ["Hi", "最近有點累", "嗯"],
    ["早安 Pod", "今天要考試", "謝謝"],
    ["好無聊", "你會講笑話嗎", "哈哈"],
]


async def main(out: str, rounds: int) -> None:
    brain = router_brain.build(lint.find_repo_root())
    if url := os.environ.get("CHAT_LLM_URL"):  # same model and flags as llama-swap's qwen3-4b-instruct, served elsewhere
        brain.judge.judge.base_url = url
        brain.fallback.model.base_url = url
    if os.environ.get("CHAT_NO_REFS"):  # experiment: the fallback sees no references
        ask = brain.fallback.ask
        brain.fallback.ask = lambda q, ctx, refs, history=(): ask(q, ctx, [], history)
    records: list[dict] = []
    brain.routing.append = records.append  # keep the routing record in memory, never on disk
    sessions = [[q] for q in SINGLE] + CONVERSATIONS
    with open(out, "w") as f:
        f.write(json.dumps({"system": fallback.SYSTEM}, ensure_ascii=False) + "\n")
        for r in range(rounds):
            for s, lines in enumerate(sessions):
                await brain.on_dismiss()
                for t, q in enumerate(lines):
                    said: list[Say] = []

                    async def send(m, said=said):
                        if isinstance(m, Say):
                            said.append(m)

                    await brain.on_query(Query(text=q), send)
                    rec = records[-1]
                    row = {
                        "round": r, "session": s, "turn": t, "query": q,
                        "stage1": rec.stage1, "outcome": rec.outcome,
                        "fallback": (rec.fallback or {}).get("kind") or (rec.fallback or {}).get("error"),
                        "say": [[seg.tag, seg.text] for m in said for seg in m.segments],
                    }
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    f.flush()
                    print(f"{r} {q}\t{rec.outcome.get('kind')}\t{row['fallback']}\t" + " / ".join(x[1] for x in row["say"]))


asyncio.run(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1))
