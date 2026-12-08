# 設計紀錄

整理自 2026-10-18～19 在 dotfiles session 中的討論。決定事項的摘要在 `CLAUDE.md`；
這份保留脈絡、理由與尚未展開的想法。

---

## 1. 環境

| 項目 | 內容 |
|---|---|
| 機器 | 筆電；i5-13500HX、32GB RAM |
| GPU | Intel UHD（內顯，eDP）＋ NVIDIA RTX 4060 Laptop 8GB（獨顯，**HDMI 接在這上面**） |
| 已知問題 | 鏡像到 HDMI 會閃爍，要用延伸模式 |
| 桌面 | Arch Linux、Hyprland（**Lua 設定**：`~/.config/hypr/hyprland.lua`）、Quickshell |
| 既有 Quickshell 元件 | nierbar、nier-launcher、nier-clipboard、nier-lock、nierintro、powermenu |
| 其他 | kitty、yazi、zsh（p10k）、fcitx5 |
| dotfiles | `~/dotfiles`（GNU Stow 管理）；`dump.sh` 會產生 pkglist、services 等快照 |

dotfiles 只負責「接上 Pod」的部分（Hyprland bind、exec-once 或 systemd user unit），
Pod 本身不依賴 dotfiles。

---

## 2. 架構

```
┌──────────── Quickshell (QML) ────────────┐
│  Pod 3D 模型 / 對話框 / 選項 / 音效       │
└───────────────┬──────────────────────────┘
                │ Unix socket (JSON lines)
┌───────────────▼──────────────────────────┐
│  pod-daemon (Python, systemd user service)│
│   Router → 處理器 → 工具執行（受風險管控）  │
│   KB：SQLite (FTS5 + sqlite-vec)          │
└───────────────┬──────────────────────────┘
                │ HTTP（OpenAI 相容）
┌───────────────▼──────────────────────────┐
│  llama-swap → llama.cpp server             │
│  Instruct 4B / Thinking 4B / embedding     │
└──────────────────────────────────────────┘
另有 CLI：pod "怎麼把 svg 轉 png"
```

### 預定的目錄結構

```
~/pod-assistant/
├── daemon/        Python（uv）
├── ui/            Quickshell 設定
├── collectors/    收集機器事實的 shell scripts
├── importers/     各種來源 → recipe
├── recipes/       通用、curated 的 recipe
├── schema/        recipe 等格式定義
├── config/        模型、門檻、llama-swap 設定範本
├── docs/
└── private_data/  （gitignored）facts/、recipes/、history/、index.db
```

`private_data/` 之後可以在裡面另外 `git init`，推到 private remote；外層已 ignore，不需要 submodule。
SQLite 是二進位檔不適合進 git：**JSONL / markdown 是真正的資料來源，index.db 隨時可重建**。

---

## 3. 模型

- 4B 的 GGUF Q4/Q8 在 4060 上很輕鬆；兩個 4B Q4 約 5GB，可同時常駐（llama-swap group）
- 使用者原本考慮 `Qwen3-4B-Thinking-2507-FP8`，但 FP8 safetensors 是給 vLLM/SGLang 用的，
  llama.cpp 要用 GGUF
- Thinking 版回答前會產生大量推理 token，不適合分類、抽參數、閒聊這類要秒回的工作，
  所以分工：Instruct 處理快的、Thinking 處理難的
- Thinking 推理期間播 Pod 的 thinking 動畫，延遲變成角色表現
- 更大的選項：MoE（如 Qwen3-30B-A3B）用 `--n-cpu-moe` 把 expert 放 CPU，32GB RAM 可行，需實測
- **省電**：llama-swap 設 TTL 閒置卸載；模型常駐會讓 dGPU 無法休眠。用電池時考慮降級
- 外接 HDMI 時，顯示也會佔用一點 dGPU 的 VRAM
- Qwen 容易輸出簡體與中國用語 → OpenCC `s2twp`
- 之後可比較 Breeze、TAIDE 的繁中表現（可當報告中的小實驗）
- 免費的遠端額度（Gemini、Groq、OpenRouter 免費模型等）通常允許拿資料訓練，條款常變；只送遮蔽過的資料

---

## 4. 分層處理

### 兩個軸
- **請求類型**（決定處理器）：查事實 / 問作法 / 要我做 / 診斷 / 閒聊，加上「延續上一個任務的追問」
- **處理成本**（處理器內部逐層升級）：規則 → recipe → 知識庫 → 4B Instruct → 4B Thinking → 地堡（遠端）

### LLM 在哪裡
LLM 不是被省掉，而是被移到便宜的位置：

| 階段 | 模型 | 頻率 |
|---|---|---|
| 建置（init/update） | 4B Instruct 補 examples / keywords / 中文說明 | 背景、有變動才跑 |
| 召回 | 無（embedding ＋ 關鍵字） | 每次 |
| 判斷＋抽參數 | 4B Instruct，JSON schema 約束解碼 | 規則沒把握的請求（Clarify；2026-10-19 的評估資料 60 句中 1 句） |
| 無 recipe 符合（fallback：閒聊、說明、提一行指令） | 4B Instruct，JSON schema 約束（2026-10-20 實作）；問事情、做事的先帶唯讀工具查（工具模式，2026-10-21） | NoMatch 的句子（評估資料 60 句中 44 句） |
| 解讀 log | 4B Thinking（預定） | 少數 |
| 地堡 | 遠端（optional） | 極少數 |

### 升級訊號（不靠模型自評信心）
- embedding / 關鍵字分數低於門檻
- 知識庫查無結果
- JSON 解析失敗、工具呼叫失敗、指令 exit code ≠ 0
- interpret 的 evidence 對不上原文，或 confidence = low
- 使用者主動要求

### 學習迴圈
沒有 recipe 符合 → Thinking 模型帶工具解決 → 成功後提議「記錄成 recipe 嗎」→
模型整理成 draft → 使用者確認後存進 `private_data/recipes/learned/`（trust = curated）。
學術上可對照 Voyager（skill library）與 LATM（LLMs as Tool Makers）。

依 kind 期待不同（2026-10-19 討論）：command、answer 可以從一次成功的經驗整理出來；
playbook 不期待 4B 模型一次寫出整份，因為收集什麼、規則的 regex、步驟順序都不是一次經驗看得出來的，
lint 也只能擋格式錯誤，擋不了語意錯誤。playbook 改成**一條規則一條規則長大**：

```
規則都沒命中 → interpret 讀 log，找到原因並引用原文的證據行
→ 使用者確認原因正確
→ Pod 提議把證據行變成一條新的 rule case ＋一個結論，加進這份 playbook（draft，需確認）
→ 下次同樣的問題由規則直接命中，不用模型
```

**interpret 的第一版（2026-12-07 #78）**：規則都沒命中時，brain 把 `inputs` 的資料（有 trim 的照 trim，沒有的取最後 40 行）和 `focus`
（slot 代入）組成一個問題，交給 fallback 的單次呼叫（instruct；recipe 寫 thinking，但 thinking 40 秒以上，先不用）。回答和 NoMatch 的模型回答
走同一條路：s2twp、標「來自模型」、指令過 vet 再確認。模型不通或判成閒聊時照舊 escalate。還沒做：引用證據行、把原因變成新的 rule case。
實測：4B 會把正常的值說成異常（5 GHz 的頻道 157 說成「非標準頻道」），所以 focus 要寫判讀的基準；能用規則判斷的（已經連上了）先寫成規則。
recipe 的指令失敗（`after.on_fail = "escalate"`，也是預設）時同樣交給 4B 讀錯誤訊息的最後幾行，說原因與下一步（#79）；
模型建議的指令只顯示文字、不提供執行，含 sudo 的不顯示（實測它會建議「加 sudo 重跑」權限不足的 tar，提示裡也禁止了）。

模型每次只做一件小事；同一個問題第二次發生就不需要 LLM。全新的 playbook 由使用者手寫，或交給地堡起草。

### NoMatch fallback：現在做什麼、之後做什麼（2026-10-20）

**現在**（`daemon/src/pod_assistant/fallback.py`，細節與量測見 `schema/recipe.md` §12「NoMatch → fallback」）：
router 判 NoMatch（階段一，或模型判斷 none）時，不再只說「沒有 recipe」，改由 4B Instruct 一次回答，輸出約束成 JSON：

- `chat`：閒聊，不加聲明；模型看得到這次叫出 Pod 以來的對話，閒聊接得下去（§4.7）。**閒聊一律由模型回答**（使用者的原則）：
  沒有回答閒聊的 recipe、沒有固定台詞，提示只描述 Pod 的個性，不放模型會照抄的回答（照抄的量測與代價見 `schema/recipe.md` §12「閒聊交給模型」）
- `answer`：說明作法或是什麼；先說一句「報告：沒有現成的 recipe，以下是本地模型的回答，未經確認。」，細節放「▸ 解說」，標明是模型寫的
- `propose`：一行 shell 指令。模型的輸出是不可信的輸入，指令要先經過檢查（`vet`），而且**一律要使用者確認才執行**。
  2026-10-21 使用者決定：確認之後任何指令都可以執行（複製到終端機是同樣的風險、多一點麻煩），檢查只產生**警告**。
  **白名單**上的唯讀用法（`ip addr show`、`nmcli device wifi list`、`systemctl --user status …`、`pacman -Qi …`、`hyprctl monitors -j`…）、
  沒有警告的，▸ 執行 一次就以 argv 執行；其餘 ▸ 執行… 先列出完整指令與每一條警告（會刪除資料、碰到私密資料、寫進自動啟動的位置、
  連網、執行別的程式、只出現在剪貼簿裡的路徑、模型自己填的值、用到 shell 語法……），再 ▸ 取消 ▸ 確定執行；shell 語法以 `sh -c` 照顯示的原文執行。
  需要 root、互動式、沒裝、無法解析的只能 ▸ 複製。黑名單量過補不完，所以白名單仍然決定「確認一次」（`schema/recipe.md` §12「為什麼是白名單」「警告與確認」）。
  執行的指令記進 `actions.jsonl`，recipe 記 `model-fallback`、trust 記 `draft`，有警告的記 `confirmed_with_warnings`

模型沒回應（llama-swap 沒開、逾時、輸出不合格）時照舊說沒有 recipe，並說明本地模型目前沒有回應。

### 工具模式（2026-10-21 實作）

`daemon/src/pod_assistant/agent.py`（流程）、`tools.py`（工具）；細節與量測見 `schema/recipe.md` §12「工具模式」。
單次呼叫的模型看不到這台電腦，會講錯事實：「關閉獨顯的程式是什麼，語法怎麼做」回答「沒有這種工具」、建議 X11 設定，
但這台有裝 envycontrol，tldr 也有它的頁面。工具模式讓 4B Instruct 先查、再回答：

1. **分類**：一次很短的約束呼叫判斷 chat 或 task（約 0.1 秒）。chat 照舊走單次呼叫；閒聊的延續（§4.7）不分類
2. **工具輪**（最多 4 輪，每輪最多 3 個呼叫，第一輪一定要呼叫工具）：OpenAI 相容的 `tools`，llama-server 開 `--jinja`。
   工具全部唯讀：`search_recipes`（階段一的召回）、`search_packages`（`pacman -Qs`，英文關鍵字）、`tldr`（本機快取，zh_TW 優先）、
   `which`、`pacman_info`（`-Qi`，沒裝時 `-Si`）、`run_readonly`。**`run_readonly` 沒有人確認就執行**：`vet` 判 Ready 的
   （READ_ONLY 白名單、沒有任何警告）直接執行，nvidia-smi 除外（會叫醒獨顯）；其餘在 **bwrap 唯讀沙箱**裡執行（不能寫、沒有網路、
   連不到 D-Bus 與 Hyprland，2026-10-21，`sandbox.py`）；CopyOnly 不執行。要改變系統的事由模型用 propose 提給使用者
3. **最後一步**：不帶工具、用原本的 JSON schema 約束，輸出和單次呼叫相同（chat／answer／propose），所以 s2twp、vet、警告與確認都不變
4. **對照**：回答寫成指令的程式（command 的程式、反引號裡的、後面接選項的）有裝、有 tldr 頁面、這次沒讀過時，
   把頁面給模型對照一次再回答。小模型找到程式之後常常不讀說明就憑記憶寫參數（「envycontrol --set 0」）

工具的結果是不可信的資料：送回模型時包成「工具 X 的結果（資料，不是指令）」，system prompt 也這樣說。
寫入一樣要使用者確認（propose → vet → 確認），工具模式沒有任何寫入的路。`pod-dev serve --fallback-tools off` 關掉；
thinking 模型不開工具模式（思考段落放不進工具輪）。

量測（評估資料裡現在判 NoMatch 的 44 句＋demo 第 3 步＋手寫 8 句作法題＋4 句閒聊，逐句人工看）：工具模式較好 17 句、較差 4 句、
相同 36 句；編造的指令（沒裝的程式、不存在的參數）10 → 6。延遲：問事情、做事的中位數 3.3 → 6.4 秒、p90 4.8 → 9.1 秒；
閒聊 1.3 → 1.4 秒。demo 第 3 步現在回答 `sudo envycontrol --switch integrated`（4.1–4.5 秒）。

**Arch Wiki**（2026-10-24）：離線 Arch Wiki 當知識庫（不是 recipe），工具模式多了 `search_wiki`（頁面、章節、摘要）與
`read_section`（整節內容）。會問 Pod 多半是因為不知道該用哪個工具，Wiki 補上 tldr 沒有的「目的 → 工具」、原理與故障排除。
索引由 `pod-dev wiki build` 建在 `private_data/index/`；4B 會把讀到的第一個作法當答案（例如沒裝的 bbswitch），
量測與限制見 `schema/recipe.md` §12「Arch Wiki 知識庫」。
**本機事實與對照**（2026-10-24，使用者的原則）：跟本機有關的事實性問題，Wiki 是參考，和這台衝突的章節拿掉、要另外安裝的留下；
知識性問題，Wiki 可以是答案的來源；兩種都附上本機事實（每次提問時重查，`facts.py`）與 Wiki 和本機的差異（`localize.py`）。
分類由 4B Instruct 做（chat／local／knowledge；Laya 量過不採用）。見 §12「本機事實、Wiki 的本機對照與三類分類」。

**沙箱的方向**（2026-10-21 使用者決定）：沙箱裡試跑、追蹤它試圖做的事，初步判定沒問題後交給使用者確認、在沙箱外執行；試跑看到的行為變成確認畫面上具體的警告。試跑不當成沒人確認就執行的保證（沙箱裡和沙箱外可以走不同的分支），細節見 `schema/recipe.md` §12「唯讀沙箱」。

**之後**：成功執行後接學習迴圈（上一節），接點在 `brain.py` 的 `_execute_model` 成功之後；
試換擅長 function calling 的模型（Hermes 之類）做 A/B。Thinking 目前不適合：同一組句子中位數 42 秒、
15% 的句子想到 4096 token 還沒有答案（`schema/recipe.md` §12）。

### 假想案例
- **查事實**「我的顯卡是什麼」→ 查 facts → 套模板回答
- **要我做**（反白 `logo.svg`）「把這個轉成 png」→ 召回 svg-to-png → slot 從 selection 填好 →
  報告（點陣化的概念）→ 提案（指令＋參數解說）→ 執行 → 報告結果。追問「那 jpg 呢」靠任務狀態改 format
- **問作法**「怎麼透過 HDMI 分享螢幕」→ recipe 要求先收集 `hyprctl monitors -j` 和 monitors.lua →
  說明延伸 vs 鏡像，並警告本機鏡像會閃爍
- **診斷**「連不上實驗室 WiFi」→ playbook：rfkill → 掃描 → 認證 → DHCP 四關，規則判斷，
  沒命中才 interpret，再不行提議地堡
- **未知**「把螢幕錄成 gif」→ 工具模式（查已裝套件：wf-recorder、ffmpeg）→ 成功後進學習迴圈（學習迴圈還沒做）
- **閒聊**「Pod，今天好累」→ fallback 的 chat：模型依 Pod 的個性自己組句子（2026-10-20 起；沒有固定台詞）；「跟我說一個笑話」這類無害的短創作直接寫出來
- **課堂 demo** 的四句與彩排方式見 `docs/demo.md`

### 參考專案
| 專案 | 參考點 |
|---|---|
| OpenVoiceOS（Mycroft 後繼） | 依信心分級的 intent pipeline，LLM 是 fallback skill；骨架最接近 |
| Home Assistant Assist（hassil） | 本地句型模板優先，比對不到才交給 LLM |
| semantic-router（aurelio-labs） | embedding 路由，對應召回階段 |
| RouteLLM（lm-sys）、Arch-Router（katanemo） | 強弱模型路由、小模型專職路由 |
| Voyager、LATM | 學習迴圈 |
| navi | 帶參數的 cheatsheet，可匯入 |
| aichat | Rust CLI，多模型、RAG、function calling |
| Open-LLM-VTuber、AIRI | LLM 虛擬角色的「虛擬人」部分 |
| end-4 dots-hyprland | Quickshell 寫 AI 介面的 QML 參考（但 UX 不採用側邊欄） |
| Open Interpreter、ShellGPT | 自然語言轉指令的確認流程 |

---

### 不知道就查網路（2026-12-08 #167，使用者要求）

使用者：「當模型發現自己沒有相關的知識的時候應該要去使用 web search 輔助理解這個 context」。量到的情況：知識性的問題（動畫、人物、國花、名詞）
模型只會查 Arch Wiki，Wiki 沒有這個主題時不會再查網路，接著照記憶編（芙莉蓮說成失憶少女、Hyprland 的作者編了名字、國花答山櫻花）。
4B 不會可靠地自己判斷「我不知道」，所以由程式判斷：分類是 knowledge、web-search plugin 啟用、工具輪結束時**什麼內容都沒讀到**
（沒有成功的 read_section、tldr、web_search、read_webpage）→ 程式用原句查一次 web_search，結果當工具結果給最後一步。
推薦、最近的作品（「最近有什麼好看的動畫」「推薦我一部電影」）也加進即時詞，從閒聊改走工具模式。代價約多 3 秒；連網指示照亮。

## 4.5 說話的分寸（2026-10-19 使用者實測後決定）

Pod **預設講得精簡**：先回答問的那件事（例如「區域截圖：Print 或 Alt + Shift + S」），
脈絡（設定檔裡的註解、寫在第幾行、概念說明、參數意義、替代工具）放在「▸ 解說」後面，使用者要求才說。
「說明脈絡」的目標不變，只是不硬塞：沒有「執行」選項的回答也提供 ▸ 解說 ▸ 了解。
CLAUDE.md 的「先寫得囉嗦沒關係」指的是**語癖**（報告／提案的前綴），不是內容量。

提案的最後一段打完字就直接出現選項，不用再按一次 Enter（問題和選項同時在畫面上）。

**要求就做（2026-12-07 #47）**：「大聲一點」「下一首」「螢幕暗一點」原本先說快捷鍵、再問「要調高音量嗎？」▸ 執行（按兩次）。
answer 的 offer 寫了 `on_request = true`、句子是直接下指令（沒有「怎麼」「要按什麼」「快捷鍵」「嗎」「？」這類問句的字）、
recipe 是自己設定或 curated、風險是 write、沒有 slot 值來自模型時，直接執行，回「已調高音量。（快捷鍵：音量增加鍵）」——
和按下那個鍵一樣，同時記得住快捷鍵。Hyprland 匯入時只替有口語說法的動作開（音量、靜音、麥克風、亮度、媒體）；
截圖不開（Pod 還蓋在畫面上），鎖定、登出是 system，照樣確認。

**長的輸出在對話框裡（2026-12-07 #50；快捷鍵 2026-12-08 #314 改成 Ctrl+H）**：一段超過 8 行時，對話框只顯示前 7 行和「…（還有 N 行，Ctrl+H 看完整的）」，完整內容在對話紀錄面板
（§4.8「長的原始輸出放面板」）——原本 12 行的 top-processes 把對話框推出螢幕下緣、最後幾行看不到。多行而且有縮排的段落（指令輸出）用等寬字、
保留連續空白，欄位才對得齊（RichText 原本把空白合併）；這種段落一次打 4 個字，不然一份狀態報告要打 8 秒。

**判斷模型選的作法（2026-12-07 #56）**：原本先說一段「判斷你要的是「…」。」再接提案（多按一次 Enter）；現在標在第一段的前綴旁〔判斷：…〕
（段落的 `note`，schema/protocol.md），對話紀錄面板也看得到。

**唯讀查詢的輸出就是答案（2026-12-07 #43）**：read 的指令跑完，輸出直接當一段、從頭顯示最多 15 行（多的寫「後面還有 N 行」），
不再先說「已執行完成。」「輸出的最後幾行：」——「我的硬碟還剩多少空間」原本要按三次 Enter。會改東西的指令維持先說做完了，再附最後幾行。

**誰寫的這一段（2026-12-07 #42）**：模型寫的段落在前綴旁用小字標「〔本地模型・未經確認〕」（地堡是「〔地堡・未經確認〕」），
取代原本第一段整句的「沒有現成的 recipe，以下是本地模型的回答，未經確認。」——那一段要多按一次 Enter 才看到答案，天氣、版本這類問題每次都是。
協定的段落多一個可選的 `source`（`model`／`bunker`，schema/protocol.md）；Pod 自己寫的（recipe、提案、vet 的警告）不標；閒聊不標（和以前一樣）。
對話紀錄面板也標。

**原理一律放進 ▸ 解說（2026-12-07 使用者決定，docs/proposals.md P1）**：command 與 playbook 也不再先說 `explain.concept`。
需要確認的提案，▸ 解說 的內容依序是原理、參數（一段）、替代方案與參考（一段）——完整指令已經在提案裡，不重複（2026-12-07 #51 重排：
原本完整指令在最前面、每個參數各一段，office-to-pdf 的解說要按 7 次 Enter）；自動執行的查詢先給結果，
後面接 ▸ 解說 ▸ 了解（解說的最後才是完整指令）（recipe 有 concept 或 see_also 時）；playbook 的每一步提案與沒有修正的結論同樣附上 recipe 的解說。
使用者的理由：遊戲式對話框適合短、可以一步一步讀的訊息；長的、要反覆讀的內容不該塞在對話框裡（§4.8）。

### 閒聊用自己的短提示（2026-12-08 #262）

閒聊和查事情共用一份系統提示時（機械報告的口吻、這台電腦的規格、propose 規則），4B 的閒聊三成在報系統狀態，調溫度沒用。
分類成閒聊的句子改用 `fallback.CHAT_SYSTEM`：只描述 Pod 的個性與不要做的事（不描述電腦、不提時間天氣數字、不推銷、不編過去的事、不煽情），
沒有示範句。量起來狀態宣稱從 9／30 降到 1／30。

## 4.6 Pod 的動畫（2026-10-20，使用者在 Blender 裡逐段確認）

模型改用 `assets/xyz_homework_nier_pod.glb`（零件已分開，但左右手臂在同一個 mesh 裡）。
`tools/blender/build_pod.py` 用 Blender 5.2 無頭模式重建全部產物，可以重複執行：

```
~/Blender-5.2.0/blender-5.2.0-linux-x64/blender -b --factory-startup \
  --python tools/blender/build_pod.py -- assets/xyz_homework_nier_pod.glb assets/pod
```

- `pod_rig.py`：在 y=0 把左右切開，依位置把零件掛到 `Pod` → `Body` → `ShoulderL/R` → `ElbowL/R`。
  整台縮放到高 1 單位。正面是夾爪那一側；不動的根節點 `Pod` 讓正面朝 Blender 的 -Y（Front 視角），
  匯出後就是 glTF 的 +Z，面向 QML 相機。左右以 Pod 自己的視角命名
- `pod_anims.py`：每段動畫是「格數 → 姿勢」的函數，每格取樣；每段都設定所有關節，切換時不會殘留前一段的角度。
  手臂角度是對稱的「解剖」角度（兩手同樣的數字＝左右對稱，X+ 往外張）。
  循環的頭尾、各段與靜止姿勢的接縫在建置時檢查（角度以 360° 為一圈），不合就中止
- 產物：`assets/pod/pod.blend`、`pod.glb`（每段一個 NLA track）、
  `pod-clips.json`（長度與循環起點；glb 本身沒有「循環」的概念）

| 動畫 | 長度 | 循環 | 對應 | 動作 | 燈 |
|---|---|---|---|---|---|
| idle | 8 s | 全段 | `state: idle` | 微飄、手臂輕擺、約 5 秒處調一次姿勢 | 暖黃，呼吸 |
| thinking | 4.4 s | 0.4 s 後 | `state: thinking` | 張望：轉頭 ±20° 並往轉向側傾，手臂慢半拍 | 深橘，1.5 Hz |
| working | 3 s | 1 s 後 | `state: working` | 開工轉一圈（手臂甩開），之後手臂固定、左右漂 | 琥珀金，3 Hz |
| report | 4.4 s | 0.4 s 後 | `state: report` | 左手往前指、往外攤開，右手呼應；有預備、回彈、關節錯開 | 奶油色 |
| alert | 2.7 s | 0.67 s 後 | `state: alert` | 嚇一跳：彈起後縮、手臂彈開，之後收成戒備姿勢 | 橘紅 |
| enter | 1.5 s | 否 | UI 事件：summon | 從斜上方（Pod 的右側）飛入、回穩 | 漸亮 |
| exit | 1.2 s | 否 | UI 事件：Esc 退場（§4.7） | 下沉蓄力後往原方向飛走 | 漸暗 |
| confirm | 0.8 s | 否 | UI 事件：在「執行」按 Enter | 點頭 | 閃亮黃白 |

enter／exit／confirm 不是 daemon 的 `state`，是 UI 自己的事件，協定不用改。
確認時被否決的方案：thinking 的「手臂舉起收到機身旁」（使用者覺得突兀）、working 的「每輪都轉」、
alert 的「劇烈抖動＋手臂猛張＋紅燈」（使用者覺得嚇人）。

**眼燈**：頂端燈罩中間的圓柱發光，上下兩圈細環不發光。燈色是暖色系（NieR 的 UI 色調），
狀態之間主要靠亮度與閃爍節奏區分。glb → balsam 帶不了材質動畫，所以燈由一個空節點 `EyeLightCtl` 承載：
glTF 的 `scale` = 顏色 (r, g, b)，`translation.x` = 發光強度（已乘上 `pod_anims.EMISSION`）。
Blender 裡用 driver 接到 `EyeLight` 材質預覽；`.blend` 用 Standard 色彩轉換，因為 AgX 會把亮的發光沖成白色。
QML 把 `eyeLight_material.emissiveFactor` 綁到同一個節點。

**UI 端（2026-10-20 接上）**：

- `tools/ui/gen_pod_qml.sh` 用 balsam（`--manualAnimations`）把 `assets/pod/pod.glb` 轉成 `ui/skins/pod042/`（外觀可替換，`ui/skins/README.md`）
  （`Pod.qml`、meshes、二進位 keyframe，約 5.2 MB，進 repo；Quickshell 直接載入，不再需要 assimp）。
  每段動畫是一個 `Timeline`（`objectName` = 動畫名稱，frame 單位是毫秒）。glb 改了就重跑，輸出是固定的。
  生成後再補三件事（`tools/ui/patch_pod_qml.py`）：
  balsam 會丟掉部分「整段不變」的 channel（idle、enter、exit 的燈色），播到那段時會沿用前一段留下的值，
  所以從 glb 讀出常數值補回成 inline keyframe；`EyeLight` 的 `emissiveFactor` 綁到
  `EyeLightCtl.scale × position.x`；附上 `clips` 表（長度、`loopStartMs`，來自 `pod-clips.json`）。
- `ui/PodClipPlayer.qml` 是唯一的狀態機：daemon 的 `state` 選循環動畫（開頭播一次，之後在
  [loopStart, 結尾] 循環）；enter（叫出）、exit（Esc，播完才隱藏舞台）、confirm（在「執行」按 Enter）是單次事件，
  播完回到目前 `state` 的動畫，exit 則停在最後一格。單次事件播放中收到的 `state` 等它播完才切換。
- 混合：用 Qt 6.11 的 `QtQuick.Timeline.BlendTrees`，兩個 `TimelineAnimationNode`（舊、新）接一個
  `BlendAnimationNode`，`weight` 在 200 ms 內 0→1（InOutQuad），舊動畫在混合期間繼續播。
  這是 keyframe 層的混合（位置線性、四元數 nlerp），不用自己算每個屬性。enter 不混合（從畫面外開始）。
  注意：`TimelineAnimationNode` 沒設 `animation` 就不產生任何值，所以掛一個不執行的 `TimelineAnimation`。
  連續快速切換時，新的混合從上一段的目標動畫開始，不是從混合到一半的姿勢（可能有少量跳動，還沒專門測）。
- 程序化浮動（`PodMotion.qml`）只留給 2D 佔位圖；`POD_FORCE_2D=1` 或缺 QtQuick3D／QtQuick.Timeline 時退回 2D。
- 相機：1 單位（機身高）畫成 173 px，Pod 停在原本的位置（對話框左上方）。`View3D` 比 Pod 的框大很多（1000×760，
  置中在 Pod 上），飛入飛出才看得到。enter／exit 的飛行（1.6～1.8 單位）結束時還在畫面內，所以 Pod 依離靜止位置的距離
  淡出：1.0 單位開始、1.8 單位全透明。比較過 0.6→1.6、1.0→1.8、1.3→2.0 三組，選中間；使用者可以再挑。
- daemon 在一輪最後一則 `say` 後立刻送 `state: idle`，report／alert 動畫會在字還沒打完前就被切掉。
  UI 在使用者讀完這一輪之前（打字、等 Enter、選項）不套用 `idle`。
- 開發用：`POD_SOCKET` 讓測試實例連到別的 daemon（`pod-dev serve --fake --socket …`）；
  `qs -p ui ipc call pod debugState <state>` 直接切動畫狀態，daemon 下一則 `state` 會蓋過。

## 4.7 待命模式與這次的對話（2026-10-20）

### UI 的三種狀態

| 狀態 | Pod | 對話框 | 這次的對話 | 鍵盤 |
|---|---|---|---|---|
| active | 預設在對話框左上方（可拖曳） | 顯示 | 保留 | 對話框（OnDemand） |
| away（看別的視窗） | 原地，半透明（0.6） | 原地，半透明，照常打字 | 保留 | 在別的視窗 |
| docked（待命） | 預設在螢幕右下角（可拖曳），縮成 0.6 倍 | 收起 | **全部保留** | 釋放 |
| hidden | 不在畫面上 | 收起 | **清掉** | 釋放 |

轉換（`ui/shell.qml` 的 `transitions` 表，一個狀態機；`leaving` 是 Esc 後 exit 動畫還在播的過渡狀態）：

- active → away（2026-12-07 使用者決定，docs/proposals.md P2，支柱 6）：使用者把焦點移到別的視窗（點別的視窗、用快捷鍵切換）。
  Pod 和對話框留在最上層、變半透明但文字看得清楚；回答照常打字、動畫照常播，使用者晚點再回來看。
  取代原本的「點外面就待命」：現在點外面的那一下直接到那個視窗
- active／away → docked 的快捷鍵（2026-12-08 #264，使用者：「讓 Pod 暫時在旁邊待命，還在運算也不影響，晚點再確認，但要看得出來已經處理好了」）：
  對話框裡 **Ctrl+D**，或桌面上 **Super + /**（IPC `toggle`：active／away 時待命，其他時候叫出）。daemon 照常做完，回答在 UI 裡等著不打字；
  待命的 Pod 左邊有一個小標籤：「處理中」（外框、方塊轉動）→「報告就緒」／「等你選擇」（實心 accent，慢慢呼吸）／「警告待讀」（alert 色），
  Pod 自己也停在 report／alert 的動作。不發通知、不閃爍（支柱 6）。叫出來時從停下的地方接著打字
- away → active：Super + /（IPC `summon`）、點對話框或 Pod。不透明度恢復，鍵盤回到對話框
- 游標在 Pod 或它叫出的卡片上也算在 Pod 這邊（2026-12-08 #313，使用者要求）：Hyprland 的焦點跟著滑鼠（follow_mouse = 1），
  游標經過不收鍵盤的圖層時焦點不動，經過底下的視窗時被拿走（讀過 Hyprland 0.56 的 `mouseMoveUnified`）。對話框和 Pod、卡片之間有空隙，
  所以 active／away 時 Pod 的視窗與卡片也是 OnDemand：游標到上面就拿到鍵盤，按鍵由隱形的 `KeySink` 轉給對話框
  （Enter、方向鍵、Esc、Ctrl+H／D；提問時打的字——包括注音組字，組字中的字顯示在輸入框游標後面——進輸入框）。blur 等 250 ms，快速經過空隙不閃。
  docked、hidden 時 Pod 的視窗不收鍵盤：角落的 Pod 被經過不搶鍵盤。
  第一版（游標到 Pod 上時重新 map 對話框拿回鍵盤）在使用者的桌面上反覆搶焦點（約每 250 ms 一次），不採用。
  - 實作：對話框是自己的 layer 視窗（`pod-assistant-box`，OnDemand），Pod 的視窗不拿鍵盤。Hyprland 只在 OnDemand 的 layer **map 的時候**給它焦點
    （實測：已經 map 的視窗從 Exclusive 改成 OnDemand 會立刻失去焦點；只設 OnDemand 不會得到焦點），所以 summon 時把對話框的視窗 unmap 一格再 map。
    失去焦點由 Qt 的 `Window.active` 得知。開發用 `ipc call pod hasKeyboard`
- active／away → docked：IPC `dock`（目前沒有滑鼠操作會待命；要的話可以綁一個快捷鍵）
- docked → active：Super + /（IPC `summon`），或點待命中的 Pod（按下、沒移動就放開）。畫面回到離開時的樣子：目前的段落、選項、輸入列裡打到一半的字；
  daemon 本來就保留任務狀態，UI 也沒有清掉任何東西
- hidden → active：`summon` 從頭開始（enter 動畫、輸入列），跟以前一樣
- active／docked → leaving → hidden：Esc 或 IPC `dismiss`（待命時也可以）：在原地播 exit，送 `dismiss` 給 daemon，清掉這次的對話
- Pod 的視窗只有 Pod 那一塊接收滑鼠（`mask` 只包 Pod 的身體），螢幕其他地方照常使用；對話框是另一個視窗
- active 與 docked 兩個位置之間是 650 ms 的飛行（InOutCubic，同時縮放），Pod 照常播目前狀態的動畫；對話框淡出 150 ms。
  沒有另外做「飛走」的 Blender 片段：飛行本身就看得出來，exit／enter 片段是離開畫面用的，不適合
- 待命的預設位置從右上角改到**右下角**（2026-10-20，使用者要求）：很多 app 的重要按鈕在右上角。
  用 Hyprland 回報的 reserved 區的下緣（`reserved[3]`，下方有 bar 時）避開，Pod 的身體離邊緣 16 px
- **拖曳**（2026-10-20）：active 與 docked 都可以按住 Pod 的身體拖到別的地方，放開就停在那裡。
  - 按下後移動不到 6 px 就放開算「點一下」（待命時＝叫回來；active 時什麼都不做），超過就是拖曳，放開時不會叫回來
  - 兩種狀態各有一個位置，都是螢幕上的絕對座標（Pod 身體的中心）；對話框不動。拖 active 的 Pod 改的是 active 的位置，
    拖待命的 Pod 改的是下次待命的位置；兩者之間的飛行就在這兩個位置之間
  - 位置一律夾在螢幕內（身體的框，待命時乘上 0.6）；換螢幕或解析度時讀取時重新夾
  - 狀態機：`shell.qml` 的 `drag()`，`idle → pressed → dragging`，放開或取消回 `idle`；`mode` 一變就取消，
    飛行中不開始拖曳。按住期間 `mask` 擴成整個視窗，拖太快滑出 Pod 也不會掉
  - 有效期間（2026-10-21 使用者決定）：拖過的位置只在這次叫出期間有效（active、待命、叫回來都沿用）；
    Esc 退場後再叫出，兩個位置都回到預設（`send` 進 active 時，不是從待命回來就 `spots.reset()`）。
    因此不再存檔（原本寫到 Quickshell 的 state 目錄）。沒拖過的跟著預設走（例如 active 的預設會跟著對話框的高度）
  - 回到預設：在 active 時**雙擊 Pod**，兩個位置都回到預設。待命時第一下就叫回來了，雙擊沒辦法只重設待命位置
    （要分辨單擊與雙擊就得讓叫回來慢 ~250 ms，不划算）。開發用：`ipc call pod resetPositions`、
    `debugMove <active|docked> <x> <y>`（和拖曳走同一個夾住與保存的路徑）、`spotsJson`
  - 拖曳時沒有另外的反應動畫，Pod 照常播目前的動畫
- 待命時收到 `say`（例如別的 client 送的 query，或之後的主動提醒）：不自動打開。Pod 播 `report`／`alert` 動畫，
  而且和 active 時一樣，使用者讀完之前不退回 `idle`；段落先不打字，叫回來時才開始打
- 協定不用改：待命不送任何訊息

### 對話紀錄面板（2026-12-07，支柱 8，docs/proposals.md P4）

active 或 away 時按 **Ctrl+H**（或 `qs -p ui ipc call pod log`）開關一個浮動的長方形面板（`ui/PodPanel.qml`，§4.8 的第一種面板），
列出這次叫出以來的每一句：你說的、Pod 的每一段（含前綴）、選了哪個選項。可以捲動、用滑鼠選取、Ctrl+C 複製；
拖標題列移動、拖右下角縮放（位置只在這次叫出期間有效）；Esc、✕ 或再按 Ctrl+H 關掉，鍵盤回到對話框。

- 卡片（圖表、圖片、短片、天氣）看完就收起來（2026-12-08 #314，使用者：「使用者已經明確看過……這個資訊也就不需要留著」）：
  讀到這一輪的最後一段按 Enter，或選「了解」時關掉；選「解說」不關。紀錄裡在那一輪留一行「▸ 再看一次：標題」，點了在紀錄旁邊重新打開。
- 紀錄由 **UI 自己記**（它本來就收到每一則 `say`、知道自己送出的句子與選項），所以協定不用加 `history`（提案原本的設計）。
  和 daemon 的對話一樣只在記憶體、Esc 退場清掉；別的 client（`pod` CLI）送的句子只會看到 Pod 的回答
- 面板是 layer 視窗（`pod-assistant-panel`，OnDemand），Hyprland 不會把它排進 tiling；map 時拿到鍵盤。
  鍵盤在面板或對話框都算「在 Pod 這裡」，移到別的視窗才是 away，這時面板也一起半透明

### 這次的對話（daemon）

`daemon/src/pod_assistant/conversation.py`：每一輪記下使用者的句子、Pod 回的段落、這一輪是什麼（recipe 的 kind、clarify、
沒有 recipe、fallback 的 chat／answer／propose）；選了選項之後的回覆併進同一輪。**只存在 daemon 的記憶體**，
`dismiss`（Esc）清掉，daemon 重啟也就沒了，從不寫進磁碟（`routing.jsonl` 跟以前一樣只記每一句本身）。

- 用途：NoMatch 的 fallback 模型拿到它當聊天紀錄（system → 先前的對話 → 這一句），閒聊才接得下去：
  「Hi」之後說「最近有點累」，再回「嗯」，模型知道「嗯」在接疲勞的話題（「狀態已記錄為疲勞……」）。
  Pod 的回答以 fallback 的 JSON 格式放進紀錄，小模型看著自己的格式比較不會亂
- **閒聊不報狀態、不說做了事（2026-12-07 #48）**：「嗨 Pod」→「電量 82%，磁碟空間充足」（編的）、「今天好累」→「螢幕亮度已調高 5%」（沒做，
  參考裡有亮度的快捷鍵）。閒聊呼叫不再附參考 recipe；回答裡報機器狀態或說做了什麼的段落（`fallback.CHAT_CLAIM`）在還有別的段落時拿掉，
  只有那一段時留著（不換成固定台詞）。`experiments/chat/chat_eval.py` 一輪 26 句：11 → 0（`experiments/chat/claims.py`，第一版規則漏掉換了說法的
  「環境溫度正常，系統執行穩定」，放寬後才是 0）
- 閒聊可以稍長（一到三段），可以反問一句接話；問事情、做事的回答照 §4.5 精簡。使用者只回「嗯」「好」時一段收尾，不再反問
- 閒聊之後的短句（「哈哈」「還好」「謝謝」）常勉強對上幾份 recipe（階段一 Clarify）。上一輪是閒聊、這句又是 Clarify 時，
  不交給判斷，直接當成閒聊的延續交給 fallback（不附參考）；`routing.jsonl` 的 outcome 記 `follows_chat`。
  階段一 Direct 照常執行；NoMatch 本來就交給 fallback。評估資料的句子沒有前文，所以 `eval route --judge` 的代價不變（18）
- 判斷（judge）不看對話：它只從候選裡選一個
- **短追問的改寫（2026-12-07 #64，`followup.py`）**：「CPU 溫度」→「那硬碟呢」原本只看「那硬碟呢」，配不到 temperatures、交給模型後回「無法讀取」。
  上一輪不是閒聊、這句是「那 X 呢／還有 X 呢／X 呢」這種短句時，本地 4B 依上一句改寫成完整的一句（「硬碟溫度」，JSON 約束；
  改寫要包含 X、不能照抄追問，否則用原句），再照常路由，第一段前綴旁標〔當成「…」〕。提示裡放了兩個改寫範例才不照抄追問。
  實測 6 句：硬碟溫度、記憶體還剩多少、新竹明天會下雨嗎、有線網路現在連到哪個網路、怎麼把 webp 轉成 jpg、python 最新版本是多少

### 情境測試的 dry-run（2026-12-07 #65）

`pod-dev serve --dry-run`：唯讀的指令照常執行（看得到真的結果），會改東西的（風險不是 read 的 recipe、要求就做的快捷鍵、模型指令、複製到剪貼簿）
一律不執行、回「（dry-run：沒有執行）」；也不寫路由紀錄、回饋、學來的作法、不消耗「更新」的提示。
路由紀錄（含工具軌跡）印到 daemon 的 stderr（`route {json}`，#72），不寫檔。
起因：loop #64 在測試 daemon 上說「音量調到 40%」，真的改了使用者的音量；測試 daemon 也一直把句子寫進使用者的 routing.jsonl。

### 提醒與時間（2026-12-07 #66）

規則層（`reminders.py`，在 recipe 路由之前）：「十分鐘後叫我」「明天早上 8 點提醒我開會」解析成時間與內容，
產生一份 curated、write 的 recipe `pod/reminder`：`systemd-run --user --unit pod-remind-<時間> --on-calendar … notify-send -a Pod -u critical …`。
一次性的使用者 timer：不用 root、不用裝東西、時間到跳桌面通知；重開機就沒了（說明裡講）。照常提案、確認，undo 是 `systemctl --user stop <unit>.timer`。
「現在幾點」「今天幾號」「星期幾」整句符合時直接回答。原本這兩類交給模型：模型說做了沒做的事（「已設定關機」）或提 sudo。
「有哪些提醒」查 `systemctl --user show 'pod-remind-*.timer'`（唯讀，直接查；內容在 timer 的 Description），
「取消開會的提醒／取消全部提醒」提案 `systemctl --user stop …`（write、確認；有好幾個又沒指名時列出來問），
「怎麼設定／取消提醒」說明用法（原本交給模型，講了不相干的通知服務）（#67）。

提醒的提案只說「要這樣設定嗎？（完整指令在 ▸ 解說）」：Pod 自己依句子產生的 pod/ recipe，前一段已經用白話說了要做什麼（#93）；
其他 recipe 與模型的指令仍然在提案裡顯示完整指令。

簡單的算術也在規則層（`calc.py`，#98）：整句只有算式時用 ast 直接算（只允許數字與四則運算），不交給模型。

### 規則層的直接路由（2026-12-07 #71）

句型固定、召回卻常抓不到的要求，用 `rules.py` 的正規表示式直接交給一份 recipe 並帶上 slot（目前：「誰在用 8080 port」→ port-owner）。
規則只選 recipe 與 slot，之後照常走 recipe（風險、確認不變）。另外有一張常見說法的對照表（`rules.PHRASES`，#95：電腦好卡、筆電很燙、wifi 訊號）。用在加例句會讓別的說法掉出去的時候（#29、#68、#71 都遇過 BM25 漂移）。

### context 預算

- `qwen3-4b-instruct` 改成 `--parallel 4 --ctx-size 32768`：每個 slot 8192 token（原本 16 × 2048 放不下聊天紀錄）。
  KV cache 一樣是 q8_0、`--cache-ram 0`。代價是 `pod-dev enrich` 同時只送 4 個請求（`enrich.DEFAULT_WORKERS`），
  依 2026-10-19 的量測約每分鐘 50 份（16 個 slot 時 115–127 份）；長時間的 enrich 可以暫時改回 16
- 預算 = slot 的 context（`ModelSpec.context`）− 回答上限（`max_tokens` 600）− system prompt − 這一句（含情境、參考）− 256 的餘裕，
  剩下的給先前的對話；放不下時從最舊的整輪丟掉，不把一輪切一半
- token 用估的、寧可高估：非 ASCII 字元一個算一個 token，ASCII 每 3 個字元算一個。和 Qwen3 的 tokenizer 比：
  system prompt 實際 948、估 1192；中文句子實際 12、估 18。所以 instruct 大約有 5900 個「估計 token」（實際約 4000）可以放對話，
  一般閒聊幾十輪都放得下

## 4.8 資訊怎麼呈現：對話框之外的面板（2026-12-07，使用者對 P1 的回覆）

使用者：遊戲式對話框只適合**好理解、可以一步一步讀**的訊息（目前最常見的情境）；調查研究某個問題時篇幅長、要反覆讀或記下來，
對話框反而礙事；問股票走勢時，一張走勢圖比口述有用。所以對話框是 Pod **說話**的地方，不是唯一**呈現資訊**的地方。

### 情境與適合的呈現

| 情境 | 例子 | 內容的形狀 | 呈現 |
|---|---|---|---|
| 一個答案、一個動作 | 「怎麼截圖」「獨顯有在跑嗎」「把這個轉成 jpg」 | 一到三段短文、一個指令 | 對話框（現狀） |
| 一步一步做 | wifi 診斷、HDMI 外接 | 依序的段落與選項 | 對話框；Enter 代表「讀懂了、往下」 |
| 調查、研究、長的解說 | 「為什麼開機變慢」「Wayland 和 X11 差在哪」、Wiki 章節、診斷報告 | 標題、段落、清單、程式碼，幾百到幾千字 | **文件面板**：可捲動、可選取複製、可另存；對話框只說一句結論＋ ▸ 開啟 |
| 一串同類的東西 | 程序列表、Wi-Fi 列表、已安裝的套件、大檔案 | 欄位固定的列 | **表格面板**（可排序）；對話框說「最大的是…」 |
| 數字隨時間或分類變化 | 股票走勢、電池歷史、各目錄的磁碟用量 | 數列 | **圖表面板**（chart plugin）；對話框說趨勢的一句話 |
| 圖片 | 截圖、轉檔前後 | 檔案 | **圖片面板** |
| 長的原始輸出 | journalctl、編譯錯誤 | 很多行文字 | **log 面板**：相關的行標出來，對話框說判讀 |
| 這次的完整對話 | 回頭看三句前 Pod 說了什麼 | 一輪一輪 | **對話紀錄面板**（P4，Ctrl+H） |
| 要送出去的內容 | 地堡的預覽 | 可以編輯的文字 | **編輯面板**（P6）：改完再送 |
| 正在進行的事 | 下載、更新 | 進度 | Pod 旁邊的小進度條／圖示（不開面板，不佔鍵盤） |

### 規則

- **對話框永遠先說一句**：面板裡是什麼、結論是什麼（「報告：整理好了，三個可能的原因，最可能是 …」▸ 開啟 ▸ 了解）。
  不看面板也知道發生了什麼；面板是「要細看再開」，不自動搶畫面（支柱 6）。例外：使用者直接要求的（Ctrl+H、「畫給我看」）直接開
- **面板是浮動的長方形視窗**，不是全螢幕（使用者對 P4 的要求）；預設在對話框上方、寬約螢幕的 45%，可移動、可縮放、Esc 或 ✕ 關掉。
  面板是一般視窗（Hyprland 會給它焦點），所以使用者可以在面板和其他視窗之間切換；關掉面板不影響對話框
- 誰決定用哪種面板：**內容的形狀**，不是模型的心情。recipe 的輸出宣告形狀（之後 recipe 規格加 `after.present`，例如 `table`、`chart`，
  這是規格變更、實作時再寫進 schema/recipe.md）；工具模式的回答超過約 300 字或有三層以上的結構就進文件面板，對話框只留摘要；
  plugin 可以帶自己的面板（P3 的 `ui = "Window.qml"`）
- 面板的內容和對話一樣**只存在這次叫出期間**（§4.7 的隱私決定），Esc 退場一起清掉；要留下來就用面板的「另存」（寫到使用者選的位置）
- 協定：daemon → UI `{"type":"panel","id":…,"kind":"document|table|chart|image|log|history|editor","title":…,"content":…}`，
  對話框的段落用 `▸ 開啟` 選項指向 `id`；UI 用一個 `PodPanel.qml` 依 `kind` 載入對應的元件。編輯面板送回
  `{"type":"panel_submit","id":…,"content":…}`。這是協定變更，實作時寫進 schema/protocol.md

### 2026-12-08 使用者的補充：輔助、不蓋過畫面

面板是輔助：不要放在畫面中間、不要大到蓋住使用者正在做的事。改成 Pod 旁邊的窄卡片（半透明、可展開），圖表與圖片也用同一種卡片。
要做的種類：圖表（例：匯率走勢）、圖片（網頁截圖、搜尋到的圖）。UI 可以多做幾種版本比較，用 docs/ui-rubric.md 評分。

### 卡片與圖表（2026-12-08 #263）

- 面板改成「卡片」：預設在對話框右端的正上方（寬約螢幕 34%、最多 620 px，高度最多 440 px 且不超過對話框以上的空間），
  不在畫面中間；使用者不在卡片上時 94% 不透明。拖曳、縮放照舊，只在這次叫出期間有效。開著圖表時，其他卡片排在圖表左邊。
- 卡片的視窗（#272）：全螢幕、透明、只有卡片本身收輸入（mask），移動與縮放只是視窗裡的 Item 在動。原本每張卡片是自己的小 layer 視窗，拖曳時每個滑鼠事件都改 margins，Hyprland 每次都重新擺放視窗，卡片跟不上、會抖（使用者：「額外開啟的介面在拖拉上很不順暢」）。和 Pod 自己的視窗同一種做法。
- 圖表卡片（`panel kind="chart"`）不拿鍵盤：Enter 繼續在對話框往下讀。最新的數值放大、旁邊是期間的漲跌（漲用 accent、跌用 alert），
  游標移到線上顯示那一天的值。下一句或 Esc 關掉。
- 資料由 plugin 給：plugin 工具宣告 `figure = true` 時 stdout 是 `{"text", "figure"}`，figure 照 `protocol.Chart` 檢查，
  不合格就只用 text。模型不畫圖、不產生數字，只用 text 寫一兩句。
- plugin 可以輸出 `say`（#276）：程式算好的句子由 Pod 直接說（`pod_said`），不經模型改寫。匯率、股價用它（6 → 1.8 秒、3.8 → 1.0 秒，數字不會被抄錯）；函數圖的形狀描述仍由模型寫。
- 第一個用到的是匯率（`plugins/exchange-rate`）：問匯率時程式先查（像天氣，`agent._first_tool`），台銀牌告會擋自動抓取，
  所以用 fawazahmed0/currency-api 的市場參考中價，回答與圖表都標出來源與「不是銀行買賣價」。

### 股價與函數圖（2026-12-08 #265）

- `plugins/tw-stock`：證交所 STOCK_DAY（一次一個月）＋ openapi STOCK_DAY_ALL（名稱 → 代號），只有上市；回答不預測、不給投資建議。
- `plugins/plot`：本機算 y = f(x)，式子用 ast 檢查（只有數字、x、四則與次方、常見單參數函數、pi、e），不經 eval 的任意程式；
  `Chart.style = "function"`：標題是式子、畫 x、y 軸、不填面積，漸近線（tan）的跳躍不連線。text 附零點、最大最小值，模型只說形狀的重點。
- 兩者都由程式先呼叫（`asks_stock`、`asks_plot`）；名稱沒有「股價」時只認常見的大型股名稱加期間（模型對「台積電最近三個月」會去 web_search）。

### 圖片卡片（2026-12-08 #266）

- `plugins/images`：`page_screenshot`（zen-browser 無視窗、獨立的暫存設定檔，不帶使用者的 cookie 與登入；1280×800 第一個畫面）、
  `wiki_image`（維基百科條目的代表圖，是標誌或向量圖時改用條目裡第一張照片）。圖片在 `$XDG_RUNTIME_DIR/pod-assistant/images`（tmpfs），一天以上的刪掉。
- daemon 只接受那個目錄底下存在的檔案（`plugins.image_ok`），UI 不會因為 plugin 給錯路徑去讀別的檔案。
- 和圖表同一張卡片（不拿鍵盤）：圖片置中、深色底與細框，下面是出處與「▸ 在瀏覽器開啟」。
- 模型看不到圖片：截圖由 Pod 自己說一句（要內容就說「讀一下 網址」），維基百科的圖只根據摘要說這是什麼，不描述圖片。
- 匯率、股價、函數圖、圖片的預先呼叫在分類判成 local 時也做（常被判成 local）；天氣仍然不做（「CPU 幾度」）。

### 模型選擇的呈現方式（2026-12-09 #327）

- 使用者：「我希望讓模型自己判斷要不要使用 manim 幫助 user 理解，要的話他怎麼呈現。不僅限於 manim，卡片式的訊息也好、圖片的呈現也好……
  如果其他資訊呈現方式都被侷限成僅有問題 match 某種 pattern 而去主動跑特定的 script，我會覺得太過侷限模型的能力。」
- 實驗（`experiments/visual/`，2026-12-09）：4B 自己寫 manim（在 bwrap 沙箱裡算）。加上規則（沒有 LaTeX、play 只放動畫）與一次修正後 8/8 跑得動，
  但版面重疊、內容亂（畢氏定理是幾個無關的方塊、DNS 的七個步驟疊在一起）：**小模型擅長填結構，不擅長排版**。
- 決定（使用者確認）：**兩層**。
  - 第一層：模型填結構化的資訊卡，Pod 排版。六種：steps（步驟）、sequence（幾方之間依序傳訊息）、compare（並排比較）、table、timeline、tree。
    `protocol.VisualFigure`，UI 是 `PodVisual.qml`（同一張浮動卡片，高度隨內容，最多 560 px，超過捲動；看完收起來，Ctrl+H 的紀錄可以再打開）。
  - 第二層（還沒做）：較強的模型（thinking、地堡）可以直接寫 manim／HTML，在沙箱裡算，只拿出影片或圖片。
  - **安全模型的變更**：模型寫的繪圖程式（manim、HTML、Python）在 bwrap 沙箱裡執行時**不用使用者確認**——沒有網路、檔案系統唯讀、連不到桌面與服務、
    有時限、只拿出產生的影片或圖片。會改變這台電腦的指令照舊經過 vet 並由使用者確認。
- 怎麼問模型：不是放進回答的格式（試過：回答加卡片超過 max_tokens 600；調到 1100 又吃掉工具輪的預算，7 個測試抓到），
  而是**和最後的回答同時另外問一次**（`fallback.CARD_ASK`、`card_schema`；`agent` 的 `cards` 設定）：同樣的對話與查到的資料，
  只問「附一張卡會不會更好懂、要的話放什麼」，回 card 或 null。llama-server 有空的 slot，兩個一起算，不多等。卡片不合格（actors 對不上、樹有兩個根）就丟掉，回答照用。
- 量測（測試 daemon）：TCP 三次握手→sequence、堆疊與佇列→compare、DNS 查詢與 Linux 開機→steps、rebase 與 merge→compare；
  電池、tar 怎麼用、閒聊都沒有附。回答的時間和原本一樣（6–15 秒）。
- 2026-12-09 #328 使用者：「圖表也讓模型有能力輸出，但原本的功能保留著（匯率、股票這種固定出現的不必給模型做）；天氣也沒必要交給模型；
  說明短片我不覺得現在有任何必要去設計預先做好的來匹配」。所以：
  - 資訊卡多一種 **chart**（bar 比較幾個數字、line 隨時間變化，最多三組）。匯率、股價、天氣、函數圖照舊由句型觸發 plugin。
  - **數字要有出處**：圖表與表格的數字要在模型看過的資料（工具結果、本機狀態、對話）裡出現過，有一個是編的整張不附（`agent.grounded_card`）。
    實測「台灣六都的人口」第一次的表格寫台北 250、高雄 450 萬，和它自己的回答（新北 400 萬）都對不上；檢查後不附卡片，只留文字。
  - 預先做好的說明短片（explain-clips plugin、句型觸發）整個拿掉；manim 環境留給第二層。

### 動畫的影格率（2026-12-08 #316）

- 量測（測試實例，`/proc/<pid>/stat`）：每個 3D 影格約花一個核心的 1.2%（iGPU、Mesa；和 MSAA 品質、View3D 大小、renderMode 都無關）。
  原本用 FrameAnimation 每個 vsync 更新，165 Hz 螢幕上 Pod 叫出或待命時、什麼都沒做也吃約 60% 的核心（風扇 6000 RPM 時它排第一）。
- 改成計時器：一次性的動作（進場、退場、確認）與混合中 60 fps；閒置的循環 30 fps（動作慢，看起來一樣）；待命（docked）或使用者在別的視窗（away）12 fps。
  叫出時約 35%、待命時約 15%、收起來 0%。`POD_FPS` 可以固定一個值（量測用）。
- 再往下要減少每個影格的成本（模型的面數、材質數），那是 Blender 那邊的事，還沒做。

### 天氣卡片與自動位置（2026-12-08 #311）

- 使用者：「如果今天沒有設定 config 的話我希望預設去抓目前的位置資訊……天氣也有個面板可以用圖示排版的方式呈現資訊」。
- 地點的順序：使用者說的 → `[weather] city` → **網路位置**（plugin 的 `auto_value = "@here"`；`plugins.grounded_value` 在沒有設定時用它，不再追問）。
  `@here` 讓 wttr.in 依連線的 IP 判斷位置；它只給英文的小地名（舊式拼音），對不到可靠的中文，所以主名稱寫「目前位置」、原文放在卡片的附註，
  Pod 說的話結尾加「依網路位置判斷」。VPN 時會不準，這點照實說。
- 卡片（`PodWeather.qml`、`WeatherIcon.qml`）：上方大圖示＋溫度＋描述，下面體感、濕度、降雨；分隔線下今天、明天、後天三欄（日期、圖示、高低溫、降雨，50% 以上用強調色）。
  圖示用 Canvas 畫線條、用 Theme 的顏色（太陽與雨滴用強調色、雲用墨色），不用 emoji——emoji 是彩色的、和 Pod 的配色不合（測試時雨傘 emoji 就是橘色的，改成文字）。
- 圖示由 wttr.in 的天氣代碼對應（`weather._CODES`），白天的代表取中午那一格。卡片和圖表、圖片共用同一個面板（不拿鍵盤），文字回答照舊。

#### 一週預報與目前位置的名稱（#312）

- 使用者：「如果是用目前位置的話，顯示結果時也要把你認為的目前位置是哪裡給寫出來」；「未來一週天氣」被回答成「需指定城市」。
- 失敗的原因：`ground_pattern` 把「未來一週」「新竹星期六」整段當成地點，wttr.in 查不到或對到別的地方。時間詞（未來、接下來、一週、星期X、週X）不再算進地點。
- 目前位置的名稱：wttr.in 給的座標用 OpenStreetMap Nominatim 反查成中文（`accept-language=zh-TW`），寫「某市某區附近」——
  IP 判斷的位置只是大概，區界上可能是隔壁區。Pod 說的第一句、卡片標題都有地名；模型寫的回答沒提到地名時，程式在前面加一句（`agent.with_weather_place`）。
  反查失敗就寫「目前位置」、附註放 wttr.in 的英文小地名。
- 一週：wttr.in 只有三天；第四到第七天用 Open-Meteo（免費、不用金鑰，只送座標；失敗再試一次，仍失敗就只有三天、照實說查得到哪天）。
  前三天仍是 wttr.in（有時段的細節），文字和卡片的來源一致。
- 問「未來一週／這幾天」「週末／星期幾」「下週」時，Pod 直接用卡片的資料說（`week_say`、`asked_days_say`），不交給 4B：
  它把星期四到星期日說成「這週末」、把 13 日說成下週、降雨 6% 也叫人帶傘。問「明天會不會下雨」「晚上冷不冷」這種要讀時段的，仍交給模型。

#### 問某一天（#317）

- 「今晚會冷嗎」「明天會下雨嗎」「明天早上要帶傘嗎」「後天幾度」：Pod 用那天各時段（清晨、上午、下午、晚上，`WeatherDay.periods`，只有 wttr.in 的前三天有）
  直接說降雨機率與氣溫、體感，加一句建議（降雨 ≥ 60% 帶傘、40% 以上帶傘比較保險；體感 ≤ 15°C 穿外套、≤ 20°C 帶薄外套）。沒有時段的日子用整天的範圍。
  原本交給 4B：7 秒、會寫出「55%……整體降雨機率較低」。「適合出門嗎」「要穿什麼」這類仍交給模型。
- 「今晚會冷嗎」以前不算天氣問題（只認「會不會冷」），去網路搜尋；現在「今晚／明天／出門……冷、熱、涼」也算。
- 剛過午夜時 wttr.in 的第一天可能還是昨天：比今天早的丟掉，卡片最多七天（原本變成八天，整張卡片被協定擋掉）。

### 說明短片（manim，2026-12-08 #268）

- 使用者（19:30）：「也可以使用 manim 去做一些說明的簡單短片並展示」。
- `plugins/explain-clips`：**只跑 plugin 自己的範本**（`scenes.py`：單位圓與 sin、泡泡排序、二分搜尋），不執行模型寫的 manim 程式——
  任意 Python 等於讓模型在這台執行程式，安全模型不允許。範本附寫好的說明，Pod 直接說（`Advice.pod_said`，不標「本地模型」）；模型不改寫。
- manim 裝在 `~/.local/share/pod-assistant/manim-venv`（408 MB，uv；系統的 cairo、pango、ffmpeg 已經有，不用裝系統套件）；
  `[explain-clips] manim` 可改位置，沒裝時照實說並給安裝指令。720p30，2–3 秒算完，mp4 在圖片目錄，卡片裡靜音循環、點一下暫停。
- 觸發：範本的主題＋（動畫／短片／原理／怎麼運作…）。新範本：在 scenes.py 加 Scene、clip.py 的 TEMPLATES 加一列（regex、名稱、說明）。

### LaTeX 數學式（2026-12-08 #281）

- 使用者：「希望可以有 LaTeX 顯示支援，也提示模型可以使用 LaTeX」。
- 模型的提示（`fallback.ANSWER_FORMAT`）：數學式用 LaTeX，行內 `$…$`、重要的式子單獨一段 `$$…$$`；指令、檔名、錢不要包 `$`。
- daemon（`mathtex.py`）在送出 say 之前找出式子（`$…$`、`$$…$$`、`\(…\)`、`\[…\]`；「$120 和 $80」這種錢、只有數字的不算），
  用 matplotlib 的 mathtext 畫成透明底 PNG（不需要裝 TeX；字型用 IBM Plex Sans TC，`\text{中文}` 可以；顏色是 Theme.selInk），
  放在 `$XDG_RUNTIME_DIR/pod-assistant/math`，在 `Segment.math` 標出「原文 → 圖檔」。畫不出來的（`\begin{…}` 環境等）照原文顯示。
- UI：對話框與對話紀錄把原文換成圖片；行內的和文字同一行，`$$` 的單獨一行。打字機效果打到式子結尾才換成圖片，之前照原文一個字一個字出來。
- matplotlib 加在 daemon 的 uv 專案裡（不是系統套件）。
- 和內文融在一起（#296，使用者：「在字體上很不協調，在一群文字當中看起來很突兀」）：同色（Theme.ink）、同字級（20 px，單獨一行 22 px）、
  同一個字型家族（直立字與 \text 用 IBM Plex Sans TC，變數用 IBM Plex Sans 斜體——使用者同意下載字型，裝在 ~/.local/share/fonts/ibm-plex-sans，
  沒有時退回直立的 Plex Sans TC）；基線：Qt 的 vertical-align: middle 把圖片中心對到基線上方約 0.35 個字高（量的），
  所以在圖片上或下補透明的列，讓公式的基線剛好落在文字的基線上。
- 字型改成 Computer Modern（#304，使用者：「太過圓滑了……HackMD 的數學式 render 就很好看」）：HackMD 用 KaTeX，字型就是 TeX 的
  Computer Modern；mathtext 內建同一套（fontset cm）。它的字身比 Plex 小，行內畫 22 px、單獨一行 24 px。只有 \text{中文} 的式子還用 Plex（CM 沒有中文）。
  顏色、透明底、基線對齊照舊。

### 不用簡體字（2026-12-08 #286）

- 使用者：「務必避免使用簡體中文」「你剛剛寫的 code 裡面也要檢查」。
- 送給使用者的每一段（say 的 segments、面板的標題與內容）在 brain._finish 送出前經過 `enrich.no_simplified`：有簡體字才轉成台灣用語，
  已經是繁體的原樣不動（s2twp 對繁體也會換詞）。原本只有模型寫的會轉；plugin、網頁、Wiki 標題、Pod 自己的句子沒有。
- repo 裡不放簡體字：`tests/test_no_simplified.py` 檢查所有 git 追蹤的檔案。測試要簡體輸入時用 `conftest.simp("繁體字")`；
  要比對網頁上的簡體字時寫 `\uXXXX`。台灣本來就這樣寫的字（台、游、里、干、占、丑、划）不算。

### 先做哪些

1. 對話紀錄（P4）＋ 文件面板：同一個浮動視窗元件，先證明「浮動、不全螢幕、可以切換焦點」在 Hyprland 上可行（2026-12-07 都做了：文件面板 #52——▸ 解說 超過 360 字時開在文件面板，對話框只說一句）
2. 編輯面板（P6 地堡的預覽）
3. 表格、圖表、圖片：跟 plugin（P3）一起，chart plugin 是第一個用到圖表面板的

### 評量標準（2026-12-08）

UI 的改動用 `docs/ui-rubric.md` 評分（視覺層級、資訊效率、可讀性、互動與易用性、視覺一致性，加上六種情境的適配）。
使用者：**只要這個標準下的分數不差，就可以自由調整**，不用等使用者選（除非另外說了限制）。

## 4.9 工具 plugin（2026-12-07，支柱 3，docs/proposals.md P3）

工具模式的工具除了內建的（`tools.py`），可以由 plugin 加入、移除。

- 位置：`plugins/<name>/plugin.toml`（repo）與 `private_data/plugins/<name>/`（自己的）；同名時 private 優先
- **預設全部啟用**（使用者決定）。關掉：`private_data/config.toml`
  ```toml
  [plugins]
  disabled = ["web-search"]
  ```
- `plugin.toml`：`schema = 1`、`name`（和目錄同名）、`title`、`summary`、`capabilities`（`network`、`record-screen`、`record-audio`、`window`）、
  `[[tools]]`（`name`、`description`、`param`、`param_description`、`argv`、`timeout`）。格式錯的 plugin 不載入，daemon log 一行
- 執行：一律子行程、argv、不經 shell，經過 executor 的逾時與輸出上限。參數只能是**整個** argv 元素 `{param}`，值原樣成為一個元素
  （不能拼進 `--q={query}`）；`{plugin}` 是 plugin 的目錄，可以寫在路徑裡。工具名稱不能和內建的重複
- 可見的指示：宣告 `network` 或 `record-*` 的 plugin，工具執行期間 daemon 送 `indicator`（schema/protocol.md），UI 在 Pod 旁顯示「⇅ 連網中」
  （away 時也是全不透明）、錄影時螢幕右上角紅點。指示由 UI 畫，plugin 關不掉
- 結果和其他工具一樣是資料、截到預算以內

### web-search（第一個 plugin）

`web_search`（DuckDuckGo 的 HTML 版，前 6 筆）與 `read_webpage`（一個網頁的文字，最多 2 MB）。只用 Python 標準函式庫。

- 支柱 1：web search 可以直接搜尋；送出的只有模型寫的查詢字串，提示要求不放個人資料、路徑、主機名稱，也不自己加年份
- `read_webpage` 只讀公開網站：只接受 http/https，主機解析到 loopback、私有、link-local、保留位址的一律拒絕，轉址的每一站重新檢查
  （模型給的網址不能拿來讀 127.0.0.1 上的 llama-swap 或區域網路）
- DuckDuckGo 對連續的自動查詢會回驗證頁（2026-12-07 測試時遇到）：照實回報、不重試、不繞過。穩定的作法是自己架 SearXNG，
  `private_data/config.toml` 的 `[web-search] searxng = "http://127.0.0.1:8888"`（使用者設定的位址，可以是本機）
- 有 web_search 時，提示改成「即時資訊用 web_search 查、寫出處、沒查到就說查不到」（`fallback.SITUATION_WEB`、`agent.WEB_RULE`、`LATEST_WEB`）；
  這一句查網路全部失敗時，最後一步多一句「不要寫版本號、日期、價格，直說這次查不到」（`agent.WEB_FAILED`）：
  加之前 DuckDuckGo 拒絕時模型照記憶寫「最新是 6.8.0」，加之後 3/3 照實說查不到並附原因
- 順帶修正（`agent._fits_another_round`）：工具輪的 context 預算原本要求每一輪都留得下 3 個工具結果（各 1000 估計 token），
  多了兩個工具的定義後，knowledge 的句子超過 1 token，**第一輪整個跳過、一次都沒查就回答**。現在第一輪只要留得下一個結果，
  每個結果依剩下的空間平分截短
- **還沒驗證**：查詢成功時的回答品質（測試期間 DuckDuckGo 一直回驗證頁）。之後用真實使用的 `routing.jsonl` 看

### weather（第二個 plugin，2026-12-07 #41）與 grounded 參數

`weather`（wttr.in 的 JSON）：現在、今天／明天／後天的溫度與各時段降雨機率，**日期由資料標好**（模型曾把明天寫成 12 月 9 日）。只送出地點名稱。

- `[[tools]]` 多了 `grounded = true`、`default_setting`：參數的值要出現在使用者的句子裡（臺／台視為相同）。沒有時用
  `private_data/config.toml` 裡 plugin 同名段落的設定（`[weather] city = "新竹"`），也沒有就**不執行**，回給模型「這是猜的，問使用者」。
  起因：使用者問「明天天氣如何」，4B 每次都自己查台北
  - 2026-12-07 #69：「問使用者」不再交給模型（它把問句寫成 `echo '請問您…'` 指令、或先說查不到再問）。工具回 `ToolResult.ask`，
    工具模式就此停下，Pod 用固定的一句問地點；下一句短回答（12 字內、不是問句）併回原句再路由一次，只併一次
- web_search 的查詢裡，使用者沒說的年份由程式拿掉（`agent.without_unsaid_years`）：模型加了「2025」就查到去年的 LTS，說成最新版
- 最後一步多了今天的日期與「日期在今天之後的是預定」「不要自己加截至某年」「沒說地點就問」（`agent.web_rules`）
- 查過的網路來源（成功的查詢字串、讀過的網址）由程式附在 explain（▸ 解說）的最後（`agent.with_web_sources`），不靠模型記得寫出處

### 下一步

- `screenshot`（grim＋slurp，不連網）：附帶 recipe 的 plugin，要先把 plugin 的 `recipes/` 接進 router 的語料（會動到 eval）
- `chart`（`window`）：數字畫成圖、開 §4.8 的圖表面板；需要 daemon → UI 的 `panel` 訊息
- 錄影（`record-screen`）：支柱 3 寫的是「會錄影的 plugin 必須 opt-in」，使用者這次決定 plugin 預設啟用——做錄影 plugin 之前要再確認一次

## 4.10 地堡：遠端 AI（2026-12-07，支柱 1、7，docs/proposals.md P6；**未經實際的遠端服務測試**）

逐層升級的最後一層。使用者還沒有 API，所以先實作、標記未測試；整條路徑用本機 llama-swap 當 OpenAI 相容端點跑過一次（`daemon/src/pod_assistant/bunker.py`）。

- **設定**（沒有就沒有這一層，選項也不出現）：`private_data/config.toml`
  ```toml
  [bunker]
  base_url    = "https://api.openai.com/v1"        # 任何 OpenAI 相容的 /chat/completions（OpenRouter、Gemini 的相容端點等）
  model       = "gpt-4.1-mini"
  key_command = ["pass", "show", "pod/bunker"]     # 或 ["secret-tool", "lookup", "service", "pod-bunker"]
  ```
  API key 每次送出時由 `key_command` 取得（argv，不經 shell），不進設定檔、不進 log。改了設定要重新啟動 daemon
- **只由使用者觸發**：本地模型回答後（不是閒聊），選項多一個 ▸ 請求地堡支援（▸ 解說 之後也還在）；不自動升級
- **預覽與編輯**（使用者的要求：內容可能很長，要彈出浮動介面，可以改）：選了之後 daemon 送 `panel`（kind `editor`），UI 開 §4.8 的浮動面板，
  內容是**遮蔽後**、要送出的全文：使用者的問題、情境（視窗、選取、剪貼簿的文字）、本地模型的回答。以 # 開頭的說明行不送。
  游標在最後，打的字接在後面。▸ 送出（Ctrl+Enter）才連線；▸ 取消（Esc）或對話框的 ▸ 取消 都不送
- **遮蔽**在預覽之前、任何網路呼叫之前：家目錄 → `~`，使用者名稱、主機名稱、已存的 NetworkManager 連線名稱（多半是 SSID）、
  IPv4／IPv6、MAC、email、像 token 的字串（`sk-`、`ghp_`、JWT、32 字以上的 hex／base64）→ `<USER>` 這類標記。
  使用者在面板裡改過的內容照原樣送出（看到的就是送出的）
- **回答**：要求和本地模型同一種 JSON（`fallback.ANSWER_FORMAT`），經過 s2twp、vet、確認，和本地模型的回答一樣處理；前綴改成
  「以下是地堡（遠端 AI）的回答，未經確認。」送出期間 Pod 旁顯示「⇅ 連網中」（`indicator`）
- **紀錄**：`routing.jsonl` 記一行 `{"outcome": {"kind": "bunker", "chars": N}}`，不記內容（`pod-dev eval label` 會略過這一行）
- 還沒做：Anthropic 原生 API（它的 OpenAI 相容端點可以先用）、串流、地堡的回答進這次的對話紀錄給本地模型接著用（目前只併進同一輪）

## 4.11 自我更新：裝了新東西，Pod 自己跟上（2026-12-07 使用者的要求，規劃中）

使用者：「我希望這個系統最終是一個能 self-improve 的 system，否則我如果每次安裝新的東西、有新的功能都還需要重新使用 Claude Code 來處理，會過度依賴於外部。」

loop #39–#58 補的東西大致分三類，Pod 要能自己處理前兩類：
1. **這台變了**（裝了新套件、改了 hyprland.lua、換了輸入法設定）→ 匯入的 recipe 過期。目前要手動 `pod-dev import …`、`index build`
2. **常問、但沒有作法**（模型一再答錯、或每次都要跑工具模式的問題）→ 目前靠人寫 curated recipe
3. 判斷規則、UI 的錯（只能靠開發）

### 計畫（依序做，每一步都本地、零成本，不需要遠端）

1. **`pod-dev refresh`＋使用者 systemd timer**：比對上次的快照（已安裝套件清單、PATH 上的指令、hyprland.lua／fcitx5 設定的修改時間），
   只重跑有變的匯入（新指令的 tldr 頁、改過的快捷鍵），embedding 只算新的（index 本來就是增量），跑 lint。插電時也替新的 imported recipe 跑 enrich。
   結果寫成一行摘要，下次叫出 Pod 時說一次（「你新裝了 obs-studio，Pod 學會了 6 種用法」）。daemon 啟動時與每天一次；不用 root（不用 pacman hook）
2. **學習迴圈**：模型提的指令經使用者確認、執行成功後，問一句「要把這個記成作法嗎？」→ 寫成 `private_data/recipes/learned/` 的 draft recipe
   （這一句當例句、指令照原樣、風險照 vet 的結果；draft 一律確認，安全模型不變）。下次同樣的要求直接走 recipe，不用再叫模型。
   使用者說「記錯了」或在 ▸ 解說 裡選「忘掉這個作法」就刪掉
3. **從失敗學**：使用者選「都不是」、說「不對」、或 Esc 掉一個提案的句子，記到 `private_data/eval/`（只有句子與 Pod 選了什麼）；
   `pod-dev eval label` 已經能標記。refresh 時用這些真實句子量一次，代價變高就不套用新的 enrich overlay（自動回退）
4. **不常見但重要的設定**（像 fcitx5、閒置、桌布）：模型在工具模式查到、使用者確認有用的回答，也走 2 的「記成作法」

### 和支柱的關係
- 本地優先：全部在本機跑；enrich 用本地 4B，只在插電時
- 安全模型不變：學來的一律是 draft，一律確認；sudo 照樣只顯示
- 不打斷使用者：refresh 在背景跑，結果只在下次叫出時說一句

loop 從 #59 開始依序做 1 → 2 → 3。

**1 已做（#59）**：`pod-dev refresh`（`daemon/src/pod_assistant/refresh.py`）＋ `config/systemd/pod-refresh.{service,timer}`（登入 10 分鐘後、之後每天一次）。
快照在 `private_data/index/refresh-state.json`（PATH 上的指令、hyprland.lua 的雜湊），摘要在 `private_data/history/refresh.jsonl`；
有變時重新啟動 daemon，下一次沒有選項的回覆最後加一段〔更新〕「你新裝了 …，Pod 從它們的說明學會了 N 種用法」，說一次就記下（`refresh-seen`）。
實測：10 月之後這台多了一些指令，tldr 匯入從 8550 份變 9248 份、新算 1529 句 embedding（78 秒）；eval 仍是 7。
**timer 要使用者自己啟用**（loop 不替使用者裝常駐的東西）：
`systemctl --user link ~/pod-assistant/config/systemd/pod-refresh.{service,timer} && systemctl --user enable --now pod-refresh.timer`

**2 已做（#60）**：模型的指令經使用者確認、執行成功後，選項是 ▸ 了解 ▸ 記成作法（了解在前，多按 Enter 不會誤記）。記成作法 →
`private_data/recipes/learned/<時間>.toml`（`learn.py`）：trust draft（一律確認）、例句是當時那句話、指令照執行的原文、風險照當時 vet 的結果、
解說寫明是哪天從對話學來的。寫完立刻加進 FTS（`RecipeIndex.add`），向量在背景補算，不用重新啟動。不要了就刪掉那個檔案。
指令裡有 `{名稱}`（會被當成 slot 的模板）時不提供記成作法。

**3 已做（#61）**：`feedback.py`。使用者選「都不是」、取消 recipe 的提案、或緊接著說「不對／不是這個／錯了」，記到 `private_data/history/feedback.jsonl`
（句子、Pod 走的 recipe、哪一種）。「不對」立刻生效：Pod 回「記下了：「…」不該用「…」」，同一句話（去掉空白與標點）之後不再直接走那份 recipe，改交給本地模型；
「不對」本身不路由。`pod-dev refresh` 列出最常被說錯的 recipe。自動回退（用這些句子量 enrich overlay）等 enrich 真的開始套用時再做。

**管理學來的作法（#62）**：規則層（不經 recipe 路由）處理「列出學過的作法」（編號、標題、指令）、「忘掉 2」「忘掉第 2 個作法」「忘掉剛剛學的」：
刪檔、從 FTS 移除、背景重建語意索引（重建完之前語意的結果先濾掉已經不在的 id）。只說「忘掉」「刪掉」不動作——要有編號或提到學來的作法。

## 5. 情境感知

Wayland 下 Pod 一拿到 focus，前景視窗就變成 Pod 自己。解法：**按下快捷鍵時，先由
`pod-summon` 拍下情境快照，再叫出 Pod**。Quickshell 的 Hyprland 模組也能追蹤「最後一個非 Pod 的視窗」當備援。

| 前景 | 拿得到 | 方法 |
|---|---|---|
| 任何視窗 | class、title、所在螢幕 | `hyprctl activewindow -j` |
| 任何視窗 | 反白的文字 | primary selection：`wl-paste -p`（最實用） |
| 任何視窗 | 剪貼簿 | `wl-paste`；file URI 轉路徑 |
| kitty | cwd、上一個指令的輸出 | `/proc/<pid>` 找 shell 子程序的 cwd；`kitty @ get-text --extent last_cmd_output`（需開 remote control 和 shell integration） |
| yazi | hover / 選取的檔案 | 寫 yazi plugin 發出路徑 |
| Dolphin / Thunar | 選取的檔案 | 較難；Ctrl+C 後讀剪貼簿 |
| 其他 | 畫面內容 | `grim -g` 擷取 → VLM（延後） |

**`pod-summon`（2026-12-07，`summon/`，Rust）**：印出一個 JSON 物件，key 是 recipe 的情境來源名稱：
`window.class`、`window.title`（`hyprctl activewindow -j`）、`window.cwd`（前景視窗的行程底下最近啟動的 shell 的 cwd；kitty 開多個分頁時不保證是正在用的那個）、
`selection.text`／`.file`（`wl-paste --primary`）、`clipboard.text`／`.file`（`text/uri-list` 取第一個存在的檔案，文字是一行的存在路徑時也填 `.file`）。
文字最多 4000 字、每個外部指令最多等 0.4 秒（來源程式沒回應時 wl-paste 會卡住），圖片等二進位內容不讀，任何一步失敗都略過、一律 exit 0。
實測約 35 ms。內容只給本機的 daemon；daemon 只把它放進本地模型的 prompt，`routing.jsonl` 不記情境。
`terminal.last_output`（要 kitty remote control）還沒做。
UI（2026-12-07）：每次進入 active（從 hidden 或待命回來）都重拍一次，附在之後送出的每一句 `query.context`；
`POD_SUMMON` 可以換成別的程式（測試用）。PATH 上沒有 `pod-summon` 時情境是空的，其他照常。
從待命回來也重拍：待命期間使用者可能選了別的檔案。Pod 的 layer-shell 視窗不會改變 Hyprland 的 active window，所以拍到的是底下的程式。

---

## 6. 知識庫與 init / update

### 三類資料
| 類型 | 來源 | 更新 |
|---|---|---|
| 機器事實 | `facts.py`：/proc、/sys、/boot、pacman 資料庫（不叫子行程）；之後再加 lsblk、`hyprctl monitors -j` 等 | 每次提問時重查（事實會變），不存檔 |
| 工具知識 | `pacman -Qi`、whatis/man、tldr-pages（部分 zh_TW）、arch-wiki-lite（離線 Arch Wiki，`pod-dev wiki build`） | 套件變動時 |
| 個人歷史 | Pod 的操作紀錄、問答、pacman.log、shell history | 持續累積 |

### init / update 流程
```
① 收集事實（shell，無 LLM）              → private_data/facts/*.json
② 從本機設定產生 recipe（無 LLM，trust=config）
     hyprctl binds -j（描述取自 bind 上方註解）、.desktop＋MimeType、
     ~/.local/bin 與 alias、systemd --user units、Quickshell IPC
③ 匯入外部知識，只限已安裝的套件（trust=imported）：tldr、navi
④ LLM 增補（背景、插電時）：examples、keywords、中文 title/summary/explain；
     分析 shell history 的常用指令 → 提議新 recipe（需確認）
⑤ 建索引
```
觸發：pacman hook（①③⑤）、dotfiles 變動（②⑤）、每日 timer（④）。
增補結果以內容雜湊快取，來源沒變就不重跑。

`requires` 讓 recipe 跨機器可用：同一個 recipe 庫，各機器依 facts 決定啟用哪些。

最有價值的一點：「怎麼做 X」的答案常常是使用者自己設好的東西（例如截圖快捷鍵），
所以 ② 的優先度很高。

---

## 7. 其他值得做（未排程）

- **主動提醒**：電量、磁碟、失敗的 systemd unit、溫度；**`pacman -Syu` 前檢查 Arch News 是否需要手動介入**
- **看螢幕**：截圖＋VLM，回答「這個錯誤視窗在說什麼」（跟課程的「遙視」相關）
- **遠端存取**：Tailscale＋簡單的 web 或 Telegram 介面，用手機問 Pod 筆電狀態（另一種「遙視」）
- **教學功能**：每條指令逐參數拆解、可調詳細程度；偵測重複提問並提議建 alias；每週學習摘要
- **評估資料集**：量化路由準確率、延遲、隨時間的成本變化（課程報告用）
- **語音輸入**（低優先）：faster-whisper / whisper.cpp ＋ Breeze-ASR-25（台灣華語、中英夾雜）

## 8. 建議的開發順序

1. P0：Quickshell Pod UI ↔ daemon 打通（先用假回應或本地模型），Pod 有幾個狀態動畫
2. P1：機器事實、工具 spec、確認後才執行
3. P2：recipe 庫、兩階段 router、本地模型、學習迴圈
4. P3：主動提醒、看螢幕、評估實驗；語音最後
