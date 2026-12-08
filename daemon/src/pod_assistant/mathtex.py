"""回答裡的 LaTeX 數學式（2026-12-08 使用者：「希望可以有 LaTeX 顯示支援，也提示模型可以使用 LaTeX」）。

模型照提示（fallback.ANSWER_FORMAT）把公式寫成 $…$（行內）或 $$…$$（單獨一行），也接受 \\(…\\)、\\[…\\]。
daemon 用 matplotlib 的 mathtext（不需要裝 TeX）把每個式子畫成透明底的 PNG，放在 $XDG_RUNTIME_DIR/pod-assistant/math
（tmpfs、依內容雜湊命名、重複的式子不重畫），在 Segment.math 標出「原文 → 圖檔」；UI 把原文換成圖片。畫不出來的照原文顯示。
mathtext 只支援 TeX 的數學子集（分數、根號、上下標、希臘字母、積分與總和、\\text）；不支援 \\begin{…} 這類環境。
"""

import hashlib
import logging
import os
import re
import threading
from pathlib import Path

from .protocol import Segment

log = logging.getLogger("pod.mathtex")

DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "pod-assistant" / "math"
INK = "#d7d0c4"  # ui/Theme.qml 的 ink：和對話框的內文同一個顏色（#296：原本用較亮的 selInk，在一段字裡特別突出）
TEXT_PX = 20     # 對話框內文的字級（DialogBox.qml font.pixelSize）：基線位置照它算
MATH_PX = 22     # Computer Modern 的字身比 Plex 小（#304 截圖：行內的 π、r 偏小），畫的時候大一點
DISPLAY_PX = 24
DPI = 144
MIDLINE = 0.35   # Qt 的 AlignMiddle 把圖片中心放在基線上方約 0.35 個字高（量的）
STYLE = "v8-cm-cjk-serif"  # 畫法改了就換：快取的圖檔名包含它，舊的（白底）不會再被用到
# $$…$$ 與 \[…\]：單獨一行；$…$ 與 \(…\)：行內。行內的 $ 不能貼著空白（「$5 和 $10」是錢，不是公式），也不能只有數字
FORMULA = re.compile(r"\$\$(?P<d1>[^$]+?)\$\$|\\\[(?P<d2>.+?)\\\]|\\\((?P<i1>.+?)\\\)|(?<![\w$])\$(?P<i2>[^\s$](?:[^$\n]*[^\s$])?)\$(?![\w$])|(?<![\w$])\$ (?P<sp>[^$\n]+?) ?\$(?![\w$])", re.S)
_CJK_IN_TEXT = re.compile(r"[\u4e00-\u9fff]")
_TEXISH = re.compile(r"[\\^_{}=()\[\],<>+*/|]")
_CJK_OUTSIDE_TEXT = re.compile(r"[\u4e00-\u9fff]")
_ONLY_NUMBER = re.compile(r"[\d.,\s]+")
_lock = threading.Lock()  # matplotlib 不是 thread-safe


def formulas(text: str) -> list[tuple[str, str, bool]]:
    """(原文, TeX, 是否單獨一行)"""
    out = []
    for m in FORMULA.finditer(text):
        tex = m["d1"] or m["d2"] or m["i1"] or m["i2"]
        # 模型常寫成「$ D_{KL} $」（#284，貼著空白）：有空白時要有 TeX 的符號才算，「$5 和 $10」仍然不算
        if m["i2"] is None and m["sp"] is not None:
            tex = m["sp"]
            # 有 TeX 或數學符號、而且 \text{} 以外沒有中文才算（「$ 120 和 $ 80」有「和」，是錢）
            short_var = re.fullmatch(r"[A-Za-z]{1,3}", tex.strip()) is not None  # 「其中 $ r $ 是半徑」
            if not (_TEXISH.search(tex) or short_var) or _CJK_OUTSIDE_TEXT.search(re.sub(r"\\text\{[^}]*\}", "", tex)):
                continue
        if tex and not _ONLY_NUMBER.fullmatch(tex):
            out.append((m[0], tex.strip(), bool(m["d1"] or m["d2"])))
    return out


def _has_font(name: str, style: str) -> bool:
    from matplotlib import font_manager
    return any(f.name == name and f.style == style for f in font_manager.fontManager.ttflist)


def _center_baseline(png: Path, depth_px: float) -> None:
    """UI 用 vertical-align: middle：Qt 把圖片的中心對到文字行的中線，量起來在基線上方約 0.35 個字高（#296 截圖：
    只把公式的基線放在圖片正中間時，行內的 π 比旁邊的字高了 7 px）。在上或下補透明的列，讓圖片中心落在公式基線上方
    MIDLINE × 字高，公式就和旁邊的字坐在同一條基線上。"""
    import numpy as np
    from matplotlib import image
    img = image.imread(str(png))
    height = img.shape[0]
    descent = round(depth_px)
    ascent = height - descent
    # 圖片中心在基線上方 (ascent - descent) / 2；要讓它等於 MIDLINE × 字高
    want = round(2 * MIDLINE * TEXT_PX)
    pad = abs((ascent - descent) - want)
    if pad == 0:
        return
    blank = np.zeros((pad, img.shape[1], img.shape[2]), dtype=img.dtype)
    img = np.concatenate([img, blank] if ascent - descent > want else [blank, img])
    image.imsave(str(png), img)


_last_prune = 0.0


def prune(now: float | None = None, max_age: float = 86400) -> None:
    """一天以上的公式圖刪掉（#302：images 目錄有清，math 目錄沒有；tmpfs，開機開久了會一直長）。每小時最多掃一次。"""
    global _last_prune
    import time
    now = time.time() if now is None else now
    if now - _last_prune < 3600 or not DIR.is_dir():
        return
    _last_prune = now
    for f in DIR.glob("*.png"):
        try:
            if now - f.stat().st_mtime > max_age:
                f.unlink()
        except OSError:
            pass


def render(tex: str, display: bool) -> Path | None:
    prune()
    key = hashlib.sha256(f"{STYLE}\0{display}\0{tex}".encode()).hexdigest()[:16]
    path = DIR / f"{key}.png"
    if path.exists():
        return path
    try:
        import matplotlib
        matplotlib.use("Agg")
        logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)  # 找不到 cursive 字型的警告每次都印
        # #304（使用者：「太過圓滑了……HackMD 的數學式 render 就很好看」）：HackMD 用 KaTeX，字型是 TeX 的 Computer Modern。
        # mathtext 內建同一套（fontset cm）。Computer Modern 沒有中文：\text{中文} 的式子用襯線的 Noto Serif CJK TC 寫字，
        # 變數與符號仍是 Computer Modern（cmmi10、cmex10…），和其他式子同一種 TeX 的樣子（#306；#304 時這種式子還是無襯線的 Plex）
        if _CJK_IN_TEXT.search(tex) and _has_font("Noto Serif CJK TC", "normal"):
            fonts = {"mathtext.fontset": "custom", "mathtext.rm": "Noto Serif CJK TC", "mathtext.it": "cmmi10", "mathtext.bf": "cmb10",
                     "mathtext.sf": "cmss10", "mathtext.tt": "cmtt10", "mathtext.cal": "cmsy10", "mathtext.fallback": "cm"}
        elif _CJK_IN_TEXT.search(tex):
            fonts = {"mathtext.fontset": "custom", "mathtext.rm": "IBM Plex Sans TC", "mathtext.it": "IBM Plex Sans TC",
                     "mathtext.bf": "IBM Plex Sans TC:bold", "mathtext.sf": "IBM Plex Sans TC", "mathtext.fallback": "stixsans"}
        else:
            fonts = {"mathtext.fontset": "cm"}
        # math_to_image 存檔時預設白底；對話框是深色的，要透明（#288，使用者：「不應該有背景」）
        matplotlib.rcParams.update(fonts | {"savefig.transparent": True})
        from matplotlib import font_manager
        from matplotlib.mathtext import math_to_image
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp.png")
        px = DISPLAY_PX if display else MATH_PX
        with _lock:
            depth = math_to_image(f"${tex}$", str(tmp), prop=font_manager.FontProperties(size=px * 72 / DPI), dpi=DPI, format="png", color=INK)
        _center_baseline(tmp, depth * DPI / 72)
        tmp.replace(path)
        return path
    except Exception as e:  # mathtext 不認得的語法、字型問題：照原文顯示
        log.info("formula not rendered (%s): %s", type(e).__name__, tex[:80])
        return None


def annotate(seg: Segment) -> Segment:
    found = formulas(seg.text)
    if not found:
        return seg
    math = {src: str(p) for src, tex, display in found if (p := render(tex, display)) is not None}
    if not math:
        return seg
    return seg.model_copy(update={"math": math, "math_h": {src: _height(Path(p)) for src, p in math.items()}})


def _height(png: Path) -> int:
    """PNG 的高度：IHDR 在固定位置（第 20–24 位元組）。"""
    with png.open("rb") as f:
        head = f.read(24)
    return int.from_bytes(head[20:24], "big")
