"""plot plugin：python3 -I plot.py 「sin 函數」「y = x^2 - 1 從 -3 到 3」。

只認得數學式（數字、x、+ - * / ^、括號、常見函數與 pi、e），用 ast 檢查後自己計算，不經過 eval。輸出 JSON：text 給模型讀，figure 給 UI。
"""

import ast
import json
import math
import re
import sys

FUNCS = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "exp": math.exp, "log": math.log, "ln": math.log,
         "sqrt": math.sqrt, "abs": abs, "asin": math.asin, "acos": math.acos, "atan": math.atan,
         "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh, "log10": math.log10, "log2": math.log2}
CONSTS = {"pi": math.pi, "e": math.e}
# 中文的說法 → 式子
NAMED = [(r"正弦", "sin(x)"), (r"餘弦", "cos(x)"), (r"正切", "tan(x)"), (r"指數函數", "exp(x)"), (r"對數函數", "ln(x)"),
         (r"二次函數|拋物線", "x^2"), (r"三次函數", "x^3"), (r"反比|倒數函數", "1/x"), (r"平方根", "sqrt(x)"),
         (r"sigmoid|S 型", "1/(1+exp(-x))"), (r"高斯|常態分布|鐘形", "exp(-x^2/2)")]
POINTS = 241


def expression(text: str) -> str | None:
    t = re.sub(r"\be\s*\^\s*\(?([^()\s的]+)\)?", r"exp(\1)", text)  # e^x → exp(x)
    t = t.replace("（", "(").replace("）", ")").replace("×", "*").replace("÷", "/").replace("²", "^2").replace("³", "^3")
    if m := re.search(r"(?:y|f\(x\))\s*=\s*([0-9A-Za-z_+\-*/^().\s]+)", t):
        return m[1].strip()
    if m := re.search(r"((?:[0-9.]+\s*\*?\s*)?(?:sin|cos|tan|exp|ln|log|sqrt|sinh|cosh|tanh|abs)\s*\(?[0-9A-Za-z_+\-*/^().\s]*\)?)", t):
        e = m[1].strip()
        e = re.sub(r"^((?:[0-9.]+\s*\*?\s*)?)(sin|cos|tan|exp|ln|log|sqrt|sinh|cosh|tanh|abs)\s*$", r"\1\2(x)", e)
        e = re.sub(r"(sin|cos|tan|exp|ln|log|sqrt|sinh|cosh|tanh|abs)\s+x\b", r"\1(x)", e)
        return e.strip() or None
    if m := re.search(r"([0-9x()+\-*/^.\s]*x[0-9x()+\-*/^.\s]*)", t):
        if any(op in m[1] for op in "^*/+-") or m[1].strip() == "x":
            return m[1].strip()
    for pat, e in NAMED:
        if re.search(pat, t):
            return e
    return None


def parse(expr: str):
    py = expr.replace("^", "**")
    py = re.sub(r"(\d)\s*([a-z(])", r"\1*\2", py)  # 2x → 2*x，3(x+1) → 3*(x+1)
    py = re.sub(r"\)\s*([a-z0-9(])", r")*\1", py)
    tree = ast.parse(py, mode="eval")
    for node in ast.walk(tree):
        ok = isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Name, ast.Call, ast.Load,
                               ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd))
        if not ok or (isinstance(node, ast.Constant) and not isinstance(node.value, (int, float))):
            raise ValueError("不是單純的數學式")
        if isinstance(node, ast.Name) and node.id not in FUNCS and node.id not in CONSTS and node.id != "x":
            raise ValueError(f"不認得「{node.id}」")
        if isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or node.func.id not in FUNCS or len(node.args) != 1 or node.keywords):
            raise ValueError("只能用常見的單一參數函數")
    return compile(tree, "<expr>", "eval")


def value(code, x: float) -> float | None:
    try:
        y = eval(code, {"__builtins__": {}}, {**FUNCS, **CONSTS, "x": x})  # noqa: S307 — ast 已經檢查過，只有數學
    except (ValueError, ZeroDivisionError, OverflowError):
        return None
    return y if isinstance(y, (int, float)) and math.isfinite(y) and abs(y) < 1e6 else None


def span(text: str, expr: str) -> tuple[float, float]:
    if m := re.search(r"(-?[0-9.]+|-?\d*\s*pi|-?\d*π)\s*(?:到|至|~|,)\s*(-?[0-9.]+|-?\d*\s*pi|-?\d*π)", text):
        def num(s: str) -> float:
            s = s.replace("π", "pi").replace(" ", "")
            if "pi" in s:
                k = s.replace("pi", "")
                return (float(k) if k not in ("", "-") else (-1.0 if k == "-" else 1.0)) * math.pi
            return float(s)
        a, b = num(m[1]), num(m[2])
        if b > a:
            return a, b
    if re.search(r"sin|cos|tan", expr):
        return -2 * math.pi, 2 * math.pi
    if re.search(r"log|ln|sqrt", expr) and "exp" not in expr:
        return 0.01, 10.0
    return -5.0, 5.0


def main(argv: list[str]) -> int:
    text = argv[1].strip() if len(argv) == 2 else ""
    expr = expression(text)
    if expr is None:
        print(json.dumps({"text": "句子裡沒有看得懂的函數；請使用者寫成 y = … 的形式（例如 y = sin(x)）。"}, ensure_ascii=False))
        return 0
    try:
        code = parse(expr)
    except (SyntaxError, ValueError) as e:
        print(json.dumps({"text": f"「{expr}」畫不出來：{e}。請使用者寫成 y = … 的形式。"}, ensure_ascii=False))
        return 0
    a, b = span(text, expr)
    xs = [a + (b - a) * i / (POINTS - 1) for i in range(POINTS)]
    pts = [(x, y) for x in xs if (y := value(code, x)) is not None]
    if len(pts) < 2:
        print(json.dumps({"text": f"「{expr}」在 {a:g} 到 {b:g} 之間沒有可以畫的值。"}, ensure_ascii=False))
        return 0
    # tan 這類有漸近線的：把極端值剪掉，圖才看得到形狀
    ys = sorted(y for _, y in pts)
    lo_cut, hi_cut = ys[len(ys) // 20], ys[-len(ys) // 20 - 1]
    if hi_cut - lo_cut > 0 and (ys[-1] - ys[0]) > 20 * (hi_cut - lo_cut):
        pts = [(x, y) for x, y in pts if lo_cut - (hi_cut - lo_cut) <= y <= hi_cut + (hi_cut - lo_cut)]
    hi = max(pts, key=lambda p: p[1])
    lo = min(pts, key=lambda p: p[1])
    zeros: list[float] = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if abs(y0) < 1e-9:
            z = x0
        elif abs(y1) >= 1e-9 and (y0 < 0) != (y1 < 0) and abs(y1 - y0) < 10:  # 跳過漸近線（tan）
            z = x0 - y0 * (x1 - x0) / (y1 - y0)
        else:
            continue
        if not zeros or abs(z - zeros[-1]) > 0.05:
            zeros.append(round(z, 2) + 0.0)
    if abs(pts[-1][1]) < 1e-9 and (not zeros or abs(pts[-1][0] - zeros[-1]) > 0.05):
        zeros.append(round(pts[-1][0], 2))
    shown = f"y = {expr}"
    lines = [f"{shown}，x 從 {a:.3g} 到 {b:.3g}（{len(pts)} 個點，本機計算）",
             f"最大值約 {hi[1]:.3g}（x ≈ {hi[0]:.3g}），最小值約 {lo[1]:.3g}（x ≈ {lo[0]:.3g}）",
             f"和 x 軸的交點約在 x = {', '.join(f'{z:g}' for z in zeros[:8])}" if zeros else "這個範圍裡和 x 軸沒有交點",
             "Pod 已經把圖畫給使用者看；回答用兩三句說形狀的重點（例如週期、對稱、遞增遞減、最大最小值），不要列出數字表。"]
    figure = {"title": shown, "unit": "", "style": "function",
              "series": [{"label": shown, "points": [(f"{x:.3g}", y) for x, y in pts]}], "source": "本機計算", "digits": 3}
    print(json.dumps({"text": "\n".join(lines), "figure": figure}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
