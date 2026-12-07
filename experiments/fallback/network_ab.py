"""「這台電腦沒有網路」的 A/B（2026-12-07）：連到 `pod-dev serve --socket SOCK` 的測試實例，8 句各跑 RUNS 次，記下 Pod 說的段落。

  python3 experiments/fallback/network_ab.py SOCK RUNS OUT.jsonl；評分：network_score.py OUT.jsonl…
注意：記到的回答和句子錯開一列（第 0 列是空的，原因沒查；看內容就對得上），評分只看整體比例。"""
import json, socket, sys
sock, runs, out = sys.argv[1], int(sys.argv[2]), open(sys.argv[3], "w")
QS = ["台北明天會下雨嗎", "今天有什麼新聞", "台積電股價現在多少", "美金匯率現在多少", "Linux 最新的 kernel 版本是多少",
      "跟我說一個笑話", "我現在有連上網路嗎", "幫我上網查一下 hyprland 的最新版本"]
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
