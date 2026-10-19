"""playbook（§8）裡不需要 I/O 的部分：rule 的比對與 collect 的 trim。執行順序在 brain.py。"""

import json
import math
import re
from collections import Counter
from collections.abc import Mapping
from typing import Any

from .recipe import AllCase, FieldCond, MatchCond, Trim
from .template import Scope, Unbound, render_regex

Cond = MatchCond | FieldCond


def _field(data: Any, path: str) -> Any:
    for part in path.split("."):
        if not isinstance(data, dict) or part not in data:
            return None
        data = data[part]
    return data


def holds(cond: Cond, vars: Mapping[str, str], scope: Scope) -> bool:
    """regex 裡的 `{slot}` 會 escape；引用到還沒有值的名稱時，這個條件不成立。"""
    text = vars.get(cond.var, "")
    if isinstance(cond, FieldCond):
        try:
            return _field(json.loads(text), cond.field) == cond.equals
        except json.JSONDecodeError:
            return False
    try:
        pattern = render_regex(cond.match, scope)
    except Unbound:
        return False
    return (re.search(pattern, text) is not None) != cond.negate


def case_holds(case: MatchCond | FieldCond | AllCase, vars: Mapping[str, str], scope: Scope) -> bool:
    if isinstance(case, AllCase):
        return all(holds(c, vars, scope) for c in case.all)
    return holds(case, vars, scope)


def _approx_tokens(line: str) -> int:
    return math.ceil(len(line.encode("utf-8")) / 4)


def trim(text: str, spec: Trim) -> list[str]:
    lines = text.splitlines()
    if spec.grep:
        pattern = re.compile(spec.grep)
        ctx = spec.context or 0
        keep = sorted(
            {j for i, line in enumerate(lines) if pattern.search(line) for j in range(max(0, i - ctx), min(len(lines), i + ctx + 1))}
        )
        lines = [lines[j] for j in keep]
    if spec.dedupe:
        counts = Counter(lines)
        lines = [f"{line} ×{counts[line]}" if counts[line] > 1 else line for line in dict.fromkeys(lines)]
    if spec.head:
        lines = lines[: spec.head]
    if spec.tail:
        lines = lines[-spec.tail :]
    if spec.max_tokens:
        while lines and sum(map(_approx_tokens, lines)) > spec.max_tokens:
            lines.pop(0)
    return lines
