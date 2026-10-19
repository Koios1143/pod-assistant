"""Recipe 模板（§3）：`{slot}` 與 `{slot|filter}`。

lint 檢查引用、執行時代入值，都經過這裡的同一個 REF，兩邊不會對「什麼算引用」有不同看法。
代入方式依用途不同：說話的文字直接代入、argv 每個引用維持單一元素、shell 會 shell-quote、regex 會 escape。
"""

import posixpath
import re
import shlex
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from .recipe import ConditionalArgv, Scalar

# `${name}` 是 shell 變數；數字開頭的 `{2,3}` 是 regex 量詞；兩者都不是引用。
REF = re.compile(r"(?<!\$)\{([A-Za-z_][A-Za-z0-9_]*)(?:\|([A-Za-z0-9_]+))?\}")


def _stem(path: str) -> str:
    name = posixpath.basename(path)
    stem, dot, _ = name.rpartition(".")
    return stem if dot and stem else name


def _ext(path: str) -> str:
    name = posixpath.basename(path)
    stem, dot, ext = name.rpartition(".")
    return ext if dot and stem else ""


FILTERS: dict[str, Callable[[str], str]] = {
    "dir": lambda p: posixpath.dirname(p) or ".",
    "name": posixpath.basename,
    "stem": _stem,
    "ext": _ext,
}


@dataclass(frozen=True)
class Ref:
    name: str
    filter: str | None


def refs(text: str) -> Iterator[Ref]:
    for m in REF.finditer(text):
        yield Ref(m[1], m[2])


class Unbound(LookupError):
    """模板引用了目前沒有值的名稱。"""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


Scope = Mapping[str, Scalar]


def scalar_text(value: Scalar) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _substitute(text: str, scope: Scope, quote: Callable[[str], str]) -> str:
    def one(m: re.Match[str]) -> str:
        if m[1] not in scope:
            raise Unbound(m[1])
        value = scalar_text(scope[m[1]])
        if m[2]:
            value = FILTERS[m[2]](value)
        return quote(value)

    return REF.sub(one, text)


def render_text(text: str, scope: Scope) -> str:
    return _substitute(text, scope, lambda v: v)


def render_shell(text: str, scope: Scope) -> str:
    return _substitute(text, scope, shlex.quote)


def render_regex(text: str, scope: Scope) -> str:
    return _substitute(text, scope, re.escape)


def has_value(scope: Scope, name: str) -> bool:
    return name in scope and scope[name] != ""


def render_argv(items: Sequence[str | ConditionalArgv], scope: Scope) -> list[str]:
    """每個元素各自代入，所以值裡的空白、引號都留在同一個 argv 元素裡；條件片段只在 slot 有值時加入。"""
    out: list[str] = []
    for item in items:
        if isinstance(item, ConditionalArgv):
            if has_value(scope, item.if_):
                out.extend(render_text(a, scope) for a in item.argv)
        else:
            out.append(render_text(item, scope))
    return out
