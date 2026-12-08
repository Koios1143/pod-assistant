# 無人看管改進的紀錄（loop-log）

2026-12-07 起，在 branch `auto-improve` 上由 Claude 定期挑一件不需要使用者決定的事做完。
每一件在 `feat/<主題>` 上做、驗證後合併回 `auto-improve`。`main` 不動。

驗證（每一件都要過）：`uv run --project daemon pytest`；`pod-dev eval route --judge --accept eval/router-accept.json`
（「加上模型判斷」那一行的總代價）不高於基準；動到 UI 時用測試實例（`POD_SOCKET` ＋ `--fake`）實際操作並截圖。

**基準**：使用者給的基準是 18，但 2026-12-07 開始時量到的是 **27**——加入 `clipboard-image-to-jpg` 之後就是 27
（schema/recipe.md §12「加入 clipboard-image-to-jpg 之後的評估」）。所以以實際量到的值當基準，往 18 降。目前基準：**7**（#28，低於使用者給的 18）。

---

## 待辦（依優先度；✋ ＝ 需要使用者決定，loop 不做）

1. ~~vet 把 `2>&1` 當成「寫入檔案 1」~~（#2 完成）
2. ~~fallback 把「模型沒有網路」說成「這台電腦沒有網路」~~（#3 完成）
2a. ~~（#4 完成）~~ 「我現在有連上網路嗎」：工具模式把 nm-online／nmcli 放進沙箱執行、失敗，回答「查不到」（3/3）。網路類的唯讀查詢應該走 READ_ONLY 的 Ready 形式（`nmcli -t -f STATE general`、`nmcli device status`）或 SANDBOX_BLIND 的處理
2b. ~~（#5 完成）~~ 「Linux 最新的 kernel 版本是多少」：把已安裝的版本說成最新版（3/3）。本機事實和「最新」混在一起；至少要說「這台裝的是…，最新版 Pod 查不到」
2c. ~~（#6 查過，重現不出來，不改程式）~~ 判斷不穩定：「firefox 最新版本是多少」的判斷 prompt 完全相同（472 token），不同的 daemon 實例有時選 none、有時選 `tldr/fc-cache/display-version`。
    先查判斷的 temperature／seed 與 llama.cpp 的平行 slot 是否造成不確定（CLAUDE.md 2「模型很願意選看起來相關的 tldr」）
3. ~~wifi-diagnose 的 not_in_range 問了問題卻沒有選項~~（#7 完成）
4. curated recipe：~~nvidia-dgpu-status（#9 完成）~~、~~top-processes（#16）~~、~~envycontrol（demo 第 3 句，#8 完成）~~、~~hdmi-extend-display（#17）~~（CLAUDE.md 4）；
   每份都要量 eval，例句不放評估原句
4a. ~~原理先說~~（使用者選放進 ▸ 解說，#33）
5. ~~開源準備：安裝步驟~~（#11 docs/install.md）；剩下：路徑仍寫死在 systemd unit 與 llama-swap.yaml（文件已列出要改哪裡）
6. ~~UI 送出 `context`~~（#12 pod-summon、#13 UI）
7. ~~4B 不照拒絕訊息的建議走~~（#14）
7a. ~~battery-status~~（#15）
8. ~~支柱 6 釋放鍵盤焦點~~（#35 away 狀態）
9. ~~plugin 架構~~（#37，預設啟用；下一步 screenshot、chart；錄影 plugin 要再確認 opt-in）
10. ~~完整對話 log~~（#36 Ctrl+L 面板）
11. ~~地堡~~（#38，未經實際的遠端服務測試）
12. ~~外觀可替換~~（#34 ui/skins）
13. ~~✋~~（#228 依使用者的評量標準處理：curated 的長腳本放進 ▸ 解說）recipe 的提案顯示整段 shell（clipboard-* 兩份都有幾百字的指令）；改成先顯示 summary、▸ 解說 才看完整指令 → 使用者可見行為，寫提案
14. ✋ §13 增補是否進 router、全部跑完（schema/recipe.md「待決定」）
14a. 評估資料裡還沒寫、唯讀、常問的 recipe：~~disk-usage（#18）~~、~~systemd-failed-units（#19）~~、~~fact/gpu（#20）~~、~~port-owner（#21）~~、~~ufw-status（#22）~~、~~pacman-installed-check（#23）~~
14d. ~~（P8）~~ `fused_t_min` 30 → 28.5（#33，使用者確認）；之後仍要每次跑 eval。14c 的 wifi-show-password 可以再試
14b. （P7，使用者接受「先不做」：累積真實 routing.jsonl 後再數）Direct 但必填的 string slot 沒填到時一律 ask（「有沒有裝 cowsay」要兩輪）。§12 量過「交給模型抽 slot」、當時不採用；常見的「有沒有裝 X」「X 是哪個版本」值得重量 → 提案
14c. wifi-show-password：#29 試了三版都讓代價變差（7 → 14／14／12），不合併。原因：加了含「wifi／網路」的文件改變 FTS 的 IDF，r006 的 wifi-diagnose 掉到 T_abs 30 以下（29.6）；
    判斷對「wifi」選了它、對「WiFi 密碼是多少」反而選 none。r008 現在由 tldr 的 nmcli 頁（標記二接受）答對，不急。要再試得先處理門檻對語料變動太敏感的問題
15. ✋ r003（追問）、r040（soffice 是否收進標記二）→ 動到 eval 標記
18. ✋ （#149）這台繁體中文的預設無襯線字型是 Symbols Nerd Font（不是中文字型），襯線、等寬是 Noto CJK 的 KR 版（部分漢字是韓國字形）。
    要不要在 ~/.config/fontconfig/fonts.conf 把 sans-serif／serif／monospace 的繁中優先改成 Noto Sans／Serif／Sans Mono CJK TC？（repo 外的設定，Pod 不改）
17. ~~✋~~ （#204 已處理：使用者授權門檻可自行調整，fused_t_min 改 27）（#146）r006「csie 的網路一直斷」的 FTS 分數 28.58，只比 `fused_t_min` 28.5 高 0.08：加任何 recipe（BM25 的文件數變了）它就掉到門檻下、階段一 NoMatch——
    #135、#145 的 network-speed-diagnose、可能還有 #29、#138 都是這樣失敗的。#32 量過 `fused_t_min` 27–30 代價都是 7（25 以下 10），
    建議改成 27：代價不變、r006 多 1.5 分的餘裕，network-speed-diagnose（r007）就能加進來。門檻是使用者確認過的（P8），所以等使用者決定。
16. ✋ （#121）這台關了螢幕之後按鍵不會亮回來（`misc.key_press_enables_dpms`、`mouse_move_enables_dpms` 都是 false、沒有 hypridle）。
    要不要寫進 hyprland.lua 的 misc？Pod 的 display/screen-off 只在執行時暫時打開（到重新載入設定為止）；Pod 不改 repo 外的設定
19. ✋ （#195，使用者 2026-12-08 提）待命目前只有 `ipc call pod dock`，沒有按鍵或滑鼠操作：要不要綁一個快捷鍵（hyprland.lua 在 repo 外，Pod 不改）、或點 Pod 本身切待命？
20. ~~✋~~ （#221 用使用者的評量標準採用 A）（#195，使用者 2026-12-08 提）對話框與 Ctrl+L 的完整 log 不夠美觀。#196 做了對話框的版本：`experiments/ui-variants/compare.png`（目前／A／B）。
    A＝原配色，前綴改成標題列（小方塊＋「報告」）、選項橫排在右下；B＝NieR 米色底、深色字、標題列反白、選中的選項整個反白。
    （C＝沒有框的字幕式，在終端機、編輯器前面讀不到字，淘汰。）等使用者挑一個（或說哪裡要改），再一起改 Ctrl+L 的 log 框。
21. ✋ （#195，使用者 2026-12-08 問）文不對題是不是模型太弱、要不要試 MoE：見 #195 的分析；要試的話需要下載新模型（磁碟 31 GB 剩、VRAM 6 GB 上限）。

---

## 等使用者決定

**2026-12-07 使用者回覆了 P1–P8**（docs/proposals.md 開頭），#33–#38 照著做完。下面的 P1 是當時的提案原文。

P2–P7 在 docs/proposals.md（釋放鍵盤、plugin 架構、對話 log、外觀、地堡、Direct 的 string slot）。

### P1 原理先說還是放進 ▸ 解說（2026-12-07，#10）

**現況**：command 與 playbook 一開始就把 `explain.concept` 整段當 report 說出來（`brain._command`、`_handle` 的 playbook 分支），
read 的指令接著自動執行，所以使用者要先按幾次 Enter 讀完原理才看到結果。例：「現在獨顯有在跑嗎」先四行 RTD3 原理，才是「獨顯：醒著」與程式清單。
answer 不會這樣（原理只在 ▸ 解說）。

**衝突**：design.md §4.5（2026-10-19 使用者實測後決定）「預設精簡，脈絡放 ▸ 解說」；但 docs/demo.md 第 2 步刻意展示先說原理
（「報告：PNG 是無損壓縮……JPEG 是有損壓縮……」），schema/recipe.md §7 的自動組合也是「concept → 指令 → 結果」。

**提案**（選一個）：
- A. 一律照 §4.5：concept 不先說；需要確認的提案保留 ▸ 解說（裡面第一段是 concept），自動執行的 read 在結果後面加 ▸ 解說 ▸ 了解。demo 第 2 步改成按 ▸ 解說 展示原理
- B. 只有自動執行的 read 照 §4.5（結果先出來），需要確認的提案維持先說原理（使用者決定要不要執行前，先知道它在做什麼）
- C. recipe 加一個欄位決定（例如 `explain.upfront = true`）——這是 recipe 規格變更
建議 B：改動最小、demo 不用改，又解決「查狀態要先讀原理」。

---

## 2026-12-08 的摘要（#66–#109，使用情境 loop）

**數字**：eval 代價維持 **7**（每輪都量；#107 起 `--max-cost 7` 擋 commit）；pytest 1261 → 1436；
`experiments/ux` 裡有預期 recipe 的情境 69＋10 句，`eval route --judge --rules` 全對。

**新能力**（例句都在 dry-run 驗證過，「你會做什麼」會列出來，#105）
- 提醒：「十分鐘後提醒我關火」「明天早上 8 點提醒我開會」、「有哪些提醒」「取消開會的提醒」（systemd-run 使用者 timer，#66–#67）
- 立即回答：現在幾點／今天幾號（#66）、「123 乘以 456」（#98）、「100 公里是幾英里」「攝氏 30 度是華氏幾度」（#99）
- 查狀態：亮度、音量、開機多久、藍牙、現在在播什麼、家目錄哪個資料夾最大、自動啟動的程式、可以更新的套件、「node 版本」（#70–#108）
- 做事：亮度／音量調到 N（含中文數字）、游標大小、換桌布、打開瀏覽器、顯示 WiFi 密碼（先確認）（#68–#106）
- 診斷：藍牙連不上（#77）；規則都沒命中時由本地模型讀收集到的資料（interpret，#78）；指令失敗時由本地模型解讀錯誤訊息（#79）

**行為改變**
- 不再編：閒聊說「已進入低功耗模式」「已偵測到語音」會重問（#82–#83）；「沙箱看不到」不再說成「沒有」（#72）；不把機器狀態反問使用者（#74）
- 不再吃掉問題：等參數時的問句會當成新的要求（#97）；沒說地點時 Pod 自己問、回答併回原句（#69）
- 指令：有 `/path/to`、`username` 這類佔位的只能複製（#101）；匯入的作法說明改白話、X11 工具在 Wayland 上會警告（#80）；提醒的提案不放一長串指令（#93）
- 答完不再補「若需…」的推銷與反問（#100）；台灣用語補了一批（包管理器、進程、網絡卡、遊標、早上好…，#73、#83、#85）
- 常見說法走規則層（電腦好卡、筆電很燙、清一下垃圾、系統要更新嗎、聲音開到 N、誰在用 8080 port、X 版本…，`rules.py`）

**開發工具**：dry-run 的路由與工具軌跡印到 stderr（#72）；`eval route --rules`（#102）、eval 自動補向量與 `--max-cost`（#107）；
`pod-dev import` 用 daemon 的 PATH（#81）；測試擋同名常數（#101）、擋 help 裡沒驗證的例句（#109）。

**出過的錯**（都已修正、記在各輪）：#77、#106 把 eval 變差的版本 push 了（指令串沒擋、新 recipe 沒向量）；#80 用終端機的 PATH 蓋掉 private_data 的 tldr；
#97、#101 新常數和既有的同名、把舊的蓋掉。

**等使用者決定**
1. 要不要裝 pacman-contrib（`sudo pacman -S pacman-contrib`）：「系統要更新嗎」就能用 checkupdates 查最新的（#103）
2. 閒聊的人設口吻：4B 常說「系統記錄你將離開」這類機械台詞、每句都用反問結尾（#82–#83，要先量再改提示）
3. ~~「今天要考試」被分類成任務（#84）~~：#111 用分類後的生活詞檢查解決（沒動提示、沒動標記）
4. 在測試實例上送 Enter 的 wtype 被權限擋下（#93）：要的話在設定裡允許，UI 測試就能翻頁
5. 錄影 plugin 要不要 opt-in（之前就在等）

**注意**：CLAUDE.md 的「目前狀態」還停在 interpret 沒實作等描述（CLAUDE.md 不上傳，loop 沒改它）；`qs -c nierbar` 仍佔 26–35% CPU（#71）。

---

## 2026-12-07 結束時的摘要（#1–#32）

**數字**：eval 代價（加上模型判斷）27 → **7**（使用者給的基準 18）；pytest 1142 → 1184；新增 curated recipe 21 份；daemon 的改動都有測試。

**做了的**
- recipe：clipboard-save-image、gpu/dgpu-off（demo 第 3 句）、nvidia-dgpu-status、battery-status、top-processes、hdmi-extend-display、disk-usage、
  systemd-failed-units、fact/gpu、port-owner、ufw-status、pacman-installed-check、office-to-pdf、image-resize、pacman-upgrade（sudo 只顯示）、ytdlp-audio
- daemon：vet 不再把 `2>&1`／`/dev/null` 當寫入；「Pod 查不到」不再說成「這台沒有網路」（7/24 → 1/24）；「最新版」不說成已安裝的版本（3/9 → 8/9）；
  工具模式網路狀態查得到（7/18 → 15/18，nmcli 縮寫、拒絕訊息指向白名單用法、Wi-Fi 掃描列表附註）；被拒絕後提醒一次再查（有線網路 1/3 → 3/3）；
  wifi-diagnose 的 not_in_range 直接列出掃描結果
- 情境：`summon/`（Rust 的 pod-summon）＋ UI 每次叫出時附上 `query.context`（測試實例截圖驗證過）
- 文件：docs/install.md（開源安裝步驟）、docs/proposals.md（P1–P8）、experiments/ 底下的量測腳本

**等使用者決定**（依影響排序）
1. P2 送出後釋放鍵盤（支柱 6）——建議等超過 1.5 秒才自動待命
2. P8 `fused_t_min` 30 → 28.5（在平台邊緣，加 recipe 很容易掉出去）——決定之前再加 recipe 容易像 #29 失敗
3. P3 plugin 架構（支柱 3）、P4 對話 log 視窗（支柱 8）、P5 外觀（支柱 2）、P6 地堡（支柱 1）
4. P1 原理先說還是放進 ▸ 解說；P7 Direct 時抽 string slot（量過只影響 1 句，建議先不做）
5. 評估標記：r003（追問）、r011／r012（要情境路 `match.context`）、r010（hyprland 匯入的截圖 recipe 沒有中文說法）

**注意**
- 使用者的 UI 要重新啟動才會送出情境（`pod-summon` 已裝到 ~/.cargo/bin）
- loop 期間測試實例在使用者看影片時出現過幾秒（#13），之後的 UI 測試要挑使用者不在用電腦的時候
- `qs -c nierbar` 閒置約 30% CPU（不在這個 repo，給使用者參考）

---

## 紀錄

### 2026-12-07 起：使用情境 loop（#39 之後）

使用者的新指示：每一輪假想使用情境，挑整體 UX 的刺（模型的回覆、呈現方式、畫面排版），不用等使用者意見，
只要不破壞支柱、遵守資源與桌面安全的限制。每輪的情境句子放 `experiments/ux/*.jsonl`（不是評估基準）。

### 2026-12-09 #328 模型也能畫圖表；拿掉預先做好的說明短片

- 使用者：圖表也讓模型能輸出，匯率、股價、天氣的固定功能保留；預先做好的說明短片不需要。
- **做了什麼**：資訊卡加 `chart`（bar／line，最多三組，`PodVisual.qml` 畫：整數級距的格線、單位、圖例、少量長條標數值）；
  `agent.grounded_card`：圖表與表格的數字要在模型看過的資料裡出現；刪除 `plugins/explain-clips` 與 `wants_clip`；help 的說法改成「會自己附資訊卡」。
- **驗證**：pytest 全過；eval 代價 7；測試實例上長條與折線圖截圖正常；測試 daemon：「六都人口」原本附了數字編造的表格，現在不附；
  「2024 前五大手機品牌市佔率」附了表格（數字來自搜尋）；「日幣匯率走勢」仍是原本的 plugin 圖表（1.2 秒）。
- **下一步**：第二層（較強的模型寫 manim／HTML，沙箱算）；卡片裡的大陸用語（「包管理」「內核」）。

### 2026-12-09 #327 模型自己決定要不要附資訊卡（第一層）

- 使用者：讓模型自己判斷要不要用 manim、卡片、圖片幫助理解，不要只靠句型觸發特定 script。決定兩層、沙箱裡的繪圖程式不用確認（design.md「模型選擇的呈現方式」）。
- **實驗**：4B 寫 manim，8/8 跑得動但看不懂（版面重疊）；所以第一層是模型填結構、Pod 排版。
- **做了什麼**：`protocol.VisualFigure`（六種）、`fallback.CARD_ASK`／`card_schema`／`parse_card`、agent 的最後一步同時送出卡片的請求、
  brain 開 `visual` 面板、`PodVisual.qml`（六種排版；卡片高度隨內容）。測試的 Script 認得 card 請求。
- **驗證**：pytest 全過；測試 daemon：TCP→sequence、堆疊佇列→compare、DNS／開機→steps、rebase→compare，電池／tar／閒聊沒有附，時間不變；
  測試實例上六種卡片都截圖看過（排版正常，短內容不留大片空白）。
- **下一步**：第二層（thinking／地堡寫 manim、HTML，沙箱算）；把圖表、天氣、說明短片也變成模型可選的材料；sequence 的訊息太長時兩行截斷。

### 2026-12-09 #326 容量單位換算

- **問題**（#325 看到）：「1TB 等於幾 GB」交給模型，11.2 秒，答 1 TB = 1024 GB（那是 TiB／GiB）。
- **做了什麼**：計算機的單位換算加 B、KB／MB／GB／TB／PB（1000 進位）與 KiB／MiB／GiB／TiB／PiB（1024 進位），大小寫都認；
  兩邊都是 1000 進位時補一句系統常顯示 1024 進位的換算（1 TB ≈ 931.3 GiB）。結果剛好是有限小數時寫「=」。
- **驗證**：pytest 全過；測試 daemon 0.0 秒回答。

### 2026-12-09 #325 「麥克風沒聲音」

- 情境（00:33–00:36）：麥克風沒聲音、資料夾壓成 zip、拼音輸入法怎麼切換、nvim 怎麼存檔離開、這台是什麼型號、1TB 等於幾 GB。
- **問題**：「麥克風沒聲音」沒配到 audio/mic-status，模型 5.1 秒、沒查就說「可能是靜音」。「1TB 等於幾 GB」11.2 秒，說 1 TB = 1024 GB（那是 TiB／GiB）。
- **做了什麼**：mic-status 加例句（麥克風沒聲音、收不到聲音）；麥克風開著時多一句下一步（看會議程式選的麥克風、程式自己的靜音）。
- **驗證**：eval 代價 7；測試 daemon：兩句 0.1 秒到 mic-status，「喇叭沒聲音」仍到 audio-output-diagnose。
- **下一步**：容量單位換算（TB／GB／TiB）交給計算機，不要交給模型；audio-output-diagnose 對「喇叭沒聲音」的判斷說「沒偵測到耳機：插緊一點」，對喇叭的問題不對題。

### 2026-12-09 #324 閒聊不編使用者的作息、身體紀錄

- 情境（00:29–00:33）：最近更新了哪些套件、開機要多久、怎麼把螢幕錄下來、找上週下載的 pdf、1 美金多少台幣（都很好，0.0–1.2 秒）、你覺得我該睡了嗎。
- **問題**：「你覺得我該睡了嗎」→「系統紀錄你昨晚 23:47 睡了，今天 08:12 憑床……腦波分析顯示你昨晚有 3 段深度睡眠」——Pod 沒有任何使用者的資料，全是編的。
- **做了什麼**：`CHAT_CLAIM` 多認「紀錄／監測／分析……你」、腦波、深度睡眠、睡眠時間、心跳、心率、血壓、步數；全段都是這種時照原本的機制重問一次，附註多寫「也沒有使用者的任何紀錄」。
  試過把「該睡」算成跟時間有關（附上現在時間）：回答變成只剩一句反問（報時的子句被 without_chat_clock 拿掉），不採用。
- **驗證**：pytest 全過；測試 daemon 問三次都沒有編紀錄（「你的眼睛還在亮，但心應該早就累了。是想睡，還是只是想讓自己停一下？」）。

### 2026-12-09 #323 計時器與番茄鐘

- 情境（00:26–00:28）：幫我設一個 25 分鐘的番茄鐘、倒數三分鐘、番茄鐘是什麼。
- **問題**（#322 看到）：提醒的規則層只認「提醒我／叫我」，「番茄鐘」「計時」交給模型寫 `sleep 25m && notify-send`（5.7 秒，要確認警告）。
- **做了什麼**：`reminders.parse_timer`：「N 分鐘的番茄鐘／計時器／倒數」「計時／倒數 N 分鐘」，「開番茄鐘」沒說多久時 25 分鐘；問「是什麼、怎麼用、取消」不算。走原本的提醒（systemd-run timer、需確認）。
- **驗證**：pytest 全過；測試 daemon：番茄鐘、倒數三分鐘都 0.0 秒提案（選取消）；「番茄鐘是什麼」照舊交給模型。

### 2026-12-09 #322 tldr 的 git 子指令頁要這台真的有

- 情境（00:22–00:24）：git 怎麼取消上一個 commit、我的 IP、記憶體、docker 有在跑嗎、25 分鐘的番茄鐘、好累喔。
- **問題**：「git 怎麼取消上一個 commit」Direct 到 tldr 的 git-undo，提案 `git undo`——那是 git-extras 的子指令，這台沒有。
  匯入只看範例的第一個字（git）有沒有裝，git-extras、git-annex、git-flow…的頁全都進來了。
- **做了什麼**：`importers/tldr.page_command`：git 的子指令頁要在 `git --list-cmds=main,others,alias` 裡；重跑 `pod-dev import tldr`（git 頁 199 → 117，共 8980 份）。
- **驗證**：pytest 全過；eval 代價 7；「取消上一個 commit」改由模型答 `git reset --soft HEAD~1`（對，但 12.9 秒）。
- **下一步**：「25 分鐘的番茄鐘」交給模型（sleep 25m && notify-send，5.7 秒）——提醒的規則層沒認得「番茄鐘」。

### 2026-12-09 #321 下載資料夾最新的圖片轉檔

- 情境（00:19–00:21）：把下載資料夾裡最新的圖片轉成 jpg、剛下載的圖片轉成 png、把這個轉成 jpg（剪貼簿）、把剪貼簿的圖片存成檔案。
- **問題**（#320 看到）：模型的指令 find 的 -o 沒加括號、輸出成 x.png.jpg、用 ImageMagick 6 的 convert，9.6 秒。
- **做了什麼**：`convert/latest-download-image`（enum jpg／png／webp，預設 jpg；下載資料夾第一層最新的一張；同名不覆蓋，加 -1；透明鋪白；GIF 取第一格；已經是那個格式就照說）。
- **驗證**：pytest 全過；eval 代價 7；在假的 HOME 實際跑過（最新的已是 jpg 時照說、轉 webp 時讀到壞檔照實失敗）；測試 daemon 四句都到對的 recipe（選取消）。

### 2026-12-09 #320 電池為什麼掉很快；TLP 被說成沒開

- 情境（00:14–00:18，測試 daemon dry-run）：今天有什麼新聞（5.9 秒，比上一輪快）、科技新聞、你是誰、你可以幫我做什麼、音量調到 30、開 firefox、
  把下載資料夾最新的圖片轉成 jpg、為什麼我的筆電電池掉很快。
- **問題**：電池那句交給模型：說「沒有啟動任何電源管理服務（如 TLP）」——TLP 是 oneshot 服務，沒有行程，facts 只看行程所以漏掉；建議安裝電源管理套件；也沒看獨顯（這時獨顯正醒著）。
- **做了什麼**：facts 以 `/run/tlp/` 認 TLP；新 recipe `power/battery-drain`（唯讀）：拔電時的耗電 W、獨顯 runtime_status 與開著它的程式（fuser，不叫醒）、
  亮度、電源管理、這半秒最吃 CPU 的三個程式。
- **驗證**：pytest 全過；eval 代價 7；測試 daemon：兩句耗電都 0.3 秒到 recipe；「這台有開電源管理嗎」答 TLP。`experiments/ux/heat.jsonl` h07–h08。
- **下一步**：「把下載資料夾最新的圖片轉成 jpg」模型的 find 沒加括號（-o 的優先順序錯）、輸出成 x.png.jpg、用 IM6 的 convert，9.6 秒——該有 recipe。

### 2026-12-09 #319 推薦作品要是真的；「瞭」

- 情境（00:10–00:14，測試 daemon dry-run）：藍牙耳機連不上、今天有什麼新聞、python 的 venv 怎麼用、東京現在幾點、硬碟還剩多少、推薦我一首歌。
- **問題**：「推薦我一首歌」算閒聊，4B 編出「《Lullaby》- 田中芳樹（日語搖滾）」——田中芳樹是小說家（誠實）。「推薦一本書」的回答有「探討瞭如何」：s2twp 把部分「了」換成「瞭」。
- **做了什麼**：推薦作品（歌、電影、書、動畫、劇、遊戲……）的句子分類成 chat 也改走 knowledge（查網路）；`taiwan_text` 把瞭解、明瞭、瞭望、瞭然、瞭若之外的「瞭」換回「了」。
- **驗證**：pytest 全過；eval 代價 7；測試 daemon：歌（方大同《愛愛愛》）、電影、書（《被討厭的勇氣》《原子習慣》）都是查到的真實作品，6–8 秒。`experiments/ux/recommend.jsonl`。
- 其他：新聞 11.4 秒偏慢；藍牙、硬碟、東京時間都很好（0.0–0.7 秒）。

### 2026-12-09 #318 調整螢幕縮放

- 情境（00:07–00:10，測試 daemon dry-run）：hyprland 怎麼設定螢幕縮放、螢幕縮放改成 1.25、螢幕縮放是多少。
- **問題**：沒有改縮放的 recipe，「怎麼設定」被 display/monitors 接走，只回了「縮放 1」。
- **做了什麼**：`display/monitor-scale-set`（enum 1／1.25／1.5／1.6／2；`hyprctl eval` 呼叫 hl.monitor——0.56 的設定是 Lua，舊的 `hyprctl keyword monitor` 不適用；
  write、需確認；之後說怎麼寫進 hyprland.lua）。`hyprctl eval` 先用無害的 Lua 確認過能用、錯誤時回非 0。
  enum 的抽取改成「包含在另一個也提到的選項裡的不算」（「改成 1.25」原本同時算到 1 和 1.25，不猜、又問一次）。
- **驗證**：pytest 全過；eval 代價 7（第一版 summary 較長時 r006 的 FTS 從 27.1 掉到 27.0、變成 NoMatch，代價 9——r006 仍在門檻邊緣，見 #31）。
  測試 daemon：三句都到對的 recipe，「改成 1.25」直接提案（選了取消，沒有改到使用者的螢幕）。`experiments/ux/display.jsonl`。

### 2026-12-09 #317 天氣：問某一天由 Pod 直接回答；午夜後卡片消失

- 情境（00:01–00:04，測試 daemon dry-run）：今晚會冷嗎、明天會下雨嗎、明天早上要帶傘嗎、後天幾度、今天天氣、未來一週天氣。
- **問題**：「今晚會冷嗎」不算天氣問題，web_search 11 秒；「明天會下雨嗎」4B 7 秒、自相矛盾。測試時剛過午夜，wttr.in 第一天還是昨天，
  加上 Open-Meteo 變成 8 天，WeatherFigure 最多 7 天 → 卡片整張不見、一週與單日的程式回答也失效。
- **做了什麼**：天氣資料多了各時段（`WeatherPeriod`：天氣、溫度、體感、降雨）；`agent.day_say`；天氣句型多收「今晚／明天……冷熱涼」；比今天早的日子丟掉、最多七天。
- **驗證**：pytest 全過；eval 代價 7；六句都由程式回答，約 1.8 秒（原本 7–11 秒）。`experiments/ux/heat.jsonl` h04–h06。
- **下一步**：「hyprland 怎麼設定螢幕縮放」只回了目前的縮放（monitor-status），沒說怎麼改（設定檔是 hyprland.lua）。

### 2026-12-08 #316 Pod UI 閒置時吃 CPU

- #315 看到：CPU 79°C、風扇 6000 RPM 時最吃 CPU 的是 Pod UI。測試實例量：收起來 0%，叫出或待命、什麼都沒做時 58–64%；2D 佔位圖 11%。
- **原因**：clip 用 FrameAnimation 每個 vsync（165 Hz）更新，3D 每個影格約 1.2% 核心；MSAA 關掉、View3D 縮小、Inline 模式都沒差（34–39%）。
- **做了什麼**：計時器驅動，一次性動作 60、閒置 30、docked／away 12 fps。
- **驗證**：叫出 35%、待命 15%、收起來 0%（原本 64／59／0）；測試實例截圖 3D 正常。pytest 全過。
- **下一步**：每個影格的成本本身（模型面數、材質）要在 Blender 那邊看；請使用者看 30 fps 的閒置動作順不順。

### 2026-12-08 #315 「筆電現在多熱」（loop 恢復）

- 情境（23:09–23:13，測試 daemon dry-run）：明天會下雨嗎、今晚會冷嗎、筆電現在多熱、hyprland 怎麼設定螢幕縮放、最近有什麼好看的動畫。
- **問題**：「筆電現在多熱」交給模型，溫度全是編的；數字過濾拿掉編的子句後只剩「屬於正常範圍，未見偏熱；略偏熱但未達警戒值；正常」。
  temperatures recipe 明明有「電腦現在多燙」卻沒被召回。另外試加例句「筆電好燙」時它和 top-processes 重複，temperatures 整份沒被載入（9927 份）——重複例句會讓 recipe 消失，要小心。
- **做了什麼**：temperatures 加例句「筆電現在多熱」；規則層的溫度句型多收「多熱」「會不會太熱」「是不是太熱」；
  `drop_ungrounded_numbers`：一段裡編了兩個以上的數字、或一半以上的子句被拿掉時整段不留，改說沒查到。
- **驗證**：pytest 全過；eval 代價 7；測試 daemon：「筆電現在多熱」0.2 秒列出 CPU、獨顯、NVMe、記憶體、風扇。`experiments/ux/heat.jsonl`。
- **看到的另一件**：CPU 79°C、風扇 6000 RPM 時，最吃 CPU 的是使用者的 Pod UI（qs，67%），而它是 hidden——下一輪查。
- 其他待改：「今晚會冷嗎」沒走天氣（「會冷嗎」不在天氣句型）、時段沒有溫度；「明天會下雨嗎」7.6 秒且「55%……降雨機率較低」自相矛盾。

### 2026-12-08 #314 焦點（第二版）、卡片看完就收、Ctrl+H

- 使用者：#313 之後快速移到 Pod 或卡片上仍會失焦（從對話框或從外面都是）；卡片在按下最後的「了解」後不必留著，但紀錄裡要能叫回來；Ctrl+H 比 Ctrl+L 更像 history。
- **原因**：讀 Hyprland 0.56 的 `InputManager::mouseMoveUnified`：游標在不收鍵盤（NONE）的圖層上時焦點不動，經過視窗時才換。
  #313 的做法（游標到 Pod 上就重新 map 對話框）在使用者的桌面上和 Hyprland 互搶，使用者的 Pod log 有約每 250 ms 一次的 textinput 警告。
- **做了什麼**：active／away 時 Pod 的視窗與卡片改成 OnDemand，游標到上面就拿鍵盤；`KeySink.qml`（隱形 TextInput）把按鍵、輸入法送出的字、組字轉給對話框；
  拿掉 #313 的重新 map。卡片在讀完最後一段或選「了解」時關掉，紀錄裡多一行「▸ 再看一次」（點了放在紀錄左邊）。Ctrl+L → Ctrl+H（UI、文件、recipe 的說明）。
- **驗證**：測試實例：對話框 → 空隙 0.05 秒 → Pod／卡片：active、有鍵盤；away 時移到 Pod：active；游標在 Pod 上用 wtype 打字，注音進了輸入框；
  「今天天氣」讀完三段後卡片關掉，紀錄的連結重新打開、放在紀錄旁邊（截圖）。docked 時不收鍵盤（mode 條件）。
- **需要使用者確認**：真的滑鼠移動（我只能用 `hl.dsp.cursor.move` 模擬）。

### 2026-12-08 #313 游標在 Pod 或卡片上也算在 Pod 這邊

- 使用者：滑鼠離開對話框就失去焦點，但游標在 Pod 3D 模型、Pod 叫出的卡片上時也應該算 focus 在 Pod。
- **原因**（測試實例＋`hl.dsp.cursor.move` 重現）：Hyprland 的 follow_mouse = 1。直接把游標移到 Pod 或卡片上不會失去鍵盤；
  但對話框和 Pod、卡片之間有 15–25 px 的空隙，游標經過時底下的視窗拿走鍵盤，到了 Pod 或卡片上（不收鍵盤的圖層）也拿不回來 → away。
- **做了什麼**：blur 等 250 ms；游標到 Pod 或任何卡片（`PodPanel.hovered`）上時，鍵盤交回對話框（和點 Pod 一樣：away → summon，active → takeKeyboard）。
  只在 active／away 時；待命（docked）在角落的 Pod 被游標經過不會搶鍵盤。
- **驗證**：測試實例：對話框 → 空隙（0.05 秒）→ Pod：active、有鍵盤；→ 卡片：active、有鍵盤；在空隙停 1 秒 → away；away 時移到 Pod 或卡片 → active；
  docked 的 Pod 上 → 仍是 docked、不拿鍵盤。（使用者的 Pod 同時開著，兩個實例的位置重疊；量的是測試實例的狀態。）
- **下一步**：交回鍵盤時對話框會重新 map 一次（和點 Pod 回來一樣），請使用者看看有沒有閃。

### 2026-12-08 #312 天氣：寫出目前位置是哪裡；一週預報

- 使用者：用目前位置時要寫出是哪裡；「未來一週天氣」被回答「需指定城市」。
- **原因**：地點的 pattern 把「未來一週」當成地名（「新竹星期六」也整段當地名，對到別的地方，9–14°C）；wttr.in 也只有三天。
- **做了什麼**：時間詞不算地名；座標用 Nominatim 反查中文地名（「某市某區附近」），回答一定提到；第四到第七天用 Open-Meteo，卡片變七欄；
  一週、週末、星期幾、下週的問題由 Pod 用卡片資料直接說（4B 把週四到週日說成週末、把 13 日說成下週）。
- **驗證**：pytest 全過；測試 daemon：「未來一週天氣」「這週末會下雨嗎」「新竹星期六天氣」「下週天氣如何」都由程式回答且日子正確（約 1.8 秒，原本 6–7 秒）；
  `@here` 手動跑過（地名沒有寫進 commit）；測試實例上七欄卡片截圖正常。Open-Meteo 遇過一次失敗，加了重試一次。
- **下一步**：模型回答的時段問題（「明天會下雨嗎」）仍偏長。

### 2026-12-08 #311 天氣：沒設定時用目前位置；天氣卡片（圖示排版）

- 使用者：沒有設定 config 時預設抓目前位置；天氣也要有用圖示排版的面板。
- **做了什麼**：plugin manifest 多了 `auto_value`（沒說、也沒設定時的值），天氣是 `@here`（wttr.in 依 IP 判斷）；地名只有英文小地名，
  卡片標「目前位置」、附註放原文。新的面板種類 `weather`（`protocol.WeatherFigure`），UI 的 `PodWeather.qml`＋`WeatherIcon.qml`（Canvas 線條圖示，8 種）。
- **驗證**：pytest 全過（新增 auto_value、WeatherFigure 解析、天氣代碼對應的測試）；測試實例「今天天氣」截圖：卡片的現在、三天、圖示都正常；
  雨傘 emoji 顯示成彩色，改成文字「降雨」。地名沒有寫進 commit。
- **下一步**：等使用者看實際的卡片；沒設定 city 的情況只在測試裡跑過（使用者的設定有 city）。

### 2026-12-08 #310 s2twp 一律轉換的詞：對象、文件、支持

- 接 #309，掃了一批日常詞經過 to_taiwan 的結果：「交往對象」→交往物件、「研究對象」→研究物件、「說明文件」→說明檔案、「正式文件」→正式檔案、「我支持你」→我支援你。
  程式的用法（物件導向、開啟檔案）是對的。
- 做了：enrich._TAIWAN 把人（交往／研究／調查／服務／約會／聊天…對象）、文書（說明／正式／技術／官方／參考／設計／規格／API…文件）、
  情感上的支持（我支持你、支持你的決定）換回來。
- 驗證：pytest（新增一個）、eval（關卡）。

### 2026-12-08 #309 「循環」只有程式裡才是「迴圈」

- #299 記下的「按 i 迴圈進入插入模式」：s2twp 把每個「循環」都換成程式用語「迴圈」，惡性循環、血液循環、循環播放、循環經濟也一起變成迴圈。
- 做了：enrich._TAIWAN 把常見的一般用法換回（惡性／良性／血液／水／生命循環、循環播放／利用／使用／經濟／系統／往復／進入、單曲循環）；for 迴圈、無限迴圈這種程式的保留。
- 驗證：pytest（新增一個）、eval（關卡）。

### 2026-12-08 #308 會叫醒獨顯的匯入指令先說一聲

- 接 #307：匯入的 tldr recipe 裡有 nvidia-smi、lspci 這類指令，執行就把休眠中的獨顯叫醒（耗電），提案時沒提。
- 做了：brain.WAKES_DGPU（nvidia-smi、lspci、nvtop、nvidia-settings、nvidia-debugdump）；imported／draft 的提案加一段「會叫醒休眠中的獨顯；只想知道型號，說『GPU 資訊』就好」（和 X11 工具的警告同一個位置）。
- 驗證：測試 daemon 上「nvidia-smi 顯示所有 GPU 資訊」的提案帶這段；pytest、eval（關卡）。

### 2026-12-08 #307 「GPU 資訊」走不叫醒獨顯的 fact/gpu

- 來源：使用者 22:19 實際問「GPU 資訊」→ 直接採用 tldr 的 `nvidia-smi --query`（使用者按了執行）：會叫醒休眠中的獨顯、輸出幾百行原始資料。
- 做了：fact/gpu（列型號、PCI 位址、驅動，讀 sysfs、不叫醒獨顯）加例句「GPU 資訊」「顯卡資訊」；index build。
- 驗證：三句（GPU 資訊、顯卡資訊、我的顯卡是什麼）都直接到 fact/gpu；pytest、eval 7、ux 0（加三句）。

### 2026-12-08 #306 有中文的公式也用 TeX 的樣子

- #304 之後，只有 \text{中文} 的式子還是無襯線的 Plex（Computer Modern 沒有中文），和其他式子不一致。
- 做了：這類式子改用 custom fontset：\text 的字用襯線的 Noto Serif CJK TC（這台已有），變數與符號用 Computer Modern（cmmi10、cmb10、fallback cm）；沒有 Noto Serif CJK TC 時才退回 Plex。快取換版本 v8。
- 驗證：「\text{速度} = \frac{d}{t}」畫出來是明體＋CM 斜體（scratchpad cjk-final.png）；pytest、eval（關卡）。

### 2026-12-08 #305 對話紀錄裡的公式照字級縮小

- 使用者 22:07 又測了「KL Divergence 的定義是什麼」（6.4 秒）。截圖 Ctrl+L：公式圖照對話框 20 px 的字畫，對話紀錄的字是 16 px，n、n − 1 顯得大、位置偏高。
- 做了：`Segment.math_h`（每張圖的高度，讀 PNG 的 IHDR）；shell 的 withMath 在對話紀錄用 height = 原高 × 0.8（16/20），對話框照原尺寸。
- 截圖（quiet.sh 通過才開）：rubric/cm-log.png（前）、cm-log2.png（後）。
- 驗證：pytest（新增一個）、eval（關卡）。

### 2026-12-08 #304 公式改用 Computer Modern（像 HackMD／KaTeX）

- 使用者 22:13：「我還是覺得數學符號的 Render 不太好看，感覺是太過圓滑了。例如我覺得 HackMD 的數學式 render 就很好看」。
- HackMD 用 KaTeX，字型是 TeX 的 Computer Modern。mathtext 內建同一套（fontset cm），不用另外下載；\text{中文} 的式子才用 #296 的 Plex（CM 沒有中文）。
  CM 的字身比 Plex 小（截圖：行內的 π、r 偏小）→ 行內 22 px、單獨一行 24 px；顏色、透明底、基線對齊不變。快取換版本 v7。
- 截圖（quiet.sh 通過才開）：「圓面積怎麼算」「KL-Divergence 是什麼」「標準差怎麼算」（rubric/cm-*.png、cm2-*.png）——襯線、∑ 是大型運算子、分數照 TeX 排；
  根號裡有分數的行內式比較高，會撐開那一行（HackMD 也是）。
- 驗證：pytest、eval（關卡）。

### 2026-12-08 #303 刪除檔案：範圍包含整個家目錄時先講；下載資料夾的某類檔案丟垃圾桶

- 情境（測試 daemon 22:07–22:20，不開畫面）：四句檔案操作（experiments/ux/files-2.jsonl）。
  「刪掉下載資料夾裡的 zip」交給模型 → 提案 `find ~ /Downloads -type f -name "*.zip" -exec rm {} \;`：「~」後面多一個空格，範圍是**整個家目錄**、用 rm 直接刪；
  說明還寫成 ~/.config/hypr/。要確認才會執行，但四條警告都沒提到範圍。
- 做了：
  - `fallback.whole_tree`：刪除或搬移的指令（rm、-delete、shred、mv、gio trash）碰到 ~、$HOME、/、/home 時，第一條警告講清楚範圍（「~」後面有空格時也說）。
  - `recipes/files/trash-by-type.toml`：下載資料夾最上層某種副檔名的檔案丟到垃圾桶（gio trash，救得回來），一律先確認。用假的家目錄跑過：只動最上層、大小寫都算。
- 合併前的關卡擋下一件事：我新加的 regex 取名 `_DELETES`，蓋掉了原本同名的警告文字，btrfs／snapper／cryptsetup 的刪除警告都壞了（test_warnings 5 個失敗）→ 改名 `_DELETE_CMD`。
- 驗證：pytest、eval 7、ux 0（加三句）。

### 2026-12-08 #302 公式圖片的目錄也定期清

- 使用者 22:00 又問「KL Divergence 的定義是什麼呢」：Arch Wiki → 維基百科導言，7.0 秒（#297 生效）。
- images 目錄每次執行刪掉一天以上的，math 目錄（#281，tmpfs）沒有人清。mathtex.prune：每小時最多掃一次，刪一天以上的公式圖。
- 驗證：pytest（新增一個）、eval 7（關卡）。

### 2026-12-08 #301 閒聊不說「會記得你說過的每句話」

- 情境（測試 daemon 22:00–22:03，不開畫面）：晚安、我考試考砸了、講個笑話、該先寫作業還是先睡覺、謝謝你今天幫忙（experiments/ux/chat.jsonl）。
- 看到：「晚安」→「機器人沒夢，但會記得你說過的每句話。」——不對（Pod 只記得這次叫出以來的對話，Esc 就清掉）；同一批「謝謝」又說「我只會聽，不會記」。
- 做了：`fallback.MEMORY_CLAIM`（記得你說過、永遠記得、每句話都記…），在 without_chat_clock 的子句過濾裡一起拿掉；「記得早點睡」不受影響。
- 驗證：pytest、eval 7（關卡）。

### 2026-12-08 #300 天氣：中文城市名與天氣描述

- 「今天天氣」說成「Taipei 現在小雨」（預設城市設成英文）；查新竹時「新竹現在Patchy rain nearby」（wttr.in 有些狀況沒有中文）。
- 做了：weather.py 的 ZH_CITY（台灣各縣市與常見外國城市；查詢仍用原名稱）、DESC_ZH（常見的雨、雲、霧、雷雨描述），不認得的照原文。
- 驗證：直接跑 weather.py（台北、新竹）；pytest、eval（關卡）。

### 2026-12-08 #299 沒要求就不提案把回答寫進檔案

- 情境（測試 daemon 21:53–21:57，不開畫面）：四句研究類（experiments/ux/research.jsonl）。
  「推薦 Linux 上的筆記軟體」回答完提案 `echo '推薦…' | tee -a ~/.config/pod/notes_recommendation.txt`——使用者沒說要存。
  其他記下：Notion 被說成 Linux 選項（沒有官方版）；vim 那句「按 i 迴圈進入插入模式」（模型用詞）。
- 做了：`fallback.without_unasked_save`：指令只是 echo／printf 寫進檔案（tee、>、>>），句子裡沒有存、記下、寫進、加到這類字時，拿掉指令、改成 answer，段落留著。接在 without_unasked_kill 後面。
- 驗證：pytest（新增一個）、eval 7（關卡）。

### 2026-12-08 #298 說明短片：行程與執行緒

- 補 #270 下一步裡沒做的範本。scenes.py 的 ProcessThread：行程 A 三條執行緒共用一份記憶體、行程 B 隔開（✕ 不能直接讀）、底下一句重點。約 2 秒算完。
- 觸發：clip.py 與 agent.CLIP_TOPIC 加「行程／執行緒」「process／thread」「多執行緒」；CLIP_ASK 加「差在哪、差別、差異、不同」（主題也要對才觸發）。
- 驗證：最後一格截圖（scratchpad manim/pt.png）；pytest、eval（關卡）。

### 2026-12-08 #297 更多「X 是什麼」的問法

- 來源：使用者 21:38 實際問「KL Divergence 的定義是什麼呢」→ 沒對到 #285／#292 的規則，web_search 12 秒。
- 做了：共用的句尾 `_ASK_TAIL`：的定義（是什麼／為何）、是什麼（東西／意思）、是指什麼、指的是什麼，加上句尾的呢、啊；中文名詞可以只有一個字（「熵的定義」原本抓成「熵的」）。
- 驗證：pytest、eval 7、ux 0（關卡）；測試 daemon 上這句改走 Arch Wiki → 維基百科導言。

### 2026-12-08 #296 公式和內文融在一起（使用者回饋）

- 使用者 21:39：「LaTeX 的部分，現在雖然確實沒有白色背景了，但是在字體上很不協調，在一群文字當中看起來很突兀」；接著：「需要額外的字體的話也可以下載沒關係」。
- 原因：變數用 DejaVu Sans 斜體（內文是 IBM Plex Sans TC）；字比內文大（約 23 px 對 20 px）；顏色是較亮的 selInk；圖片置中，不在基線上。
- 做了：下載 IBM Plex Sans（官方 GitHub release 1.3.6，SIL OFL，裝在 ~/.local/share/fonts/ibm-plex-sans，不是系統套件，也不進 repo），
  變數用它的斜體、直立字與 \text{中文} 用 Plex Sans TC；字級照內文 20 px（單獨一行 22 px，dpi 144）；顏色 Theme.ink；
  基線：截圖量到 Qt 把圖片中心放在基線上方約 0.35 個字高，在圖片上或下補透明列對齊（第一次只放在正中間，行內的 π 高了 7 px）；
  「$ r $」這種一到三個字母的變數也算公式。快取的檔名換版本（v5），舊圖刪掉。
- 截圖（quiet.sh 通過才開）：「圓面積怎麼算」行內的 A = πr²、r、π 和旁邊的字同一條基線；KL 的定義單獨一行（rubric/blend3-*.png）。
- 驗證：pytest（新增：顏色、基線位置、單一字母）；eval 7。

### 2026-12-08 #295 「螢幕不要那麼快變暗」：照實查閒置管理程式

- 情境（測試 daemon 21:36–21:44，不開畫面）：五句找設定（experiments/ux/settings.jsonl）。四句有 recipe、都對；
  「怎麼讓螢幕不要那麼快變暗」交給模型 8.6 秒，猜是 Hyprland 的顯示設定、建議調 DPMS——這台根本沒有 hypridle／swayidle。
- 做了：`recipes/desktop/idle-dim.toml`（read）：有 hypridle 就列出每個 listener（閒置幾分幾秒 → 做什麼），有別的閒置程式就列啟動參數，
  都沒有就照實說螢幕不會因閒置而變暗、列出其他可能。解說講 hypridle 的設定檔。用假的 hypridle.conf 測過解析（on-timeout 那行一開始被當成 timeout，修了）。
- eval：第一次 7 → 9——例句「螢幕一直自己變暗」的「一直」搶走 r006（已知的陷阱），改成「螢幕會自己變暗」後回到 7。
- 驗證：pytest、eval 7、ux 0（加三句）。另外：這輪我誤跑了 nvidia-smi（會叫醒獨顯），之後不再用。

### 2026-12-08 #294 「你會做什麼」列出圖表、圖片、短片與待命

- pod/help 還停在 #105 的內容。加一段「看得到的」：匯率、0050、sin 函數的圖表；柴犬、網頁截圖；動畫說明；公式排版。解說加上卡片怎麼用、Ctrl+D／Super + / 待命與「報告就緒」。
- 合併前的關卡擋下兩件事：help 的新例句沒有驗證（test_help_examples）——改成也認得工具模式的預先呼叫（asks_fx、asks_stock、asks_plot、wants_image、wants_clip），
  「0050 這個月」不會觸發股價查詢 → 例句改成「0050 這個月的走勢」；loop-log 裡有一個簡體字（#293 的記錄）→ 改掉。
- 驗證：pytest、eval（關卡）；測試 daemon 上「你會做什麼」列出新的一段、「0050 這個月的走勢」畫 12/1 起的圖。

### 2026-12-08 #293 今天功能的回歸＋「函數／函式」看上下文

- 回歸（測試 daemon 21:29–21:33，不開畫面）：匯率、0050、sin 函數圖、柴犬、泡泡排序動畫、畢氏定理、開 Firefox、今天天氣、log2、這週行程、pacman lock、我好累——12 句都照預期。
- 看到：「sin 函式」。s2twp 把每個（簡體的）「函數」都換成程式的「函式」；#287 只補了幾個片語。
- 做了：taiwan_text 看上下文——有數學線索（$、週期、微分、導數、曲線、sin/log…）且沒有程式線索（程式碼、回傳、Python、API…）時，函式 → 函數。
- 驗證：pytest、eval（gate 串在 commit 前）。

### 2026-12-08 #292 「什麼是 X」：Arch Wiki 沒有就查維基百科的導言

- 情境：「什麼是梯度下降」9.6 秒、「KL-Divergence 是什麼」9.2 秒（web_search 的片段）；查到之後還會自動多查一次網路。
- 做了：web-search plugin 多一個工具 `wikipedia_summary`（web.py define：REST summary，中文先 zh 台灣正體；不是正式條目名稱時用維基百科的搜尋找出條目再取；找不到時算失敗，照常讓模型找別的）；
  agent：中文名詞的「什麼是 X」預先查它，英文名詞 Arch Wiki 導言沒有時改查它；查到就不再自動 web_search。用語：可微函式、函式梯度 → 函數。
- 結果：梯度下降 7.2 秒、KL 8.4 秒（只剩模型寫回答），內容來自維基百科導言；KL 的式子照常排版。
- 驗證：eval 7。**合併時 pytest 有 2 個失敗沒看到就推上去了**（#285 的測試寫「什麼是快照」不預先查、plugin 測試寫死工具清單——都是這次刻意改的行為）；
  下一個 commit 更新這兩個測試，1652 全過。之後合併前一定先確認 pytest 的結果（memory：verify-before-merge）。

### 2026-12-08 #291 對話框的最低高度 180 → 120

- 截圖（#290）裡一行的回答在 180 px 高的框裡，下面空了一大塊。最低高度改成 120 px；內容多時照舊依 contentHeight 長高。
- 看了三種狀態：輸入、一行的回答、有下一段（rubric/box-input、box-short、box-options.png；quiet.sh 通過才開）。
- 評分：Space Management（對話、狀態查詢）4 → 4.5；其他不變。

### 2026-12-08 #290 角括號與斜線紋（UI 偏 boring 的回饋）

- 使用者先前說 UI 偏 boring。卡片加上 NieR 選單的面板細節：四角的角括號（使用中 0.9、平常 0.45，不搶注意）、標題列右側的淡斜線紋；
  對話框下面兩角也加同樣的角括號（畫在框內：對話框的視窗剛好是框的大小）。
- 評分（docs/ui-rubric.md）：Visual Consistency 4.5 → 5（卡片與對話框同一套語言）；其他不變，總分 4.05 → 4.1。
- 驗證：測試實例截圖（rubric/corners.png、corners2.png；quiet.sh 通過才開）；QML 沒有錯誤。

### 2026-12-08 #289 對話框裡的公式（截圖確認）；打字時公式整個出現

- 會議結束（quiet.sh 通過）後補截圖：「KL-Divergence 的定義是什麼」（使用者 21:05 實際問的）、「softmax 的公式」。
  公式在對話框與對話紀錄裡都排版了、透明底（rubric/latex-d*.png、latex-log.png）。
- 看到：打字到一半時公式是原始 TeX（「$ D_{\text{KL}}(P \parallel Q) = \」），打完才換成圖片；「$ (0,1) $」沒排版。
- 做了：shell.skipFormulas——打字的下一站落在已排版的公式裡時跳到公式結尾，公式整個出現（rubric/typer-1.png：打到一半時已經是圖片）；
  mathtex：貼著空白的 $ … $，有數學符號（括號、逗號、運算符號）且 \text{} 以外沒有中文就算。
- 驗證：pytest 1651；測試實例截圖（quiet.sh 通過才開）。

### 2026-12-08 #287–288 常用函數的計算、數學用語；公式圖片的白底

- 情境（測試 daemon 21:03–21:10，使用者在會議中，不開畫面）：「什麼是梯度下降」「softmax 的公式」「幫我算 3 的 20 次方」「log2 1024 是多少」「標準差怎麼算」。
  LaTeX 都有排版；「log2 1024」交給模型查網路 5.6 秒；用語「損失函式」「區域性極小值」（s2twp 把函數一律換成程式的函式、局部換成區域性）。
- #287：calc.functions（log₂、log₁₀、ln、根號、sin/cos/tan 度、階乘）接在規則層；數學用語換回函數、局部。「log2 1024」0.0 秒。
- #288 使用者回饋：「現在的 LaTeX render 上會有白色背景，不應該有背景」。math_to_image 存檔時預設白底（我之前把圖鋪在深色底上看，沒發現）。
  改成 savefig.transparent；快取檔名加上 STYLE 版本，舊的白底圖不再被用到（也刪掉了）；測試檢查角落的 alpha 是 0。
- 驗證：pytest 1650；eval 7；ux 0。

### 2026-12-08 #286 不用簡體字：送出前的最後一關＋repo 裡不放簡體字

- 使用者 21:01：「務必避免使用簡體中文」；接著：「你剛剛寫的 code 裡面也要檢查」。
- 看到：只有模型寫的經過 s2twp；plugin 的句子（pod_said）、網頁與 Wiki 的標題、面板內容直接送出。repo 裡 25 行有簡體字：
  測試的輸入（test_enrich、test_fallback、test_bunker，包括 #269、#285、#286 我寫的）、enrich.py 與 loop-log 引用的原文、web.py 比對網頁上的「閱讀更多」。
- 做了：`enrich.no_simplified`（有簡體字才轉）接在 brain._finish 與長解說的面板；測試的簡體輸入改用 conftest.simp（原始碼只寫繁體字）；
  註解改寫成「簡體的『擴展』」；web.py 用 \\uXXXX；`test_no_simplified.py` 掃所有追蹤的檔案（台、游、里、干、占、丑、划 台灣也這樣寫，不算）。
- 驗證：pytest 1647；eval 7；掃描 0 行。

### 2026-12-08 #285 「什麼是 X」先讀 Arch Wiki 那一頁的導言

- 情境（測試 daemon 20:55–21:00，使用者在會議中，不開畫面）：「什麼是 systemd」15.6 秒（search_wiki＋web_search 6 秒）；「什麼是 btrfs」10.5 秒、
  「什麼是 Wayland」8.8 秒，而且模型讀的是「See also」「Troubleshooting」，不是導言。
- 做了：`agent.wants_wiki_lead`（「什麼是 X」「X 是什麼」，X 是英文名詞）→ 分類是 knowledge 時預先呼叫 read_section(X, 導言)，讀到就直接寫回答；
  沒有那一頁（KL-Divergence）時照常交給模型。台灣用語：伺服器協議→協定、合併式視窗管理器→合成器、分佈→分布。
- 結果：systemd 15.6 → 7.0 秒、btrfs 10.5 → 6.0、Wayland 8.8 → 6.4，內容都來自導言；KL-Divergence 9.3 秒（Wiki 沒有，web_search）。
- 驗證：pytest 1644；eval 7。

### 2026-12-08 #284 LaTeX 貼著空白的 $、「水蓮」查不到圖片；又一次在會議中開了測試畫面

- 來源：使用者實際問的「KL-Divergence 是什麼」（20:31、20:36）與「水蓮長怎樣，可以給我看一下圖片嗎」（20:44）。
- 看到：模型寫「$ D_{\text{KL}}(P \parallel Q) = … $」（$ 貼著空白），#281 的規則不算公式 → 沒排版；
  images.py 把句子剝成「水蓮，可以一下嗎」→ 維基百科查不到（其實「水蓮」轉到「龍骨瓣莕菜」）。
- 做了：mathtex 接受「$ … $」，但要有 TeX 符號（\ ^ _ { } =），「$ 120 和 $ 80」仍然不算；images 先拿掉客套與問法再取第一個子句；
  條目名稱和使用者說的不同時，卡片寫「水蓮＝龍骨瓣莕菜」，給模型的資料也寫清楚。
- **事故**：這輪開始時 `hyprctl clients` 的標題檢查剛好沒抓到 Meet（瀏覽器分頁標題變了），測試畫面在使用者的會議中出現約 20 秒；立刻關掉、截圖沒看就刪掉。
  改成 scratchpad 的 quiet.sh（會議視窗標題、麥克風被擷取 pactl source-outputs、攝影機被占用，任一個就不開畫面），用 && 串在每個畫面測試前（memory 也更新了）。
- 驗證：KL 的式子畫得出來（scratchpad kl.png）；pytest 1642；eval 7。對話框裡的截圖仍待會議結束。

### 2026-12-08 #283 「幫我開 Firefox」：沒裝時說這台同類的程式

- 來源：#280 的情境——「幫我開 Firefox」交給模型 7 秒，提 sudo pacman -S firefox（這台的瀏覽器是 Zen）。再試：「打開 vlc」被 tldr 的 kde-inhibit 範例接走（提案 kde-inhibit --colorCorrect vlc）；「開一下 word」交給模型 6.4 秒。
- 原因：open-app 的例句裡沒有這些英文名稱，召回抓不到。
- 做了：rules.OPEN_APP（「幫我開／打開／開一下／啟動＋英文名稱」→ open-app 帶 app；wifi、藍牙、vpn 這類開關排除）；
  open-app 找不到時看常見程式的類別（瀏覽器、文字編輯器、文書、播放器、終端機、檔案管理員），列出這台同類、已安裝的（.desktop 的 Categories）。
- 結果（直接跑腳本）：Firefox → 「已安裝的瀏覽器：Zen Browser」；vlc → mpv；word → LibreOffice。測試 daemon 上三句都 0.0 秒走 open-app（dry-run 不執行，所以看不到輸出）。
- 驗證：pytest 1640；eval 7；ux 0。

### 2026-12-08 #282 文件面板（長的解說）裡的 LaTeX

- #281 只處理了對話框與對話紀錄；長的 ▸ 解說開在文件面板，裡面的式子仍是原文。
- 做了：`Panel.math`（document 用）；brain._explain 送面板前畫好式子；PodClient 的 panel 信號多一個 math；shell.documentHtml 一般段落用 withMath（指令與縮排的區塊不換）。
- 驗證：pytest 1639（加一個：長解說的式子出現在 Panel.math）；QML 載入沒有錯誤。使用者仍在會議中，截圖延後。

### 2026-12-08 #281 LaTeX 數學式（使用者要求）

- 使用者 20:37：「希望可以有 LaTeX 顯示支援，也提示模型可以使用 LaTeX」。
- 做了：提示加一行（行內 `$…$`、單獨一段 `$$…$$`）；`mathtex.py`（找式子、mathtext 畫 PNG、`Segment.math`）；brain 在送 say 前標上（有 $ 才做，放到 thread）；
  DialogBox／對話紀錄把原文換成圖片（佔位符避開跳脫與數字加粗）。matplotlib 加進 daemon 的 uv 專案。
- 情境（測試 daemon 20:44–20:47）：「一元二次方程式的公式解是什麼」「圓面積怎麼算」「畢氏定理」——模型都用了 LaTeX，每個式子都畫出來
  （行內約 23 px 高、單獨一行約 51 px；scratchpad disp.png、inl.png）。
- 驗證：pytest 1638（test_mathtex 4 個）；eval 7；QML 載入沒有錯誤。**對話框裡的實際樣子還沒截圖**：使用者在視訊會議中，會議結束後補。
- 下一步：會議後截圖確認對話框與對話紀錄的排版；文件面板（長的解說）也換成圖片。

### 2026-12-08 #280 pacman 的 db.lck

- 情境（測試 daemon 20:34–20:40，使用者在會議中，不開畫面）：六句（experiments/ux/everyday-4.jsonl）。
  「pacman 卡在 lock 怎麼辦」→ 模型答「這台電腦未安裝 paccache」（無關）。另外記下：「什麼是 systemd」15.5 秒；「幫我開 Firefox」沒提這台的瀏覽器是 Zen，反而提 sudo pacman -S firefox。
- 做了：`recipes/system/pacman-lock.toml`（read：鎖檔在不在、有沒有 pacman／yay／paru 在跑；都沒有才給 sudo rm 的指令，不代為執行）。
- 驗證：index build；兩句 Direct 正確；eval 7；ux 0；pytest。
- 下一步：要開沒裝的程式時，先說這台有的同類程式（瀏覽器 → Zen）；知識問答的速度。

### 2026-12-08 #279 「怎麼把螢幕錄下來」：Wayland 用 wf-recorder

- 情境（測試 daemon 20:30–20:36，會議已結束但這批沒有用到畫面）：六句（experiments/ux/everyday-3.jsonl）。
  「怎麼把螢幕錄下來」模型提案 `ffmpeg -f x11grab …`（X11 的做法，在 Hyprland 上錄不到）。「推薦我一部電影」把《小丑》說成輕鬆幽默（模型品質，記下）。
- 做了：`recipes/media/screen-record.toml`（answer：wf-recorder、slurp 框選、Ctrl+C 停止、OBS；解說講 x11grab 為什麼不行）。
  id 用評估資料裡 r037「把螢幕錄成影片」預期的 `screen-record`：它就是處理錄螢幕的 recipe；只教怎麼做、不代為開始錄影——錄影要有看得見的指示，
  錄影 plugin 仍在等使用者決定（✋）。第一次用別的 id 時 r037 從 NoMatch 變成 Direct 錯誤（eval 7 → 10），改 id 後回到 7（標記沒改）。
- 驗證：index build；eval 7；ux 回歸 0（加兩句）；pytest。

### 2026-12-08 #278 「上禮拜下載的 pdf」與「這週有什麼行程」

- 情境（測試 daemon 20:27–20:33，不開畫面——使用者在會議中）：六句日常（experiments/ux/everyday-2.jsonl）。四句好；兩句有問題：
  「幫我找上禮拜下載的 pdf」列了最新的（含今天的），沒管上禮拜；「這週有什麼行程」交給模型 5.2 秒，說這台沒有行事曆。
- 做了：recent-downloads 的 `day` 加 上禮拜／上週／上星期／這禮拜／這週／本週（週一到週日）；reminders.AGENDA_Q 的時間詞加 這週、下週、週末、這個月等，
  走「Pod 自己的提醒＋沒有接行事曆」。
- 結果：上禮拜（11/30–12/06）的 1 個 pdf，0.9 秒；行程 0.0 秒。
- 驗證：pytest 1634；index build；eval 7；ux 0。

### 2026-12-08 #277 「今天天氣」由 plugin 直接說

- 來源：使用者 18:45「今天天氣」5.9 秒（weather 0.2 秒＋模型改寫）。
- 做了：weather.py 改成 JSON 輸出（text＋say：現在的天氣、今天的溫度與降雨機率，≥50% 提醒帶傘）；agent 只在沒有問明天、週末、時段、要不要帶傘（`WEATHER_DETAIL`）時直接說，其他照舊交給模型讀預報。
- 結果（測試 daemon 20:25，不開畫面）：「今天天氣」1.5 秒、「新竹天氣如何」1.4 秒；「明天會下雨嗎」照舊 6.7 秒由模型回答。
- 驗證：pytest 1633；eval 7。

### 2026-12-08 #276 匯率、股價的回答由 plugin 寫好，不經模型

- 來源：使用者 20:16 實際問「近一個月日幣匯率走勢」：exchange_rate 1.4 秒，模型改寫 4.5 秒，總共 6 秒。
- 做了：plugin 輸出可以多一個 `say`（最多 4 句）→ `ToolResult.say` → agent 的預先呼叫直接回 `Advice(pod_said=True)`。fx.py、stock.py 寫自己的句子；問金額時換算放第一句。
- 結果（測試 daemon 20:21，不開畫面——使用者在會議中）：匯率 1.8 秒、台積電 1.0 秒；函數圖照舊由模型說形狀（4.9 秒）。
- 驗證：pytest 1632；eval 7。

### 2026-12-08 #275 「這個月」從 1 號算

- 直接跑 stock.py：「鴻海這個月」原本是最近 30 天（11 月 9 日起），「0056 今年的表現」「台積電股價」「00878」都對。
- 做了：tw-stock 與 exchange-rate 的 period_days：這個月／本月 → 從 1 號開始（月初前幾天至少 5 天）。
- 驗證：pytest。使用者 20:17 已離開會議（activewindow 是 Messenger）。

### 2026-12-08 #274 匯率：使用者問的金額直接算、比特幣、跨年的日期

- 直接跑 fx.py（使用者在會議中，不開畫面）：「10 萬日幣換台幣多少」只給 1 日圓的匯率，要模型自己乘；「比特幣現在多少」不認得；「歐元最近一年」寫成「12 月 7 日 到 12 月 7 日」。
- 做了：`fx.amount`（數字／中文數字＋萬千百＋幣別）→「使用者問的金額：100,000 日圓 ≈ 20,541 新台幣」，金額寫在哪個幣別前面就從那個幣別換；
  btc／eth（currency-api 有）；跨年寫出年份；1000 以上用千分位、圖表不顯示小數；agent._MONEY 加比特幣、以太幣。
- 驗證：pytest 1629；eval 不受影響（只動 plugin 與 FX_QUESTION）。

### 2026-12-08 #273 股價的觸發不吃連接埠（「port 8080 的流量走勢」）

- #265 記下的誤判：4–6 位數字＋走勢就當成股票。改成數字前面是 port／埠／冒號（localhost:3000）時不算。
- 使用者在視訊會議中（20:13）：這一輪不開測試畫面、不截圖，只跑單元測試。
- 驗證：pytest 全過（eval 不受影響：只動 asks_stock）。

### 2026-12-08 #272 卡片拖拉不順（使用者回饋）

- 使用者 20:10：「額外開啟的介面在拖拉上很不順暢」。原因：每張卡片是自己的小 layer 視窗，拖曳時每個滑鼠事件改一次 margins，Hyprland 每次重新擺放；
  位置又用 mapToGlobal 算（layer 視窗的全域位置跟不上），所以會延遲、抖動。
- 做了：PodPanel 改成全螢幕透明的 layer 視窗＋`mask: Region { item: frame }`，卡片是裡面的 Item（x/y/width/height = px/py/pw/ph）；拖曳與縮放用視窗座標（mapToItem(null)）。和 Pod 的視窗同一種做法。
- 驗證：測試實例上 `hyprctl layers` 看到卡片視窗是 0,0 1920×1200、卡片畫在原來的位置；**實際拖拉沒辦法模擬**（沒有 ydotool），要使用者試。
  測試時使用者正在視訊會議，測試畫面蓋在會議上：立刻關掉、刪掉截圖；之後視覺測試前先看 activewindow（記在 memory）。
- 下一步：使用者確認拖拉順了；之後的截圖測試避開會議時段。

### 2026-12-08 #271 「private data 的結構」用 recipe 回答

- 來源：使用者 18:46 實際問「目前 private data 的結構是怎樣的呢」→ 模型查 Wiki 和網路，14.8 秒、答非所問（routing.jsonl）。
- 做了：`recipes/pod/private-data.toml`（read；列出每個資料夾的大小與用途，解說講哪些可以刪掉重建）；index build。
- 驗證：三句（含負例「我的個人資料夾在哪」）eval 全對（負例經判斷 → NoMatch）；eval 7；ux 回歸 0（加了兩句）；pytest。
- 下一步：繼續看 routing.jsonl 裡使用者的真實句子。

### 2026-12-08 #270 說明短片多兩個範本：TCP 三次握手、git 分支與合併

- scenes.py 加 TcpHandshake（時序圖：SYN → SYN-ACK → ACK）、GitBranch（main／feature 兩條線與 merge commit）；clip.py 的 TEMPLATES 與 agent.CLIP_TOPIC 跟著加。各約 3 秒算完。
- 驗證：最後一格截圖（scratchpad manim/tcp.png、git.png）；pytest；eval 7；ux 0。
- 下一步：使用者實際用的時候看 routing.jsonl 有沒有該畫圖卻沒畫的句子。

### 2026-12-08 #269 回答裡的大陸用語（分發版、包管理倉、無法訪問）

- 來源：#267 的 read_webpage 摘要「Linux 分發版」「包管理倉」、404 時「目前無法訪問」。s2twp 不換這些。
- 做了：enrich._TAIWAN 加 分發版→發行版、包管理倉／軟體倉庫→套件庫、無法訪問→無法連上、訪問網站→造訪網站、按回車鍵→按 Enter 鍵、高質量→高品質（只換片語，「質量」單獨出現可能是物理的質量）。
- 驗證：pytest 1628；eval 7。
- 下一步：更多說明短片的範本。

### 2026-12-08 #268 manim 說明短片（範本）＋影片卡片

- 使用者（19:30）要 manim 短片。manim 裝在獨立的 venv（~/.local/share/pod-assistant/manim-venv，408 MB，不需要系統套件）。
- 做了：`plugins/explain-clips`（三個範本：單位圓與 sin、泡泡排序、二分搜尋；720p 2–3 秒算完）；只跑範本、不跑模型寫的程式（design.md）；
  `ImageFigure.kind = video`、panel kind video；`Advice.pod_said`：範本與截圖的句子不標「本地模型」（#266 的截圖說明原本也被標了）；
  UI 的影片卡片（QtMultimedia Video，靜音循環，點一下暫停；第二支影片在同一張卡片要自己 play，autoPlay 只管第一次）。
- 情境（測試 daemon 19:58–20:06）：三句都有動畫＋寫好的兩句說明（rubric/clip-1、clip-二分、clip-泡泡.png）。
- 評分：概念說明 3.0（文字）→ 4.4。
- 驗證：pytest 1627；eval 7；ux 0；磁碟剩 30 GB。
- 下一步：更多範本（TCP 三次握手、行程與執行緒、git 分支）；回答裡的大陸用語。

### 2026-12-08 #267 句子裡的網址直接讀

- 情境（測試 daemon 19:53–19:56）：「讀一下 https://archlinux.org」「幫我整理 https://wiki.hyprland.org/Configuring/Binds/ 的重點」。
- 原本：第一句 search_wiki＋web_search，沒讀那一頁。做了：`agent.wants_page`（網址＋讀／整理／重點／內容…，不是要截圖）→ 預先呼叫 read_webpage；
  web.py 的 HTTP 404／410 說成「網址上沒有這一頁（可能搬家）」，不再是「連線失敗」（模型原本說「目前無法訪問」）。
- 結果：archlinux.org 7.7 秒，摘要＋PHP 安全公告用 alert 段落（好）；用詞「分發版」「包管理倉」不是台灣用語（OpenCC 不轉，記下）。
- 驗證：pytest 1624；eval 7；ux 0。
- 下一步：manim 短片；回答裡的大陸用語（發行版、套件庫）。

### 2026-12-08 #266 圖片卡片：網頁截圖與維基百科的圖

- 情境（測試 daemon 19:46–19:58，dry-run）：「柴犬長什麼樣子」「給我看台北 101 的照片」「幫我看一下 https://archlinux.org 長怎樣」「讀一下 https://archlinux.org」（experiments/ux/images.jsonl）。
- 看到的問題：(1) 後兩句分類判成 local，預先呼叫不做 → 模型拿網址去找維基百科的圖、台北101 答查不到；(2) 截圖之後模型編了網頁內容；
  (3) 台北101 的代表圖是 logo（透明背景）；模型說圖片「顯示 508 公尺的塔樓」——它看不到圖。
- 做了：`plugins/images`（screenshot 約 2.5 秒、wiki 約 1 秒）；`protocol.ImageFigure`、panel kind image；`plugins.image_ok`（只接受圖片目錄底下的檔案）；
  `agent.wants_image`（網址＋看畫面 → 截圖；「長什麼樣子／給我看／的照片」→ 維基百科，排除「我的、桌面、螢幕…」）；預先呼叫在 local 也做（天氣除外）；
  截圖由 Pod 自己說；logo／svg 改用條目第一張照片；UI 的圖片卡片（深色底、細框、出處、▸ 在瀏覽器開啟）。
- 評分：「X 長什麼樣子」1.8（文字描述）→ 4.3（rubric/img-1、img-11、img-12.png）。
- 驗證：pytest 1623 passed；eval 7；ux 回歸 0；磁碟剩 31 GB。
- 下一步：「讀一下 網址」應該直接 read_webpage（目前去 search_wiki＋web_search）；manim 短片。

### 2026-12-08 #265 股價（tw-stock）與函數圖（plot）也畫成圖表

- 情境（測試 daemon 19:43–19:52，dry-run）：使用者自己問過的「這一週 0050 的走勢」「一個 sin 函數的形狀會長什麼樣子呢」，加上「台積電最近三個月」「y = x^2 - 2x 長怎樣」「畫一下 tan x」。
  原本：web_search，0050 答不出數字；sin 只有文字。
- 做了：`plugins/tw-stock`（證交所，3.8 秒）、`plugins/plot`（本機，ast 白名單，零點用線性內插）；`Chart.style` function；`asks_stock`／`asks_plot`；
  PodChart 的函數樣式（式子當標題、x／y 軸、漸近線斷開）。「台積電最近三個月」第一次模型選了 web_search → 加常見大型股名稱＋期間的規則。
- 結果：五句都有圖表＋兩句說明；函數的說明對（頂點 (1,-1)、零點 0 與 2、週期 2π）；tan 那句「每個半週期從負無限到正無限」用詞不精確（模型）。
  已知誤判：「port 8080 走勢」會被當成股票（證交所查不到時照實說）。
- 評分：知識問答（函數）2.8 → 4.2；即時資訊（股價）2.4 → 4.2（rubric/fn-1..3.png）。
- 驗證：pytest 1619 passed；eval 7；ux 回歸 0。
- 下一步：圖片卡片（網頁截圖、搜尋到的圖）；manim 短片（獨立 venv）。

### 2026-12-08 #264 待命快捷鍵（Ctrl+D、Super + / 切換）＋「報告就緒」標籤

- 使用者（19:30）：讓 Pod 暫時在旁邊待命的快捷鍵；還在運算也不影響，晚點再確認，但要看得出來已經處理好了（即 ✋19）。
- 原本：待命只有 IPC `dock`（沒有鍵），回答在待命時到了也看不出來。
- 做了：對話框裡 Ctrl+D 待命；IPC `toggle`，Super + / 改成切換（~/.config/hypr/hyprland.lua 第 356 行，repo 外；備份在 scratchpad）；
  待命的 Pod 左邊的標籤 `readyNote`：處理中 → 報告就緒／等你選擇／警告待讀（design.md §4.7）。
- 測試實例（19:38–19:41，dry-run daemon）：「什麼是 btrfs」送出後立刻 toggle → docked busy，「處理中」；回答到了 →「報告就緒」；
  再 toggle → active，從第 1 段接著打字（rubric/dock-busy.png、dock-ready.png、dock-resume.png）。Ctrl+D 本身沒有用 wtype 測（不送修飾鍵組合）。
- 評分：Interaction & Usability 4 → 4.5（多工時不用等）；其他不變。
- 下一步：股價與函數圖；圖片卡片（網頁截圖）；manim 短片。

### 2026-12-08 #263 圖表卡片（匯率走勢）、面板改成對話框上方的小卡片

- 使用者回饋（19:20）：圖表比文字好、面板太佔空間、UI 偏 boring；之後（19:30）又加：manim 短片、讓 Pod 先到旁邊待命的快捷鍵（運算中也可以，處理好要看得出來）。
- 情境（測試 daemon 19:26–19:33，dry-run，寫進了 routing.jsonl）：「日幣匯率走勢」「美金現在多少」「最近三個月歐元的走勢」「日幣這半年的走勢」
  （experiments/ux/charts.jsonl）。原本：模型去 web_search，答不出數字或抄網頁。另外 routing.jsonl 裡使用者自己問了「這一週 0050 的走勢」「sin 函數的形狀」——都是該畫圖的。
- 做了：
  - `plugins/exchange-rate`（fx.py，jsDelivr 上的 fawazahmed0/currency-api，免金鑰、有台幣；台銀會擋、frankfurter 沒台幣）：幣別與期間從句子讀，
    最多 45 個點平行抓（約 0.9 秒），輸出 text＋figure。
  - plugin 工具 `figure = true`；`protocol.Chart`；`ToolResult.figure` → `Advice.figures`（agent 用 ContextVar 收集）→ brain 在 say 之前送 `panel kind="chart"`。
  - `agent._first_tool`：天氣與匯率都由程式先查（asks_fx）；匯率查到就不再自動 web_search（_found_nothing）。
  - UI：`PodChart.qml`（Canvas 折線、漸層面積、最新值放大、漲跌、hover 讀值）；`PodPanel` 改成卡片（對話框右端上方、最多 620×440、半透明、標題列 32 px），
    圖表卡片不拿鍵盤；開著圖表時 log／文件卡片排在左邊。
- 評分（docs/ui-rubric.md）：Ctrl+L 面板 前 3.55（VH 4、IE 3、Read 4、I&U 3、VC 4；Space Management 2：畫面中間 45%×55%）→
  後 4.05（VH 4、IE 4、Read 4、I&U 4、VC 4.5；Space Management 4）。匯率問答 前 2.6（文字、常查不到）→ 後 4.25。
- 驗證：pytest 1615 passed；eval 總代價 7；ux 回歸 0；測試實例截圖（rubric/chart-a.png、log-card2.png）。
- 下一步：(1) 待命快捷鍵＋「處理好了」的狀態（使用者 19:30 要求；即 ✋19）；(2) 股價（0050）與函數圖（sin）也畫圖；
  (3) 圖片卡片：網頁截圖（zen-browser --headless --screenshot）、搜尋到的圖；(4) manim 短片：系統的 cairo、pango、ffmpeg 都有，manim 可以裝在獨立的 venv（不是系統套件），先試一段 sin 的動畫。

### 2026-12-08 使用者回饋：圖表、圖片、面板不要蓋過畫面、UI 多嘗試（計畫）

- 使用者 19:20：希望 Pod 能展示圖片、畫圖表（例：問日幣匯率走勢，圖表比文字好）；web search 可以抓圖片或截圖找到的網頁再呈現；
  Ctrl+L 的面板太佔空間——Pod 的資訊是輔助，不要蓋過使用者的注意力與畫面；UI 可以多嘗試與調整，現在偏 boring。
- 計畫（照 docs/ui-rubric.md 評分，分數不變差就做）：
  1. 面板瘦身：Ctrl+L、文件面板從畫面中間的大框（45%×55%）改成 Pod 旁邊的側邊卡片（窄、半透明、不搶焦點），做 2–3 個版本截圖比較。
  2. 圖表面板：協定加 `panel kind="chart"`（資料點＋標題＋單位），QML 用 Canvas 畫 NieR 風格的折線圖；對話框只說一句趨勢。
  3. 匯率走勢：plugin（連網、有指示）抓每日匯率——rate.bot.com.tw 會擋自動抓取（驗證頁）、frankfurter 沒有台幣；
     fawazahmed0/currency-api（jsDelivr，免金鑰、有 TWD、可查歷史日期）可用。
  4. 圖片面板：`kind="image"`，網頁截圖（zen-browser --headless --screenshot，有裝）或搜尋結果裡的圖片；下載的檔案放暫存、Esc 清掉。

### 2026-12-08 #262 閒聊改用專用的短提示（fallback.CHAT_SYSTEM）

- 情境：#260、#261 之後閒聊仍生硬、常報系統狀態。直接呼叫模型量（10 句 × 3 次，算原始輸出，不算過濾後）：
  - 現在的 SYSTEM（和查事情共用：「像機械的報告」、這台電腦的規格、propose 規則…）：temperature 0.3 → 30 輪 9 輪有狀態宣稱、3 輪推銷；0.7 → 11／3。調溫度沒用。
  - 閒聊專用的短提示：30 輪 0 輪宣稱；但出現編造記憶（「我還記得你上次說想聽的那首歌」）、「我陪你去買」、猜天色、煽情寫詩。
  - 補上「只在這台電腦裡、不記得以前的對話、不提天色天氣、不煽情不寫詩、被道謝時簡單收下」：30 輪 1 輪宣稱、0 推銷，語氣是冷靜短句。
- 做了什麼：`CHAT_SYSTEM`（只寫要做與不要做的事，沒有示範句——CLAUDE.md「閒聊的提示不放模型會照抄的回答」，測試也擋 CHAT_SYSTEM）；
  `HttpModel.chat`；工具模式分類成 chat 的句子用它（`FallbackLeg._ask`，模型沒有 chat 方法時退回 advise）。查事情、做事仍用原本的 SYSTEM。
- 結果（daemon）：晚安「夜深了，風聲有點吵。」、今天好累「累是正常的，像機器一樣運作久了，也會卡住。」、謝謝你「不用說謝，我只負責聽見。」、
  講個笑話有鋪陳與笑點。還有：「我回來了」→「系統確認：你回來了」這種機械腔（Pod 的個性，留著）。
- 驗證：pytest 1610 passed（test_chat_skips_the_tools 改成 CHAT_SYSTEM；照抄測試加上 CHAT_SYSTEM）；eval route --judge 總代價 7；scratch ux 0。
- 設計決定記到 design.md §4.5。

### 2026-12-08 #261 閒聊只剩推銷時重問（fallback._retry_chat）

- 情境（dry-run 測試 daemon，19:14–19:18）：好想睡、今天好累、晚安、壓力好大（各 2 次）。
- 問題（#260 看到）：前面幾段被拿掉後只剩「要不要我幫你關掉所有正在執行的服務或設定自動關機？」——tidy_tags 只在有兩段以上時拿掉最後的推銷。
- 做了什麼：`_retry_chat`：每段都是推銷（CHAT_SALES）時，帶「剛才的回答在推銷 Pod 能做的事，使用者只是在聊天」重問一次；重問後仍是推銷、時間或狀態宣稱就照原樣（不換成固定台詞）。
- 結果：推銷不見了。但 4B 的閒聊仍然很生硬：「睡眠需求是身體的自然反應，建議確認當前時間與日間活動負荷」「晚安，系統已記錄你今日的休息意願」（重問後還是宣稱，就留著）；
  沒附時間後還會反問「你現在是白天還是夜晚？」。這是 4B 本身的限制（CLAUDE.md 下一步 8），提示再加規則容易被照抄；之後可試閒聊用較高的 temperature、或另一個模型（✋21）。
- 驗證：pytest 1610 passed；eval route --judge 總代價 7；scratch ux 0。

### 2026-12-08 #260 閒聊不再繞著時間轉：短招呼不附時間；只報時間的回答重問（fallback.py）

- 情境（dry-run 測試 daemon，19:08–19:15，寫進 routing.jsonl；另外直接呼叫模型比較三種提示，各句 2 次）：晚安、早安、午安、我要去吃晚餐了、好想睡、你今天過得如何、現在幾點、離下班還有多久。
- 問題：閒聊幾乎都在報時間或電腦狀態——「早安」→ 只回「系統時間為 19:08，今日為…」（without_chat_clock 拿掉後什麼都不剩，就整段照原樣）、
  「你今天過得如何」→「時間是 2026 年 12 月 8 日，星期二，19:08。」、「我要去吃晚餐了」→ 只剩半句「以確保有足夠時間抵達並安坐。」、
  「晚安」→「夜已深，螢幕已暗，系統仍執行中。」（19:08）。提示裡的「（背景，使用者問到日期或時間才提）現在：…19:08」4B 照樣拿來講；
  改成「晚上」這種粗略說法，「早安」就變成「時間顯示為晚上，可能有誤差，系統時間未同步」。完全不附時，不再提時間。
- 做了什麼：
  - `messages`：句子跟時間無關（TIMEISH：幾點、日期、今天、明天、多久、截止…）而且是 12 字以內的短句時不附現在時間；問事情的長句、問時間的照舊附。
    沒附時模型自己編的時間仍由 without_chat_clock 拿掉（#126）。
  - `_retry_chat`：每段都只在報日期時間時，帶「剛才只在報日期時間，使用者沒問時間」重問一次（不換成固定台詞）。
  - CHAT_CLAIM 加上「系統／電腦／機器人仍…、運行、就緒」「螢幕已暗」。
  - without_chat_clock：拿掉時間子句後只剩「以確保…」「以便…」這種目的半句時，整段不要。
- 結果：晚安／早安／晚餐／好想睡／今天過得如何都改成一句回應或問句，沒有時間；「現在幾點」仍由規則答（19:12）。
  還不好的：「好想睡」問「要不要幫你關掉所有服務或設定自動關機」——推銷功能（待辦）；道別時仍常只回問句。
- 驗證：pytest 1609 passed（test_the_model_is_told_the_current_time 改成長句附時間、「早安」不附）；eval route --judge 總代價 7；scratch ux 0。
- 下一步：閒聊裡的功能推銷（關機、設定鬧鐘）。

### 2026-12-08 #259 開機自動掛載硬碟：替每個分割區產生 fstab 一行（files/automount-drive）

- 情境（#258 看到）：「怎麼設定開機自動掛載外接硬碟」模型提案 `nano /etc/fstab`（互動式、沒 sudo，只能複製），還要使用者自己提供 sda1、ext4。
- 做了什麼：`recipes/files/automount-drive.toml`（唯讀）：lsblk 找出接著、但 UUID 還沒出現在 /etc/fstab 的分割區（排除 swap、LUKS、EFI、系統掛載點），
  每個產生一行 `UUID=…  /mnt/名稱  檔案系統  defaults,nofail,x-systemd.automount[,uid,gid]  0 0`（NTFS 用 ntfs3，uid／gid 取目前使用者），
  加法（sudoedit、daemon-reload、mount -a）只顯示。沒有就請使用者先插上外接硬碟。這台現在列出三個內建的 NTFS 分割區（Windows）。
- 驗證：pytest 1606 passed；eval route --judge 總代價 7；scratch ux 0（新增 f259-1）。
- 下一步：繼續挑情境。

### 2026-12-08 #258 誰登入過這台、有沒有遠端登入（system/login-history）

- 情境（dry-run 測試 daemon，19:02–19:08，寫進 routing.jsonl）：誰在用 port 54321、誰登入過這台電腦、開機自動掛載外接硬碟、git 使用者名稱、docker 容器、晚安。
- 問題：
  - 「誰登入過這台電腦」被 system-info 接走，只說現在登入中的工作階段。
  - 「怎麼設定開機自動掛載外接硬碟」提案 `nano /etc/fstab`（沒有 sudo、要 UUID 卻叫使用者提供 sda1）→ 待辦。
  - 「晚安」（19:02）模型回「夜已深」——不是深夜（閒聊的時間感，待觀察）。
- 做了什麼：`recipes/system/login-history.toml`（唯讀）：last 的紀錄 → 登入過的使用者、紀錄從何時開始、從別台電腦（pts＋主機／IP，排除 tmux）登入的次數與最近幾筆、最近幾次本機登入；
  btmp（登入失敗）要 root，放在 ▸ 解說。這台：只有本機登入。
- 驗證：pytest 1606 passed；eval route --judge 總代價 7；scratch ux 0（新增 f258-1、f258-2）。
- 下一步：外接硬碟開機自動掛載（UUID、nofail，要 root：只顯示）。

### 2026-12-08 #257 「我的電腦安全嗎」只說查過的，說清楚沒查的（system/security-check）

- 情境（#255 看到）：「我的電腦安全嗎」模型說「未安裝任何已知的惡意軟體」「系統核心與套件更新機制正常運作」——都沒查；
  另一段還把沒有 TLP 說成安全問題。
- 做了什麼：`recipes/system/security-check.toml`（唯讀）：防火牆有沒有在跑、對外聽著的 TCP port（排除 127.0.0.1／::1）、SSH 伺服器、
  套件上次同步幾天前與當時可更新數（14 天以上建議 pacman -Syu，只顯示）、硬碟加密、Secure Boot；最後一句「沒查的：惡意程式、rootkit…
  所以 Pod 不能說『沒有中毒』」。這台：ufw 開著、對外 54321／54322、沒有 SSH、38 天沒同步、沒加密、Secure Boot 關。
- 記下來（不做）：arch-audit／rkhunter 要另外裝；54321／54322 是哪個程式要 root 才看得到。
- 驗證：pytest 1606 passed；eval route --judge 總代價 7；scratch ux 0（新增 f257-1、f257-2：「防火牆有開嗎」仍是 ufw-status）。
- 下一步：繼續挑情境。

### 2026-12-08 #256 剪貼簿的文字存成檔案（convert/clipboard-save-text）

- 情境（#255 看到）：「幫我把剪貼簿的文字存成檔案」模型只說可以用 wl-paste 讀取再寫入檔案，沒有提案。
- 做了什麼：`recipes/convert/clipboard-save-text.toml`：剪貼簿有純文字時存成文件資料夾的「剪貼簿-日期時間.txt」，回報幾行、幾個字元；
  是圖片就指向 clipboard-save-image，空的就照說。新建檔案、不覆寫，confirm never。用假的 wl-paste 在 scratchpad 的假家目錄跑過。
- 驗證：pytest 1606 passed；eval route --judge 總代價 7；scratch ux 0（新增 f256-1、f256-2：圖片版仍是 clipboard-save-image）。
- 下一步：「我的電腦安全嗎」不要編。

### 2026-12-08 #255 「最近有沒有當機」看開機有沒有正常結束、有沒有 coredump（system/crashes）

- 情境（dry-run 測試 daemon，18:52–19:00，寫進 routing.jsonl）：剪貼簿文字存成檔案、誰登入過、電腦安全嗎、防火牆有開嗎、最近有沒有當機、bash 的 alias。
- 問題：
  - 「最近有沒有當機」模型答「沒有記錄到任何錯誤等級的系統訊息」——這次開機其實有 59 則錯誤（journal-errors）；而且當機要看的是有沒有正常關機，不是錯誤數。
  - 「我的電腦安全嗎」模型說「未安裝任何已知的惡意軟體」——沒有查過，是編的 → 待辦。
  - 「幫我把剪貼簿的文字存成檔案」只泛泛說可以用 wl-paste → 待辦（clipboard-save-image 有圖片版）。
- 做了什麼：`recipes/system/crashes.toml`（唯讀，0.4 秒）：最近 5 次開機各自的結束時間，最後 40 行有沒有卸載檔案系統／Power-Off 之類的正常關機紀錄
  （沒有＝當機、沒電或長按電源）、核心有沒有 panic／Oops（排除「Registered … drm panic」這種註冊訊息）；7 天內的 coredump。這台：5 次都正常關機、沒有 coredump。
  例句一開始有「有沒有」，r032「有沒有裝 docker」又被搶走（代價 10，#251 同樣的事）；改掉後回到 7。
- 驗證：pytest 1606 passed；eval route --judge 總代價 7；scratch ux 0（新增 f255-1、f255-2）。
- 下一步：剪貼簿文字存成檔案；「電腦安全嗎」不要編。（新 recipe 的例句避開「有沒有」：它會搶 r032。）

### 2026-12-08 #254 資料夾裡的 zip 全部解壓縮（files/unzip-all）

- 情境（dry-run 測試 daemon，18:47–18:55，寫進 routing.jsonl）：這個月用多少流量、把 Downloads 裡的 zip 都解壓縮、哪個程式最耗電、工作區 3 開了什麼、能不能玩 steam、今天適合穿什麼。
- 問題：「幫我把 ~/Downloads 裡的 zip 都解壓縮」走 unzip-extract（一次一個檔），問「要解壓縮哪個 zip 檔？」。其他幾句正常（steam 有裝、模型查了 Wiki 說 Proton，對）。
- 做了什麼：`recipes/files/unzip-all.toml`：資料夾裡每個 .zip 解到同名子資料夾（`unzip -q -n`），同名資料夾已存在就跳過，解不開的回報，原本的 zip 不刪；confirm always。
  在 scratchpad 測過（一個成功、一個已解過、一個壞檔）。關鍵字一開始有「解壓」「解開」：r011「解壓縮這個」（選取 .tar.gz）被判成 unzip-all（代價 8）；
  關鍵字改成「全部、所有、每個」、例句都帶「全部／都／每個」後回到 7。
- 驗證：pytest 1606 passed；eval route --judge 總代價 7；scratch ux 0（新增 f254-1、f254-2）。
- 下一步：繼續挑情境。

### 2026-12-08 #253 「X 跟 Y 差在哪」不交給查狀態的 recipe（brain.COMPARE）

- 情境（#251 看到；dry-run 測試 daemon，18:44–18:48）：zsh 跟 bash 差在哪、電池跟溫度狀況如何。
- 問題：「zsh 跟 bash 差在哪」被 shell-info（唯讀查狀態）接走，只說這台用 zsh、登入 shell 是 bash，沒有比較。
- 做了什麼：`brain.COMPARE`（X 跟／和／與／還是 Y ＋差在哪、差別、不同、哪個好、比較好、怎麼選）＋ `_compares_with_lookup`：
  判定的 recipe 是唯讀的 command 時改成 NoMatch，交給 fallback（查 Wiki、網路，也有這台的狀態）。「電池跟溫度狀況如何」（#214 的拆句）不算比較。
  現在 zsh／bash 回答兩者的差別與設定檔怎麼搬。
- 驗證：pytest 1606 passed；eval route --judge 總代價 7；scratch ux 0。
- 下一步：繼續挑情境。

### 2026-12-08 #252 「最近裝的哪些是 AUR 的」只列 AUR（pacman-recent 的 source）

- 情境（#251 看到；dry-run 測試 daemon，18:41–18:45）：最近裝的東西有哪些是 AUR 的。
- 問題：列了最近所有的安裝（官方的 herdr 在第一個），沒有篩。
- 做了什麼：pacman-recent 改成 argv＋可選的 enum slot `source`（AUR，從句子抽）；有的話只留 `pacman -Qqm`（官方套件庫以外、現在還裝著的）裡的套件，
  標題改成「最近新安裝的 AUR／官方套件庫以外的套件」。這台：zig0.16、t3code-bin、ffmpeg8.1、cloudflare-warp-bin、wl-screenrec…
- 驗證：pytest 1605 passed；eval route --judge 總代價 7；scratch ux 0（新增 f252-1）。
- 下一步：「zsh 跟 bash 差在哪」比較類問題不該被 shell-info 接走。

### 2026-12-08 #251 Hyprland 設定有沒有錯（desktop/hyprland-config-errors）

- 情境（dry-run 測試 daemon，18:37–18:45，寫進 routing.jsonl）：這個月用多少流量、聲音輸出換到耳機、最近裝的哪些是 AUR、hyprland 設定檔有沒有錯、可以刪什麼騰空間、zsh 跟 bash 差在哪。
- 問題：
  - 「hyprland 設定檔有沒有錯」被 hyprland 快捷鍵設定的 recipe 接走，回了 bind 的寫法。
  - 「最近裝的東西有哪些是 AUR 的」列了全部最近的安裝，沒有只列 AUR（pacman -Qm）→ 待辦。
  - 「zsh 跟 bash 差在哪」被 shell-info 接走，只說這台用哪個 shell，沒有比較 → 待辦。
- 做了什麼：`recipes/desktop/hyprland-config-errors.toml`（唯讀）：`hyprctl configerrors -j`，沒錯就說沒有（並提醒剛改完要 reload 才看得到），有錯就列出（最多 10 條）。
  例句一開始有「有沒有」「一直」：r032「有沒有裝 docker」的候選第三名變成這份、判斷改選 docker-status，r006 的 FTS 分數掉到門檻下（代價 12）；換掉例句後回到 7。
- 驗證：pytest 1605 passed；eval route --judge 總代價 7；scratch ux 0（新增 f251-1、f251-2）。
- 下一步：最近裝的 AUR 套件；兩個 shell 的比較交給知識層。

### 2026-12-08 #250 「為什麼開機要按兩次密碼」逐一查這台（system/login-prompts）

- 情境（dry-run 測試 daemon，18:33–18:40，寫進 routing.jsonl）：這個月用多少流量、開 discord、音量調大一點、python 版本、Downloads 有沒有重複的檔案、為什麼開機要按兩次密碼。
- 問題：「為什麼開機要按兩次密碼」模型先講 Windows 的設定，再泛泛說可能是加密或 GRUB——沒有查這台。
- 做了什麼：`recipes/system/login-prompts.toml`（唯讀）：一個一個查——LUKS（lsblk 的 crypt）、display manager 與自動登入、
  Hyprland 一啟動就鎖定、KWallet 有裝但沒 kwallet-pam、GNOME 金鑰圈沒進 PAM；列出幾個地方會要密碼，最後說最可能多出來的那次與作法
  （kwallet-pam 要裝套件、要 root：只顯示指令）。這台：SDDM 登入＋ KWallet（沒有 kwallet-pam）。
  （先照猜的 playbook 格式寫，lint 不認得 steps.rules；改成單一 command recipe。）
- 記下來（需要裝套件，不做）：這台裝 kwallet-pam 可以讓錢包跟著登入解鎖。
- 驗證：pytest 1605 passed；eval route --judge 總代價 7；scratch ux 0（新增 f250-1、f250-2）。
- 下一步：繼續挑情境。

### 2026-12-08 #249 CPU 現在的時脈；顯卡驅動附版本（system/cpu-frequency、fact/gpu）

- 情境（#248 看到）：「cpu 現在跑多快」模型說沒有工具能讀頻率；「顯卡驅動版本」只回 i915、nvidia，沒有版本號。
- 做了什麼：
  - `recipes/system/cpu-frequency.toml`（唯讀）：/proc/cpuinfo 的每個執行緒時脈 → 平均、最低、最高；cpufreq 的最高時脈、governor 與 EPP 偏好；
    一句說明閒著時脈低是正常的、又燙又低才是降頻。這台：平均 2.41 GHz（20 執行緒）、最高可到 4.7、powersave／balance_performance。
  - fact/gpu 最後加上 NVIDIA 驅動版本（/sys/module/nvidia/version，不會叫醒獨顯）與 Mesa 版本、核心版本；加例句「顯卡驅動版本」。
- 驗證：pytest 1605 passed；eval route --judge 總代價 7；scratch ux 0（新增 f249-1、f249-2）。
- 下一步：繼續挑情境。

### 2026-12-08 #248 「幫我記一下明天要繳電費」設成提醒，不再假裝記了（reminders）

- 情境（dry-run 測試 daemon，18:26–18:30，寫進 routing.jsonl）：這個月用了多少流量、幫我記一下明天要繳電費、顯卡驅動版本、cpu 現在跑多快、開機要多久、ssh config 在哪。
- 問題：
  - 「幫我記一下明天要繳電費」交給模型 5 秒，回「已記錄：明天需繳電費」——什麼都沒記（DONE_CLAIM 只在有提案時才擋開關類的字）。
  - 「cpu 現在跑多快」模型說沒有工具可以讀頻率（/proc/cpuinfo、/sys/…/scaling_cur_freq 都讀得到）→ 待辦。
  - 「顯卡驅動版本」回顯卡型號與驅動名稱（i915、nvidia），沒有版本號 → 待辦。
- 做了什麼（reminders.py）：TRIGGER 加上「幫我記（一下／著／住）」「記一下」「別忘了」「不要忘記」；只說哪天沒說幾點（明天、後天＋時段）時，
  照時段定時間（沒時段 9:00、下午 14:00、晚上 20:00…），提案前說「你沒說幾點，Pod 先定這個時間；要別的時間就說…」。照常確認才建立。
  「記一下這個連結」沒有日子，仍是 files/save-link。
- 驗證：pytest 1605 passed；eval route --judge 總代價 7；scratch ux 0。
- 下一步：CPU 現在的頻率、顯卡驅動版本。

### 2026-12-08 #247 Caps Lock 改 Esc 用 kb_options；「有沒有在背景下載東西」看網路活動（desktop/keyboard-remap）

- 情境（dry-run 測試 daemon，18:22–18:30，寫進 routing.jsonl）：圖縮小一點、這個月用多少流量、螢幕錄影怎麼開始、caps lock 改成 esc、有沒有在背景下載東西、電腦好熱。
- 問題：
  - 「我想把 caps lock 改成 esc」模型 9.3 秒說這台沒有能做的工具（Hyprland 的 input.kb_options 就能做：caps:escape）。
  - 「有沒有在背景下載東西」模型 19.8 秒把「背景」理解成桌布、教 wget——network/activity 就是在回答這個。
  - 「螢幕錄影怎麼開始」提案 `wf-recorder -o …`（錄影不會停、沒有可見指示；錄影 plugin 是否 opt-in 仍待使用者，沒動）。
- 做了什麼：`recipes/desktop/keyboard-remap.toml`（唯讀）：現在的 kb_options、改 hyprland.lua 的哪裡、常用選項（caps:escape、caps:ctrl_modifier、ctrl:swapcaps、
  caps:escape_shifted_capslock，都在 base.lst 確認過）；network/activity 加例句「有沒有在背景下載東西」。
- 驗證：pytest 1604 passed；eval route --judge 總代價 7；scratch ux 0（新增 f247-1、f247-2）。
- 下一步：繼續挑情境。

### 2026-12-08 #246 序號、UUID 照實說要 root；「請確認是否需要…」也算追問（feat/serial）

- 情境（#245 看到）：「這台的序號」「我的 uuid」交給模型，說 /sys/class/dmi/id/ 沒有序號欄位（有，權限 0400 root）、沙箱擋住了，
  後面再追問「請確認是否需要我協助查詢其他硬體資訊…？」。
- 做了什麼：
  - `recipes/system/serial-number.toml`（唯讀）：先說廠牌型號；序號讀得到就列出，讀不到就說只有 root 能讀、給 `sudo cat …`（只顯示）、機身貼紙與 BIOS 也看得到。
  - `fallback.OFFER` 開頭允許「請確認」「請問」（「請確認是否需要我協助…」之前沒擋到）。
- 驗證：pytest 1604 passed；eval route --judge 總代價 7；scratch ux 0（新增 f246-1、f246-2）。
- 下一步：繼續挑情境。

### 2026-12-08 #245 螢幕解析度、更新率、縮放（display/monitors）

- 情境（dry-run 測試 daemon，18:15–18:20，寫進 routing.jsonl）：我的 uuid、這台的序號、螢幕解析度多少、幾個視窗開著、裝了幾個套件、清一下快取。
- 問題：
  - 「螢幕解析度多少」被 brightness-status 接走，回「螢幕亮度：15%」。
  - 「這台的序號」：模型說查不到（/sys/class/dmi/id/product_serial 要 root），還多一段「是否需要我協助查詢…」的 query（#243 的過濾看的是最後一段 query 的子句，這句的 offer 在句首「請確認是否需要」，沒擋到）。
- 做了什麼：`recipes/display/monitors.toml`（唯讀）：hyprctl monitors -j → 每個螢幕的名稱、解析度、更新率、縮放（縮放 ≠ 1 時附實際可用的大小）、型號與位置。
  例句一開始有「外接螢幕的解析度」，r019「外接螢幕沒有畫面」被直接採用（代價 10），換掉後回到 7。
- 驗證：pytest 1603 passed；eval route --judge 總代價 7；scratch ux 0（新增 f245-1、f245-2）。
- 下一步：OFFER 加上「請確認是否需要」；序號要 root 時照實說、給 sudo 指令（只顯示）。

### 2026-12-08 #244 產生密碼直接放進剪貼簿，不顯示（desktop/password-generate）

- 情境（#243 看到；dry-run 測試 daemon，18:12–18:15）：幫我產生一個密碼、給我一組 32 位的隨機密碼、wifi 密碼是什麼。
- 問題：模型提案 `openssl rand -hex 16`：只有 0-9a-f、帶一條警告，而且執行後密碼會印在對話框、寫進 actions.jsonl 與 Ctrl+L 的 log。
- 做了什麼：`recipes/desktop/password-generate.toml`：int slot length（預設 20，8–128；「32 位」從句子抽）；Python secrets 產生（大小寫、數字、-_.!@#%，
  保證大寫、小寫、數字至少各一），**經過管線直接交給 `wl-copy --sensitive`**，Pod 只說「放進剪貼簿了，沒有顯示也沒有記下來」。confirm never（只改剪貼簿）。
  用假的 wl-copy 在 scratchpad 測過長度與範圍檢查，沒有動使用者的剪貼簿。「wifi 密碼是什麼」仍是 wifi-show-password。
- 驗證：pytest 1603 passed；eval route --judge 總代價 7；scratch ux 0（新增 f244-1、f244-2）。
- 下一步：繼續挑情境。

### 2026-12-08 #243 句尾的「是否需要…」拿掉；「今天是第幾週」直接答（feat/offer-tail）

- 情境（dry-run 測試 daemon，18:08–18:15，寫進 routing.jsonl）：1 美元等於多少台幣、100 公里幾英里、產生一個密碼、我的 uuid、今天是第幾週、翻譯 hello world。
- 問題：
  - 匯率回答後面多一段 query「這筆匯率是根據 …的資料，是否需要進一步確認其他來源…？」——OFFER 只看句首，這句的「是否需要」在後面的子句。
  - 「今天是第幾週」交給模型 6.9 秒（答對了，但 Pod 自己就知道）。
  - 「幫我產生一個密碼」提案 `openssl rand -hex 16`（帶一條警告；之後可以做成 curated：產生後放剪貼簿）。
- 做了什麼：`without_trailing_offer` 也看最後一段 query 的最後一個子句；`reminders.WEEK_QUESTION`：「今天是第幾週」「這週是今年的第幾週」
  →「今天是 2026 年第 50 週（ISO 週，12/07（一）到 12/13（日））」，0.0 秒。
- 驗證：pytest 1603 passed；eval route --judge 總代價 7；scratch ux 0。
- 下一步：產生密碼的 curated recipe。

### 2026-12-08 #242 看記下來的連結（files/show-links）

- 情境（dry-run 測試 daemon，18:05–18:10，寫進 routing.jsonl）：我的連結清單、port 3000 的程式、幫我開 obs、最近有什麼錯誤訊息、這週打了多少字、解釋 chmod 755。
- 問題：「我的連結清單」交給模型 7.6 秒，答「~/.config/links 裡沒有」——那是它編的位置，#240 記在文件資料夾的「連結.md」。其他幾句正常。
- 做了什麼：`recipes/files/show-links.toml`（唯讀）：列「連結.md」最近 10 個（新的在前）、共幾個；沒有檔案就說怎麼記。在 scratchpad 的假家目錄跑過（有、沒有）。
- 驗證：pytest 1601 passed；eval route --judge 總代價 7；scratch ux 0（新增 f242-1、f242-2；f240 的「記一下這個連結」仍是 save-link）。
- 下一步：繼續挑情境。

### 2026-12-08 #241 「滑鼠速度調快一點」直接調一格（desktop/mouse-speed-step）

- 情境（#240 看到；dry-run 測試 daemon，18:00–18:05）：滑鼠速度調快一點、滑鼠太慢了、觸控板慢一點、怎麼改滑鼠速度。
- 問題：「滑鼠速度調快一點」走 desktop/mouse-speed（唯讀說明），只列出靈敏度 0、裝置名稱、暫時改的指令——使用者要的是調。
- 做了什麼：`recipes/desktop/mouse-speed-step.toml`：enum way（快／慢）；讀 input:sensitivity，±0.2（夾在 -1～1），`hyprctl eval "hl.config({input = {sensitivity = …}})"`
  （語法用目前的值 0 實際跑過一次，沒有改到使用者的滑鼠）；到頂了就說「已經是最快了」。和亮度、音量一樣 confirm never（暫時的，重新載入設定就恢復）。
  問「怎麼改」「滑鼠太慢了」仍是原本的說明。
- 驗證：pytest 1601 passed；eval route --judge 總代價 7；scratch ux 0（新增 f241-1、f241-2）。
- 下一步：繼續挑情境。

### 2026-12-08 #240 「把這個網址存起來」記到連結清單（files/save-link）；句子裡的網址填得進 slot

- 情境（dry-run 測試 daemon，17:56–18:05，寫進 routing.jsonl）：把網址存起來、滑鼠速度調快一點、把螢幕關掉、home 有多少 git repo、電池健康度、現在用哪個 shell。
- 問題：「幫我把這個網址存起來 https://…」兩次都交給模型，說「沒有能儲存網址的工具」，建議瀏覽器書籤或 curl 下載頁面。
  另外：「滑鼠速度調快一點」只列出狀態和暫時改的指令，沒有提案（待辦）。
- 做了什麼：
  - `recipes/files/save-link.toml`：在文件資料夾的「連結.md」最後加一行「- 日期  網址」（沒有就建立），回報共幾個連結。只加一行，confirm never。
    url slot 有 pattern（http/https），也可以從剪貼簿取。
  - `slots.from_sentence`：有 pattern 的 string slot 也試空白分開的 ASCII 整段（網址有 : / ? =，原本的英文詞切法會切斷，所以一直改問）。
- 驗證：pytest 1601 passed；eval route --judge 總代價 7；scratch ux 0（新增 f240-1、f240-2）；在 scratchpad 的假家目錄跑過腳本。
- 下一步：「滑鼠速度調快／調慢一點」直接提案改靈敏度。

### 2026-12-08 #239 kitty 的字大小：快捷鍵＋改原本那行（desktop/terminal-font-size）

- 情境（#238 看到）：「怎麼讓 kitty 字大一點」模型提案 `echo 'font_size = 14' >> kitty.conf`——kitty.conf 已經有 `font_size 12`，會多一行（最後一行為準，之後改原本那行反而沒用）；
  也沒提 Ctrl+Shift+= 就能馬上放大。
- 做了什麼：`recipes/desktop/terminal-font-size.toml`（唯讀）：讀 kitty.conf 現在的 font_size（12 pt），
  說馬上放大縮小的快捷鍵（Ctrl+Shift+= / - / Backspace）與改預設的方法（改原本那行，Ctrl+Shift+F5 重新載入）。不替使用者改設定檔。
- 驗證：pytest 1600 passed；eval route --judge 總代價 7；scratch ux 0（新增 f239-1、f239-2）。
- 下一步：繼續挑情境。

### 2026-12-08 #238 「我今天要做什麼」照實說沒有行事曆，列 Pod 的提醒（reminders.wants_agenda）

- 情境（dry-run 測試 daemon，17:49–17:55，寫進 routing.jsonl）：早安、我今天要做什麼、把網址存起來、kitty 字大一點、筆電型號、GPU 型號。
- 問題：「我今天要做什麼」交給模型 11.5 秒，答「今天有 17 個檔案被修改，集中在 tldr/wine-reg-…」「目前沒有播放器在播歌」——文不對題。
  另外：「把網址存起來」說沒有工具（可以寫進檔案或剪貼簿，待辦）；「kitty 字大一點」提案 `echo 'font_size = 14' >> kitty.conf`（可能重複一行；
  Ctrl+Shift+= 就能即時放大，沒提）。
- 做了什麼：`reminders.AGENDA_Q`：「我今天要做什麼」「今天有什麼行程」「我的待辦／行事曆」→「Pod 沒有接你的行事曆或待辦清單，只看得到 Pod 自己設定的提醒。
  要記事情可以說『下午三點提醒我交報告』」＋ Pod 的提醒清單（唯讀，0.0 秒）。「提醒我等一下要做什麼」「我今天要做什麼報告」不算。
- 驗證：pytest 1600 passed；eval route --judge 總代價 7；scratch ux 0。
- 下一步：kitty 字體大小的 curated 回答（快捷鍵＋設定檔）。

### 2026-12-08 #237 備份資料夾到外接硬碟（files/backup-to-drive）

- 情境（#236 看到；dry-run 測試 daemon，17:45–17:55，寫進 routing.jsonl）：怎麼把 ~/notes 備份到外接硬碟、把文件資料夾備份到隨身碟。
- 問題：模型說 ~/notes 不存在要先 mkdir，再把 tar 寫到家目錄——不是外接硬碟。
- 做了什麼：`recipes/files/backup-to-drive.toml`：找 /run/media/$USER（udisks 掛載的地方）底下可寫的磁碟；沒有就說「插上、在檔案管理員裡打開一次之後再說一次」，
  好幾個就列出來請使用者先退出不用的；剛好一個就 `rsync -a 來源/ 磁碟/備份/<名稱>/`（第二次只補新的、改過的，不刪）。confirm always。
  在 scratchpad 模擬的掛載點上跑過（一個、兩個、沒有）。「文件資料夾」靠 #216 的 XDG 名稱對到 ~/Documents，提案寫「（Documents）」。
  例句一開始有「~/notes」，r054「幫我寫一個每天備份 ~/notes 的 script」被直接採用（代價 10），改掉例句後回到 7。
- 驗證：pytest 1599 passed；eval route --judge 總代價 7；scratch ux 0（新增 f237-1、f237-2）。
- 下一步：繼續挑情境。

### 2026-12-08 #236 tldr 的按鍵範例變成回答，不再問「要填什麼」（importers/tldr.py）

- 情境（dry-run 測試 daemon，17:41–17:50，寫進 routing.jsonl）：docker 怎麼用、vim 怎麼存檔離開、port 8080 被誰佔用、~/notes 備份到外接硬碟、截圖存在哪、鍵盤背光打開、less 裡面怎麼搜尋。
- 問題：
  - 「vim 怎麼存檔離開」：階段一直接採用 tldr/vim/save-and-quit…，那個範例是 `{{<Esc><Z><Z>|<Esc><:>x<Enter>|…}}`——整個是佔位符（在 vim 裡按的鍵），
    匯入時變成 argv 只有一個 slot 的 command，Pod 問「要填什麼？（範例是 <Esc><Z><Z>|…）」。tldr 裡有 84 個這種範例（vim、less、cava、tmux…）。
  - 「把 ~/notes 備份到外接硬碟」：模型說 ~/notes 不存在要先 mkdir，再把備份寫到家目錄，不是外接硬碟（4B，待辦）。
- 做了什麼：`tldr.to_recipe`：範例的指令以佔位符開頭時改產生 answer recipe：「vim：儲存並且離開——在 vim 裡按 <Esc><Z><Z> 或 <Esc><:>x<Enter> 或 …（是按鍵，不是終端機指令）」。
  `pod-dev import tldr` 重建（9206 份，84 份變成 answer），`index build` 不用重算向量（例句沒變）。
- 驗證：pytest 1599 passed；eval route --judge 總代價 7；scratch ux 0。
- 下一步：繼續挑情境。

### 2026-12-08 #235 「X 怎麼裝」而這台已經裝了：先說已經裝了（feat/already-installed）

- 情境（dry-run 測試 daemon，17:38–17:45，寫進 routing.jsonl）：docker 怎麼裝、rust 怎麼安裝、怎麼裝 nodejs、要怎麼安裝 obsidian。
- 問題（#234 看到）：三個都已經裝了，模型卻提案 `docker --version`、講 cargo 怎麼開專案、或去網路查 rustup（6–12 秒）。
- 做了什麼：`agent.already_installed`（工具模式開始前）：問安裝（怎麼／如何／要怎麼＋安裝／裝、安裝方法…）、句子裡只有一個英文名稱、
  而 pacman 本機資料庫有這個套件（或 PATH 上有這個指令）時，直接回「docker 這台已經裝了（docker 1:29.9.2-1），不用再裝。要看怎麼用，說「docker 怎麼用」」，
  不呼叫模型（0.2 秒）。`tools.installed`：套件名稱與版本取自 /var/lib/pacman/local 的目錄名。沒裝的（obsidian）照舊交給模型（#234 的官方套件庫提示）。
- 驗證：pytest 1598 passed；eval route --judge 總代價 7；scratch ux 0。
- 下一步：繼續挑情境。

### 2026-12-08 #234 「怎麼安裝 X」先看官方套件庫；「docker 怎麼裝」不再被當成查指令歷史（feat/repo-packages）

- 情境（dry-run 測試 daemon，17:34–17:45，寫進 routing.jsonl）：rust 怎麼安裝、怎麼裝 nodejs、要怎麼安裝 obsidian、docker 怎麼裝。
- 問題：
  - 「要怎麼安裝 obsidian」：search_packages 只查已安裝的（pacman -Qs），沒結果，模型就建議 AUR 的 `paru -S obsidian`——obsidian 在官方 extra。
  - 「docker 怎麼裝」：shell-history-search 的例句「我之前怎麼裝 docker 的」太像，階段一直接採用，列出歷史指令。
  - 「rust 怎麼安裝」：查了網路 6.3 秒，回答下載 rustup-init（Arch 有 pacman 的 rustup／rust）；這台其實已經裝了（重跑時改說用 cargo）。
- 做了什麼：
  - `tools._in_repo`：search_packages 的關鍵字本身是官方套件庫裡沒裝的套件名稱時，加一行「官方套件庫裡有、還沒裝的：obsidian（裝法：sudo pacman -S obsidian…不要建議 AUR 或官網的安裝腳本）」。
  - shell-history-search 的例句改成「我之前打過哪個指令裝驅動的」。「我之前怎麼裝 docker 的」現在判成 pacman-log-query（何時裝的）——兩個都說得通，scratch 檔加 also。
- 驗證：pytest 1597 passed；eval route --judge 總代價 7；scratch ux 0（新增 f234-1、f234-2）。obsidian 現在回 `sudo pacman -S obsidian`（只能複製）；docker 提案 `docker --version`。
- 下一步：「X 怎麼裝」而 X 已經裝了時，先說已經裝了。

### 2026-12-08 #233 「把 zen 關掉」：照按 ✕ 的方式關視窗（desktop/close-app）；摘要式提案要寫出填好的值

- 情境（dry-run 測試 daemon，17:28–17:35，寫進 routing.jsonl）：幫我把 zen 關掉、關掉藍牙、把 wifi 關掉、關掉 Pod。
- 做了什麼：
  - `recipes/desktop/close-app.toml`：`hyprctl dispatch "hl.dsp.window.close({ window = 'class:^…$' })"`（Lua 設定的寫法，DeepWiki 查 hyprwm/Hyprland 的測試確認）——
    和按 ✕／Super + C 一樣請程式自己關，有沒存的東西它會先問；不是 kill。比對 class／initialClass（「zen」對到 zen）；沒開著就列出現在開著的視窗。
    confirm always。在自己開的 kitty（--class podtestclose）上實際關過；不動使用者的視窗。
  - #228 的摘要式提案只寫 recipe 標題（「要執行『關掉某個程式的視窗』嗎？」），看不出要關的是 zen——確認的人要知道對象。
    `_proposal_text` 加上填好的 slot 值（路徑只寫檔名）：「要執行「關掉某個程式的視窗」（zen）嗎？（完整指令在 ▸ 解說）」。
    做這個時發現 brain.py 沒有 import PathSlot（只在這個新分支用到，測試補上了）。
- 驗證：pytest 1596 passed；eval route --judge 總代價 7；scratch ux 0（新增 f233-1、f233-2）。「關掉藍牙」「把 wifi 關掉」「關掉 Pod」沒被新 recipe 搶走。
- 下一步：繼續挑情境。

### 2026-12-08 #232 使用者沒說要關，模型不能提案關掉程式（feat/unasked-kill）

- 情境（dry-run 測試 daemon，17:26–17:30）：zen 瀏覽器好慢、幫我把 zen 關掉。
- 問題（#231 看到）：「zen 瀏覽器好慢」模型提案 `pkill zen-bin`，理由是佔 3.8% 記憶體。沒存的分頁、表單會不見，而且慢不一定是它造成的。
- 做了什麼：`fallback.without_unasked_kill`：模型的指令是 pkill／killall／kill，而句子沒有說關掉、結束、強制、kill、退出、停掉時，
  提案拿掉（kind → answer），改成一句「Pod 沒有提案關掉它…想看它用了多少資源說『哪些程式最吃資源』；確定要關再說『把它關掉』」。
- 這次重跑模型沒有再提 pkill（4B 不穩），但兩句的回答都不好：「好慢」說 zen 沒在執行、懷疑 qs；「幫我把 zen 關掉」不知道 zen 是瀏覽器，
  講 Hyprland 的 zen 模式、提案 `hyprctl devices`。
- 驗證：pytest 1595 passed；eval route --judge 總代價 7；scratch ux 0。
- 下一步：curated 的「把某個程式關掉」——`hyprctl dispatch closewindow class:…`（和按 ✕ 一樣，程式有機會問要不要存檔），選項從開著的視窗取。

### 2026-12-08 #231 「昨天下載的」先說那天有沒有（recent-downloads 的 day）

- 情境（dry-run 測試 daemon，17:22–17:30，寫進 routing.jsonl）：硬碟還剩多少、怎麼看程式用了多少記憶體、zen 瀏覽器好慢、昨天下載的檔案、
  hyprland 雙螢幕、電腦開多久了、rust 怎麼安裝。
- 問題：
  - 「幫我找昨天下載的檔案」列了今天、上週的檔案，沒說昨天到底有沒有下載（#53 改成直接列最新的，因為使用者常常說錯日子）。
  - 「zen 瀏覽器好慢」：模型提案 `pkill zen-bin`（關掉使用者的瀏覽器），理由是它佔 3.8% 記憶體——沒有根據 → 待辦。
  - 「rust 怎麼安裝」：建議 curl | sh 的 rustup 安裝腳本，Arch 上有 `pacman -S rustup`；還寫了 `rust --version`（是 rustc）→ 待辦。
- 做了什麼：recent-downloads 加 enum slot `day`（今天／昨天，從句子抽）：有的話先列那天下載的（時間＋檔名）；那天沒有就說「昨天（12/07）沒有下載檔案；
  最近的在下面」再照舊列最新的（保留 #53 的考量）。檔案類型一起篩。
- 驗證：pytest 1594 passed；eval route --judge 總代價 7；scratch ux 0（新增 f231-1、f231-2）。
- 下一步：模型建議關掉使用者的程式（pkill）時要有根據；Arch 上裝語言工具鏈優先建議官方套件。

### 2026-12-08 #230 解說面板裡的指令用等寬字（feat/doc-mono）

- 情境（dry-run 測試 daemon＋UI 副本，17:19–17:25）：把 a.pdf 每頁轉成 jpg → ▸ 解說（文件面板）。
- 問題（#228 看到）：完整指令（十幾行 shell）用內文字型，和說明文字混在一起，看不出哪裡開始是指令。
- 做了什麼：`shell.qml` 的 `documentHtml`：文件面板依段落排版——「完整指令：」「指令：」的段落把標籤做成和對話框標題列一樣的小字距 accent，
  指令本身用等寬字、較亮；有縮排的表格段落也用等寬字；其餘照舊。
- 評分（Extended 情境）：可讀性 3 → 4、視覺層級 3 → 4。
- 驗證：pytest 1594 passed（沒動 daemon）；測試實例截圖確認。
- 下一步：繼續挑情境。

### 2026-12-08 #229 套件庫太久沒同步時說幾天前（recipes/system/pacman-pending）

- 情境（#227 看到）：「最近有什麼套件可以更新」→「根據上次同步的套件庫（10/31 04:00），有 1 個…」；pacman.log 的最後一次 sync 是 10/31，已經 38 天，
  之後的安裝（12/01）沒有同步。Pod 只說「套件庫要同步過才是最新的」，使用者看不出這份清單其實很舊。
- 做了什麼：pacman-pending 算 core.db 的天數：兩天以上在時間後面加「N 天前」；七天以上最後一句改成「已經 N 天沒同步，實際可以更新的應該更多；
  更新系統（sudo pacman -Syu）會先同步再更新（需要 root，Pod 只顯示指令）」。沒有 checkupdates（pacman-contrib 沒裝，要裝套件，只記下）。
- 驗證：在這台跑過（38 天前、1 個）；pytest 1594 passed；eval route --judge 總代價 7；scratch ux 0。
- 下一步：文件面板裡的完整指令用等寬字；可以考慮建議裝 pacman-contrib（checkupdates 不用 root 就能看最新的更新）——要裝套件，記在待辦。

### 2026-12-08 #228 PDF 每頁轉圖片；人寫的長腳本不塞進提案（✋13，依評量標準）（feat/pdf-to-images）

- 情境（dry-run 測試 daemon＋UI 副本，17:10–17:20，寫進 routing.jsonl）：pdf 轉成圖片、把 a.pdf 每頁轉成 jpg（選 ▸ 解說，再取消）。
- 做了什麼：
  - `recipes/convert/pdf-to-images.toml`（pdftoppm，png／jpg，預設 150 dpi）：輸出到 PDF 旁邊的「檔名-頁面」資料夾，已存在就不覆寫。
    在 scratchpad 的 PDF 上跑過：26 頁 → 頁-01.png…
  - 待辦 ✋13（提案顯示整段 shell）：使用者 2026-12-08 給了 UI 評量標準、分數不變差就可以自己調整，所以照做。
    `brain._command_in_explain`：人寫的（curated）recipe 的腳本是多行或超過 120 字時，提案只說「要執行「<標題>」嗎？（完整指令在 ▸ 解說）」，
    ▸ 解說 最後附完整指令（長的開在文件面板）。看的是 recipe 寫的腳本，不是填好路徑後的長度。**模型寫的指令照舊在提案裡完整顯示**（安全模型不變）。
- 評分（提案的情境）：資訊效率 2 → 4（原本 clipboard-image-to-jpg、pdf-to-images 的提案是十幾行 shell，對話框被撐滿）；
  互動與易用性 4 → 4（要看指令多按一次 ▸ 解說）。看到的小問題：文件面板裡的完整指令不是等寬字。
- 驗證：pytest 1594 passed（test_clipboard_recipe 改成新的提案文字）；eval route --judge 總代價 7；scratch ux 0（新增 f228-1、f228-2）；測試實例截圖確認提案與解說面板。
- 下一步：文件面板裡的指令用等寬字；套件庫同步太久時明說幾天前。

### 2026-12-08 #227 「這個 pdf 有幾頁」會問是哪個（files/pdf-info）

- 情境（dry-run 測試 daemon，17:07–17:15，寫進 routing.jsonl）：這個 pdf 有幾頁、換桌布、list comprehension 怎麼寫、ssh key 在哪、有什麼套件可以更新、今天幾號、1234 乘 5678、pdf 合併、pdf 轉成圖片。
- 問題：
  - 「這個 pdf 有幾頁」交給模型，答「這台電腦目前沒有找到任何名稱為 .pdf 的檔案」——沒有情境時該問是哪一個。
  - 「pdf 轉成圖片」：模型提案 `pdfimages -png`，那是抽出 PDF 裡嵌入的圖片，不是把每一頁轉成圖（pdftoppm）→ 下一輪。
  - 「有什麼套件可以更新」：套件庫上次同步是 10/31，已經五週前；Pod 有說「要同步過才是最新的」，但沒說這麼舊。
- 做了什麼：`recipes/files/pdf-info.toml`（pdfinfo，唯讀）：頁數、檔案大小、紙張、標題、作者、是否加密；slot `file`（*.pdf，可從選取的檔案或 cwd 唯一的 PDF 取）。
- 驗證：pytest 1594 passed；eval route --judge 總代價 7；scratch ux 0（新增 f227-1）。
- 下一步：pdf 每頁轉成圖片（pdftoppm）的 curated recipe；套件庫同步太久時明說幾天前。

### 2026-12-08 #226 模型多加的 sudo 拿掉；提案還沒執行就說「已關閉」的段落拿掉（feat/needless-sudo）

- 情境（dry-run 測試 daemon，17:00–17:10，寫進 routing.jsonl）：把 wifi 關掉、wifi 先關一下、把藍牙關掉。
- 問題：
  - 「把 wifi 關掉」（wifi-off recipe 仍擱著，交給模型）：模型寫 `sudo nmcli radio wifi off`，vet 判成要 root → 只能複製。nmcli radio 不需要 root。
  - 「wifi 先關一下」：提案 `nmcli radio wifi off`，前面卻說「已關閉 Wi-Fi 連線」——還沒執行。DONE_CLAIM 只認複製、刪除、建立這類動詞，沒有開關。
  - 另一次模型在沙箱裡試跑 nmcli 失敗，就答「無法關閉 Wi-Fi」（4B 不穩，沒修）。
- 做了什麼（fallback.py）：
  - `without_needless_sudo`：單一程式、沒有管線的指令，程式在一般使用者就能用的名單上（nmcli、rfkill、bluetoothctl、brightnessctl、wpctl、
    pactl、playerctl、hyprctl、makoctl…，或 `systemctl --user`）時拿掉 sudo，▸ 解說 註明「Pod 拿掉了模型加的 sudo」。只會讓權限變少，之後照樣 vet、確認。
  - `drop_done_claims`：有提案的指令時，「已關閉／開啟／切換／重啟／安裝…」也算做了沒做的事；沒有提案時不動（「藍牙已開啟」是狀態）。
- 驗證：pytest 1594 passed；eval route --judge 總代價 7；scratch ux 0。兩句「關 wifi」都提案 `nmcli radio wifi off`（▸ 執行… 列出警告再確認）。
- 下一步：wifi-off 仍擱著（r059）；繼續挑別的情境。

### 2026-12-08 #225 評估也套故障過濾；打開 Wi-Fi、飛航模式上線；開關相反的判斷不採用（feat/eval-problem-filter）

- 情境（dry-run 測試 daemon，16:55–17:05，寫進 routing.jsonl）：打開 wifi、把 wifi 關掉、飛航模式、關掉飛航模式。
- 做了什麼：
  - `cli._eval_route_judge`：說故障的句子（brain.PROBLEM）只讓判斷看診斷類的候選，和 daemon 一樣（#202 只在 daemon 裡）。r006「csie 的網路一直斷」因此不再受候選第三名影響。
  - #220 擱著的 recipe 放回三份：network/wifi-on、network/airplane-mode、network/airplane-mode-off。
  - `judge.opposite_switch`：句子要關、判斷選了標題是「打開／開啟」的（或反過來）就不採用。沒有 wifi-off 時「把 wifi 關掉」判斷選了 wifi-on——方向相反，比不回答更糟。
- 還擱著：network/wifi-off（`experiments/recipes-pending/`）。加進來 r059「wifi」的候選前三名就被兩個開關佔掉（代價 9–10），換例句、關鍵字都一樣。
  「把 wifi 關掉」現在交給模型，模型提案 `sudo nmcli radio wifi off`（不需要 sudo，Pod 只能讓使用者複製）——下一步要處理。
- 試過不採用：故障過濾後從整個排名補滿三個診斷類候選（r006 改選 wifi-drops，代價 10）。
- scratch ux 的 n08／f203-1「wifi 一直斷線」：判斷在 [wifi-diagnose, wifi-drops] 兩個裡選了 wifi-diagnose（它的例句就有「WiFi 一直斷線」），
  兩個都算對（scratch 檔加 also，不是 eval/*.jsonl）。
- 驗證：pytest 1592 passed；eval route --judge 總代價 7；scratch ux 0。
- 下一步：「把 wifi 關掉」不該要 sudo——vet 或提示：nmcli radio 不需要 root。

### 2026-12-08 #224 多段的回答在標題列顯示「2／3」（feat/segment-step）

- 情境（dry-run 測試 daemon＋UI 副本，16:52–17:00，寫進 routing.jsonl）：藍牙耳機連不上（三段：檢查結果、兩個建議）。
- 問題：評量標準的 Diagnostic「問題與建議是否清楚」、Extended「是否容易追蹤進度」各 3：對話框一次一段，讀到第二段時不知道還有幾段、
  建議是不是最後一個；只有 ▼ 表示還有下一段。
- 做了什麼：`DialogBox` 的標題列右邊顯示目前第幾段／共幾段（只有一段時不顯示），等寬小字、muted，不搶內文。
- 評分：互動與易用性 4 → 4（更好預期何時結束，但還沒到 5）；Diagnostic、Extended 的 Content Adaptation 3 → 4。
  看到的小問題：「最近 15 分鐘的紀錄」的 15 分鐘也被 #223 加重了（不是量到的數字），先留著觀察。
- 驗證：pytest 1591 passed（沒動 daemon）；測試實例截圖確認 1／3、2／3。
- 下一步：Ctrl+L 的 log 套數字加重；回到 daemon 的情境測試（#220 擱著的 recipe：讓 eval 也套 PROBLEM 過濾）。

### 2026-12-08 #223 狀態查詢的數字加重（feat/status-figures）

- 情境（dry-run 測試 daemon＋UI 副本，16:48–17:00，寫進 routing.jsonl）：記憶體用了多少、電池還剩多少、溫度多少。
- 問題（#221 的評分）：Status 情境「數據是否突出」只有 3：記憶體的摘要行（共 31.1 GB、還可以用 11.3 GB（36%）、夠用）和下面的程序表一起被整段換成等寬字，
  數字和說明一樣淡；電池、溫度的 % 與 °C 埋在句子裡。
- 做了什麼：`DialogBox.styled`：帶單位的數字（%、°C、GB、MB、W、RPM、小時…）用 selInk＋粗體；多行的狀態報告第一行（摘要）改回內文字型、數字加重，
  只有下面的表格用等寬字。提案的指令（執行 …）不動。
- 評分：視覺層級 4 → 4（主資訊更清楚，但沒有到 5）；Status 情境的 Content Adaptation 3 → 4。其餘不變。
- 驗證：pytest 1591 passed（沒動 daemon）；測試實例截圖確認（記憶體、電池、溫度）。
- 下一步：Ctrl+L 的 log 也套同樣的數字加重；Diagnostic 的問題／建議分開。

### 2026-12-08 #222 Ctrl+L 的完整 log 跟對話框同一套語言（feat/log-style）

- 情境（dry-run 測試 daemon＋UI 副本，16:44–17:00，寫進 routing.jsonl）：記憶體用了多少 → 我好累喔 → 提醒我 10 分鐘後喝水（取消），再 Ctrl+L（`ipc call pod log`）。
- 評分（目前 → 改後）：視覺層級 2 → 4（原本「你：」和 Pod 的段落同字級、同縮排，輪與輪之間分不開；改後每輪以使用者的話開頭、較大較亮，
  上面一條分隔線，Pod 的段落縮排，前綴是小字距標籤）；資訊效率 4 → 4（試過把標籤放在獨立一行，行數多一倍、要捲動，改回同一行）；
  可讀性 4 → 4；互動 4 → 4；視覺一致性 3 → 4（面板的標題列和對話框一樣：上緣 accent 細線、小方塊、字距）。加權 3.40 → 4.00。
  模型寫的標記（本地模型・未經確認）移到段落文字後面，不再插在前綴和文字中間。
- 做了什麼：`shell.qml` 的 logText、`PodPanel.qml` 的標題列（文件面板、地堡預覽也共用）。截圖留在 scratchpad。
- 驗證：pytest 1591 passed（沒動 daemon）；測試實例截圖確認。
- 下一步：Status 的關鍵數字加重；Diagnostic 的問題／建議分開。

### 2026-12-08 #221 用評量標準選對話框：採用 A（feat/dialog-a）

- 使用者 2026-12-08 給了 UI／UX 評量標準（`docs/ui-rubric.md`）：分數不變差就可以自己調整。✋20（A／B）因此不用再等。
- 情境（dry-run 測試 daemon＋scratchpad 的 UI 副本，16:38–16:55，寫進 routing.jsonl）：記憶體用了多少（Status）、我好累喔（閒聊）、
  conda 跟 uv 差在哪（知識問答）、提醒我 10 分鐘後喝水（提案）、藍牙耳機連不上（Diagnostic）。目前與 A 各拍一次（`shots.sh`，截圖留在 scratchpad：
  畫面後面有終端機內容，不進 repo）。
- 評分（1–5；目前 → A）：

  | 項目 | 權重 | 目前 | A | 理由 |
  |---|---|---|---|---|
  | 視覺層級 | 25% | 2 | 4 | 目前「報告：」「（本地模型・未經確認）」和內文同一行、同字重；A 移到上方的小標題列（accent 小方塊＋字距），內文從第一個字開始 |
  | 資訊效率 | 25% | 3 | 4 | 目前選項直排佔兩三行；A 橫排在右下，同一個框少兩行 |
  | 可讀性 | 20% | 4 | 4 | 配色、字型不變（Theme.qml）；左邊兩條細線拿掉後內文左邊界對齊標題 |
  | 互動與易用性 | 20% | 3 | 4 | 橫排按鈕有框、目前的選項 accent 框；左右鍵、Tab 也能移動（原本只有上下） |
  | 視覺一致性 | 10% | 4 | 4 | 同一套深色 NieR 配色；B 的米色底和 nierbar、launcher、Ctrl+L 的 log 不搭，沒有採用 |
  | 加權總分 | | 3.05 | 4.00 | |

  情境適配：閒聊、知識問答一段一兩行，A 的標題列讓本地模型的標記不再擠在句首（Content 3 → 4）；Status 的數字還沒有比說明醒目（3），
  Diagnostic 的「問題／建議」仍靠 報告／提案 兩段區分（3）。
- 做了什麼：`experiments/ui-variants/DialogBox-A.qml` 套進 `ui/DialogBox.qml`；`shell.qml` 選項加上左右鍵與 Tab；dev IPC 多了 `debugAdvance`、`phase`（截圖腳本用）。
  先在副本上測：選項出現時按兩次 → 焦點從「執行」移到「取消」（只選了取消）。
- 驗證：pytest 1591 passed（沒動 daemon，eval 不受影響）；截圖確認。
- 下一步：Ctrl+L 的完整 log 照同一個方向改（標題列、每輪的前綴當小標）；Status 的關鍵數字加重（第一行的 % 或「夠用／不夠」）。

### 2026-12-08 #220 等選項時說別的不再卡住；Wi-Fi／飛航模式 recipe 先擱著（feat/wifi-toggle）

- 情境（dry-run 測試 daemon，16:24–17:10，寫進 routing.jsonl）：全螢幕截圖、把 wifi 關掉、幾個 terminal 開著、闔上蓋子不要休眠、10 分鐘後提醒喝水、我好累喔、conda 跟 uv 差在哪、飛航模式。
- 問題：
  - 「把 wifi 關掉」交給模型，提案 `nmcli dev wifi disconnect`（只斷線、不是關掉），還說讀不到狀態。
  - 「飛航模式」：模型說這台沒有飛航模式（rfkill 就是；/dev/rfkill 對登入的使用者可寫）。
  - wifi-diagnose 問「是哪一個 WiFi？」時，下一句「無線網路關一下」被當成 SSID。
  - 固定選項的問題（開／關）：下一句不管說什麼都回「只能是 開、關」，出不去；「開飛航模式」也不算回答。
- 做了什麼（合併的部分）：
  - `slots.parse_value`：enum 的回答裡剛好提到一個選項就採用（「開飛航模式」→ 開）；兩個都提到不猜。
  - `Brain._answers`：固定選項的 enum 收到不是選項、而且像新要求（REQUEST_WORDS 或直接對到別的 recipe）的句子，放下問題。
  - REQUEST_WORDS 加上開關的動詞（關掉、關一下、打開、開啟、開起來）。
- 擱著的部分：`experiments/recipes-pending/` 的 wifi-on、wifi-off、airplane-mode、airplane-mode-off 四份 recipe。
  單句都對（ux 0），但加進語料後，評估代價 7 → 9～12：r059「wifi」的候選前三名被開關佔掉，模型選了打開 Wi-Fi 或 none；
  r006「csie 的網路一直斷」的第三名換成 airplane-mode，4B 就改選 connection-status（daemon 裡 PROBLEM 只判斷 diagnose，eval 沒有同樣的過濾）。
  試過拿掉 wifi 關鍵字、改例句、單說英文主題時排除會改東西的 recipe（router 層），都沒回到 7。
  下一步：讓 eval 也套 brain 的 PROBLEM 過濾（和 daemon 一致），再把這四份放回來重量。
- 驗證：pytest 1591 passed；eval route --judge 總代價 7；scratch ux 0。

### 2026-12-08 #219 問「誰做的、哪一年」讀了 Wiki 也要查網路（feat/who-asks-web）

- 情境（dry-run 測試 daemon，16:21–16:30，寫進 routing.jsonl）：Hyprland 的作者是誰、Arch Linux 是誰開發的、Linux 是哪一年發布的、systemd 是誰寫的。
- 問題（#218 看到）：「Hyprland 的作者是誰」讀了 Arch Wiki 的 Hyprland 頁（沒寫作者）就算找到了、不查網路，4B 編出 Lennart Poettering。
- 做了什麼：`agent.ORIGIN_QUESTION`／`_needs_web`：問作者、誰開發／寫的、哪家公司、哪一年／什麼時候發布的，只要還沒成功查過網路，
  最後一步前由程式用原句查一次（#213「讀到 Wiki 就不查網路」對這類問題不成立，Arch Wiki 幾乎不寫人和年份）。
- 驗證：pytest 1589 passed；eval route --judge 總代價 7；scratch ux 0。四句都答對（Vaxry、Judd Vinet、1991、Lennart Poettering）。
- 下一步：繼續挑真實情境。

### 2026-12-08 #218 網路搜尋被擋時改用備用引擎與維基百科（feat/search-fallback-engines）

- 情境（dry-run 測試 daemon，16:17–16:40，寫進 routing.jsonl）：葬送的芙莉蓮第二季什麼時候播、今天有什麼新聞、Hyprland 的作者是誰、推薦一部動畫。
- 問題：本機 SearXNG 的一般搜尋只開了 duckduckgo、google cse，兩個今天都被擋（驗證碼、請求過於頻繁）→ 所有 web_search 都失敗，
  Pod 只能說查不到。用 `engines=bing` 指定時查得到，但 bing 時好時壞：有時回空，有時整頁不相干（芙莉蓮回了 Windows 疑難排解），
  有些網址是 SearXNG 沒解開的轉址連結（`http:///go/v1/…`），讀不到。另外 web_search 的年份清理把「2026年12月8日」切成「年12月8日」。
- 做了什麼（plugins/web-search/web.py、agent.py）：
  - 預設引擎 0 筆、而且有引擎沒回應時，改用 `engines=bing` 再查一次（`[web-search] fallback_engines` 可改；brave 常逾時 6 秒，不放）。
  - 和問題沒有共同詞的結果拿掉（英文詞、中文二字詞）；讀不到的轉址連結只留摘要；去掉網頁上簡體的「…閱讀更多」。
  - 都沒有時查中文維基百科的搜尋 API（variant=zh-tw），結果前面註明「新聞、價格這類即時的事查不到」。
  - `without_unsaid_years`：今年的年份留著；年份後面的「年」一起拿掉。
- 驗證：pytest 1588 passed；eval route --judge 總代價 7；scratch ux 0。芙莉蓮、新聞都查得到（1.2 秒、0.5 秒）。
- 看到但還沒修：「Hyprland 的作者是誰」讀了 Arch Wiki 的 Hyprland 頁（沒寫作者）就不查網路，4B 編出 Lennart Poettering。
  #213 讀 Wiki 之後就不查網路，對「誰」「作者」這類問題不成立 → 下一輪。
- 給使用者的建議（不在 repo、沒動）：`~/.config/searxng/settings.yml` 可以多開幾個一般引擎（bing、brave、startpage、wikipedia），重啟容器之後預設引擎就不會全部被擋。

### 2026-12-08 #217 問天氣一律先查天氣工具（feat/weather-first）

- 情境（dry-run 測試 daemon，16:09–16:30，寫進 routing.jsonl）：螢幕太亮、音量調到 30、剛裝的套件、開機失敗的服務、git 預設分支、推薦動畫、明天會下雨嗎、新竹這週末天氣、外面幾度。
- 問題：
  - 「明天會下雨嗎」模型沒用 weather，跑去 web_search。搜尋引擎被擋（驗證碼、請求過於頻繁），結果答「查不到」。
  - 「台北明天會下雨嗎」查完天氣還多查一次網路（1.8 秒），還多一段「web_search 失敗」的警告。
  - 「新竹這週末」：地點取成「新竹這」，wttr.in 查不到；修好之後，4B 又把星期四的預報說成「週末以陰雨為主」，工具結果裡寫了「預報只到星期四」也照樣這樣說。
- 做了什麼：
  - `agent.asks_weather`：問天氣、下雨、帶傘、幾度（不含 CPU、顯卡這類硬體）時，由程式先呼叫 weather，不交給模型挑工具。
    沒說地點時直接問地點；查到之後不再開工具輪；weather 成功也算「找到了」，不觸發網路的 fallback。
  - `agent.beyond_forecast`：問的日子（週末、星期六日、下週）超出預報範圍時，Pod 自己說查不到，附上最近一天的預報，不交給模型。
  - plugin：ground_pattern 允許連著好幾個時間詞（這週末、今天晚上、下週）；weather.py 最後一行寫出預報範圍。
- 驗證：pytest 1587 passed；eval route --judge 總代價 7；scratch ux 0。「台北明天會下雨嗎」8.6 → 5.4 秒。
- 下一步：wttr.in 有些時段的描述只有英文（Patchy rain nearby），交給模型翻譯；web 搜尋常被擋，之後看有沒有更穩的來源。

### 2026-12-08 #216 「下載資料夾」「文件資料夾」聽得懂（feat/xdg-folder-names）

- 情境（dry-run 測試 daemon，16:05–16:20，寫進 routing.jsonl）：藍牙耳機連不上、壓縮成 zip、下載資料夾佔多少空間、我的 IP、開 python 虛擬環境、今天的新聞、上次開機。
- 問題：「下載資料夾佔多少空間」「文件資料夾多大」都列出整個家目錄——disk-usage-top 沒有資料夾 slot，slot 也只認英文的 Downloads。其他句子的表現正常。
- 做了什麼：`slots.xdg_dir`／`named_dirs`：中文的使用者資料夾名稱（下載、文件、圖片／照片、音樂、影片、桌面、範本）＋「資料夾／目錄」
  依 `~/.config/user-dirs.dirs` 對到實際路徑，句子、回答（「下載」）、could_be_answer 都認得；單獨的「下載」「桌面」不算（動詞、工作區）。
  disk-usage-top 多了 `dir`（預設 ~），連檔案一起排（du -a），長檔名截斷。
- 驗證：pytest 1583 passed；eval route --judge 總代價 7；scratch ux 0（新增 f216-1、f216-2）。
- 下一步：「怎麼把這個資料夾壓縮成 zip」沒有情境時只能問（UI 送 context 仍是候選 3）。

### 2026-12-08 #215 這台的數字要有出處（feat/ground-numbers）

- 情境（dry-run 測試 daemon，16:00 前後，寫進 routing.jsonl）：「幫我做個健康檢查」「這台的狀態摘要一下」「獨顯現在幾度」「電腦現在忙不忙」。
- 問題：工具模式的 local 回答會寫出沒查過的數字（溫度幾度、記憶體用了幾 %），看起來像量到的。
- 做了什麼：`agent.drop_ungrounded_numbers`：local 路線的回答裡，帶單位的數字（%、°C、GB、W、小時…）必須出現在模型這輪看過的工具結果或本機事實裡，
  沒有出處的子句拿掉；全部被拿掉時改說「Pod 這次沒有查到這台的實際數字」。temperatures 多一句「獨顯現在幾度」。
- 限制：不帶單位的小整數（「核心數為 16」）不檢查，誤殺代價太高。
- 驗證：pytest 1582 passed；eval route --judge 總代價 7；scratch ux 0（新增 f215-1、f215-2）。
- 下一步：繼續挑真實情境。

### 2026-12-08 #214 一句話兩件事：拆開各走 recipe（feat/compound-requests）

- 情境（15:53–15:56 測試 daemon）：「電池跟溫度狀況如何」交給模型（local），**一個工具都沒呼叫**就編了「電池 82%、使用電池中、健康度 98%、CPU 48°C」
  （實際 100%、接著電源、68%、64°C）；「音量調到 30 然後亮度調到 50」被音量規則接走整句、兩個數字 → 反問「要調到百分之幾」；「先靜音再鎖螢幕」只解說。
- 做了什麼：`brain.split_compound`（「然後／接著／並且／順便／之後／，再」、「先 A 再 B」、「A 跟／和／與 B ＋ 狀況如何／多少…」把尾巴補給每一段）；
  `Brain._compound`：每一段（或去掉尾巴的版本）都要直接對到不同的 recipe（規則層或階段一 Direct）才拆，否則照原句；放在規則層之前。
  `_run_parts` 依序處理，只有「了解／解說」的回答不算在等使用者；中間一段要確認或補值就停，剩下的請使用者之後再說。
  temperatures 加「溫度多少」「電腦的溫度狀況如何」（「溫度」單獨原本 NoMatch）。
- 驗證：pytest 1581 過；eval 代價 7；ux 回歸 0；dry-run：電池＋溫度是真的數字、音量 30＋亮度 50 都調了；「wayland 跟 x11 差在哪」「再小聲一點」不拆。
- 仍然：模型在 local 路線一個工具都沒呼叫就寫出這台的數字——這次是拆句繞過了，但同樣的編造在別的句子還會發生；
  可以在 local 路線「零工具呼叫、回答裡卻有這台的數字（%、°C、GB）」時拿掉那些段落或改說查不到（下一步）。

### 2026-12-08 #213 Wiki 找到了就讀，不必查網路（feat/wiki-before-web）

- 情境（15:48 測試 daemon；量十句常見問題的回應時間）：recipe 都在 1 秒內、「找重複的檔案」3 秒、閒聊 2 秒、天氣 8 秒；「什麼是 btrfs」17.9 秒：
  search_wiki 找到了（1280 字）但模型沒讀章節就收手，#167 的「什麼都沒讀到就自動查網路」觸發，web_search 7.6 秒、只回 81 字（驗證碼）。
- 做了什麼：`agent`：記下最後一次 search_wiki 的結果；knowledge 路線什麼都沒讀到時，先看第一筆的頁面／章節名稱有沒有句子裡的英文詞（`_about`：btrfs → Btrfs），
  有就由程式代讀那一節（`_auto_call("read_section", …)`），讀到了就不查網路；沒有（Wiki 沒有的主題，例如芙莉蓮）照舊查網路。
  第一版沒有相關性檢查，芙莉蓮代讀了不相干的頁面、不再查網路，模型就編了「遊戲裡的女騎士」——#167 要防的就是這個。
- 驗證：pytest 1575 過；eval 代價 7；ux 回歸 0；dry-run：btrfs 17.9 → 7.1 秒（search_wiki＋read_section），芙莉蓮照舊查網路、答案正確。

### 2026-12-08 #212 外接裝置的兩個小錯（feat/dmesg-hint）

- 情境（15:45 測試 daemon；USB、隨身碟、印表機、外接螢幕）：大多正常（沒接隨身碟照實說、USB 清單、CUPS）。
  `files/disks` 沒接時建議「看 dmesg」——這台 `kernel.dmesg_restrict=1`，一般使用者執行 dmesg 是 Operation not permitted；
  「外接螢幕怎麼調成上下排列」→ hdmi-extend-display 只說「拖到旁邊」。
- 做了什麼：disks 改成「用 journalctl -k -n 20 看核心剛剛有沒有偵測到」（實測讀得到）；hdmi-extend-display 補「要上下排就拖到上面或下面」。
- 驗證：pytest 1574 過；eval 代價 7；ux 回歸 0。

### 2026-12-08 #211 最新的是編號最大的那一代（feat/latest-from-results）

- 情境（15:42 測試 daemon）：「nvidia 最新的顯卡是哪張」查了網路（SearXNG 第一筆：「RTX 50 系列、RTX 40 系列等」），模型卻答「最新的仍為 RTX 40 系列」——照自己記得的。
- 做了什麼：`agent.LATEST_WEB` 加一條：結果裡同一個東西有好幾代時，最新的是編號最大的；記得的停在比較早，結果比較新就以結果為準。
- 驗證：pytest 1574 過；eval 代價 7；ux 回歸 0；3 次都答 RTX 50（2 次多加「預計 2026 年後半推出」，是模型自己補的）；「python 最新版」3.15.2；
  「最新的 iphone」那次搜尋引擎全被驗證碼擋（暫時），模型照實說查不到。
- 下一步：模型在查到的事實旁邊自己補「預計…」這類沒有出處的句子；可以考慮 knowledge 的回答只保留有出處的句子（難，先記著）。

### 2026-12-08 #210 Pod 自己吃多少記憶體；清掉漏掉的測試 daemon（feat/pod-resources）

- 情境：#208 的「Pod 吃多少記憶體」答成整台電腦的記憶體（memory-status）。
- 量的時候發現：我測試用的 dry-run daemon 有 7 個還活著（約 2 GB RSS）。`uv run … &` 的 `$!` 是 uv，kill 它不會結束裡面的 python。
  已用 PID 逐一關掉（只有我啟動的、命令列帶 --dry-run 與 scratchpad 路徑的）；之後直接執行 `daemon/.venv/bin/pod-dev`，`$!` 就是 python（驗證過關得乾淨）。
- 做了什麼：新增 curated `pod/resources`（唯讀，只讀 ps）：大腦、畫面、llama-swap、各個 llama-server（從 -hf 取模型名稱；-ngl 99 的另說獨顯約 3–5 GB），合計；
  不跑 nvidia-smi（會叫醒獨顯）。keywords 只留 pod 相關的詞。
- 驗證：pytest 1574 過；eval 代價 7；ux 回歸 0——st70c「哪個程式最吃記憶體」候選多了 pod/resources 後判斷改選 top-processes（標題就是「誰在吃 CPU 與記憶體」，
  也是對的答案），scratchpad 的期望加 also = top-processes。dry-run：大腦 340 MB、畫面 217 MB、模型兩個約 1 GB、合計約 2.8 GB。

### 2026-12-08 #209 「卸載」不是「解除安裝」（feat/unload-wording）

- 情境：#208 的回答「閒置超過 10 分鐘後會自動解除安裝」——s2twp 把簡體的「卸載」一律換成「解除安裝」（uninstall），模型、模組、驅動的 unload 意思不對。
- 做了什麼：`enrich.taiwan_text`：「解除安裝」後面三個字內接模型／模組／驅動／GPU／獨顯／顯示卡／記憶體、或前面是「自動」、或「被解除安裝」接句尾時換回「卸載」；
  「解除安裝軟體」「如何解除安裝 firefox」「軟體被解除安裝了」不動。
- 驗證：pytest 過；eval 代價 7。

### 2026-12-08 #208 問 Pod 自己時附上事實、不查網路（feat/pod-facts）

- 情境（15:30–15:33 測試 daemon）：另一批 Pod 自身的問題：「Pod 會用到 GPU 嗎」→「所有運算在 CPU 上執行」；「Pod 是誰做的」→「虛構的遊戲角色、不是誰做的」；
  「Pod 的外觀可以換嗎」→ 反問要哪一種；「Pod 為什麼有時候回答很慢」→「未載入任何模型」。一題補一份 recipe 補不完。
- 做了什麼：`fallback.POD_FACTS`（Pod 是使用者自己的專案、分層、Qwen3-4B 在 RTX 4060 上跑且閒置卸載、embedding 在 CPU、Quickshell 畫面與可替換的 glb、只有文字、
  會做什麼、不知道就說查不到）；`asks_about_pod`（提到 Pod，或「你是／會／能／可以／有…」）時附在這一句後面（不是 system，別的句子不受影響）。
  問 Pod 又不是閒聊時不進工具模式（之前查了 Wiki 與網路「Pod 會用到 GPU 嗎」，結果蓋過了事實），單次呼叫、route 記成 pod。
  第一版寫「在獨顯 RTX 4060 上跑」，模型讀成「只在執行遠端 AI 模型時用 GPU」；改成獨立一條「會用到獨顯：…在這台的 RTX 4060 上跑（不是遠端）」後 3/3 正確。
- 驗證：pytest 1571 過；eval 代價 7；ux 回歸 0；dry-run：GPU、回答慢、誰做的、外觀、語音都對；「你會講台語嗎」仍是閒聊。
- 仍然：s2twp 把模型的「卸載」換成「解除安裝」（意思變成解除安裝程式）；「nvidia 最新的顯卡」查了網路還是答「RTX 40 最新」。

### 2026-12-08 #207 問 Pod 自己的事；「改成…」不直接採用只會查看的 recipe（feat/pod-self-faq）

- 情境（15:24 測試 daemon）：真實紀錄 15:11 使用者問了三種「你是哪個模型」（#205 合併前），現在都走 pod/about-model。另一批問 Pod 自己的事都答錯：
  「對話紀錄在哪」→ 叫出 Pod 的快捷鍵；「怎麼關掉 Pod」→ 待命；「Pod 的設定檔在哪」→「pod 沒有裝」；「怎麼教 Pod 新的指令」→「沒有學習機制」（有，§4.11）；
  「會不會把資料傳到網路上」→「全部在本機」（網路搜尋會送出查詢）。
- 做了什麼：五份 curated answer：`pod/history`（Ctrl+L、Esc 清掉、private_data/history/）、`pod/privacy`（預設本機；網路搜尋只送查詢、有連網圖示；地堡要預覽同意）、
  `pod/quit`（Esc 退場、systemctl --user stop pod-daemon.service）、`pod/config`（private_data/config.toml、private_data/recipes/、config/llama-swap.yaml）、
  `pod/learn-howto`（記成作法、列出學過的作法、忘掉第 N 個；draft 每次仍會問）。事實都對過程式（learn.py 的 trust、UI 連不上時的訊息）。
- 回歸：加了 5 份 pod/ recipe 之後，「把 git 使用者名稱改成 pod」的 FTS 第二名 pod/autostart 分數變低（「pod」的 IDF 變了），比值過 2 倍，
  階段一直接採用唯讀的 dev/git-identity。修法：`router.demote_lookup_for_change`——句子有「改成／設成／換成…」，階段一卻要直接採用只會查看的 recipe
  （command、read、沒有必填參數，`route_eval.lookup_only`）時降級成 Clarify 交給判斷；brain 與 eval route 都接上。
- 驗證：pytest 1570 過；eval 代價 7；ux 回歸 0（132 句）；dry-run：改名 → navi set 提案、查名稱 → git-identity、關掉 Pod、隱私都對。

### 2026-12-08 #206 「唯讀指令 | grep」在沙箱外跑（feat/readonly-grep-pipe）

- 情境（15:20 測試 daemon）：#202 的「滑鼠游標不見了」——模型的 `hyprctl clients | grep …`、`hyprctl devices | grep -E 'mouse|input'` 是管線，不在白名單，
  整串進沙箱（或被 SANDBOX_BLIND 擋掉），沙箱裡連不到 Hyprland，模型就說「hyprctl 受限於唯讀沙箱」。
- 做了什麼：`tools.split_grep`／`apply_grep`：只有一個管線、右邊是 grep（旗標限 -i -v -E -F -w -c -n、一個樣式、沒有檔名）時拆開：左邊照常 vet，Ready（白名單上的唯讀用法）
  就在沙箱外跑，grep 由 Pod 用 Python 過濾（基本 grep 的 `\|` 換成 `|`）；左邊不是 Ready 時照舊（沙箱或拒絕）。兩個以上的管線、`&&`、轉址都不拆。
  兩個測試原本寫的是「ss -tlnp | grep 8080」「df -h | grep home」「hyprctl clients | grep firefox」要被拒絕：改成用拆不開的版本測拒絕，另外測這三個現在在外面跑。
- 驗證：pytest 1569 過；eval 代價 7；ux 回歸 0；dry-run：兩次的 `hyprctl devices | grep …` 都成功（之前失敗），模型回「游標可見、硬體游標已啟用」。

### 2026-12-08 #205 Pod 自己是哪個模型（feat/pod-about-model）

- 使用者 2026-12-08 回報：問 Pod「是哪個 model backbone」，它說自己不是 LLM，或反問「你是在問哪種深度學習模型」。同 #195：Pod 自己的事，本機模型不可能知道。
- 做了什麼：新增 curated `pod/about-model`（唯讀）：說明 Pod 的分層（規則與 recipe 先處理 → Qwen3-4B-Instruct-2507 回答／判斷／工具模式 → 可選的 Thinking → 遠端要同意），
  語意比對用 Qwen3-Embedding-0.6B；即時問 llama-swap 的 `/running` 列出現在載入的模型與 GGUF（沒在跑、閒置卸載時照實說）。
- 驗證：pytest 1565 過；eval 代價 7；ux 回歸 0；dry-run：「你是哪個 model backbone」「你是 LLM 嗎」「你是用 qwen 嗎」都走它；「你是誰」仍是閒聊。
- 另：#202 的「滑鼠游標不見了」——模型的 `hyprctl clients | grep …`、`hyprctl devices | grep …` 是管線，不是白名單上的單純用法，要進沙箱，
  沙箱看不到 Hyprland 的 socket，所以失敗；`hyprctl monitors`（白名單）成功。可以讓 vet 把「唯讀指令 | grep」拆開：前半在沙箱外跑、grep 在 Pod 裡做（下一步）。

### 2026-12-08 #204 fused_t_min 28.5 → 27（feat/fused-t-min-27）

- 使用者 2026-12-08：「門檻你可以自行調整驗證沒問題的」（✋ 17）。r006「csie 的網路一直斷」的 FTS 一直貼著 28.5（#146 28.58、#203 27.9 → 28.7），每加一份帶「網路」的 recipe 就掉到 NoMatch。
- 做了什麼：`router.Thresholds.fused_t_min` 27.0。
- 驗證：pytest 1565 過；eval 代價 7（沒有任何句子變差；階段一多了幾句 Clarify 交給判斷，判斷都選對）；ux 回歸 0（123 句）。
  副作用：兩路都弱的句子多一些進 Clarify，多一次判斷（warm 約 0.3 秒）。

### 2026-12-08 #203 Wi-Fi 已連上卻常斷（feat/wifi-drops）

- 情境：#201 的「wifi 一直斷線」被 wifi-diagnose（連不上的診斷）接走，先問 SSID。
- 做了什麼：新增 curated `network/wifi-drops`（唯讀；目前訊號、頻段、速率；`iw get power_save`；journal 裡 wpa_supplicant／NM／iwd 過去 24 小時的
  CTRL-EVENT-DISCONNECTED 次數、原因碼對照（3 這台自己斷、4 閒置被踢、6／7 基地台不認得、8 漫遊、15 交握逾時）、最近三次時間；最後一句判讀；不輸出 SSID、MAC）。
  journal 讀得到（使用者在 wheel 群組）。
- 驗證過程：第一版 eval 代價 7 → 12：r059「wifi」被判斷挑成 wifi-drops（keywords 有 wifi）、r006「csie 的網路一直斷」的 wifi-diagnose FTS 從 28.58 掉到 27.9
  （✋ 17 的門檻問題：新文件帶了「網路」「直斷」，BM25 的文件頻率變了）。拿掉 keywords 的 wifi、標題寫明「不是連不上」→ 9；
  例句不用「一直斷」「網路」→ 7（r006 28.7，仍然貼著門檻）。scratchpad 的 ux 回歸檔 n08（我自己標的）改成 wifi-drops。
- 驗證：pytest 1565 過；eval 代價 7；ux 回歸 0；dry-run：「wifi 一直斷線」→ 訊號 44%、省電 off、24 小時 0 次；「wifi 連不上」仍是 wifi-diagnose。
- 再次建議 ✋ 17（fused_t_min 28.5 → 27）：r006 又差一點掉下去，之後加任何含「網路」的 recipe 都可能讓它 NoMatch。

### 2026-12-08 #202 說的是故障時，只挑診斷類的（feat/problem-needs-diagnosis）

- 情境（15:03–15:05 測試 daemon）：#201 的「滑鼠游標不見了」階段一 Clarify [cursor-size, mouse-speed, window-drag]，判斷挑了 mouse-speed（回靈敏度）；
  「螢幕一直閃」Clarify [hdmi-extend-display, screen-off, brightness-up]，挑了 hdmi-extend-display（回外接螢幕設定）。候選裡沒有找原因的，判斷挑了「看起來相關」的。
- 做了什麼：`brain.PROBLEM`（不見、一直閃／斷、閃爍、沒反應、卡住、當機、壞了、沒聲音、連不上、打不開…）：階段一 Clarify 時，判斷只從 tags 或 id 有 diagnose 的候選挑；
  一個都沒有就交給 fallback（工具模式自己查）。階段一 Direct 不動。這段在 brain，`eval route` 不經過，用 dry-run 驗。
- 驗證：pytest 1565 過；eval 代價 7；ux 回歸 0；dry-run：游標不見、螢幕一直閃 → 工具模式（後者查到 PSR 設定）；喇叭沒聲音 → audio-output-diagnose、
  藍牙耳機連不上 → bluetooth-diagnose；「游標太小了」照舊 cursor-size。
- 下一步：「滑鼠游標不見了」模型說「hyprctl 受限於唯讀沙箱」——看它跑了哪個 hyprctl 用法、該不該放進白名單；「wifi 一直斷線」的診斷。

### 2026-12-08 #201 等值的時候說了新的事（feat/slot-escape-new-request）

- 情境（14:59–15:02 測試 daemon；出問題了）：「wifi 一直斷線」→ wifi-diagnose 問「是哪一個 WiFi？」，下一句「螢幕一直閃」被當成 SSID，回「掃描結果中沒有『螢幕一直閃』」。
  其他：「滑鼠游標不見了」→ mouse-speed；「喇叭沒有聲音」只回輸出裝置與音量；「電腦突然變很慢」→ top-processes（對）。
- 做了什麼：`Brain._answers`：沒有格式可驗的值（沒有 pattern 的字串、choices_cmd 的 enum）在兩種情況下不算回答、放下問題當新要求：
  句子裡有描述問題或要求的詞（`REQUEST_WORDS`：幫我、怎麼、一直、不見、卡住、閃、連不上…），或這句話單獨走召回就直接對到另一份 recipe。
  第一版只有後者，「螢幕一直閃」沒有對應的 recipe（NoMatch），所以加了前者。「csie-5G」這種名稱照常當回答。
- 驗證：pytest 1564 過；eval 代價 7；ux 回歸 0；dry-run：「這句不像是剛才那個問題的回答…」。
- 下一步：放下之後「螢幕一直閃」被 hdmi-extend-display 接走（答非所問）；「wifi 一直斷線」需要「已連上卻一直斷」的診斷（訊號、省電、NetworkManager 的斷線紀錄），
  不是 wifi-diagnose（連不上）；「滑鼠游標不見了」；「喇叭沒有聲音」該走 audio-output-diagnose。

### 2026-12-08 #200 閒聊先接住感受（feat/chat-empathy）

- 情境（14:55–14:56；「今天好累」「我心情不好」「壓力好大」「考試考砸了」，每句新 daemon、各兩次）：大多直接反問（「最近有什麼事讓你壓力大嗎？」），
  沒有先回應感受；一次「Pod 不會提供安慰」；#191 拿掉「Pod 沒有…資料」子句後留下「但可以提供…」開頭的轉折詞。
- 做了什麼：chat 段加「使用者說到自己的感受時，第一段先針對那件事回應那份感受（用自己的話），第二段給一個做得到的小建議或問一句；不要說你不會安慰人」。
  第一版附了範例句，結果 8/8 照抄「辛苦了，今天消耗得比較多」——正是 CLAUDE.md「閒聊不放模型會照抄的回答」的理由，改成只描述。
  `without_chat_clock`：前面的子句被拿掉時，下一個子句開頭的「但／不過／可是／然而」一起拿掉。
- 驗證：pytest 1562 過；eval 代價 7；ux 回歸 0；8 次：都先回應感受、接一個具體建議（深呼吸、寫下錯題、喝溫水），句子各不相同。
- 仍然：「理解到你…」偏翻譯腔。

### 2026-12-08 #199 重跑全部真實句子（feat/real-misses-2）

- 情境（14:49–14:52 測試 daemon）：routing.jsonl 裡 12/07 21:00 以來 60 句不重複的真實句子，用現在的程式全部重跑一次：42 句走規則或 recipe（都對），
  18 句交給模型（天氣、最新版本、知識比較、閒聊、動畫），大多合理。還有的：「台式蛋餅的由來」回答裡「擴充套件為更廣泛的日常早餐」；
  「台北天氣今天天氣」接在「今天天氣」（問地點）之後，被 #69 的補句邏輯接成「台北天氣今天天氣今天天氣」；「今天好累」只回「知道。」。
- 做了什麼：`enrich.taiwan_text` 把「擴充套件」後面接為／成／到／至／了／可／性…的一律換回「擴充」（#174 只列了幾個；「瀏覽器擴充套件」不動）；
  `brain._restates`：補句前看這句是不是已經含有上一句的詞（天氣），有就不接。
- 驗證：pytest 1561 過；eval 代價 7；ux 回歸 0；dry-run：「台北天氣今天天氣」照原句路由。
- 下一步：閒聊的同理心（「今天好累」→「知道。」）。

### 2026-12-08 #198 從真實紀錄找錯：「現在時間」、「我要問的不是這個」、待命的快捷鍵（feat/real-misses）

- 情境：讀 routing.jsonl 裡使用者今天實際問的句子（排除 loop 測試的時段）。答錯或繞路的：14:26「現在時間」→ desktop/copy-datetime（把時間複製到剪貼簿；
  10:57 同一句交給模型）；14:28「讓 pod 暫時待在旁邊的快捷鍵是什麼」→ Super + / 的叫出快捷鍵；14:28／14:30 問 Pod 待機（#195 補 pod/dock 後已正確）；
  14:29「我要問的不是這個」→ 沒被當成回饋，交給模型（dry-run 時模型回了時間）；13:45「今天天氣」沒地點會問、「台北天氣今天天氣」正常；剪貼簿正常。
- 做了什麼：`reminders.TIME_QUESTION` 收「現在時間／目前的時間」（「幫我複製現在時間」仍是 copy-datetime）；`feedback.WRONG` 收前綴「我要問的／你說的…」
  與「不是這樣／不是我問的／答非所問」（「不對稱加密是什麼」不算）；pod/dock 加「讓 pod 暫時待在旁邊的快捷鍵是什麼」（「叫出 pod 的快捷鍵」仍是 Super + /）。
- 驗證：pytest 1559 過；eval 代價 7；ux 回歸 0；dry-run 三句都對。
- 下一步：之後每隔幾輪看一次真實紀錄——它比我假想的句子更能找到使用者真的會撞到的問題。

### 2026-12-08 #197 多張圖片合成 PDF（feat/images-to-pdf）

- 情境：#194 的「怎麼把多張圖合成一個 pdf」被 pdf-merge（合併 PDF）接走。
- 做了什麼：新增 curated `convert/images-to-pdf`（requires magick；同 pdf-merge 以資料夾為單位：jpg／jpeg／png／webp 照檔名排序、一張一頁、-auto-orient，
  輸出「圖片合併.pdf」，已存在就不覆蓋；write、undo rm）。在 scratchpad 用兩張產生的圖測過：2 頁、大小寫副檔名都收、txt 不收。
- 驗證：pytest 1550 過；eval 代價 7；ux 回歸 0（「合併 pdf」仍是 pdf-merge）。
- 下一步：等使用者挑對話框版本（✋ 20）；繼續找情境。

### 2026-12-08 #196 對話框的外觀版本（experiments/ui-variants）

- 情境：使用者說對話框與 Ctrl+L 的框不夠美觀（#195）。14:37–14:39 在 scratchpad 的 UI 副本＋dry-run daemon 上截圖：目前的對話框是深色長方形、左邊兩條細線、
  前綴「報告：」接在第一行文字前、選項是直排清單；log 框是一般的深色小視窗。配色與字型是使用者 10/20 選的（Theme.qml，沿用 nier-launcher）。
- 做了什麼：只改 DialogBox.qml，做三個版本、同一句（記憶體）截圖：A（原配色，前綴獨立成標題列、選項右下橫排、上緣一條 accent 線）、
  B（NieR 米色 #d2cdb6、墨色 #3e3b33／#4b4840、標題列反白、內框細線、選中的選項反白）、C（無框字幕式——在雜亂的背景前讀不到字，淘汰）。
  QML 與對照圖放在 `experiments/ui-variants/`（不在 ui/，使用者的 Pod 不會熱重載）。repo 的 ui/ 沒有改。
- 下一步：等使用者挑（✋ 20）；挑定後套進 ui/DialogBox.qml，並照同一個方向改 PodPanel（Ctrl+L）。

### 2026-12-08 #195 使用者回饋：「了解」預設、Pod 自己的待命（feat/ok-first、feat/pod-dock-howto）

- 使用者 2026-12-08 提了三件：(1) 選項預設焦點在「解說」，大多時候想選「了解」；(2)「要怎麼讓 pod 變成待機狀態」回答成 systemd 的待機（電腦休眠），
  文不對題是不是模型太弱、要不要試 MoE；(3) 對話框與 Ctrl+L 的框不夠美觀。
- 做了什麼：
  - (1) `brain.options_for`：AnswerNote 改成「了解／解說」、ModelCopyOnly 改成「了解／複製／解說」（UI 停在第一個選項）；BunkerOffer 依最後一個是不是取消決定地堡放哪。
    提案（執行／解說／取消）不動：那邊的第一個是動作本身。測試裡寫死順序的 9 處改成新順序。
  - (2) 新增 curated `pod/dock`（answer）：Pod 的待命是什麼、目前只有 `qs -p ~/pod-assistant/ui ipc call pod dock`、Super + / 或點 Pod 叫回、Esc 會清掉對話。
    「讓電腦待機」仍是 power/suspend。
- 分析 (2)：這句是 Pod 自己的事（design.md §4.7 的 UI 狀態），任何模型——包括更大的 MoE——都不可能知道，必須由 recipe 告訴它；
  這輪看到的文不對題大多是同一類：缺這台／Pod 自己的事實（#171 venv、#177 unit 名稱、#193 shell）或判斷亂填 slot（#179、#189、#194），換模型解決不了。
  真的屬於模型能力的是：工具結果的提示不照著走（#177 1/6）、閒聊單調、網路結果拼湊（#173）。MoE（例如 Qwen3-30B-A3B，Q4 約 17 GB）放不進 6 GB VRAM，
  要靠 CPU 跑 expert（RAM 31 GB，夠，但會和瀏覽器搶），值得在固定的句子組上 A/B（工具模式的 tools_bench、chat_eval），記在 ✋ 21 等使用者決定要不要下載。
- 驗證：pytest 1550 過；eval 代價 7；ux 回歸 0；dry-run：待命那句回 Pod 的待命、「讓電腦待機」提案 systemctl suspend（取消）。
- (3) 記在 ✋ 20：做 2–3 個版本截圖讓使用者挑。

### 2026-12-08 #194 格式名稱不是檔名（feat/format-is-not-a-file）

- 情境（14:31–14:32 測試 daemon；怎麼做）：「tar.gz 怎麼解壓縮」判斷選了 navi 的 extract-a-tar-using-gzip，把 targz_file 填成「tar.gz」，提案 `tar xzf tar.gz`；
  「怎麼把多張圖合成一個 pdf」被 pdf-merge（合併 PDF）接走；裁影片、md5、rsync 由模型解說，正常。
- 做了什麼：`slots.accept`：檔案、路徑類的 slot（path，或名稱含 file／archive／image／input／output）值只是格式名稱（tar.gz、zip、pdf…）就丟掉；
  問作法又缺值時照 #122 交給模型解說。
- 驗證：pytest 1550 過；eval 代價 7；ux 回歸 0；dry-run：模型解說 `tar xzf file.tar.gz` 與 -C。
- 下一步：圖片合成 PDF（magick 有裝）。

### 2026-12-08 #193 shell 分清楚終端機的與登入的；測試用的 hyprctl 讀得到真的狀態（feat/shell-info）

- 情境（14:27–14:29 測試 daemon；查狀態、做事）：「有幾個視窗開著」「滑鼠速度調快一點」執行失敗、「外接螢幕的解析度」模型說查不到——
  都是測試環境的假 hyprctl 一律回「ok」造成的（不是 Pod 的問題）。把 scratchpad 的假 hyprctl 改成唯讀的子指令（monitors、clients、getoption…）交給真的、
  dispatch／keyword 才假裝，三句都正常了。「這台用的是什麼 shell」模型只跑了 `which bash` 就答 zsh：碰巧對（kitty.conf 設 `shell /usr/bin/zsh`），但登入 shell 是 bash。
  也表示 #184 的 path-env 讀的是 bash 的 PATH，和終端機裡的 zsh 不同（zsh 的 PATH 有重複的 ~/.local/bin、~/.cargo/bin）。
- 做了什麼：新增 curated `system/shell-info`（終端機設定的 shell：kitty／foot／ghostty／alacritty；登入 shell；兩者不同時都說；列出 rc 檔）；
  `system/path-env` 改成終端機設定的 shell 優先。
- 驗證：pytest 1549 過；eval 代價 7；ux 回歸 0；dry-run：「終端機開的是 zsh（…kitty.conf）」「登入 shell 是 bash…」。
- 下一步：繼續找情境。

### 2026-12-08 #192 閒聊不主動提議笑話、謎語（feat/chat-no-joke-offer）

- 情境（14:24 測試 daemon；同 #191 的四句，每句新 daemon、各兩次）：#191 之後 8 次裡 3 次以「要不要聽冷笑話／謎語？」收尾。
  INTRO 的 chat 段有一大段在教怎麼寫笑話、謎語（使用者要求創作時用），模型沒被要求也往那裡帶。
- 做了什麼：chat 段加「使用者沒要求時，不要主動提議講笑話、謎語或故事；接話時問跟使用者說的那件事有關的」。
- 驗證：pytest 1549 過；eval 代價 7；ux 回歸 0；8 次：主動提議 3 → 1（「好無聊」問要不要冷幽默／小故事／謎語，在這句算合理）；「講個笑話」照樣直接講。
- 仍然：一次「機器人沒有感應到時間的流逝，但這一刻。」——#191 拿掉時間子句後留下沒講完的「但這一刻」。
- 下一步：繼續找情境（這幾輪偏閒聊，下一輪換回查狀態／做事）。

### 2026-12-08 #191 閒聊不報沒被問的日期時間（feat/chat-no-clock）

- 情境（14:19–14:21 測試 daemon；「今天好累」「早安」「好無聊」「我心情不好」）：同一個 daemon 連問 16 句，16/16 先報「今天是 2026 年 12 月 8 日，星期二，台灣時間 14:19」
  （#190 在 INTRO 加的「時間用台灣時間」放大了這件事；同一次叫出的對話紀錄也讓後面的回答照抄前面的）。每句用新的 daemon：8 次裡 6 次報日期時間，
  「我心情不好」還附「Pod 沒有查到當前的系統狀態或情緒資料，僅依語句回應」。
- 做了什麼：INTRO 拿掉「時間用台灣時間」（留幣別）；`messages` 的時間行標成「（背景，使用者問到日期或時間才提）」；
  `fallback.without_chat_clock`：閒聊裡報日期時間的子句（今天是／時間是 …月、YYYY 年 M 月 D 日、HH:MM、單獨的「星期二」）與「沒有查到…資料／僅依…回應」拿掉，
  只拿子句（「早安，今天是…」留「早安。」），整段都是時留著。問時間的句子走規則層，不受影響。
- 驗證：pytest 1549 過；eval 代價 7；ux 回歸 0；每句新 daemon 8 次：報日期時間 6 → 0（「機器人沒有時間感」不算）。
- 仍然：4B 的閒聊很常以「要不要聽冷笑話／謎語？」收尾（8 次裡 3 次），單調；之後用 experiments/chat 量。
- 教訓：探測閒聊要每句用新的 daemon（或 dismiss），否則對話紀錄讓模型模仿自己前一句，結果失真。

### 2026-12-08 #190 閒聊不推銷、query 要是問句、匯率預設新台幣（feat/chat-offers）

- 情境（14:14–14:16 測試 daemon；閒聊、即時資訊）：「今天好累」→「是否需要我幫你關閉不必要的服務或調低螢幕亮度？」（推銷功能，CLAUDE.md 下一步 8）；
  「你是誰」→「你希望我以什麼方式協助你？」；匯率把「若需即時匯率，建議查看台灣銀行」標成 query（UI 寫「詢問」）；
  重跑一次「美元匯率多少」回了美元對**人民幣**；笑話裡有「宕機」。天氣、推薦書、你會做什麼正常。
- 做了什麼：`fallback.tidy_tags`：不是問句的 query 改成 report；閒聊最後一段是「要我幫你…／以什麼方式協助」這類提供服務的 query 就拿掉（真正的接話，
  「你更喜歡…？」「要再講一個嗎？」留著）。INTRO 加「使用者在台灣：沒說的話，錢用新台幣、時間用台灣時間」；web-search plugin 的 `localize`：
  問匯率、只提到一種貨幣又不是台幣時，查詢補「新台幣」。`_TAIWAN` 加「宕機」→「當機」。
- 驗證：pytest 1548 過；eval 代價 7；ux 回歸 0；dry-run：美元、日幣都對新台幣（模型自己的查詢就帶了新台幣），「今天好累」沒有推銷。
- 下一步：「今天好累」曾回「系統時間為 …」，閒聊的同理心仍弱（下一步 8，chat_eval 可量）。

### 2026-12-08 #189 依類型搬下載資料夾的檔案；判斷的 enum 值要是句子提到的（feat/move-by-type）

- 情境（14:10–14:11 測試 daemon）：#188 的「幫我把下載資料夾裡的 pdf 搬到文件」（tldr mv 一次一個）；新加 recipe 後試「整理下載資料夾」：
  判斷選了它、編了 kind=pdf、to=文件（句子沒提到），直接提案搬 pdf。
- 做了什麼：
  - 新增 curated `files/move-by-type`（kind：常見副檔名 enum；to：文件／圖片／影片／音樂／桌面，用 xdg-user-dir 對到實際路徑；只看下載資料夾最上層，
    大小寫不分，`mv -n` 同名不覆蓋並說留下幾個；沒有符合的不建空資料夾；write、confirm always）。在假的 HOME 裡測過搬移、同名、子資料夾。
  - `slots.accept`：有固定選項的 enum，必填的也要是句子或情境提到的選項，否則丟掉、改問（之前只檢查選填的，#112）。schema/recipe.md 同步。
- 驗證：pytest 1545 過；eval 代價 7；ux 回歸 0；dry-run：「整理下載資料夾」→「要搬哪一種檔案？」、pdf 那句提案（選取消）。
- 下一步：提案仍顯示整段 shell（待辦 13，等使用者決定）。

### 2026-12-08 #188 匯入 recipe 的問句說要填的是什麼（feat/imported-slot-ask）

- 情境（14:06 測試 daemon）：#185 的「幫我把下載資料夾裡的 pdf 搬到文件」→ tldr mv 問「要填什麼？（範例是「path/to/source」）」，看不出是哪一個參數。
- 做了什麼：`brain._ask_text`：tldr／navi 的 slot 名稱照字典翻成要問的東西（file → 檔案、existing_directory → 已存在的資料夾、package_name → 套件名稱…，
  取匯入 recipe 最常見的 slot 名稱），問「來源是哪個？（範例寫的是「path/to/source」）」；名稱裡有認不得的字（sdxy）就照舊。
- 驗證：pytest 1544 過；eval 代價 7；ux 回歸 0；dry-run 問「來源是哪個？」。
- 下一步：這句其實是「把一批 pdf 搬到 ~/Documents」，tldr mv 一次一個；可以寫 curated 的「依副檔名搬檔案」（write、確認、列出要搬的檔案）。

### 2026-12-08 #187 勿擾模式（feat/do-not-disturb）

- 情境（14:03 測試 daemon）：#185 的「勿擾模式打開」模型說「系統中不存在與勿擾模式相關的設定」。查了一下：這台的通知服務
  （D-Bus 的 org.freedesktop.Notifications）是使用者的 nierbar（`qs -c nierbar`），它的 IPC 只有 musicEffect，沒有勿擾；swaync、dunst 有裝但沒在跑。
- 做了什麼：新增 curated `desktop/do-not-disturb`：看誰佔著 org.freedesktop.Notifications，mako → `makoctl mode -a/-r do-not-disturb`、
  swaync → `swaync-client -d`、dunst → `dunstctl set-paused toggle`，其他照實說是哪個程式在顯示、Pod 沒有它的勿擾指令。
  `confirm = "never"`（同音量：低風險、再說一次就切回來；問作法時 ASKS_HOW 仍會先提案）。
- 驗證：pytest 1543 過；eval 代價 7；ux 回歸 0；這台直接執行：「這台的通知是『qs -c nierbar』在顯示，它沒有 Pod 會用的勿擾指令…」。
- 下一步：nierbar 若加上勿擾的 IPC（使用者自己的設定，不在這個 repo），recipe 可以多一個分支；tldr 的佔位反問。

### 2026-12-08 #186 很久沒動的舊檔案（feat/old-files）

- 情境（14:00 測試 daemon）：#185 的「把 Downloads 裡超過 30 天的檔案列出來」被 recent-downloads 接走，列最新的、忽略條件。
- 做了什麼：新增 curated `files/old-files`（dir 選填預設 ~/Downloads、days 預設 30；`find -mtime +N`，不看隱藏資料夾；總數、總大小、最大的 10 個；只列不刪，
  解說裡有 gio trash 的作法）。第一版最後一行叫使用者說「把這些移到垃圾桶」，但沒有這份 recipe，改成照實說只列不刪。
- 驗證：pytest 1543 過；eval 代價 7；ux 回歸 0（days 30／90 都抽對）；dry-run 三句（「最近下載的檔案」照舊）。
- 下一步：勿擾模式；tldr 的佔位反問（「要填什麼？（範例是 path/to/source）」）。

### 2026-12-08 #185 建立資料夾、夜間模式；path 的 ~ 預設值（feat/mkdir-nightlight）

- 情境（13:53–13:57 測試 daemon；做事）：「幫我建立一個叫 test 的資料夾」模型在唯讀沙箱試跑 mkdir，跟使用者說「系統目前處於只讀狀態，無法建立」；
  「開啟夜間模式」建議用 hyprpaper 換深色桌布；「勿擾模式打開」說找不到設定（沒有通知 daemon 在跑）；「pdf 搬到文件」tldr mv 反問「範例是 path/to/source」；
  「Downloads 裡超過 30 天的檔案」被 recent-downloads 接走、忽略條件；亮度、截圖正常。
- 做了什麼：
  - 新增 curated `files/make-dir`（name 必填、parent 選填預設 ~；`mkdir -- {parent}/{name}`，write、確認、undo rmdir）與
    `display/night-light`（requires hyprsunset；沒裝時 Pod 說「需要先安裝 hyprsunset」；有裝時 `setsid -f hyprsunset -t 4500`）。
  - `slots.apply_defaults`：path 的 default 展開 ~（之前提案是 `mkdir -- '~/test'`，會建一個叫 ~ 的資料夾）。
  - `slots.from_sentence`：只有 default 是引用別的 slot 的樣板才算輸出檔；被 path slot 認走的詞不再當字串 slot 的值（同 #168 的 enum）。
  - 第一版用 sh -c 腳本，提案會顯示整段 shell（待辦 13），改成單純的 argv。
- 驗證：pytest 1543 過；eval 代價 7；ux 回歸 0；dry-run：`mkdir -- ~/Downloads/notes`、`mkdir -- ~/test`（都選取消）、夜間模式說要先安裝、zip 照舊。
- 下一步：勿擾模式（這台的通知是誰在顯示？）；「超過 30 天」的條件；tldr 的佔位反問。

### 2026-12-08 #184 讓程式自動啟動；PATH（feat/autostart-path）

- 情境（13:49–13:52 測試 daemon；找設定、研究問題）：「怎麼讓某個程式開機自動啟動」被 pod/autostart 接走（回答 Pod 自己會自動啟動）；
  「我的環境變數 PATH 有哪些」接到 tldr 的 echo，提案 `echo PATH`（少了 $）；Hyprland 設定檔、grub 等待時間、zsh 設定檔、服務 log、fcitx5 切換正常。
- 做了什麼：新增 curated `desktop/autostart-app`（讀 hyprland.lua 的 `hl.on("hyprland.start", …)` 區塊：第幾行、目前自動啟動的程式、怎麼加；
  舊的 hyprland.conf 讀 exec-once；背景服務建議 systemd 使用者服務）與 `system/path-env`（從使用者的登入 shell 讀 PATH——
  Pod 是 systemd 服務，自己的 PATH 和終端機不同；一行一個，標出不存在與重複的）。
- 驗證：pytest 1541 過；eval 代價 7；ux 回歸 0（「怎麼讓 Pod 開機自動啟動」仍是 pod/autostart）；dry-run 兩句都 Direct。
- 下一步：繼續找情境。

### 2026-12-08 #183 充飽時「還能用多久」照實說（feat/battery-on-ac）

- 情境：#181 的「電池還剩多少」→「大概還能用多久」：充飽（current_now = 0）時只回「100%，已充飽」，沒有回答問題。
- 做了什麼：`battery-status` 在 Full／Not charging 時加一行「接著電源，現在不耗電池；要估計拔掉後能用多久，拔掉電源一兩分鐘後再問」。
  不用典型耗電去猜時數（Pod 沒有這台的歷史耗電紀錄，猜的數字會被當真）。
- 驗證：pytest 1541 過；eval 代價 7；ux 回歸 0；直接執行看到新的一行。
- 下一步：繼續找情境。

### 2026-12-08 #182 追問只看那一項；連續追問接得上（feat/followup-focus）

- 情境（13:42–13:43 測試 daemon）：「CPU 溫度幾度」→「那 GPU 呢」仍列出整張溫度表（8 行）；接著「那硬碟呢」落到模型（8 秒），
  因為改寫的依據是上一句的原文「那 GPU 呢」，不是改寫後的「GPU 溫度」。
- 做了什麼：`followup.focus_lines`：追問改寫後的第一段是 recipe 的多行報告（≥ 3 行）時，只留提到追問對象的行（別名表：GPU → 獨顯／顯卡／nvidia、
  硬碟 → nvme／ssd…）；一行都沒對上或全部對上就照原樣。`Brain._last_asked` 記上一句實際路由的句子（改寫後的），連續追問用它改寫；Esc 清掉。
- 驗證：pytest 1541 過；eval 代價 7；ux 回歸 0；dry-run：GPU → 只有獨顯、硬碟 → 兩顆 NVMe、風扇 → 兩個風扇；「那 swap 呢」只剩 swap 兩行。
- 下一步：「大概還能用多久」在插電、充飽時沒正面回答。

### 2026-12-08 #181 swap 滿了不等於記憶體不夠（feat/memory-swap-verdict）

- 情境（13:39 測試 daemon；多輪追問）：CPU 溫度 → 那 GPU 呢、電池 → 大概還能用多久、記憶體 → 那 swap 呢：路由都對。
  但記憶體回「還可以用 11 GB——夠用」緊接著「swap：用了 4.0 GB（共 4.0 GB）」，看起來矛盾也沒解釋；PSI（/proc/pressure/memory）是 0。
- 做了什麼：`memory-status` 加 PSI：最近一分鐘等記憶體的時間 ≥ 5% 時說「現在真的不夠，程式會變慢」；
  否則 swap 用了九成以上時說「較早換出去、很久沒用到的資料，用到時會換回來，不用處理」。
- 驗證：pytest 1538 過；eval 代價 7；ux 回歸 0；直接執行 recipe 看到新的一行。
- 下一步：追問只問其中一項時（「那 GPU 呢」）仍列出全部溫度；「大概還能用多久」在插電、充飽時沒正面回答。

### 2026-12-08 #180 哪些 git repo 沒 commit／push；日期的組合問句（feat/git-dirty-and-date）

- 情境（13:37 測試 daemon）：#179 看到的兩句。
- 做了什麼：新增 curated `dev/git-dirty-repos`（find 家目錄五層內的 .git，跳過隱藏資料夾、node_modules；每個 repo 用
  `git status --porcelain=v2 --branch` 算沒 commit 的檔案與「# branch.ab +N」沒推的 commit；18 個 repo 約 2.5 秒）。
  `@{upstream}` 會被當成 recipe 模板，所以不用 rev-list。`reminders.TIME_QUESTION` 允許幾個問法串在一起（「今天幾號是星期幾」「今天幾月幾號，禮拜幾」「現在幾點幾分」）。
- 驗證：pytest 1538 過；eval 代價 7；ux 回歸 0；dry-run：日期規則 0 秒、git 列出 6 個有未提交修改的 repo。
- 下一步：繼續找情境。

### 2026-12-08 #179 判斷的數字要是使用者說的；列出在聽的 port（feat/judged-numbers-from-sentence）

- 情境（13:31–13:34 測試 daemon）：「哪個 port 有在聽」→ port-owner，判斷抽了 port=3000（recipe 例句裡的數字），提案一整段 shell 要確認；
  「我有幾個 git repo 沒 commit」模型在家目錄跑 git status（不是 repo），說沒有未提交的修改；「今天幾號是星期幾」交給模型（6 秒）；
  播放中、下一首、docker、縮圖、開機次數正常。
- 做了什麼：`slots.accept`：判斷給的 int 要出現在句子或情境裡（阿拉伯數字或中文數字），否則丟掉（記在 dropped）；schema/recipe.md 的 slot 規則同步。
  三個測試原本寫死「句子裡沒有 512 也接受 width=512」，改成句子裡有那個數字，並加上沒有時丟掉的斷言。
  新增 curated `network/listening-ports`（`ss -tulnp`：port、協定、只有本機／對外、程式；root 的程式看不到名稱時照實說；對外的排前面）。
  TOML `'''` 字串不處理跳脫：awk 的 `\\.` 會原樣進去變成「反斜線＋任意字元」，要寫 `\.`。
- 驗證：pytest 1534 過；eval 代價 7；ux 回歸 0；dry-run：列出 17 個 port、「誰在用 8080 port」「音量調到三十」照舊。
- 下一步：「我有幾個 git repo 沒 commit」（curated：找家目錄底下的 repo、列出有未提交修改的）；日期的規則。

### 2026-12-08 #178 硬碟健康（SMART）不用 root（feat/disk-health）

- 情境（13:28 測試 daemon）：#176 的「我的硬碟健康嗎」答成磁碟用量；smartctl 要 root。
- 發現：udisks2 已經用 root 讀好 SMART，一般使用者經由 D-Bus 就讀得到（`busctl --system … NVMe.Controller SmartGetAttributes`：
  percent_used、avail_spare、media_errors、溫度、通電時數、總寫入；SATA 有 Drive.Ata 的 SmartFailing 與壞軌數）。
- 做了什麼：新增 curated `system/disk-health`（python3 讀 `busctl --json=short`；NVMe 的 Drive.Size 是 0，容量改用 lsblk 依型號對）。
  判定「要注意」：控制器警告、媒體錯誤 > 0、備用區塊 ≤ 門檻、壽命已用 ≥ 90%。recipe 的 Python 裡字面的 `a{sv}` 會被當成模板，用 chr() 組出來。
- 驗證：pytest 1534 過；eval 代價 7；ux 回歸 0（例句原本有「多少」，「快取吃掉多少硬碟」被它搶走，改寫例句後恢復）；dry-run 兩顆 NVMe 都健康。
- 下一步：繼續找情境。

### 2026-12-08 #177 systemctl 找不到 unit ≠ 服務沒啟動（feat/missing-unit-note）

- 情境（13:21–13:22 測試 daemon）：「ssh 連不上」→ 模型查 `systemctl status network-manager`（Debian 的名稱），得到「could not be found」，
  說「NetworkManager 服務未啟動」、提案 `sudo systemctl start NetworkManager`（實際是 active）；也會查 `systemctl status sshd --user`（sshd 是系統服務）。
- 做了什麼：`tools._missing_unit_note`：run_readonly 的輸出有「Unit X could not be found」時，列出系統與使用者兩邊的 service，
  附上名字相近的（`similar_units`：忽略大小寫與 -_.@；短於 4 個字不猜）與它屬於哪一邊（「系統服務，查的時候不要加 --user」），並說找不到不代表沒啟動。
- 驗證：pytest 1534 過；eval 代價 7；ux 回歸 0；dry-run 6 次：「NetworkManager 沒啟動」0 次（之前 2/2）。
- 仍然：6 次裡 1 次模型照樣說「系統中無 sshd.service」（4B 不一定照工具的提示走，CLAUDE.md 3a）；
  「ssh 連不上」通常是連出去連不上，模型卻建議在這台 `systemctl enable sshd`（那是讓別人連進來）。可以考慮寫 curated 的 ssh 連線診斷 playbook（ssh -v 的常見錯誤對照）。

### 2026-12-08 #176 SSH 金鑰；閒聊不編天氣（feat/round-176）

- 情境（13:17–13:19 測試 daemon）：「我的 ssh key 在哪」交給模型：~/.ssh 在沙箱裡被遮住，模型說「實際內容需由使用者自行檢查」，再反問要不要看私鑰檔；
  「早安」→「今天是星期二，天氣應該還不錯」（沒查天氣）；「我的硬碟健康嗎」回了用量；「ssh 連不上」說已連上 Wi-Fi、又說 NetworkManager 沒啟動；
  提醒、錄影、桌布、流量正常（流量沒有 vnstat 時照實說）。
- 做了什麼：新增 curated `network/ssh-keys`（`ssh-keygen -l` 讀 .pub：類型、長度、指紋、註解、私鑰在不在；ssh-agent 載入幾把；不輸出任何金鑰本體）；
  `fallback.CHAT_CLAIM` 加「天氣…不錯／很熱／晴…」；補 #175 `asks_latest_out_there` 的單元測試。
- 驗證：pytest 1531 過；eval 代價 7；ux 回歸 0（104 句）；dry-run：ssh key 列出兩把、早安沒有天氣。
- 下一步：「ssh 連不上」的矛盾（NetworkManager 實際是 active）；「我的硬碟健康嗎」至少該說用量不是健康、SMART 要 root（`sudo smartctl -a`，只顯示指令）。

### 2026-12-08 #175 「最新的…」問市面上的；核心版本（feat/latest-is-online）

- 情境（13:12–13:15 測試 daemon）：「nvidia 最新的顯卡是哪張」階段一 Clarify，判斷選了本機的 fact/gpu，回這台的顯卡；
  「我的核心是幾版」被 hardware-specs 答成「i5-13500HX，共 14 個核心」；「更新完核心要重開機嗎」判斷選了 power/reboot（問句）。
- 做了什麼：`fallback.LATEST_OUT_THERE`（「最新／最近出／新出的＋顯卡、手機、CPU、版本、核心…」；「最新的截圖」「最新下載的檔案」不算）：
  階段一 Clarify 時不交給判斷、直接交給 fallback，也算進 looks_like_realtime（分類成 chat 時改走 knowledge）。
  新增 curated `system/kernel-version`（uname -r、已安裝的 linux* 套件；/usr/lib/modules 裡沒有跑著的版本時說「更新過、還沒重開機」）；
  rules 加 KERNEL_VERSION（「我的核心是幾版」「kernel 版本」；有「最新」不算）與 KERNEL_REBOOT（「更新完核心要重開機嗎」）。
- 驗證：pytest 1519 過；eval 代價 7；ux 回歸 0（102 句）；dry-run 四句都對，「打開最新的截圖」仍是本機截圖。
- 下一步：繼續找情境。

### 2026-12-08 #174 補充說明不標成「提案」；兩個 s2twp 誤轉（feat/facts-not-proposals）

- 情境（13:07–13:08 測試 daemon）：知識類回答常把補充說明標成 proposal，UI 在事實前面寫「提案」（「swap 可以是一個獨立的磁碟分割區或一個檔案」
  「Wayland 提供更佳的效能與安全性…」，7 句裡 3 句）；s2twp 把簡體的「擴展」當成 extension：「以擴充套件可用的虛擬記憶體」，「全局」→「全域性快捷鍵」；
  「nvidia 最新的顯卡是哪張」被本機 GPU recipe 接走，回了這台的顯卡；新聞、btrfs、電影正常。
- 做了什麼：`fallback.facts_as_reports`：沒有附指令的回答裡，proposal 段落沒有建議的語氣（建議、可以（不含「可以是」）、可用／可試、試試、請、記得、應該…）就改成 report；
  `enrich._TAIWAN` 加「擴充套件可用／到／成／性」「以擴充套件」→ 擴充、「全域性」→ 全域（「瀏覽器擴充套件」不動）。
- 驗證：pytest 1510 過；eval 代價 7；ux 回歸 0；dry-run：swap 兩段都是 report，Steam 的回答沒有廢話提案。
- 下一步：「nvidia 最新的顯卡」這類「X 最新的…」是問網路上的，不該由本機狀態的 recipe 回答。

### 2026-12-08 #173 拿掉「在今天以後已經發布」的子句（feat/future-date-claims）

- 情境（13:04 測試 daemon）：#172 時「rust 最新版本是多少」回「1.100.1，於 2026 年 12 月 24 日發布」（今天 12/08）：模型從搜尋結果拼出不可能的日期。
- 做了什麼：`fallback.drop_future_events`（工具模式、非閒聊的回答，接在 drop_done_claims 後面）：子句裡有「發布／推出／上市／更新／宣布…」
  而且日期晚於今天就拿掉那個子句（「將於／預計／即將」這類講未來的不動；沒有事件動詞的日期，例如「聖誕節是 12 月 25 日」，也不動）；整段都是這種子句時留著，不給空白回答。
- 驗證：pytest 1506 過；eval 代價 7；ux 回歸 0；dry-run 三句（這次模型給的日期都在今天以前，沒有觸發；Steam 冬季特賣的未來日期保留）。
- 下一步：Steam 特賣的提案是「確認客戶端已更新以確保最佳購物體驗」，沒有用的建議；看要不要在知識類回答裡不放 proposal。

### 2026-12-08 #172 slot 值不算「句子裡沒對上的詞」（feat/slot-word-not-unrelated）

- 情境（13:01 測試 daemon；另外 #171 合併後 12:59 對真的 daemon 問了一句唯讀的「python 裝在哪」，寫進 routing.jsonl）：
  「把 git 使用者名稱改成 pod」判斷選了 navi 的 set-global-git-user-name、name=pod，卻被 `unrelated_word` 擋下（「pod」不在這份 recipe 裡），
  落到模型：提案正確但說「已無法直接修改」。
- 做了什麼：`judge.unrelated_word` 不檢查模型抽成 slot 值的詞（使用者給的資料本來就不會出現在 recipe 裡）；「rust 最新版本」→ rkhunter 的保護不變（沒有 slot 值）。
  imported 的寫入 recipe 照舊一律確認。
- 驗證：pytest 1505 過；eval 代價 7；ux 回歸 0（100 句）；dry-run：改名、改 email 都 Direct、提案 `git config --global user.name pod`。
- 下一步：「rust 最新版本是多少」網路回答說 1.100.1「於 2026 年 12 月 24 日發布」：日期在今天之後，模型從搜尋結果湊出來的；
  可以檢查回答裡的日期是否晚於今天（有就拿掉那句或標示不確定）。

### 2026-12-08 #171 daemon 自己的 venv 不再出現在 PATH 上；python 版本、git 身分（feat/where-installed-git-identity）

- 情境（12:55–12:57 測試 daemon）：「python 裝在哪」查網路、回「通常透過官方套件倉庫安裝」；「python 是什麼版本」模型說這台裝的是 3.12（實際 3.14.8）；
  「git 的使用者名稱是什麼」被 navi 的 set-global-git-user-name 接走，提案執行 `git config --global user.name '使用者名稱'`（問句變成寫入）。
- 根本問題：pod-daemon.service 用 `uv run` 啟動，PATH 最前面是 `daemon/.venv/bin`，所有子行程（recipe、模型的唯讀工具、`shutil.which`）看到的 python 都是 Pod 自己的。
  給 pacman-owner 加「裝在哪」的例句後，它答「…/daemon/.venv/bin/python 不屬於任何 pacman 套件」。
- 做了什麼：`cli.leave_own_venv`：serve 啟動時把自己 venv 的 bin 從 PATH 拿掉、清掉 VIRTUAL_ENV（daemon 本身用 sys.executable，不靠 PATH）；
  rules 的 VERSION 多收「是什麼版本／現在是幾版／裝的是哪個版本／版本是什麼」；pacman-owner 加「python 裝在哪」「ffmpeg 的路徑在哪裡」；
  新增 curated `dev/git-identity`（讀 ~/.gitconfig 的 user.name、user.email、init.defaultBranch，只讀）。
- 驗證：pytest 1504 過；eval 代價 7；ux 回歸 0（99 句）；dry-run：「/usr/bin/python 屬於套件 python（3.14.8-1）」「已安裝：python 3.14.8-1」。
- 下一步：「把 git 使用者名稱改成 pod」判斷拒絕了 navi set（slot 沒抽到），落到模型，提案正確但說「已無法直接修改」。

### 2026-12-08 #170 找空資料夾（feat/empty-dirs）

- 情境（12:51 測試 daemon）：「找空資料夾」交給模型，只丟一條很長的瀏覽器快取路徑；「資源回收筒是空的嗎」判斷在 trash-status／trash-empty 之間判 none，
  模型說「查不到」；「這個資料夾是空的嗎」（沒有選取）模型說家目錄有 7717 個空資料夾，數字來源不明。
- 做了什麼：新增 curated `files/empty-dirs`（dir 選填、預設家目錄；`find -type d -empty`，不看隱藏資料夾與相依套件目錄，列數量與前 15 個，只列不刪）；
  `files/trash-status` 加兩句「是空的嗎」的例句。
- 驗證：pytest 1498 過；eval 代價 7；ux 回歸 0（95 句，新加 3 句 Direct 正確）。
- 下一步：「這個資料夾」沒有選取時應該問是哪個資料夾，而不是交給模型亂答（UI 送 context 之前，指示代名詞的句子常會這樣）。

### 2026-12-08 #169 找重複的檔案（feat/duplicate-files）

- 情境（12:46–12:47 測試 daemon）：「找重複的檔案」交給模型，答成 paru 快取裡的大檔案、建議清理（答非所問）；
  「找空資料夾」只丟一條很長的瀏覽器快取路徑；IP、時間、記憶體、藍牙、天氣、亮度都正常。
- 做了什麼：新增 curated `files/duplicate-files`（dir 選填、預設家目錄）：先依大小分組，大小相同的先比前 1 MB 的 SHA-1、再比整個檔，
  只看 1 MB 以上、不看隱藏資料夾與 node_modules 這類目錄；依浪費的空間排序列前 8 組，只列不刪。家目錄約 4 秒。
- 也發現 #168 加進 ux 回歸檔的 4 句缺 id／intent（`eval route --file` 因此拒絕執行，那次的「回歸 0」是加句前跑的），已補上並重跑。
- 驗證：pytest 1498 過；eval 代價 7；ux 回歸 0（92 句，#168／#169 的 6 句都 Direct 正確）。
- 下一步：「找空資料夾」。

### 2026-12-08 #168 照檔名找檔案（feat/find-by-name）

- 情境：「找檔名有 hw3 的檔案」落到模型，兩次答案矛盾（找到 19 個／沒有）；「找出所有 mp4」答成 l-smash 套件；「幫我找一個叫 report 的 pdf」。
- 做了什麼：新增 curated `files/find-by-name`（term：檔名裡的英文數字、kind：常見副檔名 enum，兩個都選填、都沒有時問）：
  `find ~` 跳過隱藏資料夾與 node_modules／.venv／target 這類目錄，列總數與最新 15 個（日期、大小、路徑）。
  `slots.from_sentence` 先填 enum，已經是 enum 選項的詞不再當成 string slot 的值（之前「叫 report 的 pdf」兩個英文詞 → term 沒填；「所有 mp4」→ term 也是 mp4）。
- 驗證：pytest 1498 過；eval 代價 7；ux 回歸 0（加 4 句）；dry-run 四句都 Direct 且 slot 正確（12:43 的測試 daemon 寫進 routing.jsonl）。
- 下一步：「找重複的檔案」「找空資料夾」仍落到模型；中文檔名（term 只收英文數字）要不要支援待看實際使用。

### 2026-12-08 #167 不知道就查網路（feat/knowledge-web-fallback；使用者要求）

**使用者**：「web search 功能好像不太理想，如果問了一些隨意的問題，當模型發現自己沒有相關的知識的時候應該要去使用 web search 輔助理解這個 context」。
**量測**（dry-run 12:34）：8 句知識性的問題，分類 knowledge 的 6 句**全部只呼叫 search_wiki**、沒有一句查網路；Wiki 沒有這些主題，模型接著照記憶編：
芙莉蓮「失憶少女」、Hyprland 的作者「Koen van Zyl」（實際 Vaxry）、台灣國花「山櫻花」（梅花）、2B 含糊；「最近有什麼好看的動畫」「推薦我一部電影」判成 chat、沒有工具。
**做了什麼**：(1) `agent._web_fallback`：knowledge＋有 web_search＋工具輪結束時 `_found_nothing`（沒有成功的 read_section／tldr／web_search／read_webpage）→
程式用原句查一次 web_search，當成工具結果給最後一步（連網指示照亮、出處照樣由程式寫）。不靠 4B 自己判斷「我不知道」。
(2) `fallback.REALTIME_WORDS` 加「最近／推薦／好看／新出 … 電影／動畫／影集／新番／漫畫／小說／遊戲／專輯」，chat 改走工具模式（標成 chat 的分類資料仍然沒有被改到，測試）。
設計記在 design.md §4「不知道就查網路」。
**驗證**：測試（什麼都沒讀到 → 查一次、結果進最後一步；讀過 tldr → 不查）；pytest 1495；`--max-cost 7` 過；dry-run 7 句：芙莉蓮、Vaxry、梅花、2B 都答對，
A2DP 也查了網路；約 8–13 秒（多約 3 秒）。
**還有的**：「最近有什麼好看的動畫」把舊作說成 2026 年的新作（搜尋結果混雜，模型沒分清楚）。

### 2026-12-08 #166 家目錄概況（feat/home-overview）

**情境**：#165 看到的三句：「我的照片放哪」答 ~/.vscode 擴充套件裡的圖示；「家目錄有多少個檔案」答 38（只數第一層）；「哪個副檔名的檔案最多」講通論。
**做了什麼**：curated read `files/home-overview`：xdg-user-dir 的照片／文件／下載／影片／音樂位置、各自檔案數與大小；家目錄（不算隱藏資料夾、node_modules、
__pycache__、.venv、target）總檔案數與前 6 名副檔名，約 0.5 秒。
**驗證**：第一版情境回歸代價 3（f112a「下載資料夾有幾個檔案」被拉來，預期 recent-downloads）；recent-downloads 加例句「下載資料夾裡有幾個檔案」後 0；
eval 7（r027 照舊）；dry-run 三句＋下載資料夾都對；pytest 全過。
**看到但沒做**：「Pictures 資料夾有多大」模型 5 秒答對了（150M），但其實 home-overview 也有這個數字。

### 2026-12-08 #165 最新的截圖（feat/screenshot-latest）

**情境**（dry-run 12:24–12:35）：找 report 的 pdf、照片放哪、截圖傳到剪貼簿、最新的截圖、開最新的截圖、Pictures 多大、家目錄幾個檔案、哪種副檔名最多。
「最新的截圖是哪張」模型說 7/25 那張（實際是 12/7，共 641 張）；「幫我開最新的截圖」提再截一張；「把剛剛的截圖傳到剪貼簿」說 wl-paste 不在白名單。
**做了什麼**：(1) curated read `files/screenshot-latest`：資料夾從 hyprland.lua 截圖快捷鍵的 `home .. "/…"` 讀（讀不到用 ~/Pictures），總數、最新 3 張與時間，
說明截圖快捷鍵是 copysave（存檔同時複製到剪貼簿，不用再傳）。(2) curated `files/screenshot-open-latest`：最新那張用 `hyprctl dispatch hl.dsp.exec_cmd("xdg-open '…'")` 開；
檔名有 " \ ' 就不開（引號跳脫）。用假的 hyprctl 與帶單引號的檔名測過。r010「截圖存去哪了」不動（例句避開「存、哪裡」）。
**驗證**：`index build` 後 eval 7（r009 照舊、r010 照舊）、情境回歸 0；dry-run 三句正確、「怎麼截圖」照舊；pytest 全過。
**看到但沒做**：「我的照片放哪」答 VS Code 擴充套件裡的圖示；「家目錄有多少個檔案」答 38（只數了第一層）；「哪個副檔名最多」講通論。

### 2026-12-08 #164 複製現在時間（feat/copy-datetime）

#163 之後「幫我複製目前的時間」不再說謊，但模型仍提「echo 時間 > /tmp/current_time.txt」。curated `desktop/copy-datetime`：`date '+%Y-%m-%d %H:%M' | wl-copy`，
回「複製好了：2026-12-08 12:20」（write、confirm never，只改剪貼簿）。沒有在真的桌面上跑（會蓋掉使用者的剪貼簿），dry-run 路由正確；
「現在幾點」「今天幾號」照舊走規則層。eval 7、情境回歸 0、pytest 全過。

### 2026-12-08 #163 說做了其實沒做（feat/no-done-claims）

**情境**：#162 的「幫我複製目前的時間」：「目前時間已複製為 20261208_121538」——什麼都沒複製，只提了一個寫檔到 /tmp 的指令。
**原因與不變式**：工具模式的模型只能跑唯讀工具，從來沒有替使用者做過任何事，所以它說「已複製／已刪除／已建立…」一定是假的（閒聊的 CHAT_CLAIM 管不到工具模式）。
**做了什麼**：`fallback.DONE_CLAIM`＋`drop_done_claims`：工具模式的回答拿掉說「已（幫你）複製、刪除、移除、建立、新增、傳送、寄出、存檔、儲存、寫入、下載、上傳、調整、設定好、改好、執行完、完成」的段落；
「已安裝」「已開啟」常是描述狀態，不算。全部段落都是時：有提案的指令就全拿掉（提案說明要做什麼），沒有就照舊。測試三種情況。
**驗證**：pytest 1493；`--max-cost 7` 過；dry-run 3 次都不再說「已複製」（2 次提寫檔的提案、1 次直接說現在時間）。
**還有的**：模型仍提「寫到 /tmp 的檔案」而不是 `wl-copy`——答案品質的問題。

### 2026-12-08 #162 剪貼簿（feat/clipboard-show）

**情境**（dry-run 12:15–12:25）：找 report 的 pdf、找 hw3、照片放哪、截圖幾張、清除剪貼簿、剪貼簿裡是什麼、複製目前時間、把截圖傳到剪貼簿。
「剪貼簿裡是什麼」「把剛剛的截圖傳到剪貼簿」都被 clipboard-image-to-jpg（demo 的轉檔）接走；「清除剪貼簿」接到 hyprland 的「開啟剪貼簿歷史」。
**做了什麼**：curated read `desktop/clipboard-show`（wl-paste --list-types；文字給前 300 字、圖片給格式與大小；內容只在對話框）、
curated `desktop/clipboard-clear`（`wl-copy --clear`，write、confirm never；提醒剪貼簿歷史要另外刪）。
**驗證**：`index build` 後 eval 7（r038、r060 照舊）、情境回歸 0、pytest 全過（含 demo 路由測試）；dry-run 兩句正確，「轉成 jpg」「開剪貼簿歷史」照舊。
**看到但沒做**：「幫我複製目前的時間」模型說「已複製」（沒有）並提案寫檔；「把剛剛的截圖傳到剪貼簿」——截圖的快捷鍵本來就 copysave，應該說明而不是轉 jpg。

### 2026-12-08 #161 某個程式的設定檔在哪（feat/config-location）

**情境**：#160 的「我的 nvim 設定檔在哪」模型 5 秒說 ~/.config/nvim 不存在（對）——但 nvim 根本沒裝、vim 有裝而且有 ~/.vimrc，它都沒說。
**做了什麼**：curated read `files/config-location`（string slot program）：先說有沒有裝（nvim／vim 互相提示），再查 ~/.config/X、~/.Xrc、~/.X、~/.config/X.conf、
幾個程式的慣用位置（zsh、bash、git、vim）、/etc/X*，只列實際存在的；都沒有就說可能用預設值、看 man 的 FILES。
**驗證**：直接跑 nvim／kitty／git／zsh／不存在的程式；`index build` 後 eval 7、情境回歸 0；dry-run 三句 0.1 秒，「hyprland 的設定檔」照舊走它自己的 recipe；pytest 全過。

### 2026-12-08 #160 套件的整體狀況（feat/pacman-summary）

**情境**（dry-run 12:08–12:15）：nvim 設定檔、找 report 的 pdf、開機自動啟動、AUR 套件、自己裝了幾個、孤兒套件、pacman 快取、上次更新。
模型答：AUR「2 個」（實際 25）、孤兒「沒有」（實際 38）、上次更新「沒有紀錄」（10/31 有）；「幾個套件是我自己裝的」接到 pacman-recent（最近裝的清單）。
**做了什麼**：curated read `system/pacman-summary`：pacman -Qq／-Qqe 的數量、-Qqm（官方套件庫以外）、-Qqdt（孤兒，附移除指令、需要 root 不代為執行）、
pacman.log 最後一次「starting full system upgrade」。解說寫孤兒不一定都能刪、`pacman -D --asexplicit`。
**驗證**：`index build` 後 eval 7（r029 更新系統、r030、r032 照舊）、情境回歸 0；dry-run 三句 0.3–0.4 秒，「更新系統」「有什麼套件可以更新」照舊；pytest 全過。

### 2026-12-08 #159 磁碟與 USB 隨身碟（feat/disks）

**情境**：#157 的「掛載了哪些磁碟」模型 7 秒，說根目錄所在的分割區「掛在 /var/log」（btrfs 子卷看錯）；「USB 隨身碟在哪」說沒偵測到、列了一堆 USB 輸入裝置。
**做了什麼**：curated read `files/disks`：`lsblk -J -b`，第一行先說 USB 隨身碟／外接硬碟（沒有的話照實說；有但沒掛載就給 `udisksctl mount -b`，不用 root），
再列每顆實體磁碟的分割區、檔案系統、標籤、所有掛載點（btrfs 一個分割區多個）、沒掛的 NTFS 標「多半是 Windows」。不列序號。
**驗證**：`index build` 後 eval 7、情境回歸 0；dry-run 掛載／USB 0.1 秒，「硬碟還剩多少空間」照舊走 disk-usage；pytest 全過。

### 2026-12-08 #158 今天改過的檔案（feat/recent-files）

**情境**：#157 的「今天改過哪些檔案」模型 15 秒說找不到 Git 庫；「哪個資料夾最近有改過」接到 recent-downloads。
**做了什麼**：curated read `files/recent-files`：`find ~ -xdev -newermt 今天` 略過隱藏資料夾、node_modules、__pycache__、.venv、target（約 0.2 秒），
報總數、依前兩層資料夾分組的前 6 名、最近的 10 個（長路徑從前面截短）。改過的檔案一多（這台今天 9 千多個，大多是 Pod 自己的 private_data）分組比清單有用。
**驗證**：`index build` 後 eval 7、情境回歸 0；dry-run 兩句 0.5 秒、「最近下載的檔案」照舊；pytest 全過。紀錄不寫檔名。

### 2026-12-08 #157 下載資料夾裡最大的（feat/downloads-biggest）

**情境**（dry-run 11:59–12:10）：nvim 設定檔、找 report 的 pdf、Downloads 最大的檔案、最近改過的資料夾、今天改過的檔案、備份 Documents、掛載的磁碟、USB 隨身碟。
「Downloads 裡最大的檔案」→ recent-downloads 照時間列「最新的」。
**做了什麼**：recent-downloads 加選填 enum `order`（只有「最大」，句子裡有才填，#112）；參數改成具名的 `kind=…`、`order=…`（argv 的條件式沒有 else，
位置參數會錯位），sh 裡 case 解析；說「最大」時照大小排、標題寫「最大的」。例句加「下載資料夾裡最大的檔案」。
**驗證**：直接跑三種組合（無、最大、pdf＋最大）；pytest 1491；`index build` 後 eval 7、情境回歸 0；dry-run 三句都對。
**看到但沒做**：「今天改過哪些檔案」模型 15 秒說找不到 Git 庫；「掛載了哪些磁碟」把 btrfs 子卷看成根目錄掛在 /var/log。

### 2026-12-08 #156 swap 的說法（feat/swap-phrasing）

「這台有沒有 swap」走 tldr 的 swapon 範例（imported、要確認）；memory-status 本來就有 swap 那一行。加例句「這台有設定 swap 嗎」「置換空間多大」「swap 有開嗎」
與關鍵字「置換空間」。另外量「swap 開了嗎」：第一版仍 NoMatch，加「swap 有開嗎」後 Direct 正確。eval 7、情境回歸 0、pytest 全過。

### 2026-12-08 #155 這台的基本資料（feat/system-info）

**情境**（dry-run 11:55–12:00）：nvim 設定檔、有沒有 swap、幾個人登入、上次開機、電腦名稱、時區、語系、Arch 版本。
模型答：時區「無法讀取」、語系「Hyprland 設定檔沒記錄」、電腦名稱答成產品型號、登入「0 users」（沙箱裡看不到）、Arch 版本答成核心版本——都 4–6 秒。
**做了什麼**：curated read `system/system-info`：hostnamectl 的主機名稱、使用者與 loginctl 的工作階段數、timedatectl 的時區與現在時間、
localectl 的系統語系與 $LANG（兩個可以不同：這台系統是 en_US、桌面是 zh_TW）、uname -r、Arch 是滾動更新＋pacman 紀錄第一筆的日期。
**驗證**：`index build` 後 eval 7、情境回歸 0；dry-run 四句 0.1–0.2 秒（「核心版本」也接到這裡，輸出有核心），「上次開機」「規格」照舊；pytest 全過。紀錄不寫主機名稱。
**看到但沒做**：「這台有沒有 swap」走 tldr 的 swapon 範例（要確認）——memory-status 其實有 swap 那一行。

### 2026-12-08 #154 鍵盤背光（feat/keyboard-backlight）

**情境**：#153 的「鍵盤背光調亮」：模型提 `brightnessctl set 10%+`——沒有 `-d` 時調的是螢幕。這台 /sys/class/leds 沒有 kbd_backlight（Predator 的 RGB 鍵盤走廠商的 WMI）。
**做了什麼**：curated read `display/keyboard-backlight`：有 kbd_backlight 裝置就報亮度與 `brightnessctl -d 裝置 set N`；沒有就照實說 Linux 調不到、先試鍵盤的 Fn 快捷鍵。
不推薦沒查證過的第三方工具。解說寫螢幕與鍵盤背光是不同的裝置。
**驗證**：`index build` 後 eval 7（r020 螢幕調暗照舊）、情境回歸 0；dry-run 鍵盤背光調亮／鍵盤燈關掉 0.1 秒、「螢幕調暗一點」照舊；pytest 全過。

### 2026-12-08 #153 垃圾桶（feat/trash）

**情境**（dry-run 11:50–12:00）：鍵盤背光、nvim／hyprland／zsh 設定檔、有沒有 swap、記憶體夠不夠、清理垃圾桶、垃圾桶多大。
「垃圾桶有多大」交給模型 10 秒，答成家目錄的用量；「幫我清理垃圾桶」被規則層的「清理垃圾」接到 cache-usage（#103 的規則）。
**做了什麼**：curated `files/trash-status`（read：項目數、大小、最舊的刪除日期，從 .trashinfo）與 `files/trash-empty`（`gio trash --empty`，write、confirm always）；
規則層 cache-usage 改成「垃圾(?!桶)」，測試。用假的垃圾桶測過狀態輸出。
**驗證**：pytest 1491；`index build` 後 eval 7（r027、r028 照舊）、情境回歸 0；dry-run 清理垃圾桶 → 清空的提案、垃圾桶多大 → 狀態、「清一下垃圾」「清一下快取」照舊。
**看到的**：「鍵盤背光調亮」模型提 `brightnessctl set 10%+`——那是螢幕亮度；這台沒有 kbd_backlight 裝置（Predator 的 RGB 鍵盤走廠商的 WMI），下一件。

### 2026-12-08 #152 沙箱試跑的失敗被說成答案（feat/no-destructive-trial）

**情境**：#151 看到的：單獨貼 `find . -name '*.pyc' -delete`，工具模式在唯讀沙箱裡跑了它（沙箱擋住、沒刪），回答「無法刪除 .pyc，因為在唯讀檔案系統上」。
**第一版（不採用）**：run_readonly 直接拒絕會刪改東西的指令——但既有測試刻意讓 `rm -rf /tmp/pod-x` 在沙箱裡跑，CLAUDE.md 記的使用者方向是
「試跑＋追蹤 → 初步判定 → 確認後在沙箱外執行」，拒絕和這個方向衝突，改掉。
**做了什麼**：保留試跑，`fallback.destructive(text)`（用 _segments／_program／_destructive 找第一個會刪改資料的程式）；沙箱裡跑的是這種指令時，
結果附一行「這是在唯讀沙箱裡試跑，這台的檔案沒有被動到；錯誤是沙箱擋的…真的執行時：find 會刪除找到的檔案」，測試。
**驗證**：pytest 1490（既有的沙箱測試照舊通過）；`--max-cost 7` 過；dry-run 2 次都說清楚是沙箱限制、真的執行會刪除。

### 2026-12-08 #151 這個指令什麼意思（feat/explain-command）

**情境**：r047「這個指令什麼意思」（選取了 `find . -name '*.pyc' -delete`；預期 explain-command，沒寫）。評估資料註記「需要 LLM 拆解參數，但可以有 recipe 骨架」。
**做了什麼**：curated playbook `explain-command`：ask（slot command，從選取或剪貼簿的文字）→ collect（Python：shlex 拆開、略過 sudo／env，
這台的 tldr 頁 `-p linux`（zh_TW 優先；tlrc 沒有 linux 頁時會拿 windows 的 find，看 stderr 跳過）＋ man 裡**用到的那幾個選項**的段落：
`-name`、`-delete` 這種單 dash 長字先找整個字，找不到才拆成 `-x -z -v -f`）→ interpret（instruct，只照說明解釋、會刪除或覆蓋的要點出來）。
brain `_interpret`：沒有 rule 步驟的 playbook 不說「規則沒有找到已知的原因」，改說「以下是本地模型根據這台電腦上的說明（tldr、man）整理的」。
**驗證**：`index build` 後 eval 7（r047 Direct 正確、r048 照舊 none、r049 照舊）；情境回歸 0；pytest 全過；dry-run find／tar 兩種都對（-delete 永久刪除、tar 會覆蓋同名檔案都有點出來），約 6–7 秒。
**看到但沒做**：單獨貼一行 `find … -delete`（沒說要解釋）時交給工具模式，模型在唯讀沙箱裡真的跑了它（沙箱擋住、沒刪），回答變成「無法刪除…唯讀檔案系統」——
破壞性的指令不該進沙箱「試跑」，下一輪看 run_readonly 對 vet 的 destructive 警告。

### 2026-12-08 #150 以前打過的指令（feat/shell-history-search）

**情境**：r049「我之前怎麼設定 tailscale 的」（預期 shell-history-search，沒寫）：模型提 `tailscale up`，沒回答「以前怎麼做的」。
**做了什麼**：curated read `shell-history-search`（slot term，照評估資料）：讀 ~/.zsh_history（`: 時間:0;指令`）與 ~/.bash_history，含關鍵字的指令去重、
最近 10 個附日期；像密碼、金鑰的字串（password=、token:、tskey-／ghp_ 開頭、32 字以上的亂碼）遮成「＊＊＊」。
工具模式的沙箱刻意看不到 shell 歷史；這份是使用者自己要看自己的紀錄，輸出只在對話框、不給模型。用假的歷史檔測過遮罩。
**驗證**：第一版 r049 階段一 FTS 28.0（門檻 28.5，又是 ✋ 17 的問題）→ eval 9；加改寫的例句「我之前怎麼設定 ssh 的」後 r049 Direct 正確、eval 7；
情境回歸 0；dry-run tailscale／ffmpeg 0.1 秒，「最近裝了哪些套件」照舊；pytest 1488。紀錄不寫歷史內容。

### 2026-12-08 #148–#149 滑鼠速度、中文字型（feat/mouse-speed）

**情境**（dry-run 11:34–11:45）：解釋 tar 指令、之前怎麼設定 tailscale、nvim 設定檔、字型、中文字型、滑鼠速度、鍵盤背光、使用者名稱。
「怎麼改滑鼠速度」10 秒，提 `nvidia-settings -a MouseSpeed=0.5`（X11 的工具，和 Hyprland 的滑鼠無關）。
「中文字型是哪個」8 秒，沒查就建議安裝，編了套件 `noto-fonts-wqy`，還說文泉驛「常見於 Windows」。
**做了什麼**：(1) curated read `desktop/mouse-speed`：hyprctl getoption 的 input.sensitivity、accel_profile、接著的滑鼠，
暫時改用 `hyprctl eval "hl.config({input = {sensitivity = 0.3}})"`（#121 驗證過 eval）、永久改 hyprland.lua；解說寫 -1～1、adaptive／flat、per-device、X11 工具沒用。
(2) curated read `desktop/fonts-cjk`：fc-list 的繁中字型家族、fc-match 三種預設；預設不是中文字型、或是 KR／JP／SC 版時提醒；解說寫 fonts.conf 的 alias 範例。
**查到的（這台）**：繁中的預設無襯線是 **Symbols Nerd Font**（不是中文字型），襯線、等寬是 Noto CJK **KR** 版——部分漢字字形會是韓國寫法。
Pod 不改使用者的 fontconfig；記在「需要使用者再確認」。
**驗證**：`index build` 後 eval 7、情境回歸 0；dry-run 四句 0.1 秒、「游標太小」照舊（cursor-size）；pytest 全過。
**看到但沒做**：「我之前怎麼設定 tailscale 的」（r049 shell-history-search）模型提 `tailscale up`；「鍵盤背光」說沒有 LED 裝置（沒查證）。

### 2026-12-08 #147 情境路的第一步：選取的檔案格式（feat/context-mime）

**情境**：r011／r012 都是「解壓縮這個」，只差選取的是 .tar.gz 還是 .zip（評估資料註記「只差在情境的 MIME」）；unzip-extract（r012）沒寫，
寫了的話只看句子會把 r011 也搶走。召回一直沒有情境路（CLAUDE.md 下一步 2）。
**做了什麼**：(1) `contextroute.py`：使用者選取或剪貼簿裡有檔案（selection.file／clipboard.file）、recipe 寫了 `match.context.mime`、
檔案格式（mimetypes 依副檔名，不讀檔）不在裡面（支援 `image/*`）時，FTS 與語意兩路都拿掉它。brain 與 `eval route` 的 rank_all 共用。
(2) curated `unzip-extract`（mime application/zip）：`unzip -n -q 檔案 -d 同名資料夾`（不覆蓋）、undo 刪資料夾、check 資料夾存在。規格記在 recipe.md §召回。
**驗證**：只加情境路時 eval 7（沒有任何句子變）；加 unzip-extract 後 eval 7：r012 Direct 正確、r011 沒被搶（仍是原本的 NoMatch 錯誤）、r013 壓 zip 照舊；
情境回歸 0；測試（不同格式拿掉、同格式留著、萬用字元、沒選檔案、看不出格式）；實際 zip 解過；pytest 全過。
**下一步**：r011 的 tar.gz 可以寫 tar-extract（mime application/x-tar 等）；情境「加分」還沒做。

### 2026-12-08 #146 r006 為什麼一碰就掉（只有量測）

量 r006 在基準下的路由紀錄：FTS 第一名 wifi-diagnose **28.58**，`fused_t_min` 是 **28.5**；cosine 0.67（遠低於 C_abs 0.825，語意那一路本來就不 Direct）。
所以 #145 拿掉「網路」字也沒用：加任何文件 BM25 的 IDF 都會變（文件數 N 變了），0.08 的餘裕一下就沒了——不是語意那一路（#145 的推測錯了）。
`eval route --t-min／--fused-t-min` 在 hybrid 模式下不生效（標頭一直是 28.5），沒能重掃；#32 的數字是改程式預設值量的。
結論與建議記在待辦 ✋ 17（門檻改 27，等使用者）。

### 2026-12-08 #145 用 StableJudge 重試 network-speed-diagnose（再次放棄）

**結果**：StableJudge 之後 r007「網路好慢」**變成 Direct 正確**（#135 的問題解了）。但 r006「csie 的網路一直斷」在**階段一**就變成 NoMatch（判斷看不到），eval 7 → 9。
試了：標題、例句、關鍵字、summary 全部拿掉「網路」（FTS 不再多一份含「網路」的文件）——仍是 9；拿掉這份 recipe（只留 activity 的 negative 修改）回到 7。
所以是語意那一路：新的 recipe 讓 r006 的 cosine 排名或差距變了，hybrid 的階段一判 NoMatch。
**狀態**：沒有合併；recipe 刪掉、activity 還原，`index build` 後 eval 7。
**下一步**：要量 r006 在加入前後的 cosine 前幾名與差距（`Thresholds` 的 c_margin、c_min），看是不是「新 recipe 太近 → 差距不夠」，
那就是門檻的問題（P8，要使用者確認才能改）。

### 2026-12-08 #144 判斷換順序再問一次（feat/stable-judge）

**問題**：#29、#135、#138、#143 四件都卡在同一處：新的 recipe 和既有的很像時，4B 判斷的選擇跟候選順序有關（#135：[它, activity, status] → none、反過來 → 它）。
**量測**：`judge.StableJudge` 把候選反過來再問一次。(1) 兩次不一致就當判斷失敗（留給使用者選）：60 句裡 **9 句不一致**，eval 7 → 9
（wifi-diagnose、svg-to-png 各一句從 Direct 正確變成 Clarify）——不採用。(2) 不一致時取兩個答案裡**階段一排名較前**的（none 不算選擇）：eval 7、情境回歸 0。
**做了什麼**：採用 (2)：daemon（`JudgeLeg(StableJudge(HttpJudge))`，總時限改成兩倍）與 `eval route --judge` 都用它，測試（none 不算、取排名前、都 none、一致）。
代價：Clarify 的句子多一次 4B 呼叫（warm 約 0.3 秒）。
**驗證**：pytest 1487；`--max-cost 7` 過；情境回歸 0。
**下一步**：用它重試 #135 network-speed-diagnose 與 #143 monitor-not-detected。

### 2026-12-08 #143 外接螢幕沒畫面（monitor-not-detected 放棄；hdmi 解說補充）

**目標**：r019「外接螢幕沒有畫面」（預期 monitor-not-detected，沒寫）。
**查到的**：這台的 HDMI／DP 接在 NVIDIA（card0），內建螢幕在 Intel（card1）；`~/.config/hypr/gpu.lua` 只在 envycontrol 是 hybrid／nvidia 時把
NVIDIA 加進 AQ_DRM_DEVICES——integrated 模式下外接埠完全不能用（目前是 hybrid）。
**試的**：read 診斷（各接頭 status 與所在的卡、envycontrol 模式、hyprctl monitors all，結論分 integrated／沒接上／Hyprland 沒用它／被停用），本身跑起來正確。
但 r017「怎麼接 HDMI 分享螢幕」被拉走：7 → 9（判斷 none）、拿掉 HDMI 字 → 10（判斷改選它）、negative 加改寫的「要怎麼接投影機分享畫面」→ 10。
依約定放棄（同 #29、#135、#138 的 wifi）：判斷在相近的候選之間不穩。
**留下的**：hdmi-extend-display 的解說補上「外接螢幕完全沒畫面時」：接在獨顯、integrated 模式不能用、看 /sys/class/drm/…/status
（解說不進 embedding，eval 仍 7）。
**觀察**：判斷不穩已經讓四件事放棄（#29、#135、#138、#143），都是「新的診斷 recipe 和既有的設定 recipe 很像」。值得做一件專門的事：
判斷時把候選順序打亂問兩次、不一致就當 Clarify 讓使用者選——要先量對評估代價的影響。

### 2026-12-08 #142 影片壓小（feat/video-compress）

**情境**：r039「影片壓小一點，太大傳不上去」（預期 video-compress，沒寫）。
**做了什麼**：curated `video-compress`：ffmpeg libx264 crf 28、寬度超過 1280 才縮（`scale='min(1280,iw)':-2`）、AAC 128k、+faststart，輸出「…-小.mp4」在原檔旁邊、
`-n` 與事先檢查都不覆蓋；做完報「原本 X → 現在 Y（原本的 N%）」。解說寫 crf 的意思與還太大時怎麼調。
**驗證**：測試影片實際壓過；`index build` 後 eval 7（r039 Direct 正確，r036／r038 照舊、r037 仍 NoMatch 正確）；情境回歸 0；pytest 1486；
dry-run 帶路徑 → 提案；「幫我壓縮 Documents 資料夾」照舊（zip）、「影片轉 gif」照舊。
**下一步**：評估資料還沒寫的：r007（#135 放棄）、r012 unzip-extract、r019 monitor-not-detected、r025 power-profile-set（這台沒有 power-profiles-daemon）、
r037 screen-record（錄影 plugin 待使用者確認）、r047 explain-command、r049 shell-history-search。

### 2026-12-08 #141 合併 PDF（feat/pdf-merge）

**情境**：r041「把這幾個 pdf 合成一個」（預期 pdf-merge，沒寫；評估資料註記「schema 沒有 list 型別」）。
（從這一輪起使用者要求 loop 連續跑，不再隔 20 分鐘。）
**做了什麼**：curated `pdf-merge`：以**資料夾**為單位（slot dir，預設情境的 cwd，問句說明「只想合其中幾個就先放進同一個資料夾」），
裡面所有 .pdf 照檔名排序，`qpdf --empty --pages … -- 合併.pdf`；少於兩個、輸出已存在（不覆蓋）、不是資料夾都照實說。
**驗證**：用 magick 產生兩個 PDF 實際合併（2 頁）、第二次拒絕覆蓋；`index build` 後 eval 7（r041 Direct 正確，r040 docx 轉 pdf、r042 縮圖照舊）；
情境回歸 0；pytest 1486；dry-run 問資料夾 → 回答路徑 → 提案。
**還有的**：提案把整段 shell 放在對話框（待辦 ✋ 13，等使用者決定）；真正的「選幾個檔案」要 list 型別的 slot。

### 2026-12-08 #140 影片轉 GIF，和方向相反的轉檔（feat/video-to-gif）

**情境**：評估資料裡還沒寫的 recipe 有 10 個（r007、r012、r019、r025、r036、r037、r039、r041、r047、r049）；挑 r036「把這段影片轉成 gif」——
也是 #131／#133 的「怎麼把 mp4 轉成 gif」（模型給 input.mp4 範例）。
**做了什麼**：(1) curated `video-to-gif`（id 照評估資料）：ffmpeg palettegen／paletteuse、fps 12、寬 640（int slot 預設）、輸出在原檔旁邊、`-n` 不覆蓋
（沒有 -y 時 ffmpeg 會停下來問）、undo 刪輸出檔、check 輸出存在。用 lavfi 測試影片實際跑過轉檔。
(2) 試的時候發現「gif 轉 mp4」也被它直接採用（FTS 26.8、cosine 0.89；判斷模型的「方向相反」規則只在 Clarify 時看得到）。
`brain._reversed_conversion`：句子是「A 轉 B」、recipe 標題是「X 轉 Y」，A 就是 Y 時方向相反，改成 NoMatch 交給後面的層（svg-to-png 的「png 轉 svg」同樣受惠），測試。
**驗證**：`index build` 後 eval 7（r036 Direct 正確；r037 錄螢幕、r039 壓縮影片沒被搶）；情境回歸 0；pytest 1486；
dry-run：帶路徑的句子直接提案完整 ffmpeg 指令、「怎麼把 mp4 轉成 gif」問要轉哪個影片、「gif 轉 mp4」「png 轉 svg」交給模型、「svg 轉 png」照舊。
**看到但沒做**：反方向交給模型後的回答很弱：「gif 轉 mp4」說要確認有沒有裝 ffmpeg（有裝）、「png 轉 svg」說 librsvg 能轉（不能）。

### 2026-12-08 #139 沒有聲音（feat/audio-output-diagnose）

**情境**：r022「耳機接上去沒聲音」（預期 audio-output-diagnose，之前沒寫）交給模型 8 秒，只叫使用者自己跑 wpctl。
**做了什麼**：curated read `audio-output-diagnose`（id 照評估資料）：pactl 讀預設輸出、音量、靜音、使用中的接口，卡片上的有線耳機孔有沒有偵測到，
藍牙輸出在不在、是不是預設，有沒有程式在出聲；結論列出最可能的原因與下一步（「取消靜音」「音量調到 50」、pavucontrol、`pactl set-default-sink`）。
「沒偵測到有線耳機」只在沒有其他原因時才說（問喇叭時是雜訊）。
**驗證**：`index build` 後 eval 7（r022 從「NoMatch 正確」變 Direct 正確，和 #135 不同、這次沒有被判斷拒絕）；情境回歸 0；
dry-run 兩句 0.1 秒（這台當時音量 0%，判斷說中了），「音量多少」「靜音」「藍牙耳機連不上」照舊；pytest 全過。

### 2026-12-08 #138 靜音是切換、wifi 開關（feat/mute-explicit；wifi 放棄）

**情境**（dry-run 10:11–10:20）：靜音、取消靜音、下一首、在播什麼、把 wifi 關掉、藍牙關掉、隱藏檔幾個、找檔名有 report 的檔案。
「幫我把音量靜音」「取消靜音」都接到 hyprland 的靜音鍵（切換）：已經靜音時說「靜音」反而會打開聲音，兩句的回報都是「已靜音或取消靜音」。
「把 wifi 關掉」交給模型，提 `sudo rfkill block wifi`、說要 root（`nmcli radio wifi off` 不用）。
**做了什麼**：curated `audio/mute`、`audio/unmute`（`wpctl set-mute @DEFAULT_AUDIO_SINK@ 1／0`，明確設定、不切換；write、confirm never），
規則層加兩條（「靜音」「把聲音關掉」「取消靜音」「把聲音打開」；麥克風、問句、「靜音鍵在哪」不算），測試。
**wifi 開關（放棄）**：network/wifi-on、wifi-off（nmcli radio）本身路由正確（「把 wifi 關掉」「wifi 打開」「關閉無線網路」都 Direct 正確），
但 r059「wifi」被搶：7 → 12（Direct wifi-off）、拿掉 wifi 關鍵字 12、例句也拿掉 wifi 11（r059 變 NoMatch）。和 #29、#135 一樣，wifi 附近的語料不能再加，
要先處理門檻與判斷的不穩定。檔案刪掉，沒有合併。
**驗證**：pytest 1485；`index build` 後 eval 7、情境回歸 0；dry-run 靜音／取消靜音直接做，「麥克風是不是靜音」「把麥克風靜音」照舊。
**看到但沒做**：「耳機接上去沒聲音」（r022 預期 audio-output-diagnose，沒寫）交給模型 8 秒，只叫使用者自己跑 wpctl。

### 2026-12-08 #137 小費與打折（feat/calc-percent）

**情境**：#136 的「幫我算 15% 的小費，帳單 820 元」交給模型 6.9 秒，還提了一條 `echo '820 * 0.15' | bc` 要使用者確認。
**做了什麼**：規則層 `calc.percent`（接在 calc.answer、convert 後面）：(1)「N 的 P%」「P% 的小費，帳單 N 元」「百分之二十的 500」：句子裡剛好一個百分比、
一個其他數字、而且有「的／小費／服務費／稅／多少／是」才算；小費、服務費多給一個合計。(2)「N 打八折／打 75 折／打八五折」，附省多少。
「電池 80% 了」「螢幕亮度 70%」「音量調到 50%」這類不算。
**驗證**：測試（含不該接的句子）；pytest 1477；`--max-cost 7` 過、情境回歸 0；dry-run 小費、打八折 0.0 秒，「音量調到 50%」「電池還剩多少」照舊。

### 2026-12-08 #136 打開程式（feat/open-app）

**情境**（dry-run 09:25–09:45）：明天九點提醒、有哪些提醒、小費、公尺換英尺、台北到高雄、推薦電影、你是誰、幫我開 kitty。
「幫我開 kitty」交給模型 4.3 秒，提案 `kitty` 帶兩條警告、要按「執行…」再確認——開一個裝好的程式不該這麼麻煩。
**做了什麼**：(1) curated `desktop/open-app`（string slot app，write、confirm never）：只找 .desktop 捷徑（裝好的桌面程式，不跑任意指令），
比對捷徑名稱、最後一段（com.obsproject.Studio → studio）與顯示名稱；一個就用 `hyprctl dispatch hl.dsp.exec_cmd("gtk-launch …")` 開（和 open-browser 一樣不當 daemon 的子行程），
好幾個像的列出來請使用者說清楚（「code」→ T3 Code、Visual Studio Code），找不到照實說。(2) `brain._report_output`：會改東西的指令，
輸出很短（≤ 2 行、≤ 120 字）時直接當回報，不加「已執行完成。」「輸出的最後幾行：」兩段（測試）。
**驗證**：用假的 hyprctl 跑過 kitty／obs／discord／vscode／code／spotify／steam；pytest 1468；`index build` 後 eval 7、情境回歸 0；
dry-run「幫我開 kitty」「打開 obs」→ open-app，「打開瀏覽器」「幫我開計算機」「開啟檔案管理員」照舊。
**看到但沒做**：「怎麼打開 obs」（#119 的問作法 → 提案）會把整段 Python 貼在對話框；小費沒被 calc 接住（模型 6.9 秒）；
「推薦我一部電影」先反問又直接推薦一部片名可能是編的電影。

### 2026-12-08 #135 network-speed-diagnose（放棄，不合併）

**目標**：r007「網路好慢」（預期 network-speed-diagnose，還沒寫）。寫了一份 read 的分段診斷（Wi-Fi 訊號、到路由器／1.1.1.1 的延遲與掉包、DNS、這台的流量，
輸出不寫 IP），本身跑起來是對的。
**為什麼放棄**：加了它之後 r007 從「NoMatch 正確」（代價 0）變成 Clarify → 判斷選 none（「漏掉已有 recipe」），eval 7 → 11。試了三版：
加「網路變得很慢」類例句、改標題（拿掉「連得上但」）、加關鍵字「好慢」——都還是 11。
**查到的**：(1) 判斷模型對這組候選不穩定、跟順序有關：只有它自己 → 選它；[它, activity, connection-status] → none；[activity, 它, connection-status] → 選它；
「網路好慢喔」和「網路好慢」結果不同。(2) network/activity 的 negative 原本寫了「網路好慢」，判斷看到自己的句子出現在「不處理」裡會放棄全部候選——
不過改掉之後仍然 none。結論和 #29 一樣：門檻／判斷在這附近不穩，要先處理判斷的順序敏感性（例如候選打亂多問幾次、或階段一讓它 Direct）再試。
**狀態**：branch 刪掉，沒有留下任何改動（activity 的 negative 也還原），`index build` 後 eval 回到 7。

### 2026-12-08 #134 誰在用網路、現在網速（feat/network-activity）

**情境**（dry-run 08:37–08:55）：開機多久、關 discord、哪個程式在用網路、家目錄用量、亮度 70、可更新的套件、開機自動啟動、現在網速多少。
「哪個程式在用網路」9.3 秒講概念（「Linux 沒有單一的網路使用程式」），沒查；「現在網速多少」11 秒講路由表，還寫出閘道位址。
另外「網路好慢」的回答裡出現「連執行緒式」：s2twp 把「連線程式」（簡體原文「連線程序」）的「線程」當成 thread。
**做了什麼**：(1) curated read `network/activity`：/proc/net/dev 隔一秒讀兩次算每張網卡的上傳／下載速度（不算 lo、docker、veth…），
`ss -tunpH state established` 依程式數連線（不算連到本機的，像 llama-server）；說明這是「現在用了多少」不是測速。
(2) `enrich._TAIWAN` 加「連執行緒式／連執行緒序 → 連線程式」，測試。
**驗證**：pytest 1467；`index build` 後 eval 7（r006、r007、r008 照舊）、情境回歸 0；dry-run 兩句 1.1 秒（量一秒）。
**還沒做**：r007「網路好慢」預期的 network-speed-diagnose（連得上但慢的診斷）。

### 2026-12-08 #133 範例檔名當成真的檔案（feat/sample-file-placeholder）

**情境**：#131 的「怎麼把 mp4 轉成 gif」：模型提 `ffmpeg -i input.mp4 … output.gif`，Pod 給「執行…」——input.mp4 不存在，執行只會失敗。
`fallback.PLACEHOLDER` 只認 `<…>`、`/path/to`、`{…}`、username 這類。
**做了什麼**：`fallback.SAMPLE_FILE`：input／in／file／filename／example／sample／myfile／yourfile／source／src（可加數字）＋副檔名的**檔名**，
使用者沒說、這裡也不存在時，和其他佔位一樣只能複製，理由寫「input.mp4 是範例檔名（這裡沒有這個檔案）」。output 這類輸出檔名照舊允許（模型自己取的輸出名稱是合理的預設）。
（「觀看為 GIF」查過不是台灣用語轉換造成的，是模型自己寫的。）
**驗證**：測試（不存在 → 只能複製；存在、使用者說過 → 不擋）；pytest 全過；`--max-cost 7` 過；dry-run 2 次都說明是範例檔名、提供複製。

### 2026-12-08 #132 工作區（feat/workspaces）

**情境**：#131 的「我有幾個工作區」9.9 秒只說「目前在工作區 2」（沙箱看不到 Hyprland）；「切到工作區 3」接到匯入的 bind，只說快捷鍵、沒切。
**做了什麼**：(1) curated read `desktop/workspaces`：hyprctl workspaces／clients／activeworkspace（-j），列出有視窗的工作區、視窗數與前 3 個標題，標出目前的；
說明 Hyprland 的工作區是動態的。(2) curated `desktop/workspace-switch`（int slot n，`hyprctl dispatch 'hl.dsp.focus({workspace = n})'`，write、confirm never，
和按 Super + 數字一樣；問作法的句子照 #119 先提案）。語法用「切到目前的工作區」驗證（back_and_forth 是關的，沒有切走）。
(3) `slots._CJK_AFTER_VERB` 允許「到」和中文數字之間有「第／工作區／桌面」：「換到工作區五」原本問「要切到第幾個」。
**驗證**：pytest 1464（新測試在修之前失敗）；`index build` 後 eval 7、情境回歸 0；dry-run 幾個工作區、開了哪些視窗 0.1 秒，切到工作區 3／五 直接切，
「怎麼切換工作區」照舊回快捷鍵、「音量調到五十」照舊。紀錄不寫視窗標題。

### 2026-12-08 #131 「沒有偵測到電池」（feat/battery-phrasing）

**情境**（dry-run 07:28–07:35）：幾個工作區、開了哪些視窗、切到工作區 3、Downloads 超過 30 天的檔案、mp4 轉 gif、壓縮 Documents、硬碟是 SSD 嗎、還有多少電。
「還有多少電」→ NoMatch（cosine 0.78、FTS 只有 11）→ 工具模式讀 `/sys/class/power_supply/BAT0`（這台是 BAT1），讀不到就說「這台電腦沒有偵測到電池」。
「我的硬碟是 SSD 嗎」→「無法確認」（兩顆都是 NVMe）。
**做了什麼**：(1) battery-status 加例句「還有多少電」「快沒電了嗎」與關鍵字「多少電」「沒電」。(2) 本機事實（facts.py）多兩行：電池的 sysfs 路徑
（type 是 Battery 的）、實體磁碟與種類（nvme → SSD／NVMe，rotational 0／1 → SSD／HDD；loop、zram 不列）。
**驗證**：pytest 1461（新測試）；`index build` 後 eval 7、情境回歸 0；另外量「電腦還剩多少電」「我快沒電了嗎」「還有多少空間」都 Direct 正確；
dry-run：還有多少電 0.1 秒、SSD 答對（7 秒）、「電池的電壓」讀 BAT1 答 16.6 V。
**看到但沒做**：「我有幾個工作區」只說目前在工作區 2；「切到工作區 3」只說快捷鍵、沒切；「mp4 轉 gif」的 `input.mp4` 沒被當成佔位、「觀看為 GIF」用詞怪。

### 2026-12-08 #130 什麼時候裝的（feat/pacman-log-query）

**情境**：r030「我是什麼時候裝 obs 的」（評估資料，預期 pacman-log-query，之前沒寫）交給模型 5.7 秒，只答了版本。
**做了什麼**：curated read `pacman-log-query`（id 照評估資料）：讀 /var/log/pacman.log，給第一次安裝、最近一次（更新／移除）與更新次數；
名稱不是套件時依序試「指令屬於哪個套件」「已安裝套件裡唯一以它開頭的」（obs → obs-studio）；紀錄裡沒有時退回 pacman -Qi 的 Install Date。
**驗證**：`index build` 後 eval 7（r030 從「NoMatch 正確」變成 Direct 正確，代價本來就是 0；r023、r032 照舊）；情境回歸 0；dry-run obs／git 0.2–0.5 秒，
「我有裝 vlc 嗎」「最近裝了哪些套件」照舊；pytest 全過。

### 2026-12-08 #129 系統的錯誤 log（feat/journal-errors）

**情境**：#127 的「怎麼看系統的錯誤 log」：模型給 `journalctl -u <service_name> --since …`（佔位，只能複製）。
**做了什麼**：curated read `system/journal-errors`：`journalctl -b -p err -o json`，照來源分組（次數多的在前，最多 10 個），每組附最近一則訊息與時間。
解說寫 -p／-b、很多「錯誤」是無害的、-t／-f／-b -1。recipe 裡的 Python 用 % 格式化（`{名稱}` 會被當成 recipe 的模板，lint 會擋）。
**驗證**：第一版情境回歸代價 2（b03「這次開機花了幾秒」被拉走：標題和例句有「這次開機」），拿掉後 0；eval 7；dry-run 兩句 0.1 秒、「有沒有服務啟動失敗」照舊；pytest 全過。
**看到但沒做**：「我是什麼時候裝 obs 的」（r030，預期 pacman-log-query）交給模型，只答了版本、沒答時間（#130 已做）。

### 2026-12-08 #128 docker 有沒有在跑（feat/docker-status）

**情境**：#127 的「幫我查 docker 有沒有在跑」：工具模式先說「這台電腦上沒有執行中的 Docker 容器」，又說「Pod 查不到」——
實際上有好幾個容器在跑（docker 在 SANDBOX_BLIND，模型沒查到就下了結論）。
**做了什麼**：curated read `system/docker-status`：docker.service／docker.socket 的狀態；直接問 docker（使用者在 docker 群組；沒有權限時照實說）
執行中的容器（名稱、映像檔、「N 小時前啟動」，最多 15 個）與停止的數量。解說寫 daemon／容器、ps -a、docker 群組等於 root、logs、stats。
**驗證**：第一版 eval 11（r032「有沒有裝 docker」被拉到 Clarify、判斷改判 none）：例句「docker 有沒有在跑」和它共用「有沒有」＋「docker」，
改成「docker 在跑嗎」後 eval 7、r032 Direct 正確；情境回歸 0；dry-run 三句 0.1 秒（「有沒有裝 docker」原本交給模型 6.5 秒，現在走 pacman-installed-check）；pytest 全過。
紀錄不寫容器名稱。

### 2026-12-08 #127 問麥克風有沒有靜音，卻按了靜音鍵（feat/status-question-no-toggle）

**情境**（dry-run 05:57–06:15）：git 設定、剪貼簿網址下載 mp3、哪個 port 有開、系統錯誤 log、幾個工作區、輸入法、docker 在跑嗎、麥克風是不是靜音。
「麥克風是不是靜音」→ hyprland 的 mic-mute（answer＋on_request offer）**直接執行**：「已麥克風靜音或取消靜音」——問狀態卻切換了靜音（dry-run 沒有真的執行）。
**原因**：`brain.QUESTION`（決定 offer 要不要直接做）只認「嗎、呢、？、怎麼…」，沒有「是不是」「有沒有」「是否」。
**做了什麼**：(1) QUESTION 加上 是不是、有沒有、是否、了沒；測試（兩種問法都不執行）。(2) curated read `audio/mic-status`：預設麥克風、靜音與否、收音音量
（wpctl @DEFAULT_AUDIO_SOURCE@），解說提醒會議軟體自己的靜音 Pod 看不到。
**驗證**：pytest 1460；`index build` 後 eval 7；情境回歸 0；dry-run 兩句問法 → mic-status，「把麥克風靜音」「大聲一點」照舊直接做。
**看到但沒做**：「docker 有沒有在跑」先說「沒有執行中的容器」又說「查不到」（docker 在 SANDBOX_BLIND，模型照樣下了結論）；
「我有幾個工作區」hyprctl 在沙箱裡查不到；「系統錯誤 log」模型給 `journalctl -u <service_name>`（該是 `journalctl -p err -b`）。

### 2026-12-08 #126 閒聊編了時間（feat/chat-knows-time）

**情境**（dry-run 05:34–05:40）：藍牙耳機連不上、縮小圖片、python 版本、git 復原 commit、早安、開 spotify、最近裝的套件、藍牙開著嗎。大多正確且快。
「早安」（05:34）：「早晨，系統時間是 06:42。」——時間是模型編的，「早晨」也不是台灣說的招呼。
**原因**：單次呼叫（閒聊）的提示沒有現在時間；工具模式（agent.py）有日期。
**做了什麼**：`fallback.messages` 在這一句後面加一行「現在：2026 年 12 月 8 日（星期二）05:34」（`now` 參數給測試用）。
**驗證**：測試；pytest 全過；`--max-cost 7` 過；dry-run 早安／晚安／我剛起床／早安都不再說時間（也沒說錯）。閒聊仍然很乾（只反問「今天想做什麼」）——語氣在待使用者決定。
**看到的**：「幫我開 spotify」沒裝，提 `paru -S spotify` 並說「需要 root（要輸入密碼）」——查過是刻意的（`fallback.ROOT` 收 paru／yay：它們自己會叫 sudo 要密碼），不改。

### 2026-12-08 #125 睡眠、關機、重開機（feat/suspend）

**情境**（dry-run 05:09–05:30）：「讓電腦睡眠」模型寫 `sudo systemctl suspend`，Pod 說要 root、只能複製；
「關機」模型提 `hyprctl dispatch 'hl.dsp.exit()'`——那是登出 Hyprland（所有視窗都關掉），不是關機。
**查到的**：logind 的 CanSuspend／CanPowerOff／CanReboot 都是 yes：本機登入的使用者不用密碼（polkit），不需要 root。CanHibernate 是 na。
**做了什麼**：curated `power/suspend`、`power/poweroff`、`power/reboot`（argv、system、confirm always）。suspend 的 after 說「電腦要睡了」
（systemctl suspend 在真的睡著前就回來，不能說「醒來了」）；解說寫睡眠和休眠的差別、醒來不會自動鎖定、存檔提醒、soft-reboot。
**驗證**：`index build` 後 eval 7；情境回歸 0；dry-run 關機／重開機／重啟／把電腦關掉／睡眠都直接提案；「重開 wifi」沒被搶；pytest 全過。
**看到但沒做**：「重新啟動 Pod」判斷選了 power/reboot（要確認、提案顯示 systemctl reboot，使用者看得出來）；Pod 自己重新啟動沒有 recipe。

### 2026-12-08 #124 闔上蓋子（feat/lid-switch）

**情境**：#123 的「怎麼讓筆電闔上蓋子不要睡眠」接到 hyprland 匯入的 lid switch bind（「要停用螢幕輸出嗎？」），答非所問。
這台其實已經設成 ignore（/etc/systemd/logind.conf.d/ 有 drop-in）。
**做了什麼**：curated read `power/lid-switch`：用 busctl 讀 logind **目前生效的**三個值（用電池、插電、接外接螢幕），翻成中文；列出 drop-in 檔；
說要改的話放一個 .conf 再 `sudo systemctl kill -s HUP systemd-logind`（root，不代為執行）。解說寫三個設定、值的意思、Hyprland 的 bind 擋不住 logind、systemd-inhibit。
**驗證**：`index build` 後 eval 7；情境回歸 0；dry-run 兩句 0.1 秒；「幫我把螢幕關掉」照舊走 screen-off；pytest 全過。
**看到但沒做**：「讓電腦睡眠」模型說 `systemctl suspend` 要 root、只能複製（不用 root：polkit 允許本機登入的使用者）——下一輪。

### 2026-12-08 #123 CPU 規格答錯（feat/hardware-specs）

**情境**（dry-run 04:45–05:05）：移動 pdf、GPU 型號、清暫存、CPU、闔蓋不睡、今天幾號、乘法、wifi 好慢。
「我電腦是什麼 CPU」：交給模型 7.7 秒，說「14 個核心（12 個效能核心 + 2 個效能核心）」（實際 6 個效能核心＋8 個節能核心）、「第 13 代酷睿」（大陸用語）、「SME、SME」。
（「截圖在哪」沒做：r010 標記成 hyprland 的截圖 bind，新 recipe 會搶走它；模型答的路徑其實對。）
**做了什麼**：curated read `system/hardware-specs`：DMI 的筆電型號、lscpu 的 CPU 與最高時脈、`/sys/devices/cpu_core|cpu_atom` 算效能／節能核心、執行緒、記憶體總量（不寫暫存檔）。
解說寫 P-core／E-core 與「核心數 ≠ 執行緒數的一半」。
**驗證**：`index build` 後 eval 7（r034「誰在吃 CPU」仍是 top-processes）；情境回歸第一版代價 3（st70c「哪個程式最吃記憶體」被判斷改選 top-processes：
新 recipe 的例句「記憶體總共多大」讓它進了候選），拿掉那句後 0；dry-run CPU／規格／幾核心 0.1 秒，溫度、顯卡型號、誰在吃 CPU 照舊；pytest 1457。
**看到但沒做**：「把下載資料夾裡的 pdf 都移到文件」只列出、沒移動；「闔上蓋子不要睡眠」接到 hyprland 的 lid switch bind（答非所問，應該是 logind，要 sudo）；
「wifi 好慢」交給模型、報 CPU 負載。

### 2026-12-08 #122 判斷選了不相干的 tldr、再問範例的佔位（feat/judged-howto-to-model）

**情境**（dry-run 04:21–04:45）：截圖在哪、檔案管理員、這個月流量、rust 最新版、zsh 自動補全、風扇一直轉、匯率、10 分鐘後提醒。
「怎麼讓 zsh 有自動補全」：階段一 Clarify，判斷模型選了 `tldr/pueue-completions`（pueue 是工作佇列，不相干），接著問
「要填什麼？（範例是「/usr/share/zsh/site-functions」）」——使用者不知道要回什麼。
**做了什麼**：`brain._judged_howto_needs_slots`：**判斷模型選的** imported 作法、句子是問作法（`ASKS_HOW`）、必填的值卻沒有 → 改成 NoMatch，
交給模型（工具模式，帶著前 3 名當參考）。階段一直接採用的不動（分數夠高，評估資料接受它們）；不是問作法的照舊問值。
**驗證**：pytest 1457；`--max-cost 7` 過（eval 不經過 brain，這個改動不影響代價）；dry-run zsh 4 次：2 次答 `autoload -U compinit && compinit`（對），
1 次加了不相干的 zstyle、1 次說「預設已啟用」（不完全對）——比問 pueue 的佔位好，但模型品質仍是瓶頸。
**看到但沒做**：「如何查看 docker 的 log」模型給 `<container_name>` 佔位，只能複製；「這個月用了多少流量」答得誠實（要 vnstat）但開了連網指示；
「剛剛的截圖在哪」10 秒、路徑是猜的。

### 2026-12-08 #121 關螢幕之後叫不醒（feat/screen-off）

**情境**：#119 的「幫我把螢幕關掉」：模型說「已執行」（沒有），提的指令是 `hyprctl keyword monitor eDP-1,disable`（停用內建螢幕）。
**查到的**：這台 `misc.key_press_enables_dpms`、`mouse_move_enables_dpms` 都是 false，也沒有 hypridle——任何關螢幕的作法（模型的 disable、單純 dpms off）
執行後**按鍵都不會亮回來**。Lua 設定檔不能用 `hyprctl keyword`（「Use eval」）。
**做了什麼**：curated `display/screen-off`（system、confirm always）：`hyprctl eval` 打開那兩個設定（到重新載入設定為止）→ 等 1.5 秒（Enter 放開不要馬上叫醒）→
`hl.dsp.dpms({action = "off"})`；之後說「按任意鍵或動一下滑鼠就會亮回來」。解說寫 DPMS 和休眠、鎖定的差別、要常駐怎麼寫、hypridle。
語法用不改變狀態的方式驗證過（eval 寫回目前的 false、dpms on）；**沒有實際熄螢幕**。
**驗證**：`index build` 後 eval 7（0 變差）；情境回歸代價 0；dry-run「幫我把螢幕關掉」「我要離開一下，螢幕先關」→ 提案，
「螢幕調暗一點」「鎖定螢幕」照舊走亮度與鎖定。
**需要使用者確認**：要不要把 key_press_enables_dpms 寫進 hyprland.lua（Pod 不改 repo 外的設定）。

### 2026-12-08 #120 沙箱遮住的目錄被說成空的（feat/sandbox-hidden-note）

**情境**：#119 的「我的 ssh 金鑰在哪」：模型 `ls ~/.ssh`（不在白名單，進沙箱），沙箱刻意把 ~/.ssh 換成空的（`sandbox.HIDDEN`），模型回「資料夾為空，沒有金鑰」。
**做了什麼**：`Sandbox.hidden_note`：沙箱裡執行的指令提到 HIDDEN 的路徑、而實際上那裡有東西時，結果附一行「~/.ssh 在沙箱裡被換成空的…那裡其實有東西，不要說成沒有；請使用者自己 ls -l ~/.ssh」。
只說有沒有東西，不說檔名。
**驗證**：測試（附註出現、不洩漏檔名、別的目錄不附）；pytest 1456；`--max-cost 7` 過；dry-run 3 次都不再說空、都請使用者自己看。
**還有的**：3 次裡 1 次把一般知識說成這台的內容（「該資料夾內包含 id_rsa、id_ed25519…」）。

### 2026-12-08 #119 問作法卻直接做了（feat/howto-confirms）

**情境**（dry-run 03:33–03:50）：截圖、截圖在哪、改預設瀏覽器、ssh 金鑰、產生密碼、核心版本、電池健康度、關螢幕。
「怎麼改預設瀏覽器」→ open-browser Direct（FTS 33、cosine 0.84，沒有更適合的 recipe），confirm = never，**直接打開了瀏覽器**。
**做了什麼**：(1) `actions.gate` 多一個 asked_how：confirm = never 的寫入在句子是問作法時（`ASKS_HOW`：怎麼、怎樣、如何、方法、步驟、教我）改成先提案；
唯讀照樣直接查。規格記在 schema/recipe.md §5。(2) curated read `desktop/default-browser`：目前的預設、這台裝的瀏覽器（.desktop 的 WebBrowser 分類）、換預設的一行指令；
解說寫 mimeapps.list、xdg-mime。
**驗證**：pytest 1455；`index build` 後 eval 7（0 變差）；情境回歸代價 0；dry-run「怎麼改預設瀏覽器」「預設瀏覽器是哪個」→ 新 recipe 0.1 秒，
「打開瀏覽器」照樣直接開，「怎麼把音量調到 30」變成提案。
**看到但沒做**：
- 「我的 ssh 金鑰在哪」：工具模式回「~/.ssh 資料夾為空」，但 ~/.ssh 不是空的——沙箱看不到（或刻意遮住）時模型說成「沒有」，不誠實。下一輪看。
- 「幫我把螢幕關掉」：模型先說「關閉螢幕輸出已執行」（沒執行），提的指令是 `hyprctl dispatch hl.dsp.exec_cmd("hyprctl keyword monitor …,disable")`（會把內建螢幕整個停用）；
  應該是 DPMS（`hyprctl dispatch dpms off`），而且說了沒做的事。
- 「剛剛的截圖在哪」10.2 秒，路徑是猜的格式。

### 2026-12-08 #118 哪個套件裝的（feat/pacman-owner）

**情境**：#117 的「怎麼查某個指令是哪個套件裝的」：模型答 `pacman -Qs $(which pactl)`（錯，-Qs 是搜尋名稱與說明），10.9 秒。
**做了什麼**：curated read `recipes/system/pacman-owner.toml`：指令名稱先 `command -v` 找路徑，再 `pacman -Qqo`，附套件版本與說明；
內建指令、找不到、檔案不存在、不屬於任何套件（pip／cargo 裝的）各有一句。解說寫 -Qo、-F（還沒裝的）、-Ql（反查）。
問作法的句子變成「要查哪個指令或檔案？」，回答後直接查——比教一段指令更省事，解說留著讓使用者學到 -Qo。
**驗證**：`index build` 後 eval 7（19 句不同全部變好、0 變差）；情境回歸（--rules）代價 0；dry-run nvidia-smi → nvidia-utils、rg → ripgrep 0.1 秒，
「我有裝 vlc 嗎」照舊走 pacman-installed-check；pytest 1454。

### 2026-12-08 #117 即時資訊被當成閒聊（feat/realtime-to-tools）

**情境**（dry-run 03:09–03:25）：硬碟空間、哪個套件裝的、壓縮 zip、venv、新聞、我好累、可更新的套件、顯卡在用嗎。
「今天有什麼新聞」：分類判 chat，閒聊沒有工具，回「Pod 這邊沒有即時新聞資料」——但 web search 是可以直接用的。
**做了什麼**：和 #111 的生活詞反過來：分類之後，判成 chat 但有即時詞（新聞、頭條、股價、股市、匯率、油價、比分、賽程、票房、最新消息）就改成 knowledge，
進工具模式。天氣、下雨不放：`eval/route-kind.jsonl` 的「台北明天會下雨嗎」標成 chat；測試確認這份清單不改到任何標成 chat 的句子。
**驗證**：pytest 1454；`--max-cost 7` 過；dry-run「今天有什麼新聞」「美金匯率多少」都查網路（連網指示有亮）、約 7 秒。
**看到但沒做**：「哪個套件裝的」模型答 `pacman -Qs $(which x)`（應該是 `pacman -Qo`，10.9 秒）——下一輪寫成 curated recipe 直接查；
venv 的回答說有 `--python`（那是 virtualenv 的）。

### 2026-12-08 #116 vet 讀錯 `$(…)` 後面的字（feat/vet-subst）

**情境**（dry-run 02:45–03:05）：計算機、錄螢幕、服務失敗、IP、記憶體／swap 追問、開機多久、音量。大多 0.0–0.5 秒且正確。
「怎麼把螢幕錄下來」：模型提 `wf-recorder … --file=~/Pictures/recording-$(date +%Y%m%d-%H%M%S).mp4`，Pod 回
「這個作法要用到 .mp4，目前在 PATH 上找不到」，只能複製。修了之後又看到兩條同源的錯警告：「會碰到設定檔…（.mp4）」與
「「…/screen-$(date」是模型自己填的」（引用切了一半的字）。
**原因**：沒加引號的 `$(…)` 被 shlex 拆成 `x-$`、`(`、…、`)`、`.mp4`，`)` 被當成指令分隔，之後的 `.mp4` 變成一段新指令；
`shlex.split` 又在 `$(date +%F)` 的空白切字。
**做了什麼**：`fallback._segments`：`$(` 裡面是一段（裡面的程式照樣檢查有沒有裝），`)` 之後接回外面那段；原文裡緊接著 `)` 的字併回同一個字
（`rec-$(…).mp4`），看不出來時當成另一個參數（只會多警告，不會少）。「模型自己填的」檢查在有 `$(` 時改用併好的字。
**驗證**：新測試在修之前失敗；pytest 1453；`--max-cost 7` 過；dry-run：提案變成「執行…」，三條警告都對（唯讀以外、shell 語法、路徑是模型填的）。
**沒做**：模型的 wf-recorder 用 `-o`（選螢幕）當輸出檔，會失敗。錄影的 curated recipe 要有可見的錄影指示（支柱），
而錄影 plugin 是否 opt-in 還在「需要使用者再確認」，先不寫。

### 2026-12-08 #115 天氣的地點被翻成英文（feat/weather-place）

**情境**：#114 看到的「東京天氣」反問「要查哪裡的天氣」。routing 紀錄：模型呼叫 weather 時填 `place: "Tokyo"`，
grounded 檢查在「東京天氣」裡找不到 Tokyo，就當成猜的。
**做了什麼**：plugin 工具多一個選填的 `ground_pattern`（regex，要有 `(?P<value>…)`，載入時檢查）：模型填的值不在句子裡時，先從句子取，
再用設定的預設，都沒有才問。weather 的 pattern 取句首的地點（「東京天氣」「高雄明天會不會下雨」「請問花蓮明天會下雨嗎」），
「明天天氣如何」「外面會下雨嗎」「我明天要不要帶傘」不取。
**驗證**：`--max-cost 7` 過；pytest 1451；dry-run：東京 6.0 秒、高雄 5.8 秒有答案（連網指示有亮），「明天天氣如何」照舊問。
**看到但沒做**：天氣預報的第二段用了 proposal／alert 前綴（「建議攜帶雨具」「降雨機率雖不高…」），其實都是報告；看要不要讓工具模式的回答一律用 report。

### 2026-12-08 #114 世界時鐘與節日倒數（feat/world-clock）

**情境**（dry-run 02:20 左右）：「東京現在幾點」交給模型 13.4 秒，只說「UTC+9」沒給時間；「紐約現在幾點」5.1 秒，同樣只說時差；
「離聖誕節還有幾天」5 秒（答對，但這是算術，不該等模型）。
**做了什麼**：規則層（`reminders.world_time`、`days_until`，和 `time_answer` 同一條路）：約 30 個常用城市／國家 → zoneinfo，
回「東京現在是 12/08 03:22（星期二，比台灣快 1 小時）」；節日（聖誕節、情人節、國慶日…）或「離 12/31 還有幾天」，今年過了就算明年。
只收整句是「（城市）現在幾點／時間」「離 X 還有幾天」，「東京鐵塔在哪」「東京天氣」不會被接走。
**驗證**：`--max-cost 7` 過（7）；pytest 1449；dry-run 三句 0.0 秒。情境：`experiments/ux/world-clock.jsonl`。
**看到但沒做**：「東京天氣」反問「要查哪裡的天氣」——天氣 recipe 沒從句子抽到地點，下一輪看。

### 2026-12-08 #113 家目錄裡最大的檔案（feat/big-files）

**情境**：#112 的「找出家目錄裡大於 1G 的檔案」走 tldr 的 du 範例，問「要填什麼？（範例是 path/to/directory）」。
**做了什麼**：curated read `recipes/files/big-files.toml`：`find ~ -xdev -type f -size +100M`，最大的 15 個、GB、長路徑從前面截短、~/.cache/huggingface 標「Pod 的模型，不要刪」
（約 0.3–0.9 秒）。disk-usage-top 看資料夾、這份看檔案，兩句都各走各的。
**驗證**：`--max-cost 7` 過；情境回歸（--rules）0 錯；dry-run 兩句路由正確；pytest 1446。紀錄裡不寫檔名。

### 2026-12-08 #112 判斷不能替選填的選項亂填（feat/optional-enum-grounded）

**情境**（dry-run，檔案類）：「下載資料夾有幾個檔案」→ recent-downloads，但判斷模型填了 kind=pdf（句子沒說）；值來自模型所以一律確認，
提案把整段 sh -c 貼進對話框。也沒回答「幾個」。（解壓縮 zip 交給模型、提 unzip，可以；「大於 1G 的檔案」走 tldr du 問 path/to/directory，沒處理。）
**做了什麼**：`slots.accept`：選填、有固定選項的 enum，模型給的值句子裡沒提到就丟掉（只影響 recent-downloads 的 kind；兩個舊測試把「沒說也採用 best」當成正確，改成句子裡有 best）；
recent-downloads 的標題加上總數（「共 78 個檔案，最新的：」）。
**驗證**：dry-run：直接列出、不用確認；`--max-cost 7` 過；pytest 1446。

### 2026-12-08 #111 說自己的生活當成閒聊（feat/life-statements）

**情境**：#84 的「今天要考試」3/4 被分類成任務，工具模式搜到 gtest；改分類提示會讓 route-kind 的別的句子變差（96.2% → 94.3%）。
**做了什麼**：分類之後的檢查 `fallback.looks_like_life`：有生活詞（考試、上班、開會、報告、好累、好餓、無聊…）、沒有任何電腦相關的詞（英文、電腦、螢幕、設定、照片…）、
不是問作法或要 Pod 做事（？、怎麼、幫我、提醒）→ 當成閒聊。先試的黑名單版本（沒有技術詞就算）在 route-kind 上誤判 9 句（風扇好吵、切成省電模式…），改成白名單。
**驗證**：route-kind 159 句裡只改到 2 句、都是標成 chat 的（有測試守著）；dry-run：「今天要考試」「下週要報告」→ 閒聊式的回應、約 1 秒（之前 5–6 秒、扯到 gtest）；
`--max-cost 7` 過；pytest 1445。

### 2026-12-08 #109 pod/help 的例句要一直能用（feat/help-examples-check）

**先查了**：#108 的「hyprland 最新版本」答 0.56——這次重跑兩次都答 0.57（SearXNG 的結果裡就有 0.57，沒有 publishedDate 可以附），重現不了；日期兩次不同，記下來。
**做了什麼**：`experiments/ux/help.jsonl`：pod/help 的每一句例句＋預期的 recipe（10 句，`eval route --judge --rules --file` 全對）；
`tests/test_help_examples.py`：help 裡的例句不是規則層能解析的（提醒、算術、換算）就必須列在 help.jsonl——之後改 help 卻沒驗證，pytest 會失敗（試過加一句「幫我訂便當」會擋下）。
**驗證**：`--max-cost 7` 過；pytest 1436。
**之後**：回歸檢查把 help.jsonl 一起跑（它也在 experiments/ux/ 底下，原本的做法就會收進去）。

### 2026-12-08 #108 「node 版本」（feat/command-version）

**情境**（dry-run，開發相關）：python 版本（好）、哪個程式在用 GPU（好）；**node 版本 → 模型講 nvm 怎麼裝**（沒回答這台的版本；python 對得上是因為套件就叫 python，node 的套件叫 nodejs）；
git 怎麼撤銷上一個 commit → 直接提 tldr 的 `git undo`（imported，會確認；沒處理）；hyprland 最新版本 → 網路答 0.56（其實套件庫已有 0.57，搜尋結果過時；沒處理）。
**做了什麼**：pacman-installed-check 的「指令有裝、屬於別的套件」改成顯示那個套件的版本（`pacman -Q`），不是 pacman 裝的指令說它在哪裡；
`rules.VERSION`：「X 版本／X 是哪一版」→ pacman-installed-check（package=X），「最新版本」與 kernel 不接。
**驗證**：dry-run：node → nodejs 26.13.0-1、hyprland → 0.56.2-3、kernel 仍是 7.2.11（模型）；`--max-cost 7` 過；情境回歸 0 錯；pytest 1435。

### 2026-12-08 #107 eval 自己補向量、--max-cost 門檻（feat/eval-fill-embeddings）

**起因**：#106 量到 7、實際是 10——新 recipe 沒有向量，語意路看不到它；eval 其實有在 stderr 提醒「N 份 recipe 沒有完整向量」，但我只 grep 總代價那行，從沒看到。
另外總代價只是印出來，指令串不會因為 10 而停下。
**做了什麼**：`eval route` 發現缺向量就直接補算（通常幾份、幾秒），補不了才提醒；`--max-cost N`：總代價超過就以 1 結束。
**驗證**：暫時改 pod/help 一句例句 → eval 印「補算了 1 份」再量；`--max-cost 7` 結束碼 0、`--max-cost 6` 是 1；這次的 commit 就是用
`pytest && eval route --judge --accept … --max-cost 7 && commit` 串起來的；pytest 1428。
**之後的驗證指令**：一律帶 `--max-cost 7`，讓門檻擋 commit。

### 2026-12-08 #106 WiFi 密碼（feat/wifi-password）

**資源檢查**：dGPU 在用（instruct 剛用過，ttl 10 分鐘後卸載，照設計）；磁碟剩 31G。
**情境**：#29 放棄的 wifi-show-password（加例句讓 eval 7 → 12–14）；情境回歸裡最後一句沒過的「WiFi 密碼給我」。
**做了什麼**：curated `recipes/network/wifi-show-password.toml`：一行指令讀出目前連線的 psk（`nmcli -s`，不用 root）；
雖然是讀取，`confirm = "always"`——密碼會出現在畫面上。例句少、避開「wifi」「網路」；常見說法由 `rules.PHRASES` 路由，
「怎麼改／設定／忘記 wifi 密碼」不接（NAMED_ELSEWHERE）。
**驗證**：eval 7，r008「WiFi 密碼是多少」的判斷改選這份（原本選 tldr 的 nmcli）；情境回歸（--rules）69 句**全部通過**；
dry-run：提案 → 取消（沒有顯示密碼）；「怎麼改 wifi 密碼」不接；pytest 1428。

**#106 的修正（fix/wifi-password-eval）**：合併後 eval 是 **10**（r006「csie 的網路一直斷」被判斷改選 connection-status），我的指令串只印出數字沒有擋下來就 push 了。
原因：第一次量到 7 時，新 recipe 的 embedding 還沒算（daemon 重啟後才在背景補上），語意路沒有它；補上之後它進了 r006 的候選前三。
例句、title、summary 的「無線網路」「連線」拿掉，`pod-dev index build` 之後重量 → 7、逐句除了 r008 變好以外都一樣、情境回歸 0 句錯。
**教訓**：加或改 recipe 之後先 `pod-dev index build` 再量 eval；驗證時把總代價當條件檢查（`cost=…`），不要只印出來。


### 2026-12-08 #105 「你會做什麼」（feat/pod-help）

**情境**：這幾十輪加了很多能力（提醒、算術、換算、桌布、亮度、音量、藍牙、port…），使用者不會知道；#83 的閒聊量測裡「你會做什麼」→
「會根據使用者的請求執行指令、查詢系統狀態」，沒有一個能照著說的例子。
**做了什麼**：curated answer `recipes/pod/help.toml`：三類（查狀態、調設定與做事、其他），每類都是可以直接說的例句（每一句都在 #66–#103 的 dry-run 驗證過）；
▸ 解說 說明逐層處理、確認與 root 的規則、Ctrl+L。這是 Pod 自己的事實（和 #85 的 pod/autostart 一樣），不是閒聊台詞——「你是誰」「嗨」仍然交給模型。
**驗證**：dry-run：「你會做什麼」「Pod 有什麼功能」→ pod/help（0.0 秒）；「你是誰」「嗨」仍是模型；eval 逐句不變、7；pytest 1426。
**之後**：加新能力時，順手更新 pod/help 的例句。

### 2026-12-08 #104 自動啟動的程式（feat/autostart-list）

**情境**：#103 的「開機會自動跑哪些程式」→ 模型只說了 pod-daemon。
**做了什麼**：curated read `recipes/system/autostart-list.toml`：Hyprland 設定檔裡 `hl.on("hyprland.start", …)` 的 exec_cmd（舊寫法 exec-once 也收）、
啟用中的 systemd 使用者服務、~/.config/autostart。寫的時候兩個坑：註解掉的範例區塊（`-- hl.on(…)`）也被抓到 → 先跳過 `--` 開頭的行；
awk 的 `{next}` 被 recipe 模板當成 slot（lint 報錯）→ 寫成 `{ next }`（#91 記過的規則）。
**驗證**：dry-run 0.1 秒列出 11 個 Hyprland 啟動項目＋3 個服務；「怎麼讓 Pod 開機自動啟動」仍是 pod/autostart；eval 7（r029 的路由不變，多了一次判斷）；pytest 1426。
**自己的失誤**：驗證指令串裡的 `sh | head -3` 讓 pipefail 中止了後面的 eval，差點把舊的比對結果當成這次的；重跑確認。

### 2026-12-08 #103 「清一下垃圾」「系統要更新嗎」（feat/pending-updates）

**情境**（dry-run）：服務壞了沒、最近裝了什麼（好）；
**清一下垃圾 → 模型提 `sudo rm -rf ~/.cache/* && sudo pacman -Sc`**（只能複製，但建議本身危險：~/.cache 裡有 Pod 的模型）；
**系統要更新嗎 →「系統目前沒有待更新的套件」**（編的：跑了 `pacman -Qs "*" | grep updated`；其實 hyprland 0.56→0.57 待更新，套件庫 10/31 同步）；
開機會自動跑哪些程式 → 只說了 Pod 自己（不完整，沒處理）。
**做了什麼**：curated read `recipes/system/pacman-pending.toml`（`pacman -Qu`，照實說是「上次同步的套件庫（時間）」，怎麼更新、checkupdates 是什麼）；
`rules.PHRASES` 加「清一下垃圾／清快取／釋放空間」→ cache-usage、「（系統）要／有沒有更新嗎」→ pacman-pending（「更新系統」仍是 pacman-upgrade）。
沒做：裝 pacman-contrib（checkupdates）要 sudo，只記下來。
**驗證**：dry-run 三句都對（0.2–0.3 秒）；eval 7（加不加 --rules 都是）；情境回歸（--rules）只剩 WiFi 密碼；pytest 1426。
**需要使用者決定／自己做**：要不要裝 pacman-contrib（`sudo pacman -S pacman-contrib`），裝了 pacman-pending 可以改用 checkupdates 拿最新的清單。

### 2026-12-08 #102 eval 也能套規則層，抓到規則搶走的句子（feat/eval-rules）

**起因**：#95 的回歸檢查（experiments/ux 裡有預期的句子跑 eval）每次都列出「電腦好卡」「誰在用 8080 port」這些——它們由規則層處理，但 eval 不跑規則層，檢查等於失效。
**做了什麼**：`pod-dev eval route --rules`：先套 `rules.match`（命中而且 recipe 存在就是 Direct），和 daemon 一樣；預設不套，基準 7 才能和以前比（加了也是 7）。
用它馬上抓到一個 #95 的錯：「電腦好卡，記憶體是不是不夠」被規則送去 top-processes（原本的路由是 memory-status）——
`rules.NAMED_ELSEWHERE`：句子另外點名記憶體、硬碟、網路、溫度…時「好卡」的規則不接。
**驗證**：`eval route --judge --rules --file <experiments/ux 有預期的 69 句>`：只剩「WiFi 密碼給我」（recipe 沒寫）；pytest 1422；eval 7（有沒有 --rules 都是 7）。
**之後的回歸檢查**：一律加 `--rules`。

### 2026-12-08 #101 有佔位的指令只能複製（feat/placeholder-gate）

**情境**：「怎麼把資料夾同步到隨身碟」→ `rsync -av /path/to/資料夾/ /media/usb/` 的提案可以「▸ 執行…」（5 項警告、再確認一次就會跑）；提示說了不要用佔位，模型照樣寫。
**做了什麼**：vet 加一個 gate `placeholder`：指令裡有 `/path/to`、`<file>`、`{name}`、`username`、`your_…` 這類佔位（使用者的句子裡沒有）就只能複製，
說「指令裡有範例用的佔位（/path/to），要先換成實際的路徑或值；換好之後可以複製到終端機執行」。原本只是「模型自己填的」一條警告。
**又撞到同名常數**：新寫的 `PLACEHOLDER` 蓋掉了 fallback 原本的同名常數（「模型自己填的」警告跟著壞），和 #97 的 `QUESTION` 一樣——
改成重用原本的；加 `tests/test_module_constants.py`：同一個模組裡全大寫的常數不能定義兩次（ruff 的 F811 不管常數）。
**驗證**：dry-run：rsync、ssh username@hostname 都是「複製／解說」；pytest 1421；eval 7。

### 2026-12-08 #100 答完不再補推銷與反問（feat/trailing-help-offer）

**情境**（dry-run）：「翻譯 good morning」答完補「若需翻譯其他語句，可提供原文，Pod 可協助翻譯。」；拿掉之後 4B 改寫成更無關的
「若需在系統中自動顯示此訊息，可在 hyprland 的啟動指令碼加入…」「若需設定中文輸入法…可參考 Arch Wiki」；「什麼是 RAID」答完反問「你是想了解層級還是…」。
**做了什麼**：`without_trailing_offer` 原本只拿掉結尾的反問 query；現在也拿掉結尾的 proposal，當它是推銷 Pod 的協助（「Pod 可協助」「有其他問題可以再問」）
或「若需／如需／如果需要…」開頭的條件式提議——前提是前面已經回答了、而且這不是帶指令的提案。反問的 pattern 補「你是想／你是要」。（design.md §4.5「內容預設精簡」）
**驗證**：dry-run：三句都只剩答案；rsync 的提案照常（有指令）；pytest 1416；eval 7。

### 2026-12-08 #99 單位換算（feat/units）

**做了什麼**：`calc.convert`：「數字＋單位 是幾 單位」（公里／英里、公尺／英尺、公分／英寸、公斤／磅／公克／盎司，中英文單位名）與攝氏／華氏，
直接算（約到 4 位有效數字）；類別不同（「2 公斤是幾公里」）、沒有目標單位（「100 公里」「30 度是幾度」）都不接。和 #98 的算術同一條規則。
**驗證**：dry-run：兩句 0.0 秒；「今天幾度」仍是天氣（問地點）；pytest 1411；eval 7。

### 2026-12-08 #98 簡單的算術（feat/calc）

**情境**：#97 的「123 乘以 456 是多少」交給模型 5.8 秒（答對）；「翻譯 good morning」→「早上好」。
**做了什麼**：規則層 `calc.py`：整句只有算式（數字、+ - × ÷ 次方、括號，可以說「乘以」「除以」「2 的 10 次方」）加上「算一下」「是多少」「等於」時直接算；
用 ast 只允許數字與四則運算、次方限 100 以內的整數，Fraction 算（1/3 → 0.3333333333、大數加千分位）；其他句子照常路由。台灣用語補「早上好 → 早安」。
**驗證**：dry-run：兩句算術 0.0 秒；「iPhone 15 多少錢」仍走網路（7 秒）；「翻譯 good morning」→「早安」；pytest 1401；eval 7。
**下一步**：單位換算（公里↔英里、°C↔°F）可以同樣做；翻譯的回答後面多一段「若需翻譯其他語句…」的推銷。

### 2026-12-08 #97 等參數時的問句不當成值（feat/slot-question-escape）

**情境**（dry-run）：「把兩個 pdf 合併」→ tldr 的 gs 範例問「output.pdf」；接著的「1 美元等於幾台幣」「100 公里是幾英里」都被當成參數的值吃掉，
使用者的兩個問題就消失了（string slot 什麼都接受）。另外：「123 乘以 456」交給模型 5.8 秒（答對）、「翻譯 good morning」→「早上好」。
**做了什麼**：等 slot 時收到問句（結尾是？／嗎／呢，或有多少、幾點／幾台…、是什麼、怎麼、哪個）就放下問題、當成新的要求（固定選項的 enum 剛好等於選項時例外）。
寫的時候撞到 brain 裡另一個同名的 `QUESTION`（後面定義，把新的蓋掉），改名 `SLOT_QUESTION`；第一版的測試用 path slot，本來就會擋，沒測到，改成 string slot。
**驗證**：dry-run：問句 → 「先放下那個問題」＋匯率答案；填檔名、取消照常；pytest 1386；eval 7。
**下一步**：簡單算術、單位換算用規則層直接算；「早上好」加進台灣用語對照。

### 2026-12-08 #96 「聲音開到 80」（feat/volume-rule）

**情境**：#68 起的已知問題：「聲音開到 80」NoMatch → 模型（wpctl 正確，但要多確認一次、5 秒）；替 volume-set 加例句會讓 eval 7 → 10。
**做了什麼**：`rules.PHRASES` 加「聲音／音量＋開到／調到／設成＋數字（含中文數字、一半）」→ volume-set，數字照 recipe 的 int slot 從句子抽。
**驗證**：dry-run：「聲音開到 80」→ 80%、「聲音調到一半」→ 50%、「音量開到 50」照舊（0.0 秒，dry-run 沒有真的改音量）；「聲音好大」不算；pytest 1385；eval 7。

### 2026-12-08 #95 情境預期的回歸檢查、常見說法的規則（feat/rule-table）

**檢查**：`experiments/ux/*.jsonl` 裡寫了預期 recipe 的 69 句一起跑 `eval route --judge --file`：7 句沒走到預期——
「電腦好卡」「筆電現在很燙嗎」「wifi 訊號強嗎」一直 NoMatch（交給模型）；「聲音開到 80」（#68 已知）；「WiFi 密碼給我」（recipe 沒寫，#29）；
「誰在用 8080 port」（規則層處理，eval 不跑規則層，不算）。
**做了什麼**：`rules.PHRASES`：電腦／筆電好卡、變慢 → top-processes；筆電／CPU 很燙、很熱 → temperatures；wifi 訊號 → network/connection-status
（「熱水壺很燙嗎」「這個網頁好卡」「怎麼設定…」不算）。加例句會漂移（#29、#68、#71），固定說法放規則層。
**驗證**：dry-run 三句都直接走 recipe（0.1–1.3 秒）；pytest 1382；eval 7。
**之後**：每隔幾輪用同一個方法跑一次情境預期（`experiments/ux` 的 expect 不是 none 的句子），抓新 recipe 搶走舊句子的回歸。

### 2026-12-08 #94 現在的音量（feat/volume-status）

**情境**（dry-run，多輪追問）：亮度→那音量呢、電池→那記憶體呢、藍牙有開嗎→那 wifi 呢。追問改寫都對；但「音量」只有 volume-set，
「那音量呢」反問「要調到百分之幾？」。（「wifi 有開嗎」交給模型，答得出「已啟用」，5.7 秒。）
**做了什麼**：curated read `recipes/audio/volume-status.toml`：「音量：35%（靜音中），輸出到 <裝置>」＋怎麼調整。
**驗證**：dry-run：「那音量呢」「現在音量多少」→ volume-status，「音量調到 50」仍是 volume-set（dry-run 沒有真的改，實際音量沒變），「靜音」仍是媒體鍵；
靜音的判讀用假資料確認；eval 逐句不變、7；pytest 1373。
**下一步**：wifi 狀態的追問走 connection-status？（看 eval 漂移再說）

### 2026-12-08 #93 提醒的提案不放一長串指令（feat/pod-proposal-text）

**情境**（測試實例 UI＋dry-run，只用 IPC：在測試實例上送 Enter 的 wtype 被權限擋下，改用 `ipc call pod log` 看完整對話）：
「十分鐘後提醒我關火」的提案是「執行 systemd-run --user --unit pod-remind-… --description 'Pod 提醒：關火' --on-calendar '…' --timer-property=AccuracySec=1s notify-send …」，
前一段已經用白話說了「要在 今天 01:11（10 分鐘後）提醒你：關火」。
**做了什麼**：Pod 自己依句子產生的 recipe（id 以 pod/ 開頭、curated：設定／取消提醒）的提案改成「要這樣設定嗎？（完整指令在 ▸ 解說）」，
▸ 解說照常附完整指令；其他 recipe 與模型的指令仍然在提案裡顯示完整指令（design.md §4.5）。
**驗證**：截圖確認對話紀錄；測試確認解說（開在面板裡）有完整指令；pytest 1373；eval 7。

### 2026-12-08 #92 對話框裡的長檔名（feat/long-names）

**情境**（測試實例 UI＋dry-run daemon，截圖只在本機看）：disk-usage-top 的多行輸出排版正常（等寬、「還有 4 行，Ctrl+L 看完整的」）；
「找一下我上週下載的 pdf」：論文的長檔名換行時回到最左邊，表格對不齊，8 行的框只看得到 6 筆裡的一半內容。
**做了什麼**：recent-downloads 的檔名超過 44 個字時截成「前 30 字…後 12 字」（保留副檔名；awk 用 C.UTF-8，以字元計算）。
**驗證**：截圖確認每筆一行、對齊；pytest 1372；eval 7。測試實例與 dry-run daemon 用 PID 關掉。
**還沒做**：中文檔名一個字佔兩格，44 個中文字仍會換行（要算顯示寬度）；UI 本身沒有懸掛縮排（QML Text 做不到，要改成逐行的 Repeater）。

### 2026-12-08 #91 現在在播什麼（feat/now-playing）

**情境**：#90 的「現在在播什麼歌」→ 模型在沙箱裡跑 playerctl（要 D-Bus）失敗，說查不到。
**做了什麼**：curated read `recipes/audio/now-playing.toml`：`playerctl -a metadata` 列出每個播放器的狀態（正在播／暫停中）、演出者與歌名，沒有播放器時說清楚。
playerctl 的 `{{title}}` 格式會被 recipe 模板當成 slot（lint 報 4 個 template-ref）：用 `L='{{'; R='}}'` 組出來，寫進 schema/recipe.md 的待決定（模板沒有跳脫）。
**驗證**：沒有播放器時的訊息與有資料時的排版（假資料餵 awk）都看過；dry-run：兩句 → now-playing，「下一首」仍是媒體鍵；eval 逐句不變、7；pytest 1372。

### 2026-12-08 #90 打開瀏覽器（feat/open-browser）

**情境**（dry-run）：下一首、暫停（Hyprland 媒體鍵，0.0 秒）、開計算機（快捷鍵）都好；
**打開瀏覽器 →「這台電腦目前沒有安裝任何瀏覽器套件」**（錯：模型只用 which 查了 firefox、chromium、brave，預設的是 zen）；
現在在播什麼歌 → playerctl 在沙箱裡用不了，說查不到；這張圖片多大 → 沒有情境只能問。
**做了什麼**：curated `recipes/desktop/open-browser.toml`：`gtk-launch` 開 xdg-settings 的預設瀏覽器，經 `hyprctl dispatch` 啟動（瀏覽器是 Hyprland 的子行程，不是 daemon 的）；
confirm never（使用者明確要打開，只是開程式）。
**驗證**：dry-run：「打開瀏覽器」「我要上網」→ open-browser（dry-run 沒有真的開）；展開後的指令用 echo 確認是 `gtk-launch zen`；eval 逐句不變、7；pytest 1372。
**下一步**：now-playing（playerctl metadata，唯讀）；「我要上網」也可能是網路斷了——看真實紀錄再說。

### 2026-12-08 #89 換桌布（feat/wallpaper-set）

**接續 #88**：hyprpaper 0.8 換桌布的 shell 寫法——原始碼（v0.8.4，clone 到 scratchpad、只讀）裡沒有 listactive 這些字，它們在 Hyprland 的 hyprctl；
`hyprctl hyprpaper --help` 寫明 `wallpaper [mon],[path],[fit_mode]`（mon 留空＝所有螢幕，不用 preload）。
**做了什麼**：curated write `recipes/desktop/wallpaper-set.toml`：`hyprctl hyprpaper wallpaper ,{image}`，image 從選取的檔案、剪貼簿或問；照常確認；
after 說只對這次登入有效、要永久就改 hyprpaper.conf 的 path。#88 的說明改成「想現在就換，說『把 … 設成桌布』」。
**驗證**：dry-run：給路徑 → 提案（取消，桌布仍是原本那張）；沒給 → 問；不存在的路徑 → 「找不到」再問；eval 逐句不變、7；pytest 1372。
**經驗**：要確認一個指令怎麼用，先看它自己的 `--help`，再看原始碼——比問 DeepWiki 直接。

### 2026-12-08 #88 桌布（feat/wallpaper）

**情境**：#85 的「桌布在哪裡設定」被帶到 Hyprland 快捷鍵的設定檔。這台的桌布是 hyprpaper 0.8.4（設定檔 hyprpaper.conf）。
**做了什麼**：curated answer `recipes/desktop/wallpaper.toml`：說明桌布由 hyprpaper 管、設定檔與 path、怎麼換；offer「看現在的桌布」（`hyprctl hyprpaper listactive`，唯讀）。
**沒做的**：直接換桌布。hyprpaper 0.8 的 IPC 改成 hyprwire 協定（DeepWiki：不用 preload、monitor 留空是所有螢幕），但 shell 怎麼下指令查不到，
而唯一的驗證方法是真的改使用者的桌布——先只說明。之後可以讀 hyprpaper 0.8 的原始碼或 man page 確認。
**驗證**：dry-run：兩句 → desktop/wallpaper（0.0 秒），「Super + Q 是什麼」仍是快捷鍵；eval 逐句不變、7；pytest 1372。

### 2026-12-08 #87 cursor-size（feat/cursor-size）

**情境**：#85 的「把滑鼠游標調大」→ 模型說 Hyprland 不提供、建議 `paru -S hyprcursor`（sudo，只能複製）。其實 `hyprctl setcursor 主題 大小` 就可以。
**做了什麼**：curated write `recipes/display/cursor-size.toml`：`hyprctl setcursor "${XCURSOR_THEME:-$(gsettings … cursor-theme)}" {size}`
（daemon 的環境沒有 XCURSOR_THEME，從 gsettings 取；寫成一行，提案顯示的指令才看得懂）；照常確認（數字打太大游標會很難用）；
after 說只對這次登入有效、要永久改 hyprland.lua 的 XCURSOR_SIZE／HYPRCURSOR_SIZE。
**驗證**：dry-run：「把滑鼠游標調大」→ 問大小 → 提案（取消）；「游標大小改成三十二」直接帶 32（#68 的中文數字）；指令展開用 echo 確認是 nier 的主題；
eval 逐句不變、7；pytest 1372。沒有實際改游標。
**下一步**：桌布（hyprpaper）；dry-run 時提案的 shell 很長的 recipe 可以檢查一遍（可讀性）。

### 2026-12-08 #86 disk-usage-top（feat/disk-usage-top）

**情境**：#85 的「哪個資料夾最佔空間」→ 模型跑 `du -sh /home/*`，只得到「/home/koios 148G」；r027「什麼東西佔了最多空間」指向還沒寫的 disk-usage-top。
**做了什麼**：curated read `recipes/system/disk-usage-top.toml`：家目錄總量＋最大的 10 個資料夾（含 .cache 這類隱藏的，`du -xd1`，約 1.5 秒），解說提到 ncdu／gdu 與「清快取」。
**驗證**：eval 逐句只有 r027 從 NoMatch 變成 Direct 正確，總代價 7；dry-run：「哪個資料夾最佔空間」「空間都被什麼吃掉了」→ disk-usage-top，「硬碟還剩多少空間」仍是 disk-usage；pytest 1372。
（紀錄裡不寫資料夾名稱。）
**下一步**：游標大小（hyprctl setcursor）；桌布（hyprpaper）。

### 2026-12-08 #85 which 的錯誤事實、Pod 自己的事（feat/which-package）

**情境**（dry-run）：上週下載的 pdf（好，0.0 秒）；桌布在哪裡設定 → 快捷鍵的設定檔（錯，桌布是 hyprpaper）；哪個資料夾最佔空間 → 只得到 /home/koios 148G；
**怎麼讓 Pod 開機自動啟動 → 「查不到 systemd」並反問**：工具模式的 `which systemd` 回「沒有安裝」（本體在 /usr/lib/systemd/，指令是 systemctl）；
修好 which 之後，模型還是教使用者自己寫 /etc/systemd/system/pod-assistant.service——它不知道 Pod 本來就會自動啟動；滑鼠游標 → 「遊標」「窗體管理器」。
**做了什麼**：`which` 找不到指令時看 pacman 的本機資料庫，有同名套件就說「套件有裝，提供的指令名稱不同」；
curated answer `recipes/pod/autostart.toml`（Pod 會隨 Hyprland 啟動、服務叫 pod-daemon，offer 看服務狀態）；台灣用語補「滑鼠遊標／遊標大小／遊標主題 → 游標」「窗體管理器 → 視窗管理器」（「旅遊標準」不受影響）。
**驗證**：dry-run：「這台有 systemd 嗎」→ 有；Pod 兩句 → pod/autostart（0.0 秒）；eval 逐句不變、7；pytest 1372。
**下一步**：游標大小（hyprctl setcursor）；家目錄底下哪個資料夾最大；桌布（hyprpaper）。

### 2026-12-08 #84 「今天要考試」被當成任務（試過不採用，只有紀錄）

**情境**：#83 的閒聊量測裡，「今天要考試」3/4 次被三類分類判成 local／knowledge，工具模式搜到 gtest、llvm-lit，回答「可以用 gtest 執行測試」。
**試過**：在分類提示的 chat 加「說自己的生活或行程（今天要考試、肚子好餓、要去上班）」→ `experiments/route_kind/classify_4b.py` 在 eval/route-kind.jsonl：
96.2% → 94.3%（兩次都一樣，不是雜訊；多錯的是 png 轉 svg 怎麼做、Sidar 是做什麼用的、色彩選取工具的快捷鍵，全是 local → knowledge）；
只加「或自己的近況（今天要考試）」→ 95.0%。分類提示對字句很敏感，兩版都不採用，提示維持原樣。
**之後可以試**：不動提示，改成分類之後的檢查——判成 local／knowledge 的句子，工具結果和句子沒有共同的詞（「考試」對 gtest）時退回閒聊；或擴充 route-kind 的資料（要使用者確認標記）。

### 2026-12-08 #83 量測閒聊：宣稱與「隻」（feat/chat-eval-fixes）

**量測**：`experiments/chat/chat_eval.py`（private_data 的副本，20 句單句＋3 段對話，各 2 輪，共 56 輪閒聊）。
看到的：「在，已偵測到使用者語音訊號」（沒有語音輸入）、「環境已重新建立連線」「笑點已傳遞，系統未過熱」、「Pod 會持續在後台待命」；
s2twp 把「還是只想要一句話」轉成「還是隻想要」；「今天要考試」有一次被當成 test，回答 gtest 的用法（路由，沒處理）。
**做了什麼**：CHAT_CLAIM 補「偵測到、建立連線、過熱、後台待命」（整段都是宣稱時 #82 的機制會重問）；s2twp 的保護清單加「是只」。
**結果**（同一個新 pattern 數）：宣稱 7/56 → 1/56（「任務已記錄」，重問後還是一樣，照規定留著）；「隻」2 → 0。pytest 1368；eval 7。
仍然常見：每句都用反問結尾、「機械的節奏…」這類口吻——不算錯，但重複；要改人設提示得先決定 Pod 的口吻（記在下一步）。
**下一步**：「今天要考試」→ gtest（tool 模式把閒聊當成任務）；閒聊的反問結尾。

### 2026-12-08 #82 閒聊編造的狀態與道別（feat/chat-claims）

**情境**（dry-run）：匯率（web_search 13 秒，對）、Hyprland 最新版（對）、markdown 編輯器推薦、笑話都好；
「晚安」→「系統已進入低功耗模式，螢幕將在 10 分鐘後熄滅」（什麼都沒做）；「先這樣，掰」→「掰什麼？是想分開還是要拆解？」；道別幾乎都只回反問。
**做了什麼**：`CHAT_CLAIM` 補「已進入、進入…模式、記錄為、狀態為、暫存、螢幕／系統…熄滅／休眠／待機／節能」；閒聊的回答整段都是宣稱時，
帶一句附註（「你什麼都沒做、也看不到電腦，只回應使用者」）重問一次；道別（晚安、掰、先這樣…）只留收尾的段落，全是問句時重問一次；重問後還是一樣就照原樣（不換成固定台詞）。
**試過不採用**：在閒聊提示裡寫「道別時不要說進入什麼模式、記錄或暫存了什麼」→ 4B 反而寫出「睡眠模式已記錄」「疲勞狀態已記錄」（連「今天好累」都是），撤掉。
**還沒解決**：4B 的機械口吻仍常說「系統記錄你將離開工作狀態」「工作狀態已關閉，系統進入待機」。這是閒聊人設本身的問題（CLAUDE.md 下一步 8），
要用 `experiments/chat/` 的 chat_eval＋copies 量過再改提示，不在這輪硬修。延遲多 0.1–1 秒（重問時）。
**驗證**：pytest 1362；eval 7。
**下一步**：閒聊人設（量測後再改）；「系統記錄／確認」這類宣稱。

### 2026-12-08 #81 `pod-dev import` 用 daemon 的 PATH（feat/import-daemon-path）

**起因**：#80 在終端機跑 `pod-dev import tldr`，終端機的 PATH 多了幾個資料夾，tldr 從 9206 份變成 9248 份、蓋掉 refresh 建的，eval 跟著動。
**做了什麼**：`pod-dev import tldr|navi` 預設只收 pod-daemon.service 的 PATH 上找得到的指令（和 refresh 同一個 `daemon_path`）；
`--terminal-path` 才用呼叫者的 PATH。recipe 也是在 daemon 的 PATH 下執行，收 daemon 找不到的指令沒有意義。
**驗證**：從終端機直接跑 → 9206 份、總數 9780（和 refresh 一致）；pytest 1354；eval 7。
**下一步**：回到情境測試（研究問題、即時資訊、閒聊的品質）。

### 2026-12-08 #80 匯入的作法：白話的說明與 X11 工具的警告（feat/imported-note）

**情境**（dry-run）：tldr／navi 匯入的作法每次都附「這個作法來自 tldr（tldr:linux/xrandr.md#6），trust 是 imported，還沒有經過確認。參數本來要由本地模型檢查，
這一步還沒有實作」——術語多、又承認一個沒做的功能；「xdotool 怎麼模擬按鍵」問「請提供 Hello world」（範例值當成問句）；xrandr、xdotool 在這台 Wayland 上沒有作用。
**做了什麼**：說明改成「這是 tldr 的範例指令，Pod 沒有檢查過參數：範例裡的裝置名稱、檔名不一定是這台的，執行前請看一下指令」；
X11 專用的工具（xrandr、xdotool、xclip…）在 Wayland 上加一段 alert（`facts.running()` 判斷，約 10 ms）；「請提供 X」在顯示時改成「要填什麼？（範例是「X」）」。
**試過不採用**：直接改 tldr 匯入器的問句 → r017「怎麼接 HDMI 分享螢幕」被 kscreen-doctor 搶走（7 → 9）：判斷模型的提示會列出 slot 的問句。改成只在顯示時轉換。
**出錯與修正**：用終端機的 PATH 跑 `pod-dev import tldr` 覆蓋了 private_data 的 tldr（9248 份，daemon 的 PATH 是 9206）；用 refresh 的同一段程式（daemon_path）重建，
總數回到 9780（與最近一次 refresh 相同）、eval 7。之後要重建匯入的 recipe 一律用 daemon 的 PATH。
**驗證**：dry-run：xdotool → 範例問句 → 白話說明＋Wayland 警告＋提案（取消）；pytest 1353；eval 7。
**下一步**：其他 X11／Wayland 不合的組合（例如 import、gnome-screenshot）；匯入器的 CLI 也改用 daemon 的 PATH（`pod-dev import tldr` 現在用的是呼叫者的 PATH）。

### 2026-12-08 #79 指令失敗時由本地模型解讀錯誤訊息（feat/explain-failure）

**情境**：任何 recipe 的指令失敗（on_fail 預設是 escalate）最後都說「錯誤原因本來會交給本地模型解讀，但本地模型還沒有接上這個功能」。
**做了什麼**：`brain._explain_failure`：把要做的事、指令、exit 與錯誤訊息最後幾行交給 fallback（單次呼叫），回答標「來自模型」接在錯誤訊息後面；
模型建議的指令只顯示（「沒有執行；要做的話再跟 Pod 說一次」），含 sudo 的不顯示。模型不通時改說「這次沒有回應」。
**實測**（直接呼叫 4B，3 種錯誤）：SVG 壞檔、docx 不存在都講對（約 3.5 秒）；tar 權限不足時建議「sudo tar …」→ 提示加上「不要建議加 sudo 重跑，換一個可寫的位置」後改成建議存到 ~/Desktop。
台灣用語補「文本編輯器 → 文字編輯器」。dry-run 不執行寫入的 recipe，所以這輪沒在 daemon 上造真的失敗，靠測試與直接呼叫模型驗證。
**驗證**：pytest 1351；eval 7。
**下一步**：interpret 引用證據行並提議新的 rule case；看看還有哪些「還沒有接上」的訊息（grep NO_LLM）。

### 2026-12-07 #78 playbook 的 interpret 接上本地模型（feat/interpret）

**情境**：wifi-diagnose 規則都沒命中時，只回「規則沒有找到已知的原因……本地模型還沒有接上這個功能」，沒有下一步（#77 的 bluetooth 也是）。
**做了什麼**：`brain._interpret`：把收集到的資料與 focus 組成一個問題交給 fallback（instruct，單次呼叫），回答走 `_advise`（s2twp、來自模型、vet＋確認）；
模型不通就照舊 escalate（design.md §3「interpret 的第一版」）。第一次實測 4B 說「頻道 157 是非標準頻道」並用 alert——
wifi-diagnose 的 focus 加上判讀基準（訊號 0–100、2.4／5 GHz 的頻道範圍），並加一條規則：已經連在這個 SSID 上 → 直接說已經連上（0.0 秒）。
**驗證**：dry-run：目前連著的 SSID → already_connected；別的 SSID → interpret「訊號 90、頻道 36，符合連線條件」＋連線指令（佔位密碼，vet 3 項警告、要再確認）；
pytest 1349；eval 7（逐句只有 r023 不同，#77 的）。SSID 只在終端機裡、沒有寫進紀錄。
**下一步**：interpret 引用證據行、確認後變成新的 rule case（design.md 的「一條規則一條規則長大」）；on_fail = "escalate" 也接上同一條路。

### 2026-12-07 #77 bluetooth-diagnose（feat/bluetooth-diagnose）

**情境**：r023「藍牙耳機連不上」是評估資料指向、還沒寫的 recipe（之前 NoMatch → 模型）。
**做了什麼**：curated playbook `recipes/bluetooth/bluetooth-diagnose.toml`（全部唯讀、規則判斷）：bluetooth.service 沒在跑 → 給 sudo 指令（不代為執行）；
rfkill 硬體／軟體封鎖；控制器關著 → 「打開藍牙」；沒有配對過的裝置 → 怎麼配對；log 裡 A2DP profile 失敗 → pipewire-audio；Page Timeout → 耳機沒開或連在手機上。
都沒命中時原本走到 interpret，回「規則沒有找到已知的原因……本地模型還沒有接上這個功能」就結束、沒有下一步：加一個 checked_ok 結論，說檢查過哪些、接下來試什麼。
**驗證**：eval 逐句比對只有 r023 從 NoMatch 變成 Direct 正確，總代價 7；dry-run 上兩句都走到 checked_ok（0.1 秒）；pytest 1348。
**下一步**：wifi-diagnose 也有同樣的死路（interpret 沒實作）；docker 查不到時改用 systemctl is-active；其他 string slot 的 pattern。

**#77 的修正（fix/bluetooth-diagnose-r022）**：合併時的指令串用 `pytest | tail` 判斷成功，沒擋下兩個問題就 push 了：
(1) r022「耳機接上去沒聲音」被 bluetooth-diagnose 接走（Direct 錯誤，7 → 10；第一次逐句比對時沒有出現）——拿掉例句「耳機配對了但是連不起來」，回到 7、只有 r023 變好；
(2) #66 的提醒測試寫死「今天」，23:53 加 10 分鐘跨過午夜就失敗——改成不看日期。之後的驗證指令一律 `set -o pipefail`。

### 2026-12-07 #76 bluetooth-status（feat/bluetooth-status）

**情境**：#74 的「我的藍牙耳機有連上嗎」交給模型時，模型在沙箱裡查不到（bluetoothctl 要 D-Bus），只能說查不到。
**做了什麼**：curated read `recipes/bluetooth/bluetooth-status.toml`：藍牙開著嗎 → 連線中的裝置，沒有就列出配對過的（只列名稱，不列位址）；
控制器找不到或關著時說怎麼處理。
**試過**：例句用「我的藍牙耳機有連上嗎」時 r023「藍牙耳機連不上」被判斷改選 bluetooth-on（7 → 10）；例句換成「藍牙現在有連著耳機嗎」回到 7，
「我的藍牙耳機有連上嗎」仍然走 bluetooth-status。逐句比對的做法：有／沒有新 recipe 各跑一次 eval，diff 每句的結果。
**驗證**：dry-run：四句（有連上嗎、有開嗎、連了什麼、打開藍牙）都對、0.3 秒內；pytest 1348；eval 7。
**下一步**：bluetooth-diagnose（r023，評估資料指向的 recipe）；docker 查不到時改用 systemctl is-active；其他 string slot 的 pattern。

### 2026-12-07 #75 string slot 的 pattern（feat/slot-pattern）

**情境**（dry-run daemon，路由紀錄看 stderr）：「我現在用的是哪個核心版本」→ 判斷模型選 pacman-installed-check、package=「核心版本」，
提案一長串 pacman shell；「有沒有裝 ffmpeg」→ Direct pacman-installed-check，卻回頭問「要查哪個套件」（Direct 不經過判斷，string slot 不從句子抽）。
**做了什麼**：StringSlot 多了 `pattern`／`pattern_hint`（schema/recipe.md §3）：回答不符合就再問；判斷模型抽的值不符合 → 整個選擇不採用
（`judge.pattern_mismatch`，交給後面的層）；句子裡唯一符合的英文詞直接填入。pacman-installed-check 的 package 用 `[A-Za-z0-9@._+-]+`。
**驗證**：dry-run：核心版本 → 判斷被擋下 → 工具模式答 7.2.11-arch1-1；「有沒有裝 ffmpeg」0.1 秒答出版本；pytest 1348；eval 7。
**下一步**：其他 string slot 也可以加 pattern（服務名稱、網址）；bluetooth-status；docker 查不到時改用 systemctl is-active。

### 2026-12-07 #74 不要把機器狀態反問使用者（feat/no-asking-state）

**情境**（dry-run daemon，4 句各 2 次）：「我的藍牙耳機有連上嗎」2/2 反問「你是否能確認藍牙耳機是否已配對並連上？」、
「localhost:8080 是什麼服務」1/2 反問「這台電腦目前是否有服務在用 8080？」——都是 Pod 自己該查的。
**做了什麼**：fallback 的 tag 規則加一句：query 只問使用者才知道的事（哪一種、哪個檔案、在哪裡），這台的狀態不要反問，查不到就說 Pod 查不到。
改完 0/8 反問。接著看到「docker 有在跑嗎」→「沒有執行 Docker」（docker.service 是 active）：沙箱的 /run 是空的、看不到 docker.sock；
docker、podman 加進 `tools.SANDBOX_BLIND`，現在回答「Pod 查不到」。
**驗證**：dry-run daemon（工具軌跡用 #72 的 stderr 紀錄看）；pytest 1342；eval 7。
**下一步**：「我現在用的是哪個核心版本」走 package-info、slot 填成「核心版本」、提案顯示一長串 shell（應該是 uname -r）；bluetooth-status；
docker 查不到時沒想到 `systemctl is-active docker`。

### 2026-12-07 #73 s2twp 沒換到的大陸用語（feat/taiwan-terms）

**情境**（dry-run daemon）：「pacman 和 yay 差在哪」寫「包管理器」；「什麼是 zombie process」寫「殭屍程式」「父程式」。
實測 60 個常見詞：s2twp 不換「包管理器」「構建」「獲取」，還把「進程」換成「程序」、「網卡」換成「網絡卡」（錯字）。
**做了什麼**：`enrich.taiwan_text` 的補充對照加上 包管理器／套件管理器 → 套件管理程式、軟體包 → 套件、網絡卡 → 網路卡、程序 → 行程
（s2twp 之後的「程序」只會來自「進程」）、構建 → 建置、獲取 → 取得、殭屍／父／子程式 → 行程；「處理程序」加進保護清單，
補充對照改在還原保護詞之前套用。一個舊測試把「網絡卡」當成正確答案，一起改。
**驗證**：dry-run daemon 兩句都換成台灣用語；pytest 1342；eval 7。
**下一步**：模型把自己查得到的事反問使用者；天氣 alert；「倉庫」（repository）要看上下文，沒換。

### 2026-12-07 #72 dry-run 看得到工具軌跡、沙箱看不到時的措辭（feat/blind-honesty）

**情境**：想追 #71 的「誰在用 8080 port → 沒有」是怎麼來的，但 dry-run 不寫路由紀錄，看不到模型呼叫了什麼工具。
**做了什麼**：`pod-dev serve --dry-run` 的路由紀錄（含工具軌跡）改印到 daemon 的 stderr（`actionlog.StderrLog`，每行 `route {json}`），
仍然不寫 routing.jsonl；之後的情境測試 `grep ^route <log>` 就看得到。
沙箱看不到網路／掛載點時的拒絕訊息原本寫「照實說沒有查到」，容易被讀成「沒有」：改成「說『Pod 查不到』（不要說成『沒有』）」。
**看到的**：這次重現不出 #71 的錯答——「有沒有掛載隨身碟」用 lsblk | grep（沙箱裡，結果對）；「localhost:8080 是什麼服務」只查了 Wiki，
然後回頭問使用者「這台是否有服務在用 8080」（Pod 自己查得到，應該自己查）。
**驗證**：pytest 1335；eval 7。
**下一步**：模型把自己查得到的事反問使用者（query）；「包管理器」等大陸用語；天氣 alert。

### 2026-12-07 #71 port 的規則路由（feat/port-owner-phrasing）

**情境**（dry-run daemon）：pacman 和 yay 差在哪（對，但寫「包管理器」）、同步資料夾到隨身碟（rsync 對，路徑是佔位）、我好累（閒聊自然）、
風扇一直轉（top-processes，好）、python 版本（對）、**誰在用 8080 port → 「沒有程式在用」**（錯：llama-swap 就在 8080；port-owner 早就有，但這個說法 NoMatch，
模型在沒有網路的沙箱裡查）。另外看到使用者自己的 `qs -c nierbar` 長期佔 26–35% CPU（不是 Pod，只記下來）。
**試過不採用**：port-owner 加「誰在用 8080 port」→ 這句好了、「8080 port 被誰佔用」改被 tldr 的 ss 接走；換掉一句也一樣（#29 的教訓，停手）。
**做了什麼**：`rules.py`：規則層的直接路由，句子裡有「port／埠＋數字」又有「誰／哪個／佔／在用／在聽」時直接交給 port-owner 並帶上 port
（「怎麼開放／防火牆／轉發」不算），之後照常走 recipe。design.md §4.7「提醒與時間」後面。
**驗證**：dry-run daemon：「誰在用 8080 port」「8080 port 被誰佔用」→ llama-swap（0.0 秒），9999 → 沒有程式在聽；pytest 1334；eval 7。
**下一步**：工具模式拿到「沙箱裡看不到網路」的結果時，模型仍說成「沒有」（誠實問題，agent 的提示或結果措辭）；「包管理器」等大陸用語的補充對照；天氣 alert。

### 2026-12-07 #70 開機多久、亮度多少（feat/uptime）

**情境**（dry-run daemon）：記憶體、硬碟空間、最近下載、開終端機都好（0.0–0.3 秒）。
「電腦開機多久了」走 boot-time，只回答開機過程花了 21 秒，沒說已經開了 7 天；單說「亮度」時模型把 Hyprland 的 sdrBrightness（HDR 設定）當成螢幕亮度。
**做了什麼**：boot-time 的第一行改成「已經開機 7 天 2 小時 16 分鐘（上次開機：…）」（/proc/uptime，title／summary 跟著改）；
curated read `recipes/display/brightness-status.toml`（`brightnessctl -m -c backlight info`，「螢幕亮度：20%（51／254）」＋怎麼調）。
唯讀 recipe 的 after.say 會取代指令輸出，所以提示寫在輸出裡。
**驗證**：dry-run daemon：「亮度」「現在亮度多少」→ brightness-status、「亮度調到 40」仍是 brightness-set、兩句開機都有 uptime；pytest 1323；eval 7。
**下一步**：天氣降雨機率低時不要用 alert；wf-recorder 的錯旗標；「聲音開到 80」。

### 2026-12-07 #69 沒說地點時 Pod 自己問（feat/ask-place）

**情境**（dry-run daemon）：「明天天氣如何」→ 模型把問句寫成指令提案（`echo '請問您想查詢哪個城市的天氣？'`，還有一項警告）；
「今天會下雨嗎」「外面幾度」→ 先說「無法查詢，因為未指定地點」再問城市，兩段在講同一件事；回答「台北」之後，Pod 已經忘了原本的問題。
**做了什麼**：`tools.ToolResult.ask`：工具缺一個只有使用者知道的值（grounded 的地點）時，工具模式就此停下，Pod 用固定的一句問
（「要查哪裡的天氣？說地點就好。」＋設預設的地方），不標「來自模型」、沒有選項；下一句 12 字以內、不是問句的回答併回原句（「台北」＋「明天天氣如何」），只併一次。
design.md §4.9「grounded」。
**驗證**：dry-run daemon：問地點 0.6–1.1 秒，「台北」→ 台北明天的預報、「新竹」→ 新竹今天會不會下雨；pytest 1323；eval 7。
**下一步**：天氣回答在降雨機率 26% 時也用 alert 叫人帶傘（太緊張）；亮度狀態；wf-recorder 的錯旗標；「聲音開到 80」。

### 2026-12-07 #68 螢幕亮度與中文數字（feat/brightness-set）

**情境**（dry-run daemon）：「螢幕亮度調到 50」採用了 tldr 的 xrandr 範例（`--output LVDS1 --brightness 0.5`：輸出名稱是範例的、Wayland 上也沒用）；
「亮度調到三十」「音量調到一半」抽不到數字；「聲音開到 80」交給模型（wpctl 正確，但要多確認一次，5 秒）；
單說「亮度」時模型把 Hyprland 的 sdrBrightness 當成螢幕亮度；天氣沒指定地點時同時問城市又說查不到；錄影提案用了不存在的 `wf-recorder --record`。
**做了什麼**：curated `recipes/display/brightness-set.toml`（`brightnessctl --min-value=5% set {level}%`，不用 root，最低 5% 不會關黑；
confirm never，和 volume-set 一樣）；int slot 接受中文數字（slots.py `cjk_int`）：回答「四十」「百分之六十」，句子裡只在「到／成／為／是」後面才抽
（「調到三十」「設成一半」→ 50；「調暗一點」的「一」不算）。
**試過不採用**：volume-set 加或換一句「聲音開到 …」的例句，eval 7 → 10（BM25 漂移，和 #29 一樣），還原。
**驗證**：dry-run daemon 上「亮度調到三十」「把亮度設成一半」「音量調到一半」都直接採用、0.1 秒；實際的亮度與音量都沒變；
r020「螢幕調暗一點」仍走 Hyprland 的調暗鍵；pytest 1321；eval 7。brightnessctl 的 `--min-value=5%` 用目前的 20% 試過可以解析。
**下一步**：亮度狀態（read，`brightnessctl -m info`）；天氣沒地點時的回答重複；wf-recorder 的錯旗標（tldr 對照沒擋到）；「聲音開到 80」。

### 2026-12-07 #67 列出與取消提醒（feat/reminder-list）

**情境**（dry-run daemon，加一個 2030 年、只執行 `true` 的測試 timer，測完停掉）：設了提醒之後沒辦法問「有哪些提醒」或取消；
「怎麼取消提醒」交給模型，回「這台電腦目前未啟動任何系統通知服務」並建議 dunstctl（11 秒、內容不相干）。
**做了什麼**：提醒的 timer 帶 `--description "Pod 提醒：<內容>"`；規則層多了「有哪些提醒」（`systemctl --user show 'pod-remind-*.timer'`，唯讀、直接查）、
「取消（開會的／全部）提醒」（只有一個或指名時提案 `systemctl --user stop …`，照常確認；有好幾個又沒指名就列出來問）、
「怎麼設定／取消提醒」說明用法。很久以後的提醒用天數描述。
**驗證**：dry-run daemon 上四句都對（0.0 秒）；測試 timer 已停掉、沒有剩下的 `pod-remind-*`；pytest 1306；eval 7。
**下一步**：vet 把 `wf-recorder -o …$(date …).mp4` 解析錯；「聲音開到 80」NoMatch；天氣回答太長；螢幕閒置（hypridle 沒在跑）。

### 2026-12-07 #66 提醒與現在幾點（feat/reminders）

**情境**（dry-run daemon）：「十分鐘後叫我」→ 模型回「已設定在十分鐘後自動關機並重新開機」（什麼都沒做，內容還嚇人）；
「明天早上 8 點提醒我開會」→ 模型提 sudo 寫一個 systemd 服務；「現在幾點」等了 5.2 秒。提醒是助理最常被要求的事，Pod 完全沒有。
**做了什麼**：規則層 `reminders.py`（design.md §4.7「提醒與時間」）：解析「N 分鐘／小時後」「（明天）早上 8 點（半）」與內容，
提案 `systemd-run --user --on-calendar … notify-send …`（一次性的使用者 timer，不用 root、不用裝東西），是寫入、照常確認，undo 是停掉那個 timer；
「現在幾點／今天幾號／星期幾」直接回答。`experiments/ux/time.jsonl`。
**驗證**：dry-run daemon 上三句都對（提案、取消；時間 0.0 秒），沒有建立任何 `pod-remind-*` timer；pytest 1286；eval 7。
**下一步**：「有哪些提醒」「取消提醒」（列出／停掉 `pod-remind-*`）；vet 把 `wf-recorder -o …$(date …).mp4` 解析錯；「聲音開到 80」NoMatch；天氣回答太長。

### 2026-12-07 #65 測試 daemon 的 dry-run（feat/dry-run）

把 #64 的教訓變成結構：`pod-dev serve --dry-run`（design.md §4.7「情境測試的 dry-run」）。實測：音量前後都是 0.35、routing.jsonl 沒有新的行，
電池這類唯讀查詢照常回真的結果。pytest 1261。**之後的情境測試一律用 `--dry-run`**，loop-log 不用再記「測試寫進 routing.jsonl 的時段」。

### 2026-12-07 #64 短追問的改寫（feat/followup-rewrite）

**情境**（測試 daemon 22:51–23:00）：電池→那記憶體呢、CPU 溫度→那硬碟呢、音量調到 40%→再小聲一點。

**失誤**：「音量調到 40%」（volume-set，不用確認）與「再小聲一點」（on_request）在測試 daemon 上**真的執行了**，改了使用者的音量（約 35%）；
原本的音量不知道，沒有改回。以後送到真的測試 daemon 的情境，排除會自動執行的寫入（音量、亮度、媒體、靜音），改用單元測試或 mock。

**做了**：「CPU 溫度」→「那硬碟呢」原本交給模型、回「無法讀取」。短追問用本地 4B 依上一句改寫（`followup.py`，design.md §4.7）：
6 句實測都改對；上一輪是閒聊時不改寫。另外 refresh 讓語料變小後，r028 被 cache-usage 接走（BM25 IDF 漂移），拿掉它的 pacman 例句、回到 7。pytest 1260。

### 2026-12-07 #63 refresh 用 daemon 的 PATH（fix/refresh-daemon-path）

使用者啟用了 pod-refresh.timer（22:47）。第一次 timer 回報「移除 58 個指令」：快照是 loop 在終端機手動跑的（PATH 多了幾個資料夾）；
再來手動跑又差 4 個（`uv run` 會把虛擬環境的 bin 加進 PATH）。refresh 改成一律讀 pod-daemon.service 的 Environment=PATH，
快照與 tldr／navi 匯入的指令檢查都用它（recipe 也是在這個 PATH 下執行）。之後手動跑與 timer 跑結果一致（timer：沒有變化）。
那 58 個指令的 tldr recipe 被拿掉是對的：daemon 的 PATH 上沒有它們。pytest 1258。

### 2026-12-07 #62 在 Pod 裡管理學來的作法（feat/manage-learned）

「列出學過的作法」「忘掉 2」「忘掉剛剛學的」：規則層、不經路由（design.md §4.11）。第一版只說「忘掉」也會刪掉最新的一個——太容易誤觸，
改成要有編號或提到學的／作法。pytest 1257（列出、只說忘掉不刪、忘掉第 1 個、忘掉後同一句回到模型）；eval 7。

**下一步**：回到情境挑刺（自我更新的三步與管理都有了）；「需要使用者再確認」：refresh timer 的啟用

### 2026-12-07 #61 自我更新 3：從失敗學（feat/feedback）

**做了**（design.md §4.11）：`feedback.py` 記下「都不是」、取消提案、說「不對」的句子；「不對」讓同一句話之後不再直接走那份 recipe（交給本地模型），
`pod-dev refresh` 列出最常被說錯的。pytest 1256（說不對後同一句改走別的、重新載入也記得、沒有上一句時「不對」只是一句話）；eval 7。

**自我更新的三步都有了**：refresh（這台變了自己跟上）、記成作法（成功的指令變成 draft）、從失敗學（說錯了就不再走）。
**下一步**：在 Pod 裡管理學來的作法（「列出學過的作法」「忘掉 …」）；refresh 的摘要也說「最近答錯最多的」

### 2026-12-07 #60 自我更新 2：學習迴圈（feat/learn）

**做了**（design.md §4.11）：模型的指令經使用者確認、執行成功 → ▸ 了解 ▸ 記成作法。記成作法寫 draft recipe 到 `private_data/recipes/learned/`
（例句＝當時的句子、指令＝執行的原文、風險＝當時 vet 的結果，trust draft 一律確認），立刻加進 FTS、背景補向量，不用重新啟動。
測試：記下之後同一句話直接提這個指令、而且照樣要確認；選了解什麼都不記。pytest 1254；eval 7；daemon 重啟正常。

**下一步**：自我更新 3——從失敗學（使用者選「都不是」、說「不對」、取消提案的句子記到 private_data/eval/，refresh 時量一次）；
另外學來的作法變多之後，要能在 Pod 裡列出、刪掉（目前只能刪檔案）

### 2026-12-07 #59 自我更新 1：pod-dev refresh（feat/refresh）

使用者在 #58 提的要求（design.md §4.11）的第一步。
- `pod-dev refresh`：比對 PATH 上的指令與 hyprland.lua 的雜湊，只重跑有變的匯入（tldr＋navi／hyprland）、補 embedding、記摘要、有變時重新啟動 daemon；
  daemon 在下一次沒有選項的回覆最後說一次〔更新〕。第一次跑只記快照
- 實際跑：10 月之後新增的指令讓 tldr 匯入 8550 → 9248 份，embedding 新算 1529 句（78 秒），eval 仍是 7
- pytest +4（第一次只記快照、Hyprland 改過重新匯入並只說一次、新指令列出、附註的內容）
- **需要使用者再確認**：啟用 timer（`systemctl --user link … && enable --now pod-refresh.timer`）被權限擋下——常駐的背景工作由使用者決定，
  指令寫在 install.md「自動跟上」

**下一步**：自我更新 2——學習迴圈（確認過、執行成功的模型指令 → 「要記成作法嗎？」→ private_data/recipes/learned/ 的 draft recipe）

### 2026-12-07 #58 輸入法（feat/input-method）；使用者的新要求：自我更新

**做了**：curated `fcitx5-switch-im`（從 fcitx5 的設定讀切換鍵與裝了哪些輸入法；這台是 Ctrl+Space 與右 Shift，不是模型說的 Shift+Space）、
`fcitx5-diagnose`（daemon、輸入法清單、環境變數）。兩個 id 都是評估資料原本預期、還沒寫的（r043、r044），現在都 Direct 正確；eval 7。
（第一版用 id input-method 時 r043、r044 被接走、代價 13；改用評估資料的 id、補上 diagnose 後回到 7）

**閒置（螢幕不要自動關）**：這台沒有跑 hypridle／swayidle——Hyprland 本身不會自動關螢幕。curated 的狀態報告留到之後。

**使用者的新要求（2026-12-07 22:30）**：Pod 要能自我更新——裝了新東西、有新功能時，不用再靠 Claude Code。
規劃寫在 design.md §4.11：refresh＋timer（這台變了就重跑匯入）→ 學習迴圈（確認過、成功的模型指令記成 draft recipe）→ 從失敗學。
**#59 開始做**，優先於其他情境挑刺。

### 2026-12-07 #57 Hyprland 設定檔在哪、怎麼改快捷鍵（feat/hyprland-config-answer）

**情境**（測試 daemon 22:22–22:35；`experiments/ux/settings.jsonl`）：輸入法怎麼切換、螢幕不要自動關、夜間模式、換桌布、Hyprland 設定檔在哪、那怎麼改快捷鍵。

**最糟的**：「那怎麼改快捷鍵」→ 提案 `echo 'bind = Super+Shift+L, …' >> ~/.config/hypr/hyprland.lua`：舊的 hyprland.conf 語法寫進 Lua 設定檔（4 個警告、要確認，但會寫壞設定）。
「Hyprland 的設定檔在哪」→ tldr 的 `hyprctl reload`。

**做了**：Hyprland 匯入多產生 `hyprland-bind/config`：設定檔位置、快捷鍵在第幾行、從使用者設定檔拿一行 `hl.bind(...)` 當寫法範例、提醒是 Lua 寫法、offer 用預設程式打開。
三種說法 Direct 正確；eval 7。

**其他看到的**（下一步）
- 「怎麼讓螢幕不要自動關掉」→ `hyprctl keyword monitor 'eDP-1,timeout 3600'`（編的）。要看這台用什麼管閒置（hypridle？），寫 curated
- 「輸入法怎麼切換」→ 說 Shift+Space；fcitx5 的切換鍵在 ~/.config/fcitx5/config（TriggerKeys），可以讀出來
- 「怎麼換桌布」→ `hyprpaper`（要看這台用哪個桌布程式）

### 2026-12-07 #56 情境端到端；判斷的附註（feat/judge-note）

**情境**（測試 daemon＋測試 UI，22:18–22:25）：假的 pod-summon 回傳 scratchpad 裡的 `期中報告.docx` 當選取的檔案，「把這個轉成 pdf」。
情境完整帶到：判斷選 office-to-pdf，input 是選取的檔案、outdir 是它的資料夾（用 Ctrl+L 面板看，沒有在真的 daemon 上按任何鍵）。

**看到的**：回覆第一段是「判斷你要的是「Word／簡報／試算表轉成 PDF」。」，提案要多按一次 Enter。

**做了**：段落多一個可選的 `note`；判斷選的作法標在第一段前綴旁〔判斷：…〕（design.md §4.5、schema/protocol.md）。mock 截圖；pytest 1247；eval 7。

**注意**：在真的 daemon 的測試實例上用 wtype 按 Enter 被權限擋下（可能接著出現執行選項）——之後在真的 daemon 上只用 IPC（log、dismiss）看結果。

### 2026-12-07 #55 最近下載的檔案（feat/recent-downloads）

**情境**：#53 的「幫我找昨天下載的 pdf」。trace：模型跑 `find ~/Downloads -name "*.pdf" -mtime -1`，沒結果，照實說沒有——是對的（最近一次下載是 12/2），
但使用者真正要的是「最近那個 pdf」。

**做了**：curated `recent-downloads`（read）：下載資料夾（xdg-user-dir）最新的 10 個檔案，日期、大小；句子說了類型（enum：pdf、zip、png、jpg、docx、pptx、xlsx、mp4、mp3、tar.gz）
就只列那種。類型用 argv 的條件式當 `$1` 傳進 `sh -c`——shell 模板沒有可選的寫法（沒有值就 Unbound），這樣腳本也不含使用者的值。
eval 7；`experiments/ux/files.jsonl` 10/10。

**順帶確認**：互動 shell 的 `find` 是 bfs 的 alias（不吃 `-newermt '2 days ago'`）；recipe 透過 `sh -c` 用的是 GNU find，不受影響。

**下一步**
- 選取檔案的情境（pod-summon 的 selection.file）在 UI 上實際跑一次「把這個轉成 pdf」，看情境是否真的帶到（#13 之後沒有再跑過真的 UI＋真的 daemon）

### 2026-12-07 #54 溫度、暫存檔（feat/temperatures、feat/cache-usage）

接 #53 看到的問題。
- curated `temperatures`：直接讀 /sys/class/hwmon（coretemp／k10temp、nvme、spd5118、風扇），獨顯只在已經醒著時用 nvidia-smi 讀，
  休眠中就說休眠、不叫醒。順序 CPU → 獨顯 → 硬碟 → 記憶體 → 風扇。「CPU 溫度」「GPU 溫度多少」Direct 正確；「筆電現在很燙嗎」到 top-processes（也合理）
- curated `cache-usage`（唯讀）：~/.cache、pacman 快取、/tmp、journal 的大小與最大的幾個快取。**這台的 ~/.cache/huggingface 是 Pod 自己的模型（8.5 GB）**，
  標「不要刪」；清理方法寫在解說（paccache、uv cache clean、go clean -cache、journalctl --vacuum-size），由使用者決定
- curated `pacman-clean-cache`（sudo，只顯示 `sudo paccache -rk2`）：評估資料 r028 原本指向它（還沒寫），cache-usage 加進來後 r028 被接走（代價 10），
  補上後 Direct 正確、回到 7。這台沒有 paccache，會照實說要先裝 pacman-contrib
- 情境檔的 `"expect": null` 是無效的（評估資料只收 "none"），改掉；`experiments/ux/*.jsonl` 現在都能跑

**下一步**
- 「幫我找昨天下載的 pdf」→「沒有找到」：看 trace，可能要 curated 的「最近下載的檔案」（find ~/Downloads -newermt）

### 2026-12-07 #53 輸入檔要存在；壓縮資料夾（fix/input-path-exists、feat/compress-folder）

**做了**
- 輸入檔（沒有 default 樣板的 path slot）要存在的檢查移到 `slots.parse_value`：句子、使用者的回答、判斷都經過它。
  「要轉哪個文件？」→「報告最終版.docx」（不存在）→「找不到 …」再問一次（原本照收，執行時才失敗）
- 情境（測試 daemon 22:03–22:10）：開終端機、GPU 溫度、清暫存檔、找昨天下載的 pdf、壓縮 Downloads、CPU 溫度。
  「幫我把 Downloads 資料夾壓縮起來」**直接**命中 clipboard-save-image（FTS 31.3：「幫我…起來」「資料夾」）→ 提案存剪貼簿的圖。
  新增 curated `zip-folder`（`python3 -m zipfile`，不用裝 zip）與 `compress-folder`（tar.gz）；句子裡在目前資料夾存在的英文名稱（Downloads）
  也會填進唯一的輸入 path slot（原本要有 / . ~，而且整份 recipe 只能有一個 path slot）。
  評估資料 r013（壓成 zip 傳給助教，原本指向還沒寫的 zip-folder）現在 Direct 正確；eval 7；`experiments/ux/files.jsonl` 5 句都對

**其他看到的**（下一步）
- 「幫我清一下暫存檔」→ 模型提 `hyprctl dispatch … toggle_special("hideall")`（完全不相關）。「暫存檔」意思不明（~/.cache、/tmp、pacman 快取）：
  curated 的唯讀報告（各自多大）＋ 清理的提案
- 「CPU 溫度」→ 叫使用者裝 lm_sensors；直接讀 /sys/class/hwmon 就有（coretemp、nvme、acpitz）。GPU 的 nvidia-smi 會叫醒獨顯
- 「幫我找昨天下載的 pdf」→「沒有找到」（模型查了什麼？要看 trace）

### 2026-12-07 #52 長的解說開在文件面板（feat/explain-panel）

接 #51 的下一步：模型寫的 ▸ 解說（btrfs 快照：三段、幾百字）塞在對話框裡要按很多次 Enter，也不能選取複製。

**做了**：▸ 解說 的內容超過 360 字時，daemon 送 `panel`（新的 kind `document`），對話框只說「解說比較長，開在旁邊的面板裡」（design.md §4.8）。
UI 的文件面板用 PodPanel（唯讀、可以捲動選取，Esc 關掉、鍵盤回到對話框）。測試實例＋mock daemon 截圖；pytest 1245；eval 7。

**下一步**
- 工具模式的長回答本身（不是解說）：say 每段一句，目前沒有超長的；先不動
- slot 問題的回答（使用者打的路徑）沒有存在檢查

### 2026-12-07 #51 「這個」被當成檔名；▸ 解說 的順序（fix/judged-missing-path、feat/explain-order）

**情境**（測試 daemon 21:54–22:05）：開機要多久、怎麼截圖、把這個轉成 pdf（沒有選取檔案）、什麼是 btrfs 快照，每句都打開 ▸ 解說。

**做了**
- 「把這個轉成 pdf」→ 提案 `soffice … '/home/koios/這個'`：判斷把「這個」放進 input slot，它出現在句子裡，沒有 glob 的 path slot 什麼都收。
  判斷抽出的輸入檔（沒有 default 樣板的 path slot）要存在，否則丟掉、照常問「要轉哪個文件？」（`slots.accept`）
- ▸ 解說：原理 → 參數（一段）→ 替代方案與參考（一段）→ 完整指令（提案已經顯示過就不重複）。原本完整指令在最前（boot-time 是十幾行 shell），
  office-to-pdf 要按 7 次 Enter（design.md §4.5）
- pytest 1244、eval 7

**下一步**
- btrfs 快照的 ▸ 解說 是模型寫的一大段（三段、幾百字）：長的模型說明適合 §4.8 的文件面板
- 使用者回答 slot 問題時給的路徑（「要轉哪個文件？」→ 打錯的檔名）一樣沒有存在檢查（parse_value 對沒有 glob 的 path 都收）

### 2026-12-07 #50 長的輸出在對話框裡（feat/long-output-box）

**情境**：「電腦好卡」→ top-processes 的 12 行輸出（測試實例＋mock daemon，假資料）。

**看到的**：對話框跟著內容長高，推出螢幕下緣，最後的「最吃記憶體的程式」看不到；欄位對齊用的空白被 RichText 合併，數字歪掉；一個字一個字打，要 8 秒。

**做了**（design.md §4.5「長的輸出在對話框裡」）：一段最多 8 行，其餘「還有 N 行，Ctrl+L 看完整的」；有縮排的多行段落用等寬字、保留空白（對話框與紀錄面板）；
這種段落一次打 4 個字（3.5 秒內打完）。截圖確認對話框、紀錄面板。使用者的 Pod UI 熱重載後閒置 CPU 仍正常。

**下一步**
- 「解說」裡也常有長的說明（boot-time 的 concept 三行＋參數＋替代方案）：看一下 ▸ 解說 的分段與長度

### 2026-12-07 #49 開機變慢；「你是誰」（feat/boot-time、feat/classify-self）

接 #48 的下一步。
- curated `boot-time`：`systemd-analyze` 的各階段與 critical-chain 上最慢的 5 個（不用 blame：它列出不卡開機的計時器服務，這台有一個 2 分 44 秒的 keyring 同步）。
  `experiments/ux/boot.jsonl` 開機的 3 句 Direct 正確；「電腦好卡」仍 NoMatch（補例句也沒用，撤回，交給工具模式）。eval 7
- 分類提示的 chat 加上「問 Pod 自己（你是誰、你會做什麼）」：route-kind 93.1% → 96.2%，沒有新的錯（`experiments/route_kind/out/self-*.jsonl`）

**下一步**
- 剩下的分類錯誤都是 local → knowledge（「哪個程式在用 GPU」「什麼東西佔了最多空間」「wifi」）——knowledge 走的工具一樣，影響是 Wiki 結果不做本機對照
- 看一下 UI：長的唯讀輸出（boot-time、top-processes 十幾行）在對話框裡的排版

### 2026-12-07 #48 閒聊編狀態、說做了事（feat/chat-no-claims）

**情境**（測試 daemon 21:38–21:45）：開機變慢、ext4 vs btrfs、Hyprland 兩個螢幕、timer vs cron、嗨 Pod、今天好累。

**最大的問題**：「嗨 Pod」→「系統狀態正常，電量 82%，磁碟空間充足」（編的）；「今天好累」→「螢幕亮度已調高 5%。需要我再調一次嗎？」（什麼都沒做；
動作紀錄確認沒有執行）。chat_eval 一輪 26 句裡 11 句這樣。

**做了**：閒聊不附參考；`fallback.CHAT_CLAIM` 拿掉報狀態、說做了事的段落（只有那一段時留著）。11 → 0（design.md §4.7）。

**其他看到的**（下一步）
- 「為什麼我的開機變慢了」：模型看 top 的 CPU 用量回答（qs、pod-dev），完全不是開機時間——該用 `systemd-analyze blame`／`critical-chain`（唯讀）。
  curated recipe 或工具模式的提示
- 「你是誰」被分類成 local，跑了工具、報了 NVIDIA 套件——自我介紹應該是 chat
- 「ext4 vs btrfs」「timer vs cron」：兩段，合理；▸ 解說 有細節

### 2026-12-07 #47 要求就做（feat/request-runs-offer）

**情境**：「大聲一點」命中 volume-up 後，先說「快捷鍵是音量增加鍵」，再問「要調高音量嗎？」▸ 執行——口語要求要按兩次。

**做了**：offer 多一個 `on_request`（schema/recipe.md §9、design.md §4.5「要求就做」）：句子沒有問句的字、trust curated／config、
風險 write、沒有判斷來的 slot 時直接執行，回「已調高音量。（快捷鍵：…）」。Hyprland 匯入只替有口語說法的 9 個動作開；
第一版沒有這個欄位、所有 write 的 offer 都會直接執行——「截圖」會在 Pod 還在畫面上時就開始截，所以改成逐一開啟。
pytest +3（要求就做、問句照舊、沒開的照舊）；eval 7。為了不動到使用者的音量，沒有在真的桌面上執行。

**下一步**
- 「聲音開到 80」：volume-set 的例句
- 看 UI：一句話的回答（「已調高音量。」）也要按 Enter 才收起，可以在幾秒後自動回到輸入列？（要小心支柱「Enter 代表理解」）

### 2026-12-07 #46 快捷鍵 recipe 的口語說法（feat/hyprland-requests）

**情境**：「大聲一點」「小聲一點」「下一首」「幫我暫停音樂」「螢幕亮一點」——都是 Hyprland 快捷鍵做得到的事，但匯入的例句只有「怎麼調高音量」這種問法，口語要求配不上。

**做了**：`hyprland_actions` 的動作多一個 `requests`（口語的要求，直接當例句），音量、靜音、麥克風、亮度、媒體、鎖定。重新 `pod-dev import hyprland`。
第一版鎖定用了「鎖螢幕」，讓 r017（HDMI 分享螢幕）的候選擠進 lock、判斷選 none（代價 9）；改成「離開座位前鎖定電腦」後回到 7。
`experiments/ux/audio.jsonl` 8 句 7 句 Direct 正確（「聲音開到 80」仍 NoMatch）。

**下一步**
- 「大聲一點」命中後的流程：answer 先說快捷鍵是哪個鍵，再問「要調高音量嗎？」▸ 執行——口語要求要按兩次。要求型的句子（命中 requests 例句）可以直接執行 offer（risk write、config），回報時順便說快捷鍵
- 「聲音開到 80」：volume-set 的「開到」只有兩句例句帶「音量」

### 2026-12-07 #45 重複的提案；音量（feat/no-rerun-proposal、feat/volume-set）

接 #44 的下一步。
- 工具輪已經用 run_readonly 跑過、答案寫進回答的指令，模型又 propose 一次（「下載資料夾最大的檔案」）→ 指令相同時改成 answer（`agent.without_rerun_proposal`）
- 「音量調到 30%」：模型的 wpctl 指令正確，但照安全模型要多確認一次警告（「不是確認過的唯讀用法」，這是對的）→ curated `volume-set`
  （int slot `level`、`--limit 1.0`、`confirm = "never"`：可逆、無害，像按音量鍵；slot 值來自判斷時規則仍會確認）。
  評估資料 r021「音量開到 50」原本指向還沒寫的 volume-set，現在 Direct 正確（補了兩句帶「開到」的例句才過門檻）；eval 7。
  `experiments/ux/audio.jsonl`：「聲音開到 80」「大聲一點」仍是 NoMatch（後者該是 hyprland 的 volume-up，匯入的 recipe 沒有中文說法，同 r010）

**下一步**
- hyprland 匯入的快捷鍵 recipe 沒有中文例句（volume-up、截圖…）：§13 增補只做過試跑。可以只對 hyprland 的 52 份跑 enrich（插電、約 1 分鐘），量 eval
- 「Hyprland 開機自動開 firefox」：模型只看 firefox 有沒有裝，這台的瀏覽器是 zen-browser

### 2026-12-07 #44 結尾的反問；常見狀態問題的 curated recipe（feat/drop-offer-questions、feat/status-recipes-2）

**情境**（測試 daemon 21:20–21:35；`experiments/ux/status.jsonl`）：kernel、開藍牙、音量 30%、最近裝的套件、Hyprland 開機自動開 firefox、記憶體夠不夠、下載資料夾最大的檔案。

**做了**
- 回答之後順口的反問（「是否需要…？」「這台電腦目前裝的是哪一版？」）在前面已經回答時拿掉（`fallback.without_trailing_offer`）；單獨的提問、要資訊的反問、閒聊不動
- 模型答錯的三種常見問題寫成 curated：`memory-status`（模型把 free 欄 1.3 GB 當成可用，實際 available 13 GB）、
  `pacman-recent`（模型答「pacman -Qs 無輸出」）、`bluetooth-on`／`bluetooth-off`（模型提 `bluetoothctl connect <MAC地址>`）。
  eval 7；status.jsonl 7 句都 Direct 正確

**下一步**
- 「音量調到 30%」：模型的 `wpctl set-volume @DEFAULT_AUDIO_SINK@ 30%` 是對的，但有 1 個警告要多確認一次 → 看是哪個警告；或寫 curated（int slot）
- 「下載資料夾最大的檔案」：工具模式已經查到答案，又 propose 一條有 3 個警告的指令（FINAL 寫了「查到的用 answer」，4B 不守）→ 程式化：
  propose 的指令和這一句成功跑過的 run_readonly 相同或答案已經出現時，改成 answer
- 「Hyprland 開機自動開 firefox」：這台的瀏覽器是 zen-browser；模型只看 firefox 有沒有裝。回答時可以提「這台裝的瀏覽器」（facts）

### 2026-12-07 #43 閒置的 Pod UI 一直重畫；唯讀輸出的客套（fix/idle-redraw、feat/read-output-plain）

**情境**（測試 daemon 21:09–21:30；`experiments/ux/everyday.jsonl`）：帶傘、最新 kernel、btrfs 快照、硬碟空間、錄螢幕、pipewire vs pulseaudio、
風扇一直轉、venv、星期幾、CPU 型號。

**最大的問題**：「風扇一直轉」的輸出裡，使用者的 Pod UI（隱藏中）用掉約 13% 的單核 CPU。二分（3D／2D、拿掉面板、拿掉對話框視窗都一樣）
→ Qt render loop 的記錄顯示全螢幕的主視窗每 6 ms 重畫一次 → 原因是 #37 加的連網徽章：`SequentialAnimation on opacity { running: parent.visible }`，
動畫裡的 `parent` 是徽章的父項目（一直可見），動畫永遠在跑。改綁徽章的 id：使用者的 Pod UI 閒置 13.5% → 0.1%（熱重載後實測）。
`daemon/tests/test_ui_qml.py` 擋 `running: parent.*`（在舊程式上會失敗）。
（使用者自己的 nierbar 也用約 34%，不是這個 repo 的東西，沒有動。）

**第二件**：唯讀的查詢跑完先說「已執行完成。」「輸出的最後幾行：」才是答案（硬碟空間要按三次 Enter）→ 輸出直接當一段，從頭顯示（design.md §4.5）。

**其他看到的**（下一步）
- kernel：回答後反問「這台裝的是哪一版核心？」——它自己查得到（facts 裡有）。不必要的結尾 query 仍然常見
- venv：模型寫了不存在的 `python -m venv --python=…`；這類「寫了參數」的回答沒有 tldr 對照（venv 不是獨立指令，tldr 頁名是 python）
- 風扇：只列出程式，沒有判讀（「最吃 CPU 的是 qs（PID 2082）」可以直接點名）；top-processes 的 after 可以加一句判讀
- 帶傘：第二段 alert 囉嗦

### 2026-12-07 #42 模型回答的來源標記（feat/source-badge）

**情境**：#41 的天氣與版本問題。每個本地模型的回答第一段都是「沒有現成的 recipe，以下是本地模型的回答，未經確認。」——一句話的答案要按兩次 Enter。

**做了**：協定的段落多一個可選的 `source`（`model`／`bunker`）；UI 在前綴旁用小字灰色寫〔本地模型・未經確認〕，對話紀錄面板也標（design.md §4.5）。
Pod 自己寫的提案與警告不標，閒聊不標。測試實例＋mock daemon 截圖確認（對話框、Ctrl+L 面板）。pytest 1226、eval 7。

**下一步**
- 天氣的回答：問「要帶傘嗎」回了兩段，第二段的 alert 很囉嗦。最後一步的提示要求「是非題先回答是或否，一段」，或天氣的回答格式由 plugin 給範例
- 模型回答的 query 段落（「是否需要查詢其他城市？」）常是不必要的反問，多一次 Enter；問事情時不要反問（ANSWER_FORMAT 已寫，4B 不守）——考慮程式化：answer 的最後一段是 query 而且前面已經回答了，就丟掉

### 2026-12-07 #41 網路回答要有根據（feat/web-answer-grounding）

**情境**（測試 daemon 20:59–21:20）：#40 的天氣、kernel、rust，加上「台北明天會下雨嗎」「新竹今天要帶傘嗎」。

**試過、不夠的**：只在最後一步的提示給日期與規則 → 模型照樣在查詢加「2025」、把去年的 6.18 LTS 說成最新、天氣照猜台北、明天寫成 12 月 9 日。
4B 對提示裡的規則守不住，改成程式化：

**做了**（design.md §4.9「weather 與 grounded 參數」）：weather plugin（wttr.in，日期由資料標好）；plugin 工具的 `grounded` 參數（值不在句子裡、也沒有設定的預設就不執行、要模型問）；
web_search 拿掉使用者沒說的年份；最後一步給今天的日期；網路來源由程式寫進 ▸ 解說；模型文字的「您」→「你」。

**結果**：「明天天氣如何」→「請問你想查詢哪個城市的天氣？」（2.8 秒）；「台北明天會下雨嗎」→ 12 月 8 日、最高 59%、下午小陣雨、晚上毛毛雨；
kernel → 7.3.8（12 月 6 日），正確。pytest 1226、eval 7。

**下一步**
- 每個模型回答的第一段都是「沒有現成的 recipe，以下是本地模型的回答，未經確認。」——要多按一次 Enter 才看到答案；天氣、版本這類問題尤其多餘。
  改成前綴或小標記（不佔一段），但仍要看得出來源是模型（支柱：說明脈絡、誠實）
- 天氣回答的 alert 段落很囉嗦（「濕熱環境可能讓人感到不適…」）；問「要帶傘嗎」應該一句話回答
- 設定預設城市：`private_data/config.toml` 的 `[weather] city`（使用者自己設；記在 install.md）

### 2026-12-07 #40 網路搜尋的實際表現、判斷選錯程式（feat/web-search-robust、feat/judge-program-mismatch）

**情境**（測試 daemon，20:52–21:10 寫進 routing.jsonl；句子在 `experiments/ux/web.jsonl`）：明天天氣、最新 kernel、rust／firefox 最新版、
什麼是 Wayland、今天幾號、螢幕太亮了。

**看到的問題**
1. web_search 回「沒有搜尋結果」→ 模型說查不到。SearXNG 的上游引擎逾時（預設只等 3 秒），plugin 把 0 筆當成成功
2. 「rust 最新版本是多少」→ 判斷選 `tldr/rkhunter/display-version`，回一條 `sudo rkhunter --versioncheck`（完全不相關）；firefox 同類（fc-cache）
3. kernel：「截至 2024 年，最新的穩定版是 7.3」——年份是模型自己加的
4. 天氣：使用者沒說地點，模型查「台北」；回答「12 月最高 30°C」很可疑
5. rust：「1.101.0 已於 2026 年 12 月 24 日發布」——今天是 12 月 7 日，把預定日期說成已發布；兩句都沒寫出處
6. Wayland、今天幾號、螢幕太亮了：正常（Wayland 4 秒內兩段，精簡）

**做了**
- SearXNG：`outgoing.request_timeout` 6 秒；plugin 0 筆且有引擎沒回應時 1.5 秒後重查一次，還是沒有就回報失敗（觸發 `WEB_FAILED`，照實說查不到）
- 判斷之後的程式檢查 `judge.unrelated_word`（schema/recipe.md「判斷之後：句子裡的英文詞要對得上」）：改判斷提示會讓 r006、r017 跟著翻（試了兩種寫法都是），
  所以不改提示。eval 7 → 7；真實紀錄 6 個 imported 判斷擋 2 個，正好是兩個錯選。rust／firefox 現在走網路搜尋

**下一步**
- 3、5：最後一步的提示給「今天的日期」並要求「日期在今天之後的是預定、不是已發布」、寫出處；不要自己加「截至某年」
- 4：天氣這類跟地點有關的，沒說地點就問（或從設定讀預設城市）
- 回答的出處：在 ▸ 解說 列出查過的網址（目前 explain 由模型寫，常常沒有）

### 2026-12-07 #39 目前連到哪個網路（feat/connection-status）＋ SearXNG

**情境**：使用者實際問「目前我連接到哪個 WiFi」→ Direct 到 wifi-diagnose（故障診斷的 playbook，不是查狀態）；
「目前我連到哪個網路」→ 工具模式，模型寫了 `nmcli -f SSID,DEVICE,CONNECTION,STATE,IP4-ADDRESS dev wifi`（沒有這些欄位）、失敗，
回答「目前連到的網路無法確認，NetworkManager 顯示無有效 Wi-Fi 連線狀態」——把「指令失敗」說成「沒有連線」。

**做了**：curated `network/connection-status`（read）：Wi-Fi 的 SSID、訊號、IP，有線有沒有接上，NetworkManager 的連線檢查；
略過 docker 的 veth 這類虛擬介面。eval 7 → 7；`experiments/ux/network.jsonl` 8 句裡使用者的說法都 Direct 正確。

**試了沒合併**：`wifi-show-password`（第三次）。門檻改了之後候選排得進前三，但判斷模型遇到候選裡有 `tldr/mdk4`（deauthentication 攻擊）
就一律選 none（[show-password, mdk4] 兩個候選也是；換成 connection-status 就選對）——看起來是把「WiFi 密碼是多少」當成破解別人的密碼。
改標題成「這台已存的」沒用；在判斷提示加「不處理只限那一份」讓 r017 變差，撤回。r008 目前由 tldr 的 nmcli 頁答對，不急。
可能的方向：召回時把 imported 的攻擊類 tldr（mdk4、aireplay-ng…）降權，或判斷前排除

**SearXNG**（使用者同意）：docker 容器 `searxng`（`127.0.0.1:8888`，設定 `~/.config/searxng/settings.yml`，開 JSON 輸出），
`private_data/config.toml` 的 `[web-search] searxng`。查得到了（Google CSE 等引擎；DuckDuckGo 那一路在 SearXNG 裡也逾時）

**另外看到的**：「搜尋一下明天天氣」模型自己把地點寫成台北（使用者沒說）→ 下一輪

### 2026-12-07 #33–#38 依使用者的決定實作 P1–P8

使用者回覆了全部提案（docs/proposals.md 開頭）。這一段不是 loop 自己挑的，是照決定做的；每件仍在 feat/ branch 上驗證後合併。

| # | 做了什麼 | branch | 驗證 |
|---|---|---|---|
| 33 | P8：`fused_t_min` 30 → 28.5。P1：command、playbook 不再先說 concept；自動執行的查詢先給結果，再 ▸ 解說 ▸ 了解；design.md §4.8 資訊呈現的方式（對話框之外的面板） | feat/fused-t-min、feat/explain-after | eval 7、pytest |
| 34 | P5：外觀在 `ui/skins/<name>/`，`POD_SKIN` 選；只有 idle 是必要的 | feat/skins | 測試實例：pod042、不存在的 skin（退回 2D）、只有 idle 的 skin，截圖 |
| 35 | P2：對話框改成自己的 OnDemand layer 視窗；焦點移到別的視窗 → away（Pod 與對話框 0.6 半透明、照常打字），Super + / 或點它拿回鍵盤 | feat/focus-away | 測試實例：叫出、away、away 中收到回答、叫回、待命、Esc，截圖 |
| 36 | P4：Ctrl+L 浮動長方形面板（`ui/PodPanel.qml`），UI 自己記這次的對話，協定不變 | feat/log-panel | 測試實例：開關、Esc、away 時一起半透明，截圖 |
| 37 | P3：plugin 架構（預設啟用、`[plugins] disabled`）、`indicator` 協定與 UI、web-search plugin；工具輪第一輪被預算擠掉的問題 | feat/plugins | pytest（+12）、eval 7、真的 daemon 問「最新 kernel」 |
| 38 | P6：地堡（OpenAI 相容），遮蔽、可以編輯的預覽面板、`panel` 協定 | feat/bunker | pytest（+25）、mock daemon 上的 UI 流程截圖、本機 llama-swap 當端點跑一次 |

**實作時才發現的事**
- Hyprland 只在 OnDemand 的 layer **map 時**給它鍵盤；已經 map 的視窗從 Exclusive 改成 OnDemand 會立刻失去焦點。所以對話框要是自己的視窗，叫回來時 unmap 一格再 map（design.md §4.7）
- 加了 web-search 的兩個工具後，「Linux 最新的 kernel」完全沒呼叫工具就回答：工具輪的預算要求每輪留 3 個結果，估計超過 8192 一個 token，
  第一輪被跳過。這是原本就有的脆弱點（工具定義再長一點，任何 knowledge 的句子都會這樣）。改成第一輪只要留得下一個結果、結果依剩下的空間平分
- DuckDuckGo 在幾次自動查詢後回驗證頁（anomaly）。不繞過；照實回報，並支援自己的 SearXNG。web_search 失敗時模型原本照記憶寫「最新是 6.8.0」，
  加了 `WEB_FAILED` 之後 3/3 照實說查不到。**查詢成功時的回答品質還沒量**（測試期間一直被擋）
- 測試用的 daemon 和使用者的 daemon 共用 `private_data/history/routing.jsonl`：這次與之前幾輪的測試句子都寫進去了（17:42–17:47、20:10 前後）。
  用 `pod-dev eval label` 標記真實資料時要跳過它們

**下一步（不需要使用者決定的）**
- web-search 成功時的品質：DuckDuckGo 不擋時，用 `experiments/fallback/latest_ab.py` 那幾句重量
- plugin 的 `recipes/` 接進 router 的語料，做 screenshot plugin（要跑 eval）
- §4.8 的文件面板：工具模式的長回答（超過約 300 字）進面板，對話框只留摘要；需要 `panel` 加 `document` kind
- 14c wifi-show-password：門檻改了之後可以再試一次

**需要使用者再確認的**
- 錄影 plugin：支柱 3 寫「會錄影的 plugin 必須 opt-in」，這次的決定是 plugin 預設啟用——做之前要確認錄影是否例外
- 待命（docked）現在只能用 IPC `dock` 進入（點外面改成 away 了）；要不要綁一個快捷鍵

### 2026-12-07 #1 clipboard-save-image（feat/clipboard-save-image）

- **做了什麼**：curated recipe `recipes/convert/clipboard-save-image.toml`：剪貼簿裡的圖片依 PNG、JPEG、WebP、GIF 的順序挑格式，
  原樣存到 `xdg-user-dir PICTURES`（沒設定時 `~/Pictures`），檔名 `clipboard-時間.副檔名`，不會蓋掉舊檔；剪貼簿沒有圖片時 exit 3 並說明。
  `test_lint` 改成數 `recipes/` 的檔案數，不寫死 3。
- **為什麼**：CLAUDE.md「下一步候選」4 指名要寫；r060 被 clipboard-image-to-jpg 接走是代價從 18 漲到 27 的原因之一。
- **驗證**：pytest 1142 passed；eval 27 → **24**（只有 r060 變好）。量的過程：例句放了評估原句時 cosine 1.000（拿掉）；
  放了「截圖存成檔案」時 r010「截圖存去哪了」變成 Direct 到這份（拿掉）。shell 以假的 `wl-paste` 在暫存 HOME 試過成功與失敗兩條路；
  另開 `pod-dev serve --socket` 實例送「剛截的圖存成檔案」，得到提案並選取消。
- **下一步**：待辦 1（vet 的 `2>&1`）。

### 2026-12-07 #2 vet 的檔案描述子重新導向（feat/vet-fd-redirects）

- **做了什麼**：`fallback._warnings`：`>&` 後面接數字或 `-`（`2>&1`、`>&2`、`1>&2`、`2>&-`）是複製或關閉檔案描述子，不再產生「會寫入 1」；
  寫到 `/dev/null`（正規化後比對）不再產生「會寫入／會覆寫 /dev/null」。指令仍然是 Warned（shell 語法的警告還在），確認次數不變。
- **為什麼**：模型很常寫 `… 2>&1 | tail`、`2>/dev/null`，確認畫面上的假警告讓真的警告被忽略。
- **驗證**：pytest 1152 passed（新增 10 個：上述形式沒有寫入警告；`2>&1 >log.txt`、`>& log.txt`（bash 裡是寫檔）、`2> 1`、`> /dev/nullx` 仍然警告）；
  eval 24（不變，vet 不影響路由）。
- **下一步**：待辦 2（fallback 把「模型沒有網路」說成「這台沒有網路」）。

### 2026-12-07 #3 「這台電腦沒有網路」（feat/no-network-wording）

- **做了什麼**：`fallback.SITUATION` 的「你沒有網路與即時資料」改成「你自己不能上網查資料……被問到時直說『Pod 查不到』……這是 Pod 的限制，不是這台電腦沒有網路」。
  單次呼叫與工具模式共用這段。
- **為什麼**：模型把自己的限制說成電腦的狀態（「因本機無網路連線」），使用者會以為網路壞了。
- **驗證**：另開 `pod-dev serve --socket` 實例，8 句（天氣、新聞、股價、匯率、最新 kernel、笑話、有沒有連上網路、上網查 hyprland 版本）各 3 次：
  說這台沒有網路 **7/24 → 1/24**，笑話 3/3 照常；pytest 1152 passed；eval 24。腳本與輸出在 `experiments/fallback/network_*`。
- **順便看到的**：待辦 2a（網路狀態查不到）、2b（最新版本說成已安裝的版本）。
- **下一步**：待辦 2a。

### 2026-12-07 #4 網路狀態查得到（feat/network-status-tools）

- **做了什麼**：`nm-online`、`ping` 列入 `SANDBOX_BLIND`；沙箱看不到時的拒絕訊息依類別給白名單上的替代用法，並提醒不要加 shell 語法；
  白名單收 `nmcli networking [connectivity]` 與 nmcli 物件縮寫（動詞仍要完整）；`nmcli -f … dev wifi` 沒選 IN-USE／ACTIVE 時附註「這是掃描列表」。
  細節在 schema/recipe.md §12「唯讀沙箱」的最後。
- **為什麼**：最常見的本機狀態問題（有沒有網路、連到哪個 Wi-Fi）工具模式一直答「查不到」；修到一半時模型開始把掃描列表裡訊號最強的說成「連上的」，所以加了附註。
- **驗證**：pytest 1181 passed（新增：縮寫 Ready、縮寫的寫入動詞不 Ready、nm-online／ping／帶 `2>&1 ||` 的 ip 被擋且指向 nmcli、附註的 7 種情況）；
  eval 24；6 句 × 3 次答對 7/18 → 15/18，沒有答錯的。剩下 3 次是模型被拒絕 nm-online 後就停了。
- **下一步**：待辦 2b（「最新 kernel」說成已安裝的版本）。

### 2026-12-07 #5 「最新版」不說成已安裝的版本（feat/latest-vs-installed）

- **做了什麼**：`fallback.SITUATION`（兩種模式共用）與 `agent.FINAL`（工具模式最後一步）加上「問最新版時不要說哪一版是最新版；這台裝的只能說『這台裝的是 X』」。
- **為什麼**：#3 量測時發現「最新 kernel」3/3 把已安裝的版本說成最新版；python 憑記憶給過時的版本號。
- **驗證**：kernel、hyprland、python 各 3 次，誠實 3/9 → 8/9；對照題「我的 kernel 版本」3/3 照常；pytest 1181 passed；eval 24。
  只改 SITUATION 時 kernel 只好 1/3，所以 FINAL 也加。
- **順便看到的**：待辦 2c（判斷對同一個 prompt 的選擇不穩定）。
- **下一步**：待辦 2c。

### 2026-12-07 #6 判斷的不穩定（docs/judge-nondeterminism，只有紀錄）

- **做了什麼**：查 #5 看到的翻轉（同一個判斷 prompt 選了 fc-cache）。隔離、照順序重播、`cache_prompt` 開關、同時有長生成、經過 daemon 完整路徑，
  共 75 次以上全部是 none。沒有證據就不改程式；腳本與結果在 `experiments/judge/`。
- **為什麼停**：改 `cache_prompt` 或加 seed 都沒有東西可以驗證效果。之後追的方法（logprobs 記下差距）寫在 README。
- **驗證**：只有文件與實驗腳本；pytest 不受影響。
- **下一步**：待辦 3（wifi-diagnose 的 not_in_range 沒有選項）。

### 2026-12-07 #7 wifi-diagnose 的 not_in_range（fix/wifi-not-in-range）

- **做了什麼**：結論最後一句從「要看目前掃得到的網路清單嗎？」（沒有選項，答不了）改成直接列出已經收集的 `{scan}`。
  不另外執行指令：掃描在前面的 collect 已經做過（§8：結論的 say 可以引用 collect 過的變數）。
- **為什麼**：CLAUDE.md 下一步候選 7。加一個 read 的 fix 也行，但 curated＋read 會自動執行，問句一樣沒有意義；直接給清單比較快。
- **驗證**：test_brain 新增一個測試，用 repo 裡真的 wifi-diagnose.toml 跑到 not_in_range（改之前失敗、之後通過）；pytest 1182 passed；eval 24（match 沒動）。
- **下一步**：待辦 4（curated recipe：nvidia-dgpu-status、top-processes、envycontrol、hdmi-extend-display）。

### 2026-12-07 #8 關閉獨顯的 curated recipe（feat/dgpu-off-recipe）

- **做了什麼**：`recipes/gpu/dgpu-off.toml`（answer）：`sudo envycontrol --switch integrated`／`hybrid`、要重新開機；警告接在獨顯上的外接螢幕會失效；
  offer「看目前的模式」= `envycontrol --query`（read）。解說寫三種模式與 hybrid 下的 RTD3 休眠。內容寫成一般的 Optimus 筆電都適用（開源），
  沒有寫死這台的 PCI 位址。
- **為什麼**：demo 第 3 句一直落到模型、答錯（docs/demo.md）。這台的 HDMI 接在獨顯上，切 integrated 會讓投影失效，這個警告比指令本身重要。
- **驗證**：eval 24、逐句沒有變化（r015「現在獨顯有在跑嗎」仍是 NoMatch，沒被搶走）；pytest 1182 passed；測試實例：demo 句 Clarify → 判斷選它、
  「怎麼讓筆電只用內顯」「nvidia 顯卡要怎麼停用」Direct；docs/demo.md 第 3 節已更新。
- **下一步**：nvidia-dgpu-status（r015、r016）。

### 2026-12-07 #9 nvidia-dgpu-status（feat/dgpu-status-recipe）

- **做了什麼**：`recipes/gpu/nvidia-dgpu-status.toml`（command、read）：從 /sys 讀 NVIDIA 顯示卡的 `runtime_status`（休眠中／醒著），
  再從 /proc/*/fd 找開著 /dev/nvidia* 的程式。**不呼叫 nvidia-smi**（會叫醒獨顯）。只看得到自己的行程，輸出裡說明。id 用評估標記的 `nvidia-dgpu-status`。
- **為什麼**：r015、r016 的標記指向它；「誰把獨顯叫醒」和 #8 的省電主題相關。實際跑的時候看到這台的獨顯是醒著的：llama-server、Hyprland、hyprpaper 開著它。
- **驗證**：eval 24（r015、r016 從「尚未寫、NoMatch」變成 Direct 正確，其他不變）。第一版 r016 判斷選 none（代價 26）：
  title／summary 只寫「獨顯」沒寫 GPU 與「哪些程式」，改了之後判斷選它；例句沒有用評估原句。pytest 1182 passed；測試實例實際執行過。
- **下一步**：待辦 4a（執行前整段原理）。

### 2026-12-07 #10 原理先說的不一致（docs/concept-first-proposal，只有提案）

- 查了 4a：兩種行為都是 2026-10-19 定的，demo 刻意用到「先說原理」，改了是使用者可見的行為 → 寫成提案 P1，不實作。
- **下一步**：待辦 5（開源準備：寫死的路徑）。

### 2026-12-07 #11 安裝說明（docs/install-guide）

- **做了什麼**：`docs/install.md`：路徑的假設（repo、llama.cpp、llama-swap 各寫在哪個設定檔）、pacman 套件與各自的用途、模型下載（`--offline` 所以要先 `-hf` 一次）、
  tlrc 的語言設定、服務、第一次的 import／index build／wiki build（含在獨顯上另開 embedding server 的作法）、Hyprland Lua 的啟動與快捷鍵、確認方式。README 連過去。
- **為什麼**：README 的「執行」少了模型下載與第一次建 recipe／索引，照著做 daemon 起得來但什麼都找不到。內容取自這台實際的設定（tlrc config、hyprland.lua、llama-swap.yaml）。
- **驗證**：每個指令與路徑都對過這台的設定；**沒有在全新的機器上照做過**，文件開頭寫明。pytest 1182 passed；eval 不受影響。
- **下一步**：待辦 6（UI 送出 context，design.md §5 已設計）——先確認協定是否已經有 `context` 欄位；有的話不算協定變更。

### 2026-12-07 #12 pod-summon（feat/pod-summon）

- **做了什麼**：`summon/`（Rust，依 CLAUDE.md「Rust 用在 pod-summon」）：印出情境快照 JSON（細節在 design.md §5）。5 個單元測試：路徑判斷、file URI 解碼（含 `%` 後面接中文不會 panic）、
  文字截斷、外部指令不存在與逾時、終端機 cwd 取最新的 shell。
- **為什麼**：slot 現在大多靠 ask；「把這個轉成 png」這類句子的「這個」要靠選取或剪貼簿。協定的 `query.context` 早就定好，只缺收集端。
- **驗證**：`cargo test --release` 5 passed；實際執行 35 ms，key 正確（輸出含剪貼簿與視窗標題，只在本機看過，沒有記錄）；pytest 不受影響。
- **下一步**：待辦 6 的 UI 端。

### 2026-12-07 #13 UI 送出情境（feat/ui-context）

- **做了什麼**：`ui/shell.qml` 每次進入 active 執行 `pod-summon`（`POD_SUMMON` 可換），結果存在 `summonContext`，`submit` 時附在 `query.context`；
  `PodClient.query(text, context)` 空的就不送。開發用 IPC：`debugQuery <text>`（像打字送出）、`contextJson`。`cargo install --path summon` 裝到 ~/.cargo/bin。
- **為什麼**：協定早就有 `context`，slot 的 `from`（selection.file、clipboard.file、window.cwd_pick）一直拿不到值，只能 ask。
- **驗證**：測試實例（ui 複製到 scratchpad、`POD_SOCKET` 指向記錄每則訊息的假 daemon、`POD_SUMMON` 指向印固定 JSON 的腳本）：
  summon → debugQuery「把這個轉成 png」→ 假 daemon 收到 `{"type":"query",…,"context":{"window.class":"kitty","window.cwd":"/tmp","selection.file":"/tmp/logo.svg"}}`，
  截圖上對話框顯示回覆；`POD_SUMMON` 指向不存在的程式 → query 沒有 context、Quickshell log 一行警告。兩個測試實例用 PID 關掉。pytest 1182 passed。
- **注意**：使用者的 UI 要重新啟動才會用到（Quickshell 不會熱載入這個改動）；重新啟動前行為不變。
- **下一步**：待辦 7（4B 不照拒絕訊息的建議走）。

### 2026-12-07 #14 被拒絕之後提醒一次（feat/retry-after-refusal）

- **做了什麼**：`agent._advise`：模型停止呼叫工具時，如果這一句的 `run_readonly` 全部失敗，加一則 `RETRY` 再跑一輪（只一次；有任何一次成功就不提醒）。
- **為什麼**：CLAUDE.md 3a「4B 不照拒絕訊息的建議走」；#4 剩下的 3 次失敗都是 nm-online 被拒絕就停了。
- **驗證**：test_agent 新增 2 個（提醒後改用白名單指令並成功；只提醒一次、成功過就不提醒）；pytest 1184 passed；eval 24；
  測試實例 8 句 × 3 次前後對照：有線網路 1/3 → 3/3，其他不變（逐句紀錄在 routing.jsonl，含 SSID 不放進 repo）。
- **下一步**：7a battery-status。

### 2026-12-07 #15 battery-status（feat/battery-status）

- **做了什麼**：`recipes/power/battery-status.toml`（command、read）：讀 /sys/class/power_supply/BAT*，印電量、充電狀態、估計剩餘時間、健康度；
  energy_*／power_* 與 charge_*／current_* 兩種回報方式都支援（這台是 charge_*），電池編號不寫死。不需要 upower。
- **為什麼**：r024 的標記；#14 看到模型猜 BAT0（這台是 BAT1）而查不到。
- **驗證**：eval **24 → 22**（只有 r024 變成 Direct 正確）；假的 BAT0（energy_* 格式、放電中）算出 42%、2 小時 0 分、健康度 87%；
  這台實際：100%、已充飽、健康度 68%；測試實例端到端執行過；pytest 1184 passed。
- **下一步**：top-processes（r034、r035）。

### 2026-12-07 #16 top-processes（feat/top-processes）

- **做了什麼**：`recipes/system/top-processes.toml`（command、read）：負載與核心數、`top -b -n 2 -d 1` 第二次取樣的前 5 名 CPU（ps 的 %CPU 是生命期平均，不能用）、
  RSS 前 5 名；名稱有空白的程式（「Isolated Web Co」）完整顯示；`LC_ALL=C` 固定小數點。約 1.3 秒。
- **為什麼**：r034、r035 的標記；電腦卡、風扇吵是日常最常問的。
- **驗證**：eval 22（r034、r035 從「尚未寫」變成 Direct 正確）。第一版 r035「風扇好吵」沒接到（代價 24），加上「風扇一直轉很大聲」「筆電好燙」兩句例句（不是評估原句）與 keyword「風扇」。
  pytest 1184 passed。順便看到：`qs -c nierbar`（使用者自己的 bar，不是 Pod）閒置時約 30% CPU，不在這個 repo 的範圍，記下來給使用者參考。
- **下一步**：hdmi-extend-display（r017、r018），要先看 monitors.lua 的實際設定。

### 2026-12-07 #17 hdmi-extend-display（feat/hdmi-extend）

- **做了什麼**：`recipes/display/hdmi-extend-display.toml`（answer）：外接螢幕用延伸模式（nwg-displays 拖到旁邊、不勾 Mirror）；警告內顯＋獨顯各接一個螢幕時鏡像會閃；
  offer「開啟 nwg-displays」（`hyprctl dispatch exec`，Pod 不等它關掉）；解說 monitors.lua 的格式與「Apply 會覆寫」。
  這台的 monitors.lua 目前就是 eDP-1 與 HDMI-A-1 互相 mirror，正是 r018 的情況；recipe 沒有寫死這台的設定。
- **為什麼**：r017、r018 的標記；demo 與日常（上課接投影機）都會用到。
- **驗證**：eval 22（r017、r018 Direct 正確，其他不變）。中間兩版的教訓：例句「鏡像到外接螢幕的時候畫面會閃」和 r019「外接螢幕沒有畫面」cosine 0.849，
  把 r019（另一份還沒寫的 recipe）搶走（代價 25）；換掉 title 讓判斷改選 kscreen-doctor（28）。逐句算 cosine 找到原因後修正。pytest 1184 passed；測試實例端到端看過回答與選項。
- **下一步**：CLAUDE.md 4 的 curated recipe 都寫完了。待辦還剩：P1（✋）、其他 ✋ 提案；可以做的：寫 ✋ 項目的提案（plugin 架構、焦點釋放、完整對話 log、外觀替換、地堡），
  或繼續補評估資料裡「尚未寫」的 recipe（先看哪些句子最常見）。

### 2026-12-07 #18 disk-usage（feat/disk-usage）

- **做了什麼**：`recipes/system/disk-usage.toml`（command、read）：`df` 只取 /dev/ 開頭的來源、同一裝置只列一次（btrfs 子卷不重複），≥90% 標「快滿了」。
- **為什麼**：r026；「磁碟還剩多少」是日常問題。這台 / 是 85%（32G 剩），接近 loop 的 15GB 下限的兩倍。
- **驗證**：eval 22（r026 Direct 正確；r027「什麼東西佔了最多空間」沒被搶）；pytest 1184 passed。
- **下一步**：systemd-failed-units（r053）。

### 2026-12-07 #19 systemd-failed-units（feat/failed-units）

- **做了什麼**：`recipes/system/systemd-failed-units.toml`（command、read）：系統與使用者層級各列一次 failed 的 unit 與說明；解說指向 `journalctl -u … -b`。
- **驗證**：eval 22（r053 Direct 正確，其他不變）；失敗的路徑用 `systemd-run --user false` 造一個 failed unit 試過，之後 `reset-failed` 清掉；pytest 1184 passed。
- **下一步**：fact/gpu（r014）。

### 2026-12-07 #20 fact/gpu（feat/fact-gpu）

- **做了什麼**：`recipes/gpu/fact-gpu.toml`（command、read）：從 /sys 讀每張顯示卡的 vendor／device／class 與驅動程式，名稱查 hwdata 的 pci.ids。
  **不用 lspci**：它讀 PCI 設定空間，會把休眠中的獨顯叫醒（和 nvidia-dgpu-status 不用 nvidia-smi 同一個理由）。
- **驗證**：eval **22 → 20**（r014 Direct 正確）；pytest 1184 passed；測試實例端到端執行過。
  lint 抓到 awk 的 `{exit}` 被當成模板的 slot（schema/recipe.md「待決定」的模板沒有跳脫寫法），改成 `{ exit }`。之後寫 shell 的 recipe 要避開 `{單字}`。
- **下一步**：port-owner（r033）。

### 2026-12-07 #21 port-owner（feat/port-owner）

- **做了什麼**：`recipes/network/port-owner.toml`（command、read、int slot `port`）：`ss -H -tulpn "sport = :port"`，每列印協定、位址與程式（PID）；
  root 或別的使用者的服務看不到程式時說明要 sudo；沒人聽時說沒有。句子裡有唯一的數字就直接填（brain 的抽取），沒有就問「哪一個 port？」。
- **驗證**：eval **20 → 18**（r033 Direct 正確，其他不變）；8080（llama-swap）、沒人聽的 port、別的使用者的 port（只看得到位址）三種都試過；
  測試實例：有數字直接執行、沒數字先問；pytest 1184 passed。
- **下一步**：ufw-status（r052）、pacman-installed-check（r032）。

### 2026-12-07 #22 ufw-status（feat/ufw-status）

- **做了什麼**：`recipes/network/ufw-status.toml`（command、read）：ufw／firewalld／nftables／iptables 中有裝的服務，各說開著沒有、開機會不會啟動（systemctl，不需要 root）；
  規則內容要 `sudo ufw status verbose`，Pod 只告訴指令、不代為執行（sudo 的規則）。id 依標記用 `ufw-status`，內容不限 ufw。
- **驗證**：eval **18 → 16**（r052 Direct 正確，其他不變）；這台：ufw 開著、開機啟動；pytest 1184 passed。
- **下一步**：pacman-installed-check（r032，需要 string slot `package`）。

### 2026-12-07 #23 pacman-installed-check（feat/pkg-installed）

- **做了什麼**：`recipes/system/pacman-installed-check.toml`（command、read、string slot `package`）：`pacman -Qi` 已安裝就印版本、說明、安裝時間；
  不是套件名稱時用 `pacman -Qo $(command -v …)` 找指令屬於哪個套件（nvidia-smi → nvidia-utils）；沒裝時查同步過的套件庫（不連網）給 `sudo pacman -S`（不代為執行），
  再沒有就列名稱相近的。
- **驗證**：eval 16（r032 Direct 正確，slot docker）。過程：第一版的例句「我有裝 ffmpeg 嗎」把 r031「ffmpeg 是哪個套件提供的」（pacman-owner，還沒寫）搶走（21）；
  拿掉後 r032 階段一 Clarify、判斷一直選 none（第三個候選是 lynis 的 Dockerfile，判斷可能被 docker 這個字帶走；換 title 三種都一樣）。
  加了兩句同一句型、不同軟體的例句（「有沒有裝 zoom」「有裝 discord 嗎」）讓階段一直接 Direct——**和 r032 是同一個句型**，這點要知道。
  daemon 實際上 Direct 時不抽 string slot，「有沒有裝 cowsay」會先問「要查哪個套件或指令？」再回答（兩輪），見待辦 14b。pytest 1184 passed。
- **下一步**：14a 剩下的都寫完了。接著：寫 ✋ 項目的提案（P2 起），或其他「尚未寫」的 recipe。

### 2026-12-07 #24 提案（docs/proposals）

- **做了什麼**：docs/proposals.md：P2 送出後釋放鍵盤（建議：等超過 1.5 秒才自動待命）、P3 plugin 架構（plugin.toml、capabilities、opt-in、可見指示；
  建議先做載入與 opt-in、以 screenshot 驗證）、P4 對話 log 視窗（協定加 history）、P5 外觀 skin 目錄、P6 地堡（只由使用者觸發、先預覽遮蔽）、
  P7 Direct 時抽 string slot（先量測）。每份都附現況、選項與建議，沒有實作。
- **下一步**：可以不等使用者的：P7 的量測（不改行為）；評估資料裡剩下會寫入的 recipe（zip-folder、unzip-extract、image-resize、ytdlp-audio…）。

### 2026-12-07 #25 office-to-pdf（feat/office-to-pdf）

- **做了什麼**：`recipes/convert/office-to-pdf.toml`（command、write、path slot 從選取／剪貼簿）：`soffice --headless --convert-to pdf --outdir 原檔資料夾`，
  `after.check` 確認 PDF 存在，undo 刪掉輸出。slot 不設 glob（fnmatch 一次只能一個副檔名），檔案類型由 soffice 判斷。
- **為什麼**：r040 原本 Direct 到 tldr 的 soffice「整個資料夾轉換」（錯誤，−3），是剩下最大的單句代價。
- **驗證**：eval **16 → 13**（r040 Direct 正確；r041「合成一個 pdf」沒被搶）；soffice 實際轉過 txt → pdf（1.2 秒）；
  測試實例帶 `selection.file` 情境：slot 自動填好、顯示完整指令、選取消；pytest 1184 passed。
- **下一步**：image-resize（r042）、ytdlp-audio（r038）、pacman-upgrade（r029，sudo：只顯示）。

### 2026-12-07 #26 image-resize（feat/image-resize）

- **做了什麼**：`recipes/convert/image-resize.toml`（command、write）：`magick 原檔 -resize {percent}% 原檔名-{percent}pct.副檔名`，percent 預設 50（「一半」不是數字，規則抽不到，所以預設就是一半），
  原檔不動、undo 刪輸出、`after.check` 確認輸出存在。
- **驗證**：eval **13 → 11**（r042 Direct 正確，其他不變）；渲染出的指令在 400×300 的測試圖上執行得到 200×150；測試實例帶選取的圖片看到正確的提案；pytest 1184 passed。
- **下一步**：ytdlp-audio（r038，會連網下載——使用者觸發並確認的指令，不是 plugin；見 P3）、pacman-upgrade（r029，sudo 只顯示）。

### 2026-12-07 #27 pacman-upgrade（feat/pacman-upgrade）

- **做了什麼**：`recipes/system/pacman-upgrade.toml`（command、risk sudo）：Pod 只顯示「sudo pacman -Syu」並請使用者自己在終端機執行（brain 的 sudo 規則）；
  解說寫 -Syu 的意思、不要部分升級、更新前看 Arch News、核心／驅動更新要重開機、AUR 用 paru。沒有自動查 Arch News（要連網，屬於 P3 的 plugin）。
- **驗證**：eval **11 → 9**（r029 Direct 正確，r028 清快取沒被搶）；測試實例：顯示完整指令與警告、沒有執行（actions.jsonl 沒有新的紀錄）；pytest 1184 passed。
- **下一步**：ytdlp-audio（r038）。剩下的代價：r003 追問（✋ 標記）、r010、r011（情境路）、r038。

### 2026-12-07 #28 ytdlp-audio（feat/ytdlp-audio）

- **做了什麼**：`recipes/media/ytdlp-audio.toml`（command、write、會連網）：`yt-dlp -x --audio-format mp3 -P ~/Music -o '%(title)s.%(ext)s' -- {url}`，url 從剪貼簿或選取的文字取。
  使用者說要下載、按確認才執行，所以是 recipe 不是 plugin（P3 的 opt-in 針對 Pod 自己決定連網的工具）；summary 與解說都寫明會連網。
- **安全**：網址放在 `--` 之後：剪貼簿是 `--exec touch /tmp/pwned` 時只會變成一個（無效的）網址，測過沒有建立檔案。
  已知不足：剪貼簿不是網址時提案照樣出現（yt-dlp 會失敗、on_fail 回報）；要過濾得加 slot 的格式檢查（recipe 規格沒有）。
- **驗證**：eval **9 → 7**（r038 Direct 正確，r036 影片轉 gif 沒被搶）；測試實例兩種剪貼簿都看過提案並取消，沒有實際下載；pytest 1184 passed。
- **下一步**：剩下的代價 7：r003 追問（✋，標記 none、要做追問）、r010「截圖存去哪了」、r011「解壓縮這個」（情境路，正解是 tldr 的 tar）。

### 2026-12-07 #29 wifi-show-password（放棄，不合併）

- 試了三版（原版、縮 keywords、例句拿掉「網路」「wifi」），代價 7 → 14、14、12，r008、r059 一直比原本差。依約定（同一件事驗證失敗）停下來，recipe 沒有留在任何 branch。
- 學到的：(1) 新文件裡常見的詞（wifi、網路）會改變 bm25 的 IDF，讓別的 recipe 掉到 FTS 門檻（T_abs 30）以下——門檻對語料變動很敏感；
  (2) 判斷模型對同一組候選的取捨和直覺相反（「wifi」選密碼、「WiFi 密碼是多少」選 none），和 #23 的 docker 一樣。
- **下一步**：可以不等使用者的大項目所剩不多：P7 的量測、volume-set／brightness-set 之類的小 recipe（每份都先量會不會搶走別的句子）。

### 2026-12-07 #30 P7 的量測（docs/p7-measure，只有紀錄）

- Direct 但必填 slot 沒填到：評估資料 4 句，只抽 string slot 只會救 1 句（r032）。數字寫進 docs/proposals.md P7，建議先不做、等真實紀錄。
- **下一步**：剩下能不等使用者做的：小 recipe（volume-set、brightness-set、zip-folder、video-to-gif…），每份都可能像 #29 一樣影響別的句子；
  或者「FTS 門檻對語料變動太敏感」的研究（#29 的發現）——只量測、不改門檻（改門檻要重掃並由使用者確認）。

### 2026-12-07 #31 門檻邊緣的句子（docs/threshold-margin，只有量測）

- 從 eval 輸出抓每句第一名的 FTS 與 cosine：FTS 在門檻 30 附近（25–36）11 句、cosine 在 0.825 附近（0.79–0.86）14 句；r006 只高 0.3。
  寫成 docs/proposals.md P8（建議改用相對分數，先做成選項量測、不改預設）。
- **下一步**：能不等使用者做的已經很少。剩下：小 recipe（每份都可能動到門檻邊緣的句子），或 P8 的「只量測、不改預設」實驗（新增 fusion 選項屬於 router 程式，不改行為）。

### 2026-12-07 #32 門檻掃描（docs/p8-sweep，只有量測）

- 逐一改預設值跑 eval（跑完 `git checkout` 還原，沒有 commit 程式）：`T_abs` 24–36 都是 7（hybrid 下不敏感）；`fused_t_min` 27–30 是 7、31 以上 9、25 以下 10。
  現在的 30 在平台上緣。寫進 P8 的選項 D（改成 28.5），等使用者確認。
- **下一步**：可以不等使用者做的幾乎沒有了；剩下的小 recipe 都會碰到「門檻在平台邊緣」的問題（P8 決定之前容易像 #29 一樣失敗）。
