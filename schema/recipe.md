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

`imported` 和 `draft` 等級的 recipe 一律視為 `confirm = "always"`。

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

  `choice = "none"` → 沒有合適的 recipe，交給主力模型帶工具處理（agent 模式）

門檻的初始值先憑感覺設定，之後用評估資料集調整。

### 還沒有 LLM 時的判斷（2026-10-19 實作，`daemon/src/pod_assistant/router.py`）

| 結果 | 條件 | Pod 的處理 |
|---|---|---|
| Direct | 見下面兩種情況 | 直接處理該 recipe（slot 填不滿就 ask） |
| Clarify | 介於兩者之間 | 「詢問：你是指哪一個？」列出前 3 名的 title ＋「都不是」。這一段就是之後交給 4B Instruct 判斷的範圍 |
| NoMatch | 兩路都弱 | 說明沒有 recipe，這類請求本來交給本地模型，但本地模型還沒有安裝 |

#### 兩路都有時（預設，`Thresholds.fusion = "hybrid"`）

- 語意 Direct：cosine 第一名 ≥ `C_abs = 0.9`，且領先第二名 ≥ `margin = 0.05`
- FTS Direct：bm25 第一名 ≥ `T_abs = 30`，且第一名 ÷ 第二名 ≥ `R = 2.0`（與只用 FTS 時相同）
- NoMatch：cosine 第一名 < `C_min = 0.9` **且** bm25 第一名 < `T_min = 30`（`fused_t_min`）
- 兩路的第一名是同一份 recipe 時，`C_abs` 與 `C_min` 各降 `boost = 0.025`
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

## 13. LLM 在建置階段的工作

LLM 不只在使用者發問時才出現；匯入和更新 recipe 時也會用到（Instruct 模型、背景執行、插電時才跑）：

| 工作 | 對象 |
|---|---|
| 補齊 `examples` 到 5–8 句（繁中為主） | 匯入的、從設定產生的 |
| 補齊 `keywords`（含中文同義詞） | 同上 |
| 翻譯或撰寫 `title`、`summary` | tldr（英文原文保留在 examples） |
| 撰寫 `explain.concept` | 有需要時 |

產出的欄位以內容雜湊快取：來源沒變就不重新產生，update 只處理有變動的 recipe。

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
- 評估資料集放 `eval/router.jsonl`，欄位：`id`、`query`、`intent`（fact / howto / do / diagnose /
  chat / followup）、`expect`（recipe id 或 `none`；可以是還沒寫的 recipe）、選填 `context`
  （§3 的情境來源名稱）、`follow`（followup 才有，指向先前的 id）、`slots`、`note`。
  `pod-dev eval check` 驗證格式並列出還沒寫的 recipe 各被幾句需要
- 階段一的語意路（2026-10-19）：Qwen3-Embedding-0.6B（GGUF Q8_0），llama-swap 在 CPU 上提供；
  daemon 直接呼叫 OpenAI 相容的 `/v1/embeddings`（標準函式庫，不加 HTTP 套件）。查詢與文件都不加指令前綴。
  組合方式與門檻見 §12「兩路都有時」；向量快取只是快取，可刪掉重建
- FTS 斷詞用中文二字切分（`bigram`），不用 trigram（2026-10-19，`pod-dev eval recall --tokenizer all`）：
  trigram 對「截圖」「網路」這類單獨的兩字查詢完全沒有結果；單字切分（`char`）讓「的」「這」之類的雜訊
  也算命中，負例過門檻的句數是 bigram 的兩倍。欄位權重先全部設為 1：語料只有 4 份 recipe，
  調權重量不出差別。門檻要等 recipe 增加到幾十份再量


## 待決定

- [x] 快速通道的門檻與差距值：見 §12「還沒有 LLM 時的判斷」（LLM 接上後要重掃，因為 Clarify 的代價會變）
- [x] 召回的 k 值、RRF 各路權重：兩路各取前 10；RRF 只用來排 Clarify 的候選（k = 60、權重相同），
      判斷看 cosine 與 bm25（§12）。情境路做了之後再看要不要加權
- [ ] 建置階段用 LLM 補齊 examples 時，要不要人工抽查？抽查比例？
- [ ] shell history 要改用 atuin，還是先直接讀 zsh history
- [ ] 模板語法沒有跳脫寫法：指令裡本來就有的 `{word}`（例如 tldr `imv` 頁的 `{filename_effective}`）會被當成 slot。
      目前匯入時直接略過這種範例
