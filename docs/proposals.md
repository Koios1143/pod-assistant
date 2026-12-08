# 等使用者決定的提案

2026-12-07 起由無人看管的 loop 寫（docs/loop-log.md）。每一份都**沒有實作**：會改變使用者看得到的行為、協定、recipe 規格或 plugin 架構，
依約定交給使用者決定。每份最後有「建議」，選了之後 loop 可以照著做。

**2026-12-07 使用者的決定**（原文摘要，每份下方另記）：
- P1：放進解說。對話框只適合好理解、可以一步一步讀的訊息；長的研究、圖表要有別的呈現方式 → design.md §4.5、§4.8
- P2：改成 OnDemand。叫出時焦點先在 Pod；使用者把焦點移到別的視窗時，Pod 留在最上層但整體（對話框、3D 模型）變半透明、
  文字仍看得清楚；這時再按快捷鍵＝把焦點切回 Pod（不透明度恢復）
- P3：照提案，但**預設啟用**
- P4：Ctrl+L；介面做成浮動的長方形視窗，不要全螢幕
- P5：照提案，`ui/skins/` OK
- P6：先實作、標記未測試（使用者目前沒有 API）；要送的內容做成彈出的浮動介面，使用者可以編輯後再送
- P7：接受建議（先不做）
- P8：接受建議（D：`fused_t_min` 30 → 28.5，已改，代價仍是 7）

---

## P1 原理先說還是放進 ▸ 解說

見 docs/loop-log.md「等使用者決定」。建議 B：自動執行的查詢先給結果，需要確認的提案維持先說原理。

---

## P2 不打斷使用者：送出後釋放鍵盤（支柱 6）

**現況**：active 時 Pod 獨占鍵盤（`ui/shell.qml`：`keyboardFocus: mode === "active" ? Exclusive : None`）。
送出一句之後到回答出來（工具模式中位數 6.4 秒，Wiki 題更久），使用者不能打字，也不能切去別的視窗做事（點外面會 dock，但要自己點）。
待命模式（design.md §4.7）已經有「收到 say 不自動打開、播 report／alert 動畫、叫回來才打字」的機制。

**提案**（選一個）：
- **A. 送出後自動待命**：送出 → Pod 飛到待命位置、釋放鍵盤；回答到了在角落播 report／alert（現有機制），Super + / 或點 Pod 叫回來讀。
  回答很快（< 0.5 秒，例如 Direct 的 answer）時不飛，直接顯示，避免閃一下。
  優點：完全沿用 §4.7，不用新的狀態。缺點：每次問都會看到 Pod 飛來飛去。
- **B. 留在原地，但鍵盤改成 OnDemand**：對話框不動，鍵盤焦點還給原本的視窗；回答到了只打字、不搶焦點，要按 Enter 時點一下對話框或按 Super + /。
  優點：畫面不變。缺點：「點一下才能按 Enter」不明顯，要加提示（例如「▸ 按 Super + / 繼續」）。
- **C. 只在等待超過 N 秒時才 A**（例如 1.5 秒還沒回答就飛去待命）。快的問題體驗不變，慢的（模型、工具模式）不擋人。

**建議 C**（N = 1.5 秒）：大部分 recipe 0.1 秒內就回答，不該為它們改變；等模型的時候才是使用者想去做別的事的時候。
要驗證：測試實例上量「送出 → 飛走」與「回答到 → 角落動畫」的時序、截圖；Hyprland 上 OnDemand 與 None 的差別要實測。

---

## P3 工具 plugin 架構（支柱 3）

**現況**：工具模式的工具（search_recipes、tldr、run_readonly、search_wiki…）寫死在 `daemon/src/pod_assistant/tools.py`；
沒有 web search、截圖、錄影、圖表；沒有 opt-in 或可見指示的機制。

**提案**：
- 位置：`plugins/<name>/plugin.toml`（repo 內建的）與 `private_data/plugins/<name>/`（使用者自己的），結構與 recipe 的 public／private 一致
- `plugin.toml` 宣告：
  - `capabilities = ["network", "record-screen", "record-audio", "window"]`——宣告了 network 或 record-* 的 plugin **預設停用**，
    使用者在 `private_data/config.toml` 的 `[plugins] enabled = [...]` 列出才啟用（opt-in）
  - `tools = [...]`：給工具模式的函式（名稱、說明、JSON schema 參數、執行的程式 argv），和現在 tools.py 的格式相同
  - 可選的 `recipes/`：plugin 附帶的 recipe（例如截圖 plugin 附「截一塊區域」）
  - 可選的 `ui = "Window.qml"`：要開新視窗呈現結果（圖表、圖片）時，UI 以 Loader 載入
- 執行：plugin 的工具一律是子行程（argv、不經 shell），走 executor 的逾時與輸出上限；寫入或連網的工具結果仍是「資料不是指令」
- 可見指示：網路 plugin 執行中，Pod 的眼燈旁顯示一個小圖示（UI 狀態，不是新的動畫片段）；錄影 plugin 錄製期間螢幕角落持續顯示紅點，
  不能被 plugin 自己關掉（UI 控制，不是 plugin 控制）
- 協定：新增 `{"type":"indicator","kind":"network|record","on":true}`（daemon → UI）。這是協定變更
- 第一批：`web-search`（network，opt-in；SearXNG 或 DuckDuckGo HTML，結果當資料給模型）、`screenshot`（grim＋slurp，不連網，預設啟用）、
  `screen-record`（wf-recorder，record-screen，opt-in）、`chart`（把數字畫成 PNG 開新視窗，window）

**建議**：先只做 plugin 載入與 opt-in（不含 UI 視窗、不含錄影），用 `screenshot` 當第一個 plugin 驗證架構，`web-search` 第二個（同時驗證指示圖示）。

**已實作（2026-12-07，預設啟用）**：載入、停用設定、indicator 協定與 UI、web-search plugin（design.md §4.9）。和提案不同：
第一個 plugin 改成 web-search（同時驗證工具、連網與指示）；screenshot 要接 router 語料，留到下一步。

---

## P4 完整對話 log 另開視窗（支柱 8）

**現況**：這次叫出以來的對話只在 daemon 記憶體（`conversation.py`），UI 只顯示目前這一輪；backlog 鍵還沒做（CLAUDE.md 6）。

**提案**：
- 協定新增 `{"type":"history"}`（UI → daemon）與 `{"type":"history","turns":[{"query":…,"segments":[…],"kind":…}]}`（daemon → UI）。協定變更
- UI：按 `Ctrl+L`（active 時）或 IPC `pod log` 開一個 Quickshell `FloatingWindow`，可捲動、可選取複製；遊戲式對話框不變
- 範圍：只有這次叫出以來（和模型看到的一樣），Esc 退場後就清掉，不寫磁碟（維持 §4.7 的隱私決定）。要跨次的歷史另外討論（routing.jsonl 只有句子）

**建議**：照上面做；快捷鍵用 `Ctrl+L` 或 `Tab`（遊戲裡 backlog 常用的鍵），由使用者選。

**已實作（2026-12-07）**：Ctrl+L（2026-12-08 #314 使用者改成 Ctrl+H：「更直覺聯想到 history」）、浮動長方形面板（design.md §4.7「對話紀錄面板」）。和提案不同的地方：紀錄由 UI 記，不加協定訊息。

---

## P5 外觀可替換（支柱 2）

**現況**：`ui/PodModel3D.qml` 直接載入 `ui/pod3d/`（Pod 042），片段表寫在產生的 QML 裡。

**提案**：`ui/skins/<name>/`，每個 skin 有 `Model.qml`（根節點、眼燈綁定）與 `clips.json`（idle／thinking／working／report／alert／enter／exit／confirm 八段，長度與循環起點）；
`POD_SKIN` 環境變數或 `private_data/config.toml` 選擇，預設 `pod042`。缺的片段退回 idle；完全載入失敗退回 2D 佔位圖（現有機制）。
`tools/ui/gen_pod_qml.sh` 改成產生到 `ui/skins/pod042/`。

**建議**：照做；需要使用者決定的是目錄名稱與「片段缺少時的退回規則」。

---

## P6 地堡（遠端 AI，opt-in）（支柱 1、7）

**現況**：逐層升級停在本地 4B；設計提過「向地堡請求支援」、送出前預覽遮蔽後的內容，但沒有實作。

**提案**：
- 設定：`private_data/config.toml` 的 `[bunker] provider = "anthropic" | "openai" | "openai-compatible"`、`model`、`base_url`；API key 從 `pass` 或 Secret Service 讀（不進設定檔）。沒有設定就沒有這一層
- 觸發：只由使用者觸發——本地模型回答後的選項多一個「▸ 請求地堡支援」（只在有設定時出現）；不自動升級
- 預覽：送出前顯示要送的內容（這一句、遮蔽後的情境與工具結果），遮蔽 home 路徑、主機名稱、SSID、IP、MAC、email、token 形狀的字串；▸ 送出 ▸ 取消
- 回答一樣經過 vet 與確認；`routing.jsonl` 記一行「送出到地堡」（不記內容）

**建議**：先做 openai-compatible 一種（涵蓋大部分服務），預覽與遮蔽先於任何網路呼叫實作並測試。

**已實作（2026-12-07，未經實際的遠端服務測試）**：OpenAI 相容一種、預覽在可以編輯的浮動面板裡（使用者的要求）、遮蔽有測試；
用本機 llama-swap 當端點跑過整條路徑。設定與細節見 design.md §4.10。

---

## P7 Direct 但必填的文字 slot 沒填到（loop 待辦 14b）

**現況**：「有沒有裝 cowsay」階段一 Direct 到 pacman-installed-check，但規則不抽 string slot，於是先問「要查哪個套件或指令？」（兩輪）。
schema/recipe.md §12 量過「Direct 但 slot 沒填到時交給模型」，當時不採用。

**提案**：只對 **string** slot、只在 Direct 時，交給判斷模型做「只抽 slot」（不重新選 recipe），值必須逐字出現在句子裡（現有檢查），用了模型的值就一定要確認（現有規則）。
預期多 0.3 秒、少一輪問答。要用 eval 的 slot 欄位重量。

**量測（2026-12-07，loop #30，`pod-dev eval route --judge` 的「只抽 slot」段落，不改行為）**：評估資料裡 Direct 但必填 slot 沒填到的有 4 句：
r032「有沒有裝 docker」模型抽到 `package=docker`、通過逐字檢查 → 少問一次；r006「csie 的網路一直斷」（enum `ssid`）模型沒抽；r002 的檔案在評估環境不存在（丟掉）；
r005 本來就沒有值。所以只對 string slot 做，評估資料裡只影響 1 句（約 +0.3 秒換少一輪）。樣本太少，要用真實的 routing.jsonl 看「Direct 後馬上被問 string slot」有多常見再決定。

**建議**：先不做；累積一陣子真實紀錄後，loop 可以用 routing.jsonl 數「Direct 之後 AwaitingSlot 是 string」的次數。

---

## P8 FTS 的絕對門檻會隨語料漂移（loop #29、#31 的量測）

**現況**：FTS 路用 bm25 的絕對分數判 Direct（`T_abs = 30`，schema/recipe.md §12）。bm25 含 IDF，**每加一份 recipe，所有句子的分數都會動**。
#29 加了一份含「wifi／網路」的 recipe，r006 的 wifi-diagnose 從 30.3 掉到 29.6、掉出 Direct。

**量測**（2026-12-07，`pod-dev eval route --judge`，60 句）：第一名的 FTS 分數落在 25–36 的有 11 句，其中 Direct 正確、但離 30 不到 1 的有 r006（30.3）、r040（31.0）；
cosine 落在 0.79–0.86（門檻 0.825）的有 14 句。也就是說目前代價 7 的結果，有好幾句是「剛好過」。

**提案**（選一個；都要重掃門檻 `pod-dev eval route --judge --grid`，並由使用者確認新的門檻）：
- A. FTS 改用相對分數：第一名 ÷ 這句話對自己的 bm25（或 ÷ 第二名，已經有 `R=2` 的領先比）——不受語料大小影響
- B. 保留絕對分數，但每次加 recipe 都跑 eval，代價變高就調例句（目前 loop 就是這樣做的，#29 證明會擋到新 recipe）
- C. 只靠語意路判 Direct，FTS 只用來召回與佐證

**建議 A**；先做成 `--fusion` 的另一個選項量測，不改預設。

**補量（2026-12-07，loop #32，暫時改預設值逐一跑 eval、跑完還原）**：hybrid 模式下 `T_abs` 從 24 到 36 代價都是 7——**真正敏感的是 `fused_t_min`**（FTS 的 NoMatch 門檻，也是 30）：

| fused_t_min | 22 | 25 | 27 | 28 | 29 | 30（現在） | 31 | 32 | 34 |
|---|---|---|---|---|---|---|---|---|---|
| 代價 | 10 | 10 | 7 | 7 | 7 | 7 | 9 | 9 | 9 |

現在的 30 在最低點平台（27–30）的**上緣**，分數往下漂一點（#29 的 r006 30.3 → 29.6）就掉出去。
**最小的改動（D）**：`fused_t_min` 改成平台中間的 28.5，不改演算法；之後每次加 recipe 仍要跑 eval。這是門檻變更，等使用者確認。
