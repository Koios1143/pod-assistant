# 判斷對同一個 prompt 的選擇不穩定？（2026-12-07，loop #6）

daemon 在 17:05–17:08 之間對「firefox 最新版本是多少」的判斷（候選 cargo-install、fc-cache/display-version、cargo-build；
prompt 472 token，temperature 0）連續 4 次選了 `tldr/fc-cache/display-version`，之前與之後都選 none。

重現不出來（全部是 none）：

| 腳本 | 條件 | 結果 |
|---|---|---|
| `judge_det.py` | 每次之前先送一個共用 system 前綴的別的判斷；`cache_prompt` true／false | 12／12、12／12 |
| `judge_seq.py` | 照 routing.jsonl 那段時間的判斷順序重播 4 輪；`cache_prompt` true／false | 16／16、16／16 |
| `judge_conc.py` | 同時有 0／1／2 個長生成在跑（不同 batch 組成） | 10／10、10／10、10／10 |
| daemon（`pod-dev serve --socket`） | 和當時一樣的完整路徑，5 次 | 5／5 |

所以不改程式。可能的原因（沒有證實）：llama-server 當時 slot 裡的 KV 狀態、模型重新載入。
之後若要追：判斷回應加 `logprobs`，routing.jsonl 記下 none 與第一名的差距，再看翻轉時差距多小。
用法：`uv run --project daemon python experiments/judge/judge_det.py`（要 llama-swap 開著）。
