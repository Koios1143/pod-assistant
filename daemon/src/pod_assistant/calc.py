"""規則層：簡單的算術（2026-12-08 #98）。

「123 乘以 456 是多少」交給模型要 5.8 秒（答對）。整句只有算式（數字、+ - × ÷ 次方、括號，可以用中文說）加上
「算一下」「是多少」「等於」這類字時，直接算：用 ast 只允許數字與四則運算，不 eval 任何別的東西。其餘照常路由。
"""

import ast
import math
import operator
import re
from fractions import Fraction

from .slots import cjk_int

WORDS = (("乘以", "*"), ("乘", "*"), ("除以", "/"), ("除", "/"), ("加上", "+"), ("加", "+"), ("減去", "-"), ("減掉", "-"), ("減", "-"),
         ("的平方", "**2"), ("的立方", "**3"), ("次方", "**"), ("×", "*"), ("x", "*"), ("X", "*"), ("÷", "/"), ("＋", "+"), ("－", "-"),
         ("（", "("), ("）", ")"), ("^", "**"), ("的", ""))
FILLER = re.compile(r"^(?:幫我|請)?(?:算一下|算算|計算|算)?|(?:是|等於|=)?\s*(?:多少|幾)?\s*[？?]?\s*$")
EXPR = re.compile(r"[\d\s.+\-*/()]+")
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}


def _value(node: ast.AST) -> Fraction:
    match node:
        case ast.Constant(value=int() | float() as v):
            return Fraction(str(v))
        case ast.UnaryOp(op=ast.USub(), operand=x):
            return -_value(x)
        case ast.BinOp(left=a, op=op, right=b) if type(op) in OPS:
            left, right = _value(a), _value(b)
            if isinstance(op, ast.Pow):
                if right.denominator != 1 or abs(right) > 100:
                    raise ValueError("次方只算 100 以內的整數")
                return left ** int(right)
            return OPS[type(op)](left, right)
    raise ValueError("不是算式")


def _show(x: Fraction) -> str:
    if x.denominator == 1:
        return f"{x.numerator:,}" if abs(x.numerator) >= 10000 else str(x.numerator)
    return f"{float(x):.10g}"


def answer(text: str) -> str | None:
    """整句是算式就回「123 × 456 = 56,088」，不是就 None。"""
    t = re.sub(r"的\s*(\d+)\s*次方", r"**\1", text.strip())  # 「2 的 10 次方」：次方數在後面
    for word, sym in WORDS:
        t = t.replace(word, sym)
    t = FILLER.sub("", t).strip()
    if not t or not EXPR.fullmatch(t) or not re.search(r"\d\s*(?:\*\*|[+\-*/])\s*[\d(]", t):
        return None
    try:
        result = _value(ast.parse(t, mode="eval").body)
    except ZeroDivisionError:
        return "不能除以 0。"
    except (SyntaxError, ValueError, OverflowError):
        return None
    shown = t.replace("**", "^").replace("*", "×").replace("/", "÷")
    shown = re.sub(r"(?<=[\d)])\s*([+\-×÷^])\s*", r" \1 ", shown)  # 「(1+2)*3」→「(1 + 2) × 3」；負號不動
    return f"{shown} = {_show(result)}"


# ── 單位換算（#99）：「100 公里是幾英里」「攝氏 30 度是華氏幾度」 ──────────────────────
# 名稱 → (類別, 換成基本單位的倍數)；溫度另外算
UNITS: dict[str, tuple[str, float]] = {
    "公里": ("長度", 1000), "km": ("長度", 1000), "英里": ("長度", 1609.344), "哩": ("長度", 1609.344), "mile": ("長度", 1609.344), "miles": ("長度", 1609.344),
    "公尺": ("長度", 1), "米": ("長度", 1), "m": ("長度", 1), "英尺": ("長度", 0.3048), "呎": ("長度", 0.3048), "feet": ("長度", 0.3048), "ft": ("長度", 0.3048),
    "公分": ("長度", 0.01), "cm": ("長度", 0.01), "英寸": ("長度", 0.0254), "吋": ("長度", 0.0254), "inch": ("長度", 0.0254), "in": ("長度", 0.0254),
    "公斤": ("重量", 1), "kg": ("重量", 1), "磅": ("重量", 0.45359237), "lb": ("重量", 0.45359237), "lbs": ("重量", 0.45359237),
    "公克": ("重量", 0.001), "克": ("重量", 0.001), "g": ("重量", 0.001), "盎司": ("重量", 0.028349523125), "oz": ("重量", 0.028349523125),
}
# 容量（#326：「1TB 等於幾 GB」交給模型 11.2 秒，答 1024 GB）：KB／MB／GB／TB 是 1000 進位（硬碟、SI），KiB／MiB／GiB／TiB 是 1024 進位
for _i, _p in enumerate("KMGTP", start=1):
    for _name in (_p + "B", _p.lower() + "b"):
        UNITS[_name] = ("容量", 1000.0 ** _i)
    for _name in (_p + "iB", _p.lower() + "ib"):
        UNITS[_name] = ("容量", 1024.0 ** _i)
UNITS["B"] = UNITS["byte"] = UNITS["位元組"] = ("容量", 1.0)
TEMP = {"攝氏": "C", "°C": "C", "℃": "C", "度C": "C", "C": "C", "華氏": "F", "°F": "F", "℉": "F", "度F": "F", "F": "F"}
_NUM = r"(?P<n>-?\d+(?:\.\d+)?)"
_UNIT = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
CONVERT = re.compile(rf"^{_NUM}\s*(?P<a>{_UNIT})\s*(?:是|等於|換成|轉成|=)?\s*(?:幾|多少)?\s*(?P<b>{_UNIT})\s*[？?]?$", re.I)
TEMP_Q = re.compile(rf"^(?P<a1>攝氏|華氏)?\s*{_NUM}\s*(?:度)?\s*(?P<a2>°C|°F|℃|℉|C|F)?\s*(?:是|等於|換成|轉成|=)?\s*(?P<b1>攝氏|華氏)?\s*(?:幾|多少)?\s*(?:度)?\s*(?P<b2>°C|°F|℃|℉|C|F)?\s*[？?]?$", re.I)


def _round(x: float) -> str:
    return f"{x:.4g}" if abs(x) < 1e6 else f"{x:,.0f}"


def convert(text: str) -> str | None:
    t = text.strip()
    if m := CONVERT.fullmatch(t):
        a, b = UNITS[m["a"]] if m["a"] in UNITS else UNITS[m["a"].lower()], UNITS[m["b"]] if m["b"] in UNITS else UNITS[m["b"].lower()]
        if a[0] != b[0] or m["a"] == m["b"]:
            return None
        value = float(m["n"]) * a[1] / b[1]
        exact = abs(float(_round(value).replace(",", "")) - value) <= 1e-9 * max(1.0, abs(value))
        out = f"{m['n']} {m['a']} {'=' if exact else '≈'} {_round(value)} {m['b']}"
        if a[0] == "容量" and ("i" in m["a"]) == ("i" in m["b"]) and "i" not in m["a"] and m["a"].upper() != "B":
            # 兩邊都是 1000 進位：補一句系統顯示的 1024 進位，這是「1 TB 硬碟只剩 931 GB」的原因
            out += f"（硬碟標示用 1000 進位；Linux 和 Windows 常顯示 1024 進位，{m['n']} {m['a']} ≈ {_round(float(m['n']) * a[1] / UNITS[m['b'][0].upper() + 'iB'][1])} {m['b'][0].upper()}iB）"
        return out
    if m := TEMP_Q.fullmatch(t):
        src = TEMP.get(m["a1"] or "") or TEMP.get((m["a2"] or "").upper().replace("℃", "°C").replace("℉", "°F")) or TEMP.get(m["a2"] or "")
        dst = TEMP.get(m["b1"] or "") or TEMP.get((m["b2"] or "").upper()) or TEMP.get(m["b2"] or "")
        if not src or not dst or src == dst:
            return None
        n = float(m["n"])
        out = n * 9 / 5 + 32 if src == "C" else (n - 32) * 5 / 9
        return f"{'攝氏' if src == 'C' else '華氏'} {m['n']} 度 ≈ {'華氏' if dst == 'F' else '攝氏'} {_round(out)} 度"
    return None


# ── 百分比與打折（#136 看到的：「幫我算 15% 的小費，帳單 820 元」交給模型 6.9 秒、還提 bc 指令）─────────

PERCENT = re.compile(r"(?:百分之\s*(?P<cjk>[零〇一二兩三四五六七八九十百]+)|(?P<p>\d+(?:\.\d+)?)\s*[%％趴])")
NUMBER = re.compile(r"(?<![\d.])\d+(?:\.\d+)?(?![\d.]*\s*[%％趴])")
EXTRA = ("小費", "服務費")
DISCOUNT = re.compile(r"^(?:幫我算)?\s*(?P<n>\d+(?:\.\d+)?)\s*(?:元|塊)?\s*(?:的話)?\s*打\s*(?P<d>[一二三四五六七八九]{1,2}|\d{1,2})\s*折\s*(?:是|後|之後)?\s*(?:多少|幾)?\s*(?:錢|元)?\s*[？?]?$")
_ONE_DIGIT = dict(zip("一二三四五六七八九", "123456789"))


def percent(text: str) -> str | None:
    """「820 的 15%」「15% 的小費，帳單 820 元」「1200 打八折」。只在句子裡剛好一個百分比、一個其他數字時回答。"""
    t = text.strip()
    if (m := DISCOUNT.match(t)) is not None:
        d = "".join(_ONE_DIGIT.get(c, c) for c in m["d"])
        rate = Fraction(int(d), 10 if len(d) == 1 else 100)
        n = Fraction(m["n"])
        sep = " " if m["d"].isdigit() else ""
        return f"{_show(n)} 打{sep}{m['d']}{sep}折 = {_show(n * rate)}（省 {_show(n - n * rate)}）"
    ps = PERCENT.findall(t)
    if len(ps) != 1:
        return None
    cjk, p = ps[0]
    whole = cjk_int(cjk) if cjk else Fraction(p)
    if whole is None:
        return None
    rate = Fraction(whole) / 100
    nums = NUMBER.findall(PERCENT.sub(" ", t))
    if len(nums) != 1 or not re.search(r"的|小費|服務費|稅|折扣|多少|是", t):
        return None
    n = Fraction(nums[0])
    part = n * rate
    shown = f"{_show(rate * 100)}%"
    if any(w in t for w in EXTRA):
        return f"{_show(n)} 的 {shown} = {_show(part)}，加起來 {_show(n + part)}"
    return f"{_show(n)} 的 {shown} = {_show(part)}"


# ── 常用函數（#287）：「log2 1024 是多少」交給模型去 web_search，5.6 秒 ────────────────────
_ASK = r"\s*(?:是|等於|=)?\s*(?:多少|幾)?\s*[？?]?$"
_N = r"(?P<n>\d+(?:\.\d+)?)"
_PRE = r"^(?:幫我算|算一下)?\s*"


def _rx(body: str) -> re.Pattern[str]:
    return re.compile(_PRE + body + _ASK, re.I)


# (樣式, 顯示, 計算)；計算是 None 的在 functions() 裡特別處理
FUNCS = [
    # 底數要黏著 log 寫（log2、log_2、log₂）；「log 1000」是常用對數，不是 log 10 的 00
    (_rx(rf"log(?:_?2|₂)\s*\(?\s*{_N}\s*\)?"), "log₂({n})", math.log2),
    (_rx(rf"(?:log(?:_?10|₁₀)|log)\s*\(?\s*{_N}\s*\)?"), "log₁₀({n})", math.log10),
    (_rx(rf"ln\s*\(?\s*{_N}\s*\)?"), "ln({n})", math.log),
    (_rx(rf"(?:根號|sqrt|√)\s*\(?\s*{_N}\s*\)?"), "√{n}", math.sqrt),
    (_rx(rf"{_N}\s*的\s*平方根"), "√{n}", math.sqrt),
    (_rx(rf"(?P<f>sin|cos|tan)\s*\(?\s*{_N}\s*(?:度|°)\s*\)?"), "{f}({n}°)", None),
    (_rx(rf"{_N}\s*(?:的\s*階乘|!)"), "{n}!", None),
]


def functions(text: str) -> str | None:
    t = text.strip()
    for rx, label, fn in FUNCS:
        if not (m := rx.match(t)):
            continue
        groups = m.groupdict()
        n = groups["n"]
        x = float(n)
        if label == "{n}!":
            if not n.isdigit() or int(n) > 170:
                return None
            v = math.factorial(int(n))
            return f"{n}! = {v:,}" if v < 10**15 else f"{n}! ≈ {v:.6e}"
        if label.startswith("{f}"):
            f = groups["f"].lower()
            v = getattr(math, f)(math.radians(x))
            if f == "tan" and abs(math.cos(math.radians(x))) < 1e-12:
                return f"tan({n}°) 沒有定義（cos = 0）。"
            shown = label.format(f=f, n=n)
        else:
            if x <= 0 and label.startswith(("log", "ln")):
                return "對數只對正數有定義。"
            v = fn(x)
            shown = label.format(n=n)
        r = round(v, 10)
        if r == int(r):
            return f"{shown} = {int(r)}"
        return f"{shown} = {r:g}" if abs(r - round(r, 6)) < 1e-12 else f"{shown} ≈ {v:.6g}"
    return None
