"""數閒聊回答裡報機器狀態或說做了事的輪數（fallback.CHAT_CLAIM）。python experiments/chat/claims.py OUT.jsonl [show]（2026-12-07 #48）"""
import json, re, sys
from pod_assistant.fallback import CHAT_CLAIM as CLAIM
n = bad = 0
for line in open(sys.argv[1]):
    d = json.loads(line)
    if "say" not in d or d.get("fallback") != "chat": continue
    n += 1
    hits = [s[1] for s in d["say"] if CLAIM.search(s[1])]
    if hits:
        bad += 1
        if len(sys.argv) > 2: print(d["query"], "|", hits[0])
print(f"chat turns {n}, with state/action claims {bad}")
