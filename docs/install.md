# 安裝

依開發機（Arch Linux ＋ Hyprland、RTX 4060 筆電）的實際設定整理（2026-12-07）。**還沒有在全新的機器上照著做過一次**，
遇到不一樣的地方請開 issue。

## 1. 路徑的假設

設定檔目前假設以下位置；放在別處時要改對應的檔案：

| 東西 | 位置 | 寫在哪裡 |
|---|---|---|
| 這個 repo | `~/pod-assistant` | `config/systemd/*.service`（`%h/pod-assistant`） |
| llama.cpp | `~/llama.cpp/build/bin/llama-server` | `config/llama-swap.yaml` 的 `macros.llama-server` |
| llama-swap | `~/llama-swap/build/llama-swap-linux-amd64` | `config/systemd/llama-swap.service` |

## 2. 套件

```sh
sudo pacman -S --needed quickshell qt6-quick3d qt6-quicktimeline uv bubblewrap wl-clipboard tlrc arch-wiki-lite opencc
# 選用：navi（匯入 cheatsheet）、grimblast（截圖的快捷鍵 recipe）
```

- `qt6-quick3d`、`qt6-quicktimeline`：3D 的 Pod 與動畫混合；缺的時候 UI 退回 2D 佔位圖
- `bubblewrap`：工具模式的唯讀沙箱；沒有時，白名單以外的唯讀指令一律不執行
- `tlrc`：tldr 的離線頁面（匯入 recipe、工具模式的 tldr 都讀 `~/.cache/tlrc/`）
- `arch-wiki-lite`：離線 Arch Wiki（工具模式的 search_wiki）

llama.cpp 與 llama-swap 自己編譯（CUDA 版請照 llama.cpp 的說明加 `-DGGML_CUDA=ON`）。沒有 NVIDIA 顯示卡時，
把 `config/llama-swap.yaml` 裡 4B 模型的 `-ngl 99` 改成 `-ngl 0`（CPU 上約 14 token/s，回答會慢很多）。

## 3. 模型

llama-swap 以 `--offline` 從 Hugging Face 快取載入，所以要先下載一次（每個指令等模型載入完成後 Ctrl+C）：

```sh
~/llama.cpp/build/bin/llama-server -hf Qwen/Qwen3-Embedding-0.6B-GGUF:Q8_0          # 約 0.6 GB，CPU
~/llama.cpp/build/bin/llama-server -hf unsloth/Qwen3-4B-Instruct-2507-GGUF:Q4_K_M   # 約 2.5 GB
~/llama.cpp/build/bin/llama-server -hf unsloth/Qwen3-4B-Thinking-2507-GGUF:Q4_K_M   # 選用
```

`config/llama-swap.yaml` 裡其他模型（Hermes、Qwen3.5）只是實驗用，沒下載也不影響 daemon。

## 4. tldr 頁面

```toml
# ~/.config/tlrc/config.toml：繁中優先、英文補齊
[cache]
languages = ["zh_TW", "zh", "en"]
```

```sh
tldr --update
```

## 5. 服務

```sh
systemctl --user link ~/pod-assistant/config/systemd/llama-swap.service
systemctl --user enable --now llama-swap.service
curl -s 127.0.0.1:8080/v1/models     # 列出模型就是好了
```

## 6. recipe 與索引（第一次要建，之後重跑會覆蓋）

```sh
cd ~/pod-assistant
uv run --project daemon pod-dev import hyprland   # 你的 hyprland.lua 快捷鍵 → private_data/recipes/hyprland/
uv run --project daemon pod-dev import tldr       # 只取 PATH 上有的指令
uv run --project daemon pod-dev import navi       # 選用
uv run --project daemon pod-dev index build       # embedding 快取；CPU 上約 16 分鐘（8800 份 recipe）
uv run --project daemon pod-dev wiki build        # 選用；CPU 上約 6 小時，見下方
```

`wiki build` 在 CPU 上很慢：可以在獨顯上另開一個 embedding server（模型和 llama-swap 的相同），算完再關掉：

```sh
~/llama.cpp/build/bin/llama-server -hf Qwen/Qwen3-Embedding-0.6B-GGUF:Q8_0 --embedding --pooling last --offline -ngl 99 --port 8093 &
uv run --project daemon pod-dev wiki build --url http://127.0.0.1:8093/v1
kill %1
```

plugin（`plugins/`）預設全部啟用；`web-search` 會連到 DuckDuckGo，執行時 Pod 旁邊顯示「⇅ 連網中」。
關掉或改用自己的 SearXNG 見 design.md §4.9（`private_data/config.toml`）。`weather`（wttr.in）沒說地點時會問；要有預設城市就在
`private_data/config.toml` 加 `[weather]` 段落與 `city = "新竹"`。

遠端 AI（地堡）預設沒有；要用時在 `private_data/config.toml` 加 `[bunker]`（OpenAI 相容 API，key 從 `pass` 或 `secret-tool` 取），見 design.md §4.10。

個人資料（匯入的 recipe、索引、操作紀錄）都在 `private_data/`（gitignored）；`POD_PRIVATE_DATA` 可以改位置。

## 7. daemon 與 UI

```sh
cargo install --path ~/pod-assistant/summon   # pod-summon：叫出 Pod 時拍下情境（裝到 ~/.cargo/bin）
```

```sh
systemctl --user link ~/pod-assistant/config/systemd/pod-daemon.service
```

在 `~/.config/hypr/hyprland.lua` 的啟動段落與快捷鍵（Lua 設定的寫法；舊的 `hyprland.conf` 要換成 `exec-once`／`bind`）：

```lua
-- 路徑寫絕對路徑（/home/<你>/pod-assistant），開發機的設定就是這樣寫的
hl.exec_cmd("systemctl --user start pod-daemon.service")
hl.exec_cmd("env -u QT_IM_MODULE qs -p /home/<你>/pod-assistant/ui")
hl.bind(mainMod .. " + slash", hl.dsp.exec_cmd("qs -p /home/<你>/pod-assistant/ui ipc call pod summon"))
```

daemon 要在 Hyprland 匯出 `WAYLAND_DISPLAY`、`HYPRLAND_INSTANCE_SIGNATURE` 之後才啟動（快捷鍵的 recipe 要用 hyprctl），
所以由 Hyprland 的啟動段落 start，不 enable。`env -u QT_IM_MODULE`：開發機上 fcitx5 的 Qt 輸入法模組會影響 Quickshell 的輸入列。

### 自動跟上（選用）

裝了新的程式、改了 hyprland.lua 之後，Pod 要重新匯入才會知道。`pod-dev refresh` 只重跑有變的部分；讓它每天自己跑：

```sh
systemctl --user link ~/pod-assistant/config/systemd/pod-refresh.service ~/pod-assistant/config/systemd/pod-refresh.timer
systemctl --user enable --now pod-refresh.timer
```

## 8. 確認

```sh
systemctl --user status pod-daemon.service
qs -p ~/pod-assistant/ui ipc call pod summon      # 或 Super + /
```

問「怎麼截圖」應該直接回答你的截圖快捷鍵（來自 hyprland 匯入）；問「跟我說一個笑話」會由本地模型回答。
換外觀：`POD_SKIN=<名稱>`（`ui/skins/` 底下的目錄，預設 `pod042`；怎麼做一個見 `ui/skins/README.md`），加在啟動 UI 的那一行 `env` 後面。

只想看 UI、不載入模型：

```sh
uv run --project daemon pod-dev serve --fake --socket /tmp/pod-test.sock
POD_SOCKET=/tmp/pod-test.sock qs -p ui
```
