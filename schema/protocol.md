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
| `panel_submit` | `id`、`content` | 浮動面板（`panel`）裡使用者按了送出；`content` 是面板裡（可能改過的）全文。目前只有地堡的預覽 |
| `panel_cancel` | `id` | 浮動面板裡按了取消或 Esc |
| `dismiss` | 無 | Esc，Pod 退場。daemon 清掉等待中的選項或 slot 詢問，也清掉這次的對話（design.md §4.7，只存在記憶體）；UI 下次叫出來一律回到輸入列 |

## Daemon → client

| type | 欄位 | 意義 |
|---|---|---|
| `say` | `turn`、`segments`、選填 `options` | Pod 要說的話。`segments` 是 `[{tag, text, source?, note?, math?}]`（`source`：`model` 本地模型、`bunker` 地堡寫的；沒有就是 Pod 自己；`note`：前綴旁的小字附註，例如「判斷：…」；design.md §4.5；`math`：這一段的 LaTeX 式子，原文 → 畫好的 PNG 路徑，UI 把原文換成圖片，#281；`math_h`：每張圖的高度（px），字比較小的地方照比例縮小，#305；`panel` 的 document 也有同樣的選填 `math`，#282），tag 同 recipe 的 `say`（report／proposal／alert／query）。有 `options` 時，UI 在最後一段之後顯示選項並等待 `choose` |
| `state` | `pod` | Pod 的狀態，決定動畫：`idle`、`thinking`、`working`、`report`、`alert` |
| `error` | `message` | daemon 端的錯誤（不是 Pod 的台詞） |
| `panel` | `id`、`kind`（`editor` \| `document` \| `chart` \| `image` \| `video` \| `weather` \| `visual`）、`title`、`content` | 開一個浮動面板（design.md §4.8）。`document`：唯讀的純文字（長的 ▸ 解說），看完關掉，不回訊息。`chart`：`content` 是 `Chart` 的 JSON（`title`、`unit`、`series`：最多 3 條 `{label, points: [[x, y], …]}`、`source`、`digits`），UI 畫成折線圖，和同一輪的 `say` 一起出現（`panel` 先送），不回訊息。`image`：`content` 是 `ImageFigure` 的 JSON（`path`：`$XDG_RUNTIME_DIR/pod-assistant/images` 底下的檔案、`caption`、`source`），用法同 `chart`。`video`：同 `image`，`kind` 是 `video`，`path` 是 mp4（說明動畫），UI 靜音循環播放。`weather`：`content` 是 `WeatherFigure` 的 JSON（`place`、`note`、`source`、`now`：`{icon, desc, temp, feels, humidity, rain}`、`days`：最多 7 天 `{label, date, icon, desc, min, max, rain}`；`icon` 是 sun／partly／cloud／fog／rain／heavy／thunder／snow），UI 畫成圖示排版的天氣卡，用法同 `chart`。`visual`：`content` 是 `VisualFigure` 的 JSON（`block.type` 是 steps／sequence／compare／table／timeline／tree／chart，模型自己決定附的資訊卡），UI 排版，用法同 `chart`。`editor`：`content` 是可以修改的純文字，使用者回 `panel_submit` 或 `panel_cancel`。同時送的 `say` 選項只有 `cancel`（對話框裡也能取消）；`id` 不是 daemon 正在等的面板時，daemon 只回 `state: idle` |
| `indicator` | `kind`（`network` \| `record`）、`on` | 連網、錄影的 plugin 工作期間的可見指示（支柱 3，design.md §4.9）：`on: true` 之後一定有同一個 `kind` 的 `on: false`。UI 畫指示（Pod 旁的「⇅ 連網中」、螢幕右上角的紅點），plugin 自己關不掉 |

- `turn` 由 daemon 指定，是字串。一個 turn 從一則 `query`（或 daemon 主動提醒）開始，
  可以有多則 `say`，例如先提案、`choose` 執行後再回報結果
- `options` 是 `[{id, label}]`。recipe 提案的標準選項是
  `run`（▸ 執行）、`explain`（▸ 解說）、`cancel`（▸ 取消）；沒有執行的回答是 `explain`、`ok`（▸ 了解）。
  模型提的指令另外有 `copy`（▸ 複製）與第二次確認的 `confirm`（▸ 確定執行）；有警告的指令，`run` 的 label 是「執行…」，選了之後先列出警告再問 `cancel`／`confirm`，
  規則見 `schema/recipe.md` §12「警告與確認」
- 動畫只由 `state` 驅動；`say` 的 tag 只決定前綴文字。一個 turn 結束時，daemon 送 `state: idle`
- 每則 `query`、`choose` 之後，daemon 一定會送出 `say` 或 `state: idle`，UI 不會無限期等待
- 沒有 `options` 的 `say` 代表這個 turn 的最後一段話；UI 在使用者讀完（最後一則 `ack`）後才回到輸入列。
  `state: idle` 只改變動畫，**不**結束 turn：它可能在 UI 還在打字時就送到
- daemon 收到 `hello` 後，立刻回一則目前的 `state`，讓重新連線的 UI 同步動畫
- daemon 對每則 `query`、`choose` 最多回一則 `say`：要說的段落先累積，等到需要使用者回應（有 `options`）或這一輪結束才送出。
  狀態的順序是 `thinking`（收到 query）→ `working`（每執行一個指令）→ `report` 或 `alert`（有 alert 段落時）→ `say` →
  沒有 `options` 時再送 `idle`
- Pod 用「詢問：」問 slot 時，`say` 沒有 `options`，這個 turn 就結束了；使用者的回答是一則新的 `query`（新的 turn），
  daemon 依任務狀態把整句當成 slot 的值
- `choose` 的 `turn` 不是目前等待選擇的 turn（過期或不認得的選項）時，daemon 只回 `state: idle`
- 大腦內部出錯時，daemon 送 `error` 與 `state: idle`
- UI 的待命模式（Pod 縮到右上角、對話框收起）不送任何訊息：daemon 照常保留任務狀態與對話，叫回來時接著用。
  待命時收到的 `say` 由 UI 留到叫回來才顯示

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
- [x] `dismiss` 時尚未完成的 turn：丟棄（2026-10-19 使用者決定每次叫出都回到輸入列）。之後做追問（「那改成 jpg 呢」）時，再另外保留「上一個任務」
