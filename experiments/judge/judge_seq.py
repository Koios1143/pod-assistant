import json, sys, urllib.request, collections
from pod_assistant import judge, index, lint
ROOT = lint.find_repo_root()
by = {r.id: r for r in index.router_corpus(ROOT)}
rows = [json.loads(l) for l in open(ROOT / "private_data/history/routing.jsonl")]
seq = [(r["query"], r["stage1"]["pool"]) for r in rows if r["ts"] >= "2026-12-07T17:05:00" and r["ts"] < "2026-12-07T17:07:30" and r["stage1"]["kind"] == "clarify"]
print([q for q, _ in seq])
def post(body):
    req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))
for cache in (True, False):
    c = collections.Counter()
    for _ in range(4):
        for q, pool in seq:
            out = post(judge.request_body("qwen3-4b-instruct", q, {}, [by[i] for i in pool], True, 160) | {"cache_prompt": cache})["choices"][0]["message"]["content"]
            if "firefox" in q: c[out] += 1
    print("cache_prompt", cache, dict(c))
