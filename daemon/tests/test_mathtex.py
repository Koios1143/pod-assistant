"""LaTeX 數學式（2026-12-08 使用者要求）：哪些算公式、畫成圖、標在 Segment.math。"""

from pod_assistant import fallback as fb
from pod_assistant import mathtex
from pod_assistant.protocol import Segment


def test_formulas_are_found_in_all_four_delimiters_but_money_is_not():
    text = r"解為 $$x=\frac{-b}{2a}$$，面積 $\pi r^2$，還有 \(e^{i\pi}\) 和 \[a^2+b^2=c^2\]"
    found = mathtex.formulas(text)
    assert [(tex, display) for _, tex, display in found] == [
        (r"x=\frac{-b}{2a}", True), (r"\pi r^2", False), (r"e^{i\pi}", False), ("a^2+b^2=c^2", True)]
    assert mathtex.formulas("午餐 $120 和 $80") == []
    assert mathtex.formulas("總共 $5$ 元") == []  # 只有數字不算公式


def test_annotate_renders_each_formula_once(tmp_path, monkeypatch):
    monkeypatch.setattr(mathtex, "DIR", tmp_path)
    seg = mathtex.annotate(Segment(tag="report", text=r"圓面積 $A = \pi r^2$"))
    assert list(seg.math) == [r"$A = \pi r^2$"]
    path = seg.math[r"$A = \pi r^2$"]
    assert path.startswith(str(tmp_path)) and path.endswith(".png")
    again = mathtex.annotate(Segment(tag="report", text=r"再一次 $A = \pi r^2$"))
    assert again.math[r"$A = \pi r^2$"] == path
    plain = Segment(tag="report", text="沒有公式")
    assert mathtex.annotate(plain) is plain


def test_unrenderable_tex_stays_as_text(tmp_path, monkeypatch):
    monkeypatch.setattr(mathtex, "DIR", tmp_path)
    seg = Segment(tag="report", text=r"矩陣 $\begin{pmatrix}1\end{pmatrix}$")
    assert mathtex.annotate(seg).math is None


def test_the_model_is_told_it_may_write_latex():
    assert "LaTeX" in fb.ANSWER_FORMAT and "$$" in fb.ANSWER_FORMAT


def test_formulas_with_spaces_inside_the_dollars_still_count():
    """#284：模型寫「$ D_{\\text{KL}}(P \\parallel Q) $」，貼著空白就沒排版；錢仍然不算。"""
    found = mathtex.formulas(r"定義為 $ D_{KL}(P \parallel Q) = \sum_i P(i) $，當 $ P = Q $ 時")
    assert [tex for _, tex, _ in found] == [r"D_{KL}(P \parallel Q) = \sum_i P(i)", "P = Q"]
    assert mathtex.formulas("午餐 $ 120 和 $ 80") == []


def test_formula_images_have_a_transparent_background(tmp_path, monkeypatch):
    """#288：math_to_image 預設白底，對話框裡每個式子都是一塊白色。"""
    from matplotlib import image
    monkeypatch.setattr(mathtex, "DIR", tmp_path)
    pixels = image.imread(mathtex.render(r"\pi r^2", False))
    assert pixels.shape[2] == 4 and pixels[0, 0, 3] == 0 and pixels[:, :, 3].max() > 0  # 角落透明、式子本身不透明


def test_spaced_intervals_count_but_money_with_words_does_not():
    """#289：「其每個元素範圍在 $ (0,1) $ 之間」沒排版。"""
    assert [tex for _, tex, _ in mathtex.formulas("範圍在 $ (0,1) $ 之間")] == ["(0,1)"]
    assert mathtex.formulas("午餐 $ 120 和 $ 80") == []


def test_formulas_match_the_text_and_sit_on_its_baseline(tmp_path, monkeypatch):
    """#296：公式和內文同色、同字級；圖片中心在公式基線上方 MIDLINE 個字高（Qt 的 AlignMiddle 對到文字的中線）。"""
    from matplotlib import image
    monkeypatch.setattr(mathtex, "DIR", tmp_path)
    assert mathtex.INK == "#d7d0c4"  # ui/Theme.qml 的 ink
    pixels = image.imread(mathtex.render("x", False))
    rows = [i for i in range(pixels.shape[0]) if pixels[i, :, 3].max() > 0.5]
    glyph_bottom = rows[-1]  # 「x」沒有下伸部，字的底就是基線
    center = pixels.shape[0] / 2
    assert abs((glyph_bottom - center) - mathtex.MIDLINE * mathtex.TEXT_PX) <= 2


def test_a_spaced_single_letter_is_a_formula():
    assert [tex for _, tex, _ in mathtex.formulas("其中 $ r $ 是圓的半徑")] == ["r"]


def test_old_formula_images_are_pruned(tmp_path, monkeypatch):
    """#302：math 目錄（tmpfs）沒人清。"""
    import os
    monkeypatch.setattr(mathtex, "DIR", tmp_path)
    monkeypatch.setattr(mathtex, "_last_prune", 0.0)
    old, new = tmp_path / "old.png", tmp_path / "new.png"
    old.write_bytes(b"x"); new.write_bytes(b"x")
    os.utime(old, (1000, 1000)); os.utime(new, (100000, 100000))
    mathtex.prune(now=100000 + 10)
    assert not old.exists() and new.exists()


def test_annotate_also_reports_each_formula_height(tmp_path, monkeypatch):
    """#305：對話紀錄的字是 16 px，UI 用高度照比例縮小公式圖。"""
    from matplotlib import image
    monkeypatch.setattr(mathtex, "DIR", tmp_path)
    seg = mathtex.annotate(Segment(tag="report", text=r"面積 $\pi r^2$"))
    [(src, path)] = seg.math.items()
    assert seg.math_h[src] == image.imread(path).shape[0]


def test_chinese_text_in_a_formula_still_renders(tmp_path, monkeypatch):
    """#306：\\text{中文} 的式子用 Noto Serif CJK TC 加 Computer Modern；沒有這套字型時退回 Plex。"""
    monkeypatch.setattr(mathtex, "DIR", tmp_path)
    assert mathtex.render(r"\text{速度} = \frac{d}{t}", False) is not None
