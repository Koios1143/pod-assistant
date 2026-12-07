# 使用情境的路由檢查

loop 每一輪假想使用情境時寫下的句子與預期（不是使用者確認過的評估資料，不影響 `eval/` 的基準）。
改 recipe 或門檻之後可以重跑，看真實說法有沒有被弄壞：

```sh
uv run --project daemon pod-dev eval route --judge --file experiments/ux/network.jsonl
```

- `network.jsonl`（2026-12-07）：使用者實際問「目前我連接到哪個 WiFi」被配到 wifi-diagnose、「目前我連到哪個網路」被模型答錯之後寫的。
  n07 指向還沒寫的 wifi-show-password（見 docs/loop-log.md #39）
