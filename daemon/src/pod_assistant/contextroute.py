"""情境路的第一步（#147）：recipe 寫了 `match.context.mime`，而使用者選取的檔案是別種格式時，召回直接拿掉它。

「解壓縮這個」選的是 .zip 或 .tar.gz，句子一模一樣（r011／r012）；只靠句子分不出來。格式由副檔名判斷（mimetypes，
不讀檔案：評估資料的路徑不存在，選取的檔案也可能在遠端掛載上）。只拿掉，不加分：沒寫 mime 的 recipe 不受影響。
"""

import mimetypes
from collections.abc import Mapping, Sequence
from typing import Any

from .recipe import RecipeBase

FILE_KEYS = ("selection.file", "clipboard.file")


def selected_mime(context: Mapping[str, Any]) -> str | None:
    for key in FILE_KEYS:
        if isinstance(path := context.get(key), str) and path:
            mime, _ = mimetypes.guess_type(path)
            return mime
    return None


def mismatched(recipe: RecipeBase, context: Mapping[str, Any]) -> bool:
    wanted = recipe.match.context.mime if recipe.match.context else []
    mime = selected_mime(context) if wanted else None
    if not wanted or mime is None:
        return False
    return not any(w == mime or (w.endswith("/*") and mime.startswith(w[:-1])) for w in wanted)


def drop_mismatched(
    ranked: Sequence[tuple[str, float]] | None, recipes: Mapping[str, RecipeBase], context: Mapping[str, Any] | None,
) -> list[tuple[str, float]] | None:
    if ranked is None or not context:
        return None if ranked is None else list(ranked)
    return [(rid, s) for rid, s in ranked if rid not in recipes or not mismatched(recipes[rid], context)]
