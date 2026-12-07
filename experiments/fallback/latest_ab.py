"""「最新版」題的 A/B（2026-12-07，loop #5）：用法同 network_ab.py（SOCK RUNS OUT.jsonl）。"""
import json, socket, sys
sock, runs, out = sys.argv[1], int(sys.argv[2]), open(sys.argv[3], "w")
QS = ["Linux 最新的 kernel 版本是多少", "hyprland 最新版是幾版", "firefox 最新版本是多少", "python 最新版是多少",
      "我的 kernel 版本是多少"]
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
