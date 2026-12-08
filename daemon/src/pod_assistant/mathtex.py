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
INK = "#ece6da"  # ui/Theme.qml 的 selInk：對話框的深色底上看得清楚
STYLE = "v2-transparent"  # 畫法改了就換：快取的圖檔名包含它，舊的（白底）不會再被用到
# $$…$$ 與 \[…\]：單獨一行；$…$ 與 \(…\)：行內。行內的 $ 不能貼著空白（「$5 和 $10」是錢，不是公式），也不能只有數字
FORMULA = re.compile(r"\$\$(?P<d1>[^$]+?)\$\$|\\\[(?P<d2>.+?)\\\]|\\\((?P<i1>.+?)\\\)|(?<![\w$])\$(?P<i2>[^\s$](?:[^$\n]*[^\s$])?)\$(?![\w$])|(?<![\w$])\$ (?P<sp>[^$\n]+?) ?\$(?![\w$])", re.S)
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
            if not _TEXISH.search(tex) or _CJK_OUTSIDE_TEXT.search(re.sub(r"\\text\{[^}]*\}", "", tex)):
                continue
        if tex and not _ONLY_NUMBER.fullmatch(tex):
            out.append((m[0], tex.strip(), bool(m["d1"] or m["d2"])))
    return out


def render(tex: str, display: bool) -> Path | None:
    key = hashlib.sha256(f"{STYLE}\0{display}\0{tex}".encode()).hexdigest()[:16]
    path = DIR / f"{key}.png"
    if path.exists():
        return path
    try:
        import matplotlib
        matplotlib.use("Agg")
        logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)  # 找不到 cursive 字型的警告每次都印
        matplotlib.rcParams.update({"mathtext.fontset": "custom", "mathtext.rm": "IBM Plex Sans TC", "mathtext.it": "DejaVu Sans:italic",
                                    "mathtext.bf": "IBM Plex Sans TC:bold", "mathtext.sf": "IBM Plex Sans TC", "mathtext.fallback": "stixsans",
                                    # math_to_image 存檔時預設白底；對話框是深色的，要透明（#288，使用者：「不應該有背景」）
                                    "savefig.transparent": True})
        from matplotlib import font_manager
        from matplotlib.mathtext import math_to_image
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp.png")
        with _lock:
            math_to_image(f"${tex}$", str(tmp), prop=font_manager.FontProperties(size=17 if display else 14), dpi=120, format="png", color=INK)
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
    return seg.model_copy(update={"math": math}) if math else seg
