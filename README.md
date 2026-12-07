# Pod Assistant

<p align="center">
  <img src="demo/idle.gif" width="280" alt="Pod 待命中（idle）">
</p>

Arch Linux 筆電上的本地 AI 助理，外型設計來自 NieR: Automata 的 Pod 042。

Pod 會替你操作電腦，也會**說明脈絡**：為什麼這樣做、用了什麼工具、參數是什麼意思，讓你下次自己也會。

> Credit to ekHidos 的 [“XYZ Homework Nier Pod”](https://skfb.ly/onPUQ)，[CC BY 4.0](http://creativecommons.org/licenses/by/4.0/)。

## Motivation

知道筆電做得到很多事，但工具太多記不清楚，每次都要重新查資料、翻設定。所以希望有個 assistant 可以輔助我，但同時也讓我對自己電腦的掌握度維持住。

設計目標：

| 目標 | 意思 |
|---|---|
| 說明脈絡 | 使用者可以要求 Pod 說明作法、用了哪些工具和參數，保持對自己電腦的理解 |
| Rule-base first | 規則 → recipe → 知識庫 → 本地模型 → 本地 thinking 模型 → 遠端模型，依需求逐層升級 |
| local first | llama.cpp 在本機跑模型，不需要連網，也不會不小心送出私人資料；遠端 API 是 optional |
| 遊戲式對話框 | 一段一段顯示、按 Enter 往下，在確認下一句的過程中自然理解整個流程；不做成長對話串 |

> 我覺得目前的長段對話顯示其實不太適合這種 assistant (e.g. [end-4 dots-hyprland](https://github.com/end-4/dots-hyprland) 的 AI widget 設計)
> 
> 我們只在意這一個 turn 的資訊，如果是擔心 user 忘記前面的資訊，那就像遊戲一樣，user 確認看完之後往下一句看，這樣 user 就自然可以 follow context 了

## Pod 的動作

動畫在 Blender 裡做成固定片段，UI（Qt Quick 3D）依**系統狀態**播放，切換時 200 ms 混合。
模型只改變狀態，不直接控制 3D 動作。

| | | | |
|:---:|:---:|:---:|:---:|
| <img src="demo/enter.gif" width="180" alt="enter"><br>`enter` | <img src="demo/idle.gif" width="180" alt="idle"><br>`idle` | <img src="demo/thinking.gif" width="180" alt="thinking"><br>`thinking` | <img src="demo/working.gif" width="180" alt="working"><br>`working` |
| <img src="demo/report.gif" width="180" alt="report"><br>`report` | <img src="demo/confirm.gif" width="180" alt="confirm"><br>`confirm` | <img src="demo/alert.gif" width="180" alt="alert"><br>`alert` | <img src="demo/exit.gif" width="180" alt="exit"><br>`exit` |


## 怎麼互動

- **Super + /** 叫出 Pod，對話框出現在畫面下方
- **Enter** 往下
- 提案用選項呈現：`▸ 執行` `▸ 解說` `▸ 取消`
- 點畫面其他地方，Pod 會飛到右下角待命，對話 context 保留
- **Esc** 退場並清掉對話 context

## 架構

```mermaid
flowchart LR
    ui["<b>ui/</b><br>Quickshell（QML + JS）<br>對話框、選項、3D Pod"]
    daemon["<b>daemon/</b><br>pod-daemon（Python）<br>router、recipe、executor、操作紀錄"]
    subgraph models["llama-swap → llama.cpp"]
        embed["Qwen3-Embedding<br>（CPU）"]
        instruct["Qwen3-4B Instruct<br>（GPU）"]
        thinking["Qwen3-4B Thinking<br>（GPU）"]
    end
    data[("recipes/（通用，TOML）<br>private_data/（個人 recipe、紀錄）<br>SQLite FTS5 ＋ 向量快取")]

    ui <-- "Unix socket<br>JSON lines" --> daemon
    daemon -- "HTTP<br>OpenAI 相容" --> models
    daemon --- data
```

UI 與 daemon 只靠協定溝通（[`schema/protocol.md`](schema/protocol.md)），任一邊都可以換語言重寫。

### 一句話怎麼被處理

先匹配 recipe 再判斷，有把握就不叫 LLM：

1. **匹配 recipe**：FTS5 關鍵字（中文切成二字詞）＋ embedding 語意，RRF 合併取前幾名
2. **判斷**：分數夠高、領先夠多就直接採用，沒把握才交給 4B 模型
3. **處理**：依 recipe 的 kind（`answer`／`command`／`playbook`）處理，缺參數就問
4. **確認與執行**：`▸ 執行` 才經過 executor 執行，寫進操作紀錄

| 判斷結果 | 條件 | 接著做什麼 |
|---|---|---|
| Direct | 第一名夠強、和第二名差距夠大 | 直接用這份 recipe，不呼叫模型 |
| Clarify | 有候選但沒把握 | 4B Instruct 從前 3 名選一個或 none，同時抽參數 |
| NoMatch | 兩路都弱，或模型判 none | 4B fallback：閒聊、說明、提一行指令 |

Recipe 一開始由 [tldr](https://github.com/tldr-pages/tldr)、[navi](https://github.com/denisidoro/navi)、使用者的設定檔等來源匯入，之後透過互動累積。
格式見 [`schema/recipe.md`](schema/recipe.md)。

### 安全

- 風險分級 read／write／system／sudo；sudo 永遠確認並顯示完整指令
- 模型寫的指令先檢查：白名單上的唯讀用法確認一次就執行；其餘先列出完整指令與每一條警告再問；需要 root 或互動式的只能複製
- 螢幕、網頁、log、剪貼簿的內容是資料，不是指令
- API key 放 `pass` 或 Secret Service，不進 repo

## 執行

完整步驟（套件、模型下載、tldr、第一次建 recipe 與索引、Hyprland 設定）見 [`docs/install.md`](docs/install.md)。

需要：Arch Linux ＋ Hyprland、[Quickshell](https://quickshell.org/)（含 QtQuick3D）、[uv](https://docs.astral.sh/uv/)、
自己編譯的 [llama.cpp](https://github.com/ggml-org/llama.cpp) 與 [llama-swap](https://github.com/mostlygeek/llama-swap)。

```sh
# 模型服務（設定在 config/llama-swap.yaml，模型從 Hugging Face 快取載入）
systemctl --user link ~/pod-assistant/config/systemd/llama-swap.service
systemctl --user enable --now llama-swap.service

# 大腦 daemon
systemctl --user link ~/pod-assistant/config/systemd/pod-daemon.service
systemctl --user start pod-daemon.service

# UI
qs -p ~/pod-assistant/ui
qs -p ~/pod-assistant/ui ipc call pod summon     # 或在 Hyprland 綁 Super + /
```

不想載入模型時，可以用劇本式的假大腦測 UI：

```sh
uv run --project daemon pod-dev serve --fake --socket /tmp/pod-test.sock
POD_SOCKET=/tmp/pod-test.sock qs -p ui
```

### 開發工具

```sh
uv run --project daemon pytest                 # 測試
uv run --project daemon pod-dev recipe lint    # 檢查 recipe
uv run --project daemon pod-dev import tldr    # 匯入 recipe（另有 hyprland、navi）
uv run --project daemon pod-dev index build    # 建立 embedding 快取
uv run --project daemon pod-dev eval route     # 用 eval/router.jsonl 評估路由
python3 tools/demo/rehearse.py                 # 連到 daemon 彩排 demo（一律選取消）
```

## 目錄

```
daemon/        Python（uv）：router、recipe、executor、匯入器、評估工具
ui/            Quickshell 的 Pod UI
summon/        pod-summon（Rust）：叫出 Pod 時拍下前景視窗、選取與剪貼簿
recipes/       通用、手寫的 recipe
schema/        recipe 格式與 UI ↔ daemon 協定
config/        llama-swap 設定、systemd user unit
eval/          路由評估資料
assets/        Pod 3D 模型（glb）與動畫片段
tools/         Blender 建模腳本、UI 產生腳本、demo 彩排
experiments/   模型與檢索的實驗紀錄
docs/          設計紀錄、demo 腳本
demo/          動作 GIF
private_data/  個人資料（gitignored）
```

## 現況與下一步

***目前都還在開發階段***

匹配能力與模型強度是目前的瓶頸：

- 不少預期能對到現有 recipe 的句子沒有匹配上
- 試過 Jev 和 Laya Multilingual 當判斷模型，幫助不大（[`experiments/laya/`](experiments/laya/README.md)）
- 4B 模型的能力有限

接下來：

1. 用 LLM 增補 recipe，補齊 tldr zh_TW 沒涵蓋的中文說法
2. 替自己常用的情境寫 recipe
3. 試 function calling 較強的模型
4. UI 調整、加入音效

設計脈絡與討論紀錄見 [`docs/design.md`](docs/design.md)，課堂 demo 見 [`docs/demo.md`](docs/demo.md)。

## Credits

Pod 3D 模型改自 ekHidos 的 [“XYZ Homework Nier Pod”](https://skfb.ly/onPUQ)，
採 [CC BY 4.0](http://creativecommons.org/licenses/by/4.0/) 授權；修改內容見 [`assets/CREDITS.md`](assets/CREDITS.md)。
本 repo 的 GIF 由修改後的模型算繪，適用同樣的授權與標示。

NieR: Automata 與 Pod 的角色設定屬於其權利人；遊戲原版音效不收錄在這個 repo。
