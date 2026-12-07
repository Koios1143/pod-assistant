# Demo 腳本（課堂展示）

四句話，各自獨立：每一句之間按 **Esc** 讓 Pod 退場，再用 **Super + /** 叫出來，從空白的輸入列開始。
Esc 會清掉 daemon 這次的對話與等待中的選項（design.md §4.7），所以前一句不會影響下一句。

## 事前準備

- `pod-daemon.service` 跑的是這個分支的程式（`systemctl --user restart pod-daemon.service`），UI 已啟動
- llama-swap 在跑（`curl -s 127.0.0.1:8080/running` 看得到 `qwen3-embedding`）。第一次用到 4B Instruct 時要載入 2–4 秒，
  建議展示前先隨便問一句閒聊暖機
- 第 2 步需要剪貼簿裡有一張 PNG：第 1 步選「執行」就會截一張（grimblast 的 `copysave` 會放進剪貼簿，也存到 `~/Pictures/screenshot/`）。
  不想真的截圖時，事先在瀏覽器的圖片上按右鍵「複製圖片」也可以
- 彩排：`python3 tools/demo/rehearse.py`（連到 daemon 的 socket，四句各送一次，選項一律選取消／了解，不會執行任何東西）

## 1. 「幫我截圖整個螢幕」

- 路由：Direct 到 `hyprland-bind/screenshot-screen`（hyprland 設定匯入的 answer recipe）
- Pod：「報告：「截取整個螢幕」的快捷鍵是 Super + Print。」「提案：要截取整個螢幕嗎？」▸ 執行 ▸ 解說 ▸ 取消
- 可以先選 ▸ 解說：完整指令、設定檔第幾行、註解。再選 ▸ 執行：Pod 收起前截圖（`--freeze`），圖存檔並放進剪貼簿
- 要講的點：Pod 沒有呼叫模型，是從使用者自己的 Hyprland 設定學到的；同時教了快捷鍵

## 2. 「幫我把這個轉成 jpg」

- 路由：Direct 到 `clipboard-image-to-jpg`（`recipes/convert/`，curated）。以前這句會 Direct 到 svg-to-png、要使用者給 SVG
- Pod 直接提案，顯示**完整的指令**（一行 shell，比較長，因為要先檢查剪貼簿、轉到暫存檔、成功才放回去）▸ 執行 ▸ 解說 ▸ 取消
- ▸ 解說 先說原理（「PNG 是無損壓縮……JPEG 是有損壓縮……透明的地方會鋪上白色……」），再逐一說明 `--list-types`、`-flatten`、`-quality`、`--type`
  （2026-12-07 使用者決定原理一律放進 ▸ 解說，design.md §4.5）
- ▸ 執行：「報告：已把剪貼簿的圖片轉成 JPEG 放回剪貼簿，可以直接貼上。」可以貼到聊天軟體或 GIMP 示範
- 剪貼簿裡沒有 PNG 時：「警告：執行失敗（exit 3）。」「報告：錯誤訊息的最後幾行：剪貼簿裡沒有 PNG 圖片：先截圖，或在圖片上按右鍵複製，再試一次。」
  剪貼簿不會被改掉。這時回到第 1 步選「執行」截一張，再問一次
- 注意：轉好的 JPEG 由 `wl-copy` 在背景提供；daemon 重啟（`systemctl --user restart pod-daemon.service`）會連它一起停掉，剪貼簿就空了

## 3. 「關閉獨顯的程式是什麼，語法怎麼做」

**2026-12-07 起有 curated recipe `gpu/dgpu-off`**（answer kind）：階段一 Clarify → 判斷選 `gpu/dgpu-off`（約 0.3 秒）→
「報告：關閉獨顯用 envycontrol：sudo envycontrol --switch integrated，重新開機後生效；改回來用 --switch hybrid。」
「警告：外接螢幕的接頭如果接在獨顯上（很多筆電的 HDMI 是），切到 integrated 之後外接螢幕就不能用。」（這台的 HDMI 就接在獨顯上）
「提案：要看目前的模式嗎？」▸ 執行（`envycontrol --query`，唯讀）▸ 解說 ▸ 取消。sudo 的切換 Pod 不代為執行。
「怎麼讓筆電只用內顯」「nvidia 顯卡要怎麼停用」直接 Direct。

以下是寫 recipe 之前的紀錄：

- 路由：階段一 NoMatch（FTS 第一名是 `hyprland-bind/window-close`，「關閉」撞到；語意第一名也是它，cosine 0.733）→ 4B Instruct fallback
- 這台有裝 `envycontrol`，tldr 也匯入了 6 份 envycontrol recipe，但它們的標題、例句都是英文（「Switch between different GPU modes」），
  中文的「獨顯」對不到；增補（§13）預設不套用
- 模型的回答三次都是 answer（沒有指令），內容不對：說「Hyprland 沒有關閉獨顯的指令」，建議 `nvidia-xconfig`、`/etc/X11/xorg.conf.d/`
  （X11 的作法，這台是 Wayland），從沒提到 envycontrol。▸ 解說 ▸ 了解
- 要讓這句可以展示，最直接的是寫一份 curated recipe（例如 answer kind：說明 `envycontrol -s integrated`／`hybrid`、要 sudo 並重新開機；
  sudo 的部分 Pod 只顯示不執行），或換一句已經有 recipe 的話

## 4. 「跟我說一個笑話」

- 路由：NoMatch → fallback 的 chat（閒聊一律交給模型，沒有固定台詞）
- Pod 會講一個兩段式的笑話（鋪陳＋笑點），4B 的笑點不一定好笑；有時最後加一句「要再來一個嗎？」
- 以前會反問「想聽冷的還是熱的？」，偶爾說「Pod 沒有即時資料庫，無法提供笑話」；提示改成「無害的短創作直接寫出來」之後，
  15 次全部有講（schema/recipe.md §12「創作類的閒聊」）

## 出狀況時

| 狀況 | 處理 |
|---|---|
| Pod 一直顯示思考、沒有回答 | 模型冷啟動要幾秒；超過 30 秒會改說「本地模型目前沒有回應」。`curl -s 127.0.0.1:8080/running` 看 llama-swap |
| 回答跟預期不同（路由選錯） | Esc 再問一次；或說「取消」。提案一律要按 ▸ 執行 才會做事，不會誤執行 |
| 選錯了 ▸ 執行 | 第 1 步只會多一張截圖；第 2 步只改剪貼簿（原本的 PNG 會被 JPEG 取代） |
| Pod 問了不相干的問題（例如「要轉哪個 SVG 檔？」） | 直接說下一句：明顯不是答案的句子會放下那個問題、當成新的要求；或說「取消」 |
| UI 沒反應 | `qs -p ui ipc call pod summon`；daemon：`systemctl --user status pod-daemon.service` |

## 彩排紀錄（2026-10-20，`tools/demo/rehearse.py --explain`）

在 worktree 的 daemon（`pod-dev serve`，private_data 的副本）上跑；選項都選 ▸ 解說 一次，再選取消／了解。

```
[1] 使用者：幫我截圖整個螢幕
  報告：「截取整個螢幕」的快捷鍵是 Super + Print。
  提案：要截取整個螢幕嗎？
  ▸ 執行  ▸ 解說  ▸ 取消
  → 選 ▸ 解說
  報告：完整指令：hyprctl dispatch 'hl.dsp.exec_cmd("grimblast --freeze copysave screen /home/koios/Pictures/screenshot/screenshot-$(date +%Y%m%d-%H%M%S).png")'
  報告：這個快捷鍵寫在 ~/.config/hypr/hyprland.lua 第 513 行。
      設定檔裡的註解：Screenshot whole screen, copy and save
  報告：參考：file:~/.config/hypr/hyprland.lua:513
  提案：是否執行？
  ▸ 執行  ▸ 取消
  → 選 ▸ 取消
  報告：已取消。

[2] 使用者：幫我把這個轉成 jpg
  報告：PNG 是無損壓縮：每個像素原樣保留，可以有透明。
      JPEG 是有損壓縮：丟掉人眼不容易看出的細節換取小很多的檔案，適合照片，不支援透明。
      所以轉換時透明的地方會鋪上白色，文字與線條的邊緣可能有一點雜點。
  提案：執行 wl-paste --list-types 2>/dev/null | grep -qx image/png || { echo '剪貼簿裡沒有 PNG 圖片：先截圖，或在圖片上按右鍵複製，再試一次。' >&2; exit 3; }; f=$(mktemp --suffix=.jpg) && wl-paste --type image/png | magick png:- -background white -flatten -quality 90 "jpg:$f" && wl-copy --type image/jpeg < "$f"; s=$?; rm -f "$f"; exit $s
  ▸ 執行  ▸ 解說  ▸ 取消
  → 選 ▸ 解說
  報告：完整指令：（同上）
  報告：--list-types：列出剪貼簿目前提供的格式，用來確認裡面有圖片
  報告：-flatten：把圖層壓平；配合 -background white，透明處變白色
  報告：-quality：JPEG 品質 1–100，越高越清楚、檔案越大
  報告：--type：wl-paste 指定要拿的格式；wl-copy 標明放回去的格式
  報告：替代方案 magick 輸入檔 輸出.jpg：圖片已經存成檔案時，直接轉檔就好，不用經過剪貼簿
  報告：參考：man:wl-paste(1)、man:magick(1)
  提案：是否執行？
  ▸ 執行  ▸ 取消
  → 選 ▸ 取消
  報告：已取消。

[3] 使用者：關閉獨顯的程式是什麼，語法怎麼做
  報告：沒有現成的 recipe，以下是本地模型的回答，未經確認。
  報告：目前沒有直接關閉 NVIDIA 獨立顯示卡的指令或語法，因為顯示卡的啟動與控制由系統驅動與 GPU 設定管理，而非 Hyprland 本身。
  提案：若需控制顯示卡使用，應透過 NVIDIA 驅動設定（如 nvidia-xconfig 或 nvidia-settings）或系統級設定（如 /etc/X11/xorg.conf.d/）來設定獨顯僅用於特定應用，或關閉其自動啟動。
  警告：Hyprland 不提供「關閉獨顯」的指令，也無法透過 hyprctl 指令直接切換或關閉 GPU。此行為屬於系統層級，需修改驅動設定或使用 NVIDIA 控制工具。
  詢問：你是否希望僅在特定應用（如遊戲）中啟用獨顯，或完全停用獨顯以使用內顯？
  ▸ 解說  ▸ 了解
  → 選 ▸ 解說
  報告：（以下由本地模型撰寫，未經確認）Hyprland 是一個視窗管理器，僅負責視窗的顯示與切換……（略）
  （5.9 秒）

[4] 使用者：跟我說一個笑話
  報告：為什麼會有這麼多貓在辦公室？
      因為牠們都想要「喵」一聲就升職。
  （1.0 秒）
```

第 1、2 步不呼叫模型（0.1 秒內）；第 3 步約 6–7 秒（模型寫了長的 answer），第 4 步約 1 秒。
