"""規則層：簡單的算術（2026-12-08 #98）。

「123 乘以 456 是多少」交給模型要 5.8 秒（答對）。整句只有算式（數字、+ - × ÷ 次方、括號，可以用中文說）加上
「算一下」「是多少」「等於」這類字時，直接算：用 ast 只允許數字與四則運算，不 eval 任何別的東西。其餘照常路由。
"""

import ast
import operator
import re
from fractions import Fraction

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
