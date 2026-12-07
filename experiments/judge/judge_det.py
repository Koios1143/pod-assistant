import json, sys, urllib.request, collections
from pod_assistant import judge, index, lint, fallback
ROOT = lint.find_repo_root()
by = {r.id: r for r in index.router_corpus(ROOT)}
cands = [by[i] for i in ['tldr/cargo-install/install-a-package-from-https-crates-io-t', 'tldr/fc-cache/display-version', 'tldr/cargo-build/require-that-cargo-lock-is-up-to']]
other = [by[i] for i in ['svg-to-png', 'clipboard-image-to-jpg', 'tldr/fc-cache/display-version']]
def post(body):
    req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))
for cache in (True, False):
    c = collections.Counter()
    for i in range(12):
        # 先送一個共用 system 前綴的別的判斷，讓 slot 裡留下部分可重用的 prompt
        post(judge.request_body("qwen3-4b-instruct", ["把這個轉成 jpg", "wifi 斷了", "螢幕調暗"][i % 3], {}, other, True, 160) | {"cache_prompt": cache})
        b = judge.request_body("qwen3-4b-instruct", "firefox 最新版本是多少", {}, cands, True, 160) | {"cache_prompt": cache}
        c[post(b)["choices"][0]["message"]["content"]] += 1
    print("cache_prompt", cache, dict(c))
