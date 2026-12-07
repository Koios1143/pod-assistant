import json, urllib.request, collections, threading, time
from pod_assistant import judge, index, lint
ROOT = lint.find_repo_root()
by = {r.id: r for r in index.router_corpus(ROOT)}
cands = [by[i] for i in ['tldr/cargo-install/install-a-package-from-https-crates-io-t', 'tldr/fc-cache/display-version', 'tldr/cargo-build/require-that-cargo-lock-is-up-to']]
def post(body):
    req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=120))
long = {"model": "qwen3-4b-instruct", "max_tokens": 400, "temperature": 0.7, "messages": [{"role": "user", "content": "寫一篇關於筆電散熱的長文"}]}
for n_bg in (0, 1, 2):
    c = collections.Counter()
    for i in range(10):
        ts = [threading.Thread(target=post, args=(long | {"seed": i * 7 + k},)) for k in range(n_bg)]
        for t in ts: t.start()
        time.sleep(0.3)
        c[post(judge.request_body("qwen3-4b-instruct", "firefox 最新版本是多少", {}, cands, True, 160))["choices"][0]["message"]["content"]] += 1
        for t in ts: t.join()
    print("concurrent", n_bg, dict(c))
