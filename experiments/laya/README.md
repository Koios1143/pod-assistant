# 實驗：Laya multilingual 能不能當 router 的階段二

日期 2026-10-20。這是一次性的實驗（Prototype），沒有改 daemon、服務或 `private_data/`。

## 結論

**不採用。** 不管是取代 4B 判斷、和它互補，還是取代階段一的 Direct／NoMatch，Laya 在評估資料上都沒有比現在的代價 18 好：

- 交給它的位置和 4B 判斷一樣（只處理階段一的 Clarify）時，最好的變體代價 22，留一交叉驗證（LOO）是 24。
- 讓它決定每一句時，LOO 最好是 35。
- 當作 4B 判斷的否決器時，在同一組資料上掃門檻可以打平 18，但 LOO 是 25。

原因有兩個，都量得到：

1. **在現在的位置上沒有進步空間。** 階段一只把 8 句交給階段二，4B 判斷 8 句全對。代價 18 全部來自 9 句「預期有 recipe、階段一卻判 NoMatch」的句子，這 9 句根本沒有交給階段二。
2. **Laya 的信心分不出「有對的候選」和「沒有對的候選」。** AUC 在 0.12 到 0.64 之間，大多在 0.5 附近，0.5 等於沒有分辨力（`out/separation.txt`）。候選裡有接近但不對的選項時，它會很有把握地選錯（「png 轉 svg 怎麼做」只給「SVG 轉 PNG」和「都不是」時，它以 0.89 選 SVG 轉 PNG）。Pod 的痛點正是過度選擇，而 Laya 在這點比 4B 更糟。

它做得好的地方：選項是乾淨的中文、彼此差很多時，方向、「如何／怎麼」、否定、閒聊都對（手寫探針 10/17，錯的 7 題全是下面兩類）。
做不好的有兩類。一是「太＋形容詞」：「音量太小了」會選「調小音量」，4 題全錯，和上游 zh-CN 測試的發現一樣。二是只給相近選項時不會選「都不是」，3 題全錯。

## 模型頁面怎麼說 zh_TW

使用者提到「HF 頁面／GitHub 有 zh_TW 的用法與分數」。我讀了模型卡、receptron/laya 和 NandhaKishorM/laya 的 README，三者**都沒有 zh_TW 的用法說明**。模型卡只在 metadata 的 `language` 列了 `zh`。分數在 NandhaKishorM/laya 的 `BENCHMARKS.md`（main 分支）：

- MASSIVE 20 選 1 意圖分類（隨機 0.05）每語言表：「`zh-TW` | 0.460 | 0.610 | +0.150 | 0.434 | 0.266」（english 準確率／multilingual 準確率／差／兩者 ECE）。
- 社群評估 「Community evaluation: zh-CN / zh-TW (external, 2026-09-25)」：「multilingual | 0.650 / 0.219 | 0.610 / 0.266」（zh-CN、zh-TW 的 acc／ECE）。同段也寫了 「zh-CN to native zh-TW parallel-utterance flip rate 12.8%」 與 「option-order flip rate 28% (CS) / 10.6% (voice)」。
- 溫度重新擬合：「The `noul:2` raw fit (10.2) exceeds `TEMP_MAX`: Chinese binary-judgment over-confidence outruns the shipped clamp's correction range」。

模型卡的 Limits 也有直接相關的話：

- 「**Ships uncalibrated.** … It is systematically over-confident (mean confidence 0.75–0.83 against much lower accuracy).」
- 「**Near chance on typed-decisions zero-shot** … Fine-tune for a specific workflow; that is where the capability comes from.」
- 「**`noul` can under-report "true" here.** On a clearly positive input, one measurement put `P(true)` at about 0.5」

中文的社群測試都是簡體：飛書情境 64 題，Laya 20/64，Jev 64/64；短指令 18 題，choice 最好 14/18，並記錄「太慢了」被判成 `slower`。

## 設定

- 檢查點：`convaiinnovations/laya-multilingual`，snapshot `1720e3e`。`model.safetensors` 的 sha256 是 `9d628fd9…`，和上游短指令測試記錄的 `convaiinnovations/laya` `multilingual/` 是同一份權重。
- **npm 的 `@receptron/laya` 拿不到這份權重。** `receptron/laya-onnx` 的 `base_model` 是英文版 `convaiinnovations/laya`，而且沒有 `multilingual` 子目錄（Hub API 回 `multilingual does not exist on "main"`）。要用 Node，得自己用 `export/export_onnx.py` 匯出 mmBERT 版本。結論是否定的，所以我沒有做這一步。
- 這次改用上游的 Python 套件 `laya 0.4.12`（torch 2.14.1，`device="cpu"`，`CUDA_VISIBLE_DEVICES=` 不碰 dGPU），venv 在 `experiments/laya/.venv`，不進 git。
- 階段一與 4B 判斷：`stage1_dump.py` 用 daemon 的 `route_eval`／`router`（hybrid、預設門檻），讀 `judge-cache.json` 但不寫入，60 句全部命中快取。重算的代價是只有階段一 26、加上 4B 判斷 18，和 `pod-dev eval route --judge` 一致。
- 候選：hybrid RRF 排序的前 5 名（4B 判斷用前 3 名）。每份候選的標籤是 title，說明是 summary 加最多兩句例句。state 是 `{"query": 句子, "context": 情境}`。

變體（每種都有中文、英文兩種指示，k = 3 或 5）：

| 代號 | 問法 |
|---|---|
| A | `choice`：前 k 名加上「都不是」 |
| B | `choice`：只有前 k 名，最高機率低於門檻就 NoMatch |
| N／M | 同 A／B，但選項用中性的鍵（A–E、X），title 放進說明（模型卡建議的檢查方式） |
| C | 每個候選一題 `noul`：「使用者要的是：title（說明）」，取最大 P(true)，低於門檻就 NoMatch |
| P | 同 C，只有 title |
| V | 互補：4B 判斷選，Laya 對那一份的 `noul` P(true) 要達到門檻，否則 NoMatch（Clarify 的句子仍由 4B 單獨決定） |
| ± | 三段門檻：高於 hi 就 Direct，低於 lo 就 NoMatch，中間是 Clarify |

放的位置有三種：(i) 只處理階段一的 Clarify，和現在的 4B 判斷一樣；(iii) 處理 Clarify 和 NoMatch，保留階段一的 Direct；(ii) 每一句都由它決定。

## 數字

代價函數和分類都直接 import `route_eval`。60 句裡 22 句有正解（11 句命中＋11 句 accept 的 tldr），38 句的正解是 NoMatch。門檻在這 60 句上掃，是樣本內的結果，所以另外列 LOO：每一句的門檻由其餘 59 句決定。「選錯」是 38 句 NoMatch 句裡被 Direct 到某份 recipe 的數目。全部判 NoMatch 的代價是 44。

| 作法 | 位置 | 門檻 | 代價 | LOO | Direct 對／錯 | NoMatch 錯 | 選錯 |
|---|---|---|---:|---:|---|---:|---:|
| 只有階段一 | | 預設 | 26 | | 7／0 | 9 | 0 |
| **階段一＋4B 判斷（k=3）** | i | 預設 | **18** | | 13／0 | 9 | 0 |
| 4B 判斷處理每一句 | ii | | 58 | | 17／18 | 2 | 15 |
| C5_en | i | 0.85 | 22 | 24 | 11／0 | 11 | 0 |
| B5_zh | i | 0.75 | 25 | 25 | 10／1 | 11 | 0 |
| A3_zh | i | 0.7 | 23 | 26 | 11／1 | 10 | 0 |
| A5_zh | i | 0.65 | 28 | 31 | 10／2 | 11 | 1 |
| V3_zh（互補） | iii | 0.55 | 18 | 25 | 15／2 | 6 | 1 |
| C5_zh | iii | 0.9 | 25 | 25 | 10／1 | 11 | 0 |
| C5_zh | ii | 0.85 | 33 | 35 | 6／1 | 15 | 0 |
| A5_en | ii | 0.95 | 43 | 46 | 4／3 | 17 | 2 |
| A5_zh | ii | 0.85 | 53 | 60 | 7／9 | 13 | 7 |

全部 100 組在 `out/score.txt`。

**過度選擇。** 每一句都交給模型、不設門檻時，38 句 NoMatch 句裡選了某份 recipe 的數目如下：

- 4B 判斷：15。
- A（有「都不是」）：中文 23–24，英文 15。
- N：25–34。
- B、M、C、P 沒有「都不是」，不設門檻時一定 38/38。

**挑選能力**（正解在候選裡的句子，`out/separation.txt`）：

- 前 3 名有正解的 19 句，4B 判斷選對 17 句；Laya 最好 14 句（B3_en、C3）。
- 前 5 名有正解的 20 句，Laya 最好 14 句（B5_zh、C5_zh）。
- 「選對時的信心」對「NoMatch 句的信心」的 AUC：A、B、C 是 0.41–0.64，N、M、P 是 0.12–0.39，低於 0.5 代表 NoMatch 句反而更有把握。

## 指定的句子

- **r004「png 轉 svg 怎麼做」**（正解 NoMatch）：4B 判 none，對。Laya 大多選 svg-to-png（A5_zh 0.41 對「都不是」0.28；B5_en 0.68）。只有 A5_en 選「都不是」（0.42）。在位置 (i) 靠門檻才變成 NoMatch。
- **r010「截圖存去哪了」**（accept：區域截圖）：所有作法都是 NoMatch，代價 2。B 變體會選區域截圖（0.8），但同一門檻下別的句子會錯更多。
- **r012「解壓縮這個」**（正解 NoMatch）：階段一 NoMatch。4B 若拿到會選 brotli，Laya A3_zh／B 也以 0.95 以上選 brotli。這是召回問題，Laya 救不了，反而更會選錯。
- **r046「怎麼把視窗移到另一個工作區」**：4B 對。Laya 不穩：A5 以 0.93 選對，A3 選「都不是」，B3 選 move-to-special-workspace，C 選 workspace-next。只多兩個候選，答案就整個翻掉。
- **r058「convert svg to png」**：英文句子，A／B 都沒選對（選 ksvgtopng5、pdftocairo 或「都不是」），C 以 0.84–0.89 選對。

和 4B 判斷相比的逐句變化：

- C5_en (i) 有 2 句變差：r008「WiFi 密碼是多少」、r028「清一下 pacman 的快取」，因為門檻壓掉了 4B 原本選對的。
- V3_zh (iii) 有 2 句變好：r042、r052，是 NoMatch 句被救回。也有 2 句變差：r051「復原剛剛那個」被選成 vim undo，代價 +3；r029 選成 steamos-update。

## 手寫探針（`sanity.py`，`out/sanity.txt`）

choice 用乾淨的中文選項，加上「都不是」：

- 對：「把 png 轉成 svg」與「svg 轉 png」方向都對（0.91／0.73）；「如何截圖」「怎麼截圖」都是 0.99；「要怎樣擷取螢幕畫面」0.80；「不要關機，幫我重新開機」1.00；「今天好累」「你好」選「都不是」（0.94／0.85）。
- 錯：「螢幕太亮了」選調亮、「螢幕太暗了」選調暗（0.96）、「音量太小了」選調小（0.98）、「聲音太吵了」選調大。
- 錯：把正確選項拿掉、只留相近的選項時，「png 轉 svg 怎麼做」以 0.89 選 SVG 轉 PNG，「音量調大」以 0.78 選調小音量。
- noul：「我連不上 WiFi／使用者要的是：WiFi 連線診斷」只有 0.37（模型卡說的 under-report），「png 轉 svg／SVG 轉 PNG」0.56。

## 延遲與記憶體（`bench.py`，`out/bench.json`）

CPU，torch 14 threads，60 句 × 5 輪，三種問法逐句交錯，先暖機 5 句。量的時候機器很忙（load average 7 到 17，另一個 session 開著 Blender），停不掉，所以三種問法交錯著量。

| 問法 | 中位數 | p90 | 最大 | 每輪中位數 | input tokens 中位數 |
|---|---:|---:|---:|---|---:|
| A5_zh（1 題 choice、6 個選項） | 266 ms | 317 ms | 436 ms | 245–284 ms | 216 |
| B3_zh（1 題 choice、3 個選項） | 185 ms | 231 ms | 525 ms | 173–194 ms | 141 |
| C5_zh（5 題 noul） | 426 ms | 538 ms | 618 ms | 369–438 ms | 384 |

- 載入：快取暖的時候 4.0 s（第一次含下載 647 MB 是 22.8 s）。RSS 載入前 510 MiB，載入後 2.69 GiB，也就是多了約 2.2 GiB。fp16 權重以 fp32 載入，322M 參數約 1.3 GB，其餘是 torch。
- 對照 4B 判斷（GPU，快取裡第一次呼叫的牆鐘時間）：中位數 293 ms，p90 529 ms。延遲上沒有優勢。
- 限制因素是推論出來的，沒有 profile：CPU 上 22 層 encoder 的矩陣運算，時間大致跟 token 數成正比（141 → 216 → 384 tokens，對應 185 → 266 → 426 ms），加上和 Blender 搶 CPU。模型卡寫的 32.8 ms 是 T4 GPU。
- 每一題都有回答（腳本裡有 assert）。

## 這些數字的限制

- 60 句，其中只有 22 句有正解。位置 (i) 實際只影響 8 句。一句 Direct 錯就是 3 分，所以 18 和 22 的差距只有一兩句。
- 但結論不靠這點小差距：在 4B 已經全對的位置上，Laya 只可能打平或更差。要降代價得處理階段一判 NoMatch 的句子，在那裡 Laya 的信心沒有分辨力（AUC 約 0.5），掃出來的門檻在 LOO 下都變差。
- 沒有做溫度校正，也沒有 fine-tune。上游說能力要靠 fine-tune 才有（typed-decisions zero-shot 接近隨機）。fine-tune 要自己標資料，不在這次範圍內。

## 如果還是要整合，代價是什麼

- **Python onnxruntime**：`laya` 套件本身就有 `backend="onnx"`，但 multilingual 沒有發布 ONNX 檔，要自己匯出。匯出需要 torch 環境，這次的 venv 是 5.4 GB；執行時只要 onnxruntime 和 tokenizers。daemon 要多常駐約 2 GB RSS，每句在 CPU 上多 0.2–0.4 s。
- **Node sidecar（`@receptron/laya`）**：一樣要自己匯出 mmBERT 版 ONNX（npm 套件只發布英文版）。另外多一個常駐程序和一條 socket 協定，記憶體約 2 GB。
- 比較值得做的方向是補召回：情境路 `match.context`，以及 curated recipe。4B 判斷在拿到的 8 句上已經全對，代價卡在召回。

## 檔案與重跑

| 檔案 | 作用 |
|---|---|
| `stage1_dump.py` | 階段一、4B 判斷（只讀快取）與前 5 名候選 → `out/stage1.json`（含 private_data 衍生內容，不進 git） |
| `laya_run.py` | 所有變體的機率 → `out/laya.json`（不進 git） |
| `score.py` | 用 `route_eval` 的代價函數評分、掃門檻、LOO、逐句變化 → `out/score.txt` |
| `probe_sep.py` | 挑選正確率與信心 AUC → `out/separation.txt` |
| `bench.py` | 延遲與 RSS → `out/bench.json` |
| `sanity.py` | 手寫 zh_TW 探針 → `out/sanity.txt` |

```sh
cd ~/pod-assistant-wt/laya
uv venv -p 3.12 experiments/laya/.venv && uv pip install -p experiments/laya/.venv/bin/python torch laya
POD_PRIVATE_DATA=$HOME/pod-assistant/private_data uv run --project daemon python experiments/laya/stage1_dump.py > experiments/laya/out/stage1.json
cd experiments/laya
CUDA_VISIBLE_DEVICES= .venv/bin/python -I laya_run.py out/stage1.json out/laya.json
cd ../.. && uv run --project daemon python experiments/laya/score.py experiments/laya/out/stage1.json experiments/laya/out/laya.json
```
