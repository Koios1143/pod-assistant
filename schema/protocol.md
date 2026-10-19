# UI ↔ daemon 協定（草稿 v1）

pod-daemon 是 server；Quickshell UI、`pod` CLI 都是 client。
語言無關：只要能讀寫 Unix socket 上的 JSON lines，任何元件都可以替換。

## 傳輸

- socket：`$XDG_RUNTIME_DIR/pod/daemon.sock`
- 每則訊息是一個 UTF-8 JSON 物件，以 `\n` 結尾；物件內不得有換行
- 每則訊息都有 `type` 欄位；不認得的 `type` 直接忽略（向前相容）
- 一個 daemon 可以同時有多個 client；`say`、`state` 廣播給所有 client

## Client → daemon

| type | 欄位 | 意義 |
|---|---|---|
| `hello` | `client`（`ui` \| `cli`）、`version`（1） | 連線後第一則訊息 |
| `query` | `text`、選填 `context` | 使用者輸入一句話。`context` 是 `pod-summon` 拍下的情境快照，key 是 `schema/recipe.md` §3 的情境來源名稱 |
| `choose` | `turn`、`option` | 使用者在選項中選了 `option`（選項的 `id`） |
| `ack` | `turn`、`index` | 使用者按 Enter 讀完了第 `index` 段（從 0 起算）；代表「已理解」，教學統計用 |
| `dismiss` | 無 | Esc，Pod 退場。任務狀態保留，下次叫出來可以接著追問 |

## Daemon → client

| type | 欄位 | 意義 |
|---|---|---|
| `say` | `turn`、`segments`、選填 `options` | Pod 要說的話。`segments` 是 `[{tag, text}]`，tag 同 recipe 的 `say`（report／proposal／alert／query）。有 `options` 時，UI 在最後一段之後顯示選項並等待 `choose` |
| `state` | `pod` | Pod 的狀態，決定動畫：`idle`、`thinking`、`working`、`report`、`alert` |
| `error` | `message` | daemon 端的錯誤（不是 Pod 的台詞） |

- `turn` 由 daemon 指定，是字串。一個 turn 從一則 `query`（或 daemon 主動提醒）開始，
  可以有多則 `say`，例如先提案、`choose` 執行後再回報結果
- `options` 是 `[{id, label}]`。recipe 提案的標準選項是
  `run`（▸ 執行）、`explain`（▸ 解說）、`cancel`（▸ 取消）
- 動畫只由 `state` 驅動；`say` 的 tag 只決定前綴文字。一個 turn 結束時，daemon 送 `state: idle`

## 範例

```
→ {"type":"hello","client":"ui","version":1}
→ {"type":"query","text":"把這個轉成 png","context":{"selection.file":"/home/koios/proj/logo.svg"}}
← {"type":"state","pod":"thinking"}
← {"type":"say","turn":"t1","segments":[{"tag":"report","text":"SVG 是向量圖……"},{"tag":"proposal","text":"執行 rsvg-convert -o logo.png logo.svg"}],"options":[{"id":"run","label":"執行"},{"id":"explain","label":"解說"},{"id":"cancel","label":"取消"}]}
← {"type":"state","pod":"report"}
→ {"type":"ack","turn":"t1","index":0}
→ {"type":"ack","turn":"t1","index":1}
→ {"type":"choose","turn":"t1","option":"run"}
← {"type":"state","pod":"working"}
← {"type":"say","turn":"t1","segments":[{"tag":"report","text":"已輸出 logo.png。"}]}
← {"type":"state","pod":"idle"}
```

## 待決定

- [ ] 主動提醒（電量、失敗的 unit）要不要在 Pod 隱藏時也廣播，還是由 UI 決定要不要跳出來
- [ ] 長時間執行的指令要不要串流輸出（`progress` 訊息）
