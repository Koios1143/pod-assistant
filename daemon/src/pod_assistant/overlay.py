"""LLM 增補的 overlay（§13）：匯入的 recipe 之外另存的 title、summary、examples、keywords。

- 匯入器會整個重建自己的輸出目錄，所以增補不寫回 recipe，而是放在
  `<private_data>/enrich/<與 recipe 相同的相對路徑>`，例如 `enrich/tldr/tar/list-the-contents-of-a-tar.toml`
- overlay 只能有 `Overlay` 列出的欄位（extra="forbid"）：模型的輸出碰不到 run、slots、risk、trust、explain……
- `enrich.source_hash` 是 recipe 自己那些會送進提示的欄位的雜湊；recipe 變了，舊的 overlay 就不套用（lint 報「待重新增補」）
"""

import hashlib
import json
import os
import tomllib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

import tomli_w
from pydantic import Field, StringConstraints, ValidationError

from . import lint
from .errors import describe_errors
from .recipe import RECIPE_ADAPTER, MAX_EXAMPLES, AnswerRecipe, RecipeBase, RecipeId, StrictModel, Text

ENRICHABLE = frozenset({"config", "imported"})

Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class EnrichMeta(StrictModel):
    source_hash: Sha256
    model: Text
    generated_at: datetime


class OverlayMatch(StrictModel):
    examples: list[Text] = []
    keywords: list[Text] = []


class Overlay(StrictModel):
    id: RecipeId
    enrich: EnrichMeta
    title: Text | None = None
    summary: Text | None = None
    match: OverlayMatch = Field(default_factory=OverlayMatch)


def _argv_text(argv: list[Any]) -> str:
    parts = []
    for item in argv:
        if isinstance(item, dict):
            parts.append("[" + " ".join(item["argv"]) + "]")
        else:
            parts.append(item)
    return " ".join(parts)


def _commands(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        if isinstance(node.get("argv"), list):
            yield _argv_text(node["argv"])
        if isinstance(node.get("shell"), str):
            yield node["shell"]
        for k, v in node.items():
            if k != "argv":
                yield from _commands(v)
    elif isinstance(node, list):
        for v in node:
            yield from _commands(v)


def prompt_fields(recipe: RecipeBase) -> dict[str, Any]:
    """送進增補提示的 recipe 欄位；source_hash 就是它的雜湊，所以兩者不會不同步。"""
    dump = recipe.model_dump(by_alias=True, exclude_none=True)
    fields: dict[str, Any] = {
        "id": recipe.id,
        "kind": recipe.kind,
        "title": recipe.title,
        "summary": recipe.summary,
        "examples": list(recipe.match.examples),
        "keywords": list(recipe.match.keywords),
        "commands": list(_commands({k: dump[k] for k in ("run", "answer", "steps") if k in dump})),
    }
    if isinstance(recipe, AnswerRecipe) and isinstance(recipe.answer.data.get("keys"), str):
        fields["keys"] = recipe.answer.data["keys"]
    return fields


def source_hash(recipe: RecipeBase) -> str:
    text = json.dumps(prompt_fields(recipe), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def _dedupe(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for item in items:
        key = item.strip().casefold()
        if key and key not in seen:
            seen.add(key)
            out.append(item.strip())
    return out


def merge(recipe: RecipeBase, overlay: Overlay) -> RecipeBase:
    """title、summary 取代；被取代的原文留在 examples；examples 原本的在前、去重、最多 10 句；keywords 取聯集。"""
    replaced = [old for old, new in ((recipe.title, overlay.title), (recipe.summary, overlay.summary)) if new and new != old]
    examples = _dedupe([*recipe.match.examples, *replaced, *overlay.match.examples])[:MAX_EXAMPLES]
    data = recipe.model_dump(by_alias=True, exclude_none=True)
    data["title"] = overlay.title or recipe.title
    data["summary"] = overlay.summary or recipe.summary
    data["match"]["examples"] = examples
    data["match"]["keywords"] = _dedupe([*recipe.match.keywords, *overlay.match.keywords])
    return RECIPE_ADAPTER.validate_python(data)


@dataclass(frozen=True)
class OverlayDirs:
    """recipes：private 的 recipe 目錄；enrich：overlay 的目錄。overlay 的相對路徑與 recipe 相同。"""

    recipes: Path
    enrich: Path

    @classmethod
    def for_root(cls, root: Path) -> "OverlayDirs":
        base = lint.private_data_dir(root)
        return cls(base / "recipes", base / "enrich")

    def path_for(self, recipe_path: Path) -> Path | None:
        try:
            rel = recipe_path.resolve().relative_to(self.recipes.resolve())
        except ValueError:
            return None
        return self.enrich / rel


def read(path: Path) -> Overlay:
    """overlay 檔是系統邊界：格式不對丟 ValueError，訊息是繁中。"""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, OSError) as exc:
        raise ValueError(f"無法讀取 TOML：{exc}") from exc
    try:
        return Overlay.model_validate(data)
    except ValidationError as exc:
        raise ValueError("；".join(f"{loc}: {msg}" if loc else msg for loc, msg in describe_errors(exc))) from exc


def write(path: Path, overlay: Overlay) -> None:
    """先寫到同一個目錄的暫存檔再 rename：中斷時不會留下寫到一半的 overlay。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(tomli_w.dumps(overlay.model_dump(mode="json", exclude_none=True)), encoding="utf-8")
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


@dataclass
class Applied:
    items: list[lint.Loaded]
    broken: list[lint.Finding]
    stale: list[Path]


def apply(items: Iterable[lint.Loaded], dirs: OverlayDirs) -> Applied:
    """套用符合的 overlay。過期的（雜湊不同）不套用、列在 stale；壞掉的不套用、回報成錯誤。"""
    result = Applied([], [], [])
    for item in items:
        path = dirs.path_for(item.path) if item.recipe.trust in ENRICHABLE else None
        if path is None or not path.is_file():
            result.items.append(item)
            continue
        try:
            ov = read(path)
            if ov.id != item.recipe.id:
                raise ValueError(f"overlay 的 id 是「{ov.id}」，recipe 是「{item.recipe.id}」")
            current = ov.enrich.source_hash == source_hash(item.recipe)
            merged = merge(item.recipe, ov) if current else item.recipe
        except ValueError as exc:
            result.broken.append(lint.Finding(path, "error", "overlay", f"增補檔無法套用：{exc}"))
            result.items.append(item)
            continue
        if not current:
            result.stale.append(path)
        result.items.append(lint.Loaded(item.path, item.private, merged))
    return result


def preparer(dirs: OverlayDirs) -> lint.Prepare:
    def prepare(items: list[lint.Loaded]) -> tuple[list[lint.Loaded], list[lint.Finding], int]:
        applied = apply(items, dirs)
        return applied.items, applied.broken, len(applied.stale)

    return prepare
