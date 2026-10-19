"""Hyprland 的 Lua 設定檔用到的那一小部分語法：斷詞、運算式、求值。

只做靜態解析，不執行任何東西。遇到不支援的語法或查不到的變數就丟 LuaError，
由呼叫端決定那一段要略過還是回報。
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any


class LuaError(Exception):
    pass


@dataclass(frozen=True)
class Token:
    kind: str  # name | str | num | op | comment
    text: str
    line: int
    start: int
    end: int
    value: Any = None
    block: bool = False
    own_line: bool = False


@dataclass(frozen=True)
class LuaTable:
    items: tuple[tuple[str | None, Any], ...]

    def named(self) -> dict[str, Any]:
        return {k: v for k, v in self.items if k is not None}

    def positional(self) -> list[Any]:
        return [v for k, v in self.items if k is None]


@dataclass(frozen=True)
class Call:
    func: str
    args: tuple[Any, ...]


@dataclass(frozen=True)
class Closure:
    first_line: int
    last_line: int
    source: str


_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'", "0": "\0"}
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_LONG_OPEN = re.compile(r"\[(=*)\[")
_OPS = ("...", "..", "==", "~=", "<=", ">=", "//", "::")


def tokenize(src: str) -> list[Token]:
    tokens: list[Token] = []
    i, line, last_code_line = 0, 1, 0
    n = len(src)
    while i < n:
        ch = src[i]
        if ch == "\n":
            line += 1
            i += 1
        elif ch.isspace():
            i += 1
        elif src.startswith("--", i):
            long = _LONG_OPEN.match(src, i + 2)
            if long:
                close = "]" + long[1] + "]"
                end = src.find(close, i)
                end = n if end < 0 else end + len(close)
                tokens.append(Token("comment", src[i:end], line, i, end, block=True, own_line=last_code_line != line))
                line += src.count("\n", i, end)
                i = end
            else:
                end = src.find("\n", i)
                end = n if end < 0 else end
                tokens.append(Token("comment", src[i:end], line, i, end, own_line=last_code_line != line))
                i = end
        else:
            token, i, line = _code_token(src, i, line)
            last_code_line = line
            tokens.append(token)
    return tokens


def _code_token(src: str, i: int, line: int) -> tuple[Token, int, int]:
    ch = src[i]
    if ch in "\"'":
        j, chars = i + 1, []
        while j < len(src) and src[j] != ch:
            if src[j] == "\\" and j + 1 < len(src):
                j += 1
                chars.append(_ESCAPES.get(src[j], src[j]))
            elif src[j] == "\n":
                raise LuaError(f"第 {line} 行：字串沒有結尾")
            else:
                chars.append(src[j])
            j += 1
        if j >= len(src):
            raise LuaError(f"第 {line} 行：字串沒有結尾")
        return Token("str", src[i : j + 1], line, i, j + 1, "".join(chars)), j + 1, line
    if m := _NUMBER.match(src, i):
        text = m[0]
        return Token("num", text, line, i, m.end(), float(text) if "." in text else int(text)), m.end(), line
    if m := _NAME.match(src, i):
        return Token("name", m[0], line, i, m.end()), m.end(), line
    long = _LONG_OPEN.match(src, i)
    if long:
        close = "]" + long[1] + "]"
        end = src.find(close, i)
        if end >= 0:
            body = src[long.end() : end]
            stop = end + len(close)
            return Token("str", src[i:stop], line, i, stop, body.removeprefix("\n")), stop, line + src.count("\n", i, stop)
    for op in _OPS:
        if src.startswith(op, i):
            return Token("op", op, line, i, i + len(op)), i + len(op), line
    return Token("op", ch, line, i, i + 1), i + 1, line


_OPENERS = {"function", "if", "do"}


def block_end(tokens: list[Token], start: int) -> int:
    """tokens[start] 是 function / if / do；回傳對應 `end` 的位置。for 與 while 的 do 就是它們的開頭。"""
    depth = 0
    for j in range(start, len(tokens)):
        t = tokens[j]
        if t.kind == "name":
            if t.text in _OPENERS:
                depth += 1
            elif t.text == "end":
                depth -= 1
                if depth == 0:
                    return j
    raise LuaError(f"第 {tokens[start].line} 行開始的區塊沒有結尾")


Env = Mapping[str, Any]
Resolver = Callable[[str, tuple[Any, ...]], Any]
_BINOPS: dict[str, Callable[[Any, Any], Any]] = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
    "/": lambda a, b: a / b,
    "%": lambda a, b: a % b,
    "//": lambda a, b: a // b,
}


class Evaluator:
    """從 tokens[pos] 開始解析並求值一個運算式；回傳 (值, 下一個 token 的位置)。tokens 不含註解。"""

    def __init__(self, tokens: list[Token], src: str, env: Env, getenv: Callable[[str], str | None]) -> None:
        self.tokens = tokens
        self.src = src
        self.env = env
        self.getenv = getenv

    def evaluate(self, pos: int) -> tuple[Any, int]:
        return self._concat(pos)

    def _at(self, pos: int, *texts: str) -> bool:
        return pos < len(self.tokens) and self.tokens[pos].kind in ("op", "name") and self.tokens[pos].text in texts

    def expect(self, pos: int, text: str) -> int:
        if not self._at(pos, text):
            line = self.tokens[min(pos, len(self.tokens) - 1)].line
            raise LuaError(f"第 {line} 行：預期 {text!r}")
        return pos + 1

    def _concat(self, pos: int) -> tuple[Any, int]:
        left, pos = self._additive(pos)
        if self._at(pos, ".."):
            right, pos = self._concat(pos + 1)
            return _tostr(left) + _tostr(right), pos
        return left, pos

    def _additive(self, pos: int) -> tuple[Any, int]:
        left, pos = self._multiplicative(pos)
        while self._at(pos, "+", "-"):
            op = self.tokens[pos]
            right, pos = self._multiplicative(pos + 1)
            left = _arith(op.text, left, right, op.line)
        return left, pos

    def _multiplicative(self, pos: int) -> tuple[Any, int]:
        left, pos = self._unary(pos)
        while self._at(pos, "*", "/", "%", "//"):
            op = self.tokens[pos]
            right, pos = self._unary(pos + 1)
            left = _arith(op.text, left, right, op.line)
        return left, pos

    def _unary(self, pos: int) -> tuple[Any, int]:
        if self._at(pos, "-"):
            line = self.tokens[pos].line
            value, pos = self._unary(pos + 1)
            return _arith("-", 0, value, line), pos
        return self._primary(pos)

    def _primary(self, pos: int) -> tuple[Any, int]:
        if pos >= len(self.tokens):
            raise LuaError("運算式在檔案結尾被截斷")
        t = self.tokens[pos]
        if t.kind in ("str", "num"):
            return t.value, pos + 1
        if self._at(pos, "("):
            value, pos = self._concat(pos + 1)
            return value, self.expect(pos, ")")
        if self._at(pos, "{"):
            return self._table(pos + 1)
        if t.kind == "name":
            return self._name(pos)
        raise LuaError(f"第 {t.line} 行：不支援的運算式 {t.text!r}")

    def _name(self, pos: int) -> tuple[Any, int]:
        t = self.tokens[pos]
        if t.text in ("true", "false", "nil"):
            return {"true": True, "false": False, "nil": None}[t.text], pos + 1
        if t.text == "function":
            end = block_end(self.tokens, pos)
            last = self.tokens[end]
            return Closure(t.line, last.line, self.src[t.start : last.end]), end + 1
        parts, pos = [t.text], pos + 1
        while self._at(pos, ".") and pos + 1 < len(self.tokens) and self.tokens[pos + 1].kind == "name":
            parts.append(self.tokens[pos + 1].text)
            pos += 2
        name = ".".join(parts)
        if pos < len(self.tokens) and (self.tokens[pos].kind == "str" or self._at(pos, "(", "{")):
            return self._call(name, pos)
        if name not in self.env:
            raise LuaError(f"第 {t.line} 行：查不到變數 {name}")
        return self.env[name], pos

    def _call(self, name: str, pos: int) -> tuple[Any, int]:
        t = self.tokens[pos]
        args: list[Any] = []
        if t.kind == "str":
            args, pos = [t.value], pos + 1
        elif t.text == "{":
            table, pos = self._table(pos + 1)
            args = [table]
        else:
            pos += 1
            while not self._at(pos, ")"):
                value, pos = self._concat(pos)
                args.append(value)
                if self._at(pos, ","):
                    pos += 1
            pos = self.expect(pos, ")")
        if name == "os.getenv":
            value = self.getenv(args[0])
            if value is None:
                raise LuaError(f"第 {t.line} 行：環境變數 {args[0]} 沒有設定")
            return value, pos
        return Call(name, tuple(args)), pos

    def _table(self, pos: int) -> tuple[LuaTable, int]:
        items: list[tuple[str | None, Any]] = []
        while not self._at(pos, "}"):
            t = self.tokens[pos]
            if t.kind == "name" and self._at(pos + 1, "=") and not self._at(pos + 2, "="):
                value, pos = self._concat(pos + 2)
                items.append((t.text, value))
            else:
                value, pos = self._concat(pos)
                items.append((None, value))
            if self._at(pos, ",", ";"):
                pos += 1
        return LuaTable(tuple(items)), self.expect(pos, "}")


def _tostr(value: Any) -> str:
    if isinstance(value, bool) or value is None or not isinstance(value, (str, int, float)):
        raise LuaError(f"無法把 {value!r} 接成字串")
    return value if isinstance(value, str) else str(value)


def _arith(op: str, a: Any, b: Any, line: int) -> Any:
    if isinstance(a, bool) or isinstance(b, bool) or not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise LuaError(f"第 {line} 行：{a!r} {op} {b!r} 不是數字運算")
    return _BINOPS[op](a, b)


_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*$")


def render(value: Any) -> str:
    """把求值後的值寫回 Lua 運算式；字串接起來的結果已經是字面值，所以輸出是自足的。"""
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "nil"
    if isinstance(value, str):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        return f'"{escaped}"'
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, LuaTable):
        if not value.items:
            return "{}"
        parts = [render(v) if k is None else f"{k if _IDENT.match(k) else f'[{render(k)}]'} = {render(v)}" for k, v in value.items]
        return "{ " + ", ".join(parts) + " }"
    if isinstance(value, Call):
        return f"{value.func}({', '.join(render(a) for a in value.args)})"
    raise LuaError(f"無法輸出 {value!r}")
