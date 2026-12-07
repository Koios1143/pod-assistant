# 外觀（skin）

每個子目錄是一個外觀；`POD_SKIN=<目錄名>` 選擇，沒設定時用 `pod042`（design.md §4.6、docs/proposals.md P5）。

## 一個 skin 要有什麼

`<name>/Model.qml`：根節點是 QtQuick3D 的 `Node`，提供

| 屬性 | 型別 | 說明 |
|---|---|---|
| `bodyNode` | `Node` | 會飛進飛出的那個節點；UI 依它離原點的距離淡出 |
| `clips` | `var` | `{ 名稱: { timeline, durationMs, loopStartMs } }`；`loopStartMs` 是 `null` 表示只播一次 |

片段名稱：`idle`、`thinking`、`working`、`report`、`alert`（循環，依 daemon 的狀態）；`enter`、`exit`、`confirm`（一次性的 UI 事件）。

- **只有 `idle` 是必要的**。缺少的狀態片段改播 `idle`；缺少的 `enter`、`confirm` 不播；缺少的 `exit` 直接退場
- 沒有 `Model.qml`、載入失敗、或沒有 `idle`／`bodyNode` 時，UI 退回 2D 佔位圖（和缺 QtQuick3D 時一樣）
- 模型高 1 單位、正面朝 +Z（面向相機），和 pod042 相同，才會在對話框旁邊大小剛好
- 眼燈、材質等都寫在 `Model.qml` 裡；動畫由系統狀態驅動（支柱 5），skin 不接收 daemon 的訊息

## pod042

`tools/ui/gen_pod_qml.sh` 用 balsam 從 `assets/pod/pod.glb` 產生（Blender 的建置見 design.md §4.6），整個目錄會被覆蓋，不要手改。
模型來源與授權見 `assets/CREDITS.md`（CC-BY-4.0）。

自己做一個：Blender 匯出 glTF（每段動畫一個 action），`balsam --manualAnimations` 轉成 QML，
在產生的檔案最後加上 `bodyNode` 與 `clips`（可以參考 `tools/ui/patch_pod_qml.py`），放到 `ui/skins/<name>/Model.qml`。
個人的 skin 不想進 repo 時，放在 `ui/skins/` 底下並加進 `.git/info/exclude`。
