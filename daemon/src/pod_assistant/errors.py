"""把 pydantic 的 ValidationError 轉成繁體中文的 (位置, 訊息)。"""

from pydantic import ValidationError

_MESSAGES = {
    "missing": lambda e: "缺少必填欄位",
    "extra_forbidden": lambda e: "不認得的欄位（是不是打錯字了？）",
    "too_short": lambda e: f"至少需要 {e['ctx']['min_length']} 項",
    "too_long": lambda e: f"最多只能有 {e['ctx']['max_length']} 項",
    "string_too_short": lambda e: "不能是空字串",
    "string_pattern_mismatch": lambda e: f"格式不符（需符合 {e['ctx']['pattern']}）",
    "literal_error": lambda e: f"只能是 {e['ctx']['expected']}",
    "union_tag_invalid": lambda e: f"不支援的值 {e['input']!r}，可用：{e['ctx']['expected_tags']}",
    "union_tag_not_found": lambda e: "缺少用來判斷類型的欄位",
    "string_type": lambda e: "必須是字串",
    "int_type": lambda e: "必須是整數",
    "bool_type": lambda e: "必須是布林值",
    "list_type": lambda e: "必須是陣列",
    "dict_type": lambda e: "必須是表（table）",
    "value_error": lambda e: str(e["ctx"]["error"]),
}


def describe_errors(exc: ValidationError) -> list[tuple[str, str]]:
    out = []
    for e in exc.errors():
        loc = e["loc"] if e["type"].startswith("union_tag") else _strip_tags(e["loc"])
        describe = _MESSAGES.get(e["type"])
        out.append((".".join(map(str, loc)), describe(e) if describe else e["msg"]))
    return out


def _is_union_site(path: list) -> bool:
    """path 這個位置的值是帶 tag 的聯集（見 recipe.py），pydantic 會在其後插入 tag。"""
    last = path[-1]
    if len(path) == 1:
        return last == "run"
    return (
        (len(path) == 2 and path[0] in ("slots", "steps"))
        or last in ("fix", "check")
        or (path[-2] in ("cases", "all") and isinstance(last, int))
    )


def _strip_tags(loc: tuple) -> list:
    """去掉 pydantic 插在聯集後的 tag，讓位置對應到檔案裡的欄位。"""
    if loc and loc[0] in ("command", "playbook", "answer"):
        loc = loc[1:]
    path: list = []
    skip_next = False
    for part in loc:
        if skip_next:
            skip_next = False
            continue
        path.append(part)
        skip_next = _is_union_site(path)
    return path
