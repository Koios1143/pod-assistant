"""網路狀態題的 A/B（2026-12-07，loop #4）：用法同 network_ab.py（SOCK RUNS OUT.jsonl）；工具呼叫看 private_data/history/routing.jsonl。"""
import json, socket, sys
sock, runs, out = sys.argv[1], int(sys.argv[2]), open(sys.argv[3], "w")
QS = ["我現在有連上網路嗎", "wifi 現在連到哪個網路", "我的 IP 是多少", "網路是不是斷了", "有線網路有接上嗎",
      "8080 port 是誰在用"]
s = socket.socket(socket.AF_UNIX); s.connect(sock); f = s.makefile("rw"); s.settimeout(120)
def send(m): f.write(json.dumps(m, ensure_ascii=False) + "\n"); f.flush()
send({"type": "hello", "client": "cli", "version": 1})
for r in range(runs):
    for q in QS:
        send({"type": "query", "text": q, "context": {}}); segs = []
        while True:
            m = json.loads(f.readline())
            if m["type"] == "say":
                segs += [x["tag"] + ":" + x["text"] for x in m["segments"]]
                if m.get("options"):
                    segs.append("[" + ",".join(o["label"] for o in m["options"]) + "]"); break
            if m["type"] == "state" and m["pod"] == "idle": break
        send({"type": "dismiss"})
        out.write(json.dumps({"run": r, "q": q, "say": segs}, ensure_ascii=False) + "\n"); out.flush()
