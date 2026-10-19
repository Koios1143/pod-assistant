"""所有匯入器共用的輸出端：模型 → TOML 文字 → 以目錄為單位原子地換上。

每個匯入器擁有自己的整個輸出目錄。先寫到旁邊的暫存目錄，再換掉舊目錄，
所以中途失敗不會留下寫到一半的目錄，重跑會收斂到同一個結果。
"""

import re
import shutil
import tomllib
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import tomli_w

from ..recipe import RECIPE_ADAPTER, RecipeBase

_KEY_ORDER = (
    "schema", "id", "kind", "title", "summary", "tags", "trust", "source", "match", "requires",
    "slots", "run", "answer", "steps", "conclusions", "risk", "explain", "after",
)


def is_installed(command: str, which: Callable[[str], str | None]) -> bool:
    return which(command) is not None


@dataclass
class Imported:
    recipes: list[RecipeBase]
    notes: list[str] = field(default_factory=list)


def to_toml(recipe: RecipeBase) -> str:
    data = recipe.model_dump(by_alias=True, exclude_none=True, exclude_defaults=True)
    ordered = {k: data[k] for k in _KEY_ORDER if k in data} | data
    for name, slot in ordered.get("slots", {}).items():
        ordered["slots"][name] = {"type": slot["type"]} | slot
    return tomli_w.dumps(ordered)


def source_time(path: Path) -> datetime:
    """檔案的 mtime，不是現在：來源沒變，輸出就逐位元組相同。"""
    return datetime.fromtimestamp(int(path.stat().st_mtime)).astimezone()


def home_relative(path: Path) -> str:
    try:
        return "~/" + str(path.expanduser().absolute().relative_to(Path.home()))
    except ValueError:
        return str(path)


def slugify(text: str, max_len: int = 40) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug[:max_len].strip("-")


class SlugPool:
    """在一個範圍內發出不重複的 slug；重複的加 -2、-3。順序由呼叫端保證穩定。"""

    def __init__(self) -> None:
        self._taken: set[str] = set()

    def take(self, base: str) -> str:
        slug, n = base, 2
        while slug in self._taken:
            slug, n = f"{base}-{n}", n + 1
        self._taken.add(slug)
        return slug


def relative_path(recipe_id: str) -> Path:
    """id 的第一段是匯入器自己的前綴，目錄已經代表它，所以檔案路徑從第二段開始。"""
    _, _, rest = recipe_id.partition("/")
    return Path(rest + ".toml")


def _leftovers(out: Path) -> list[Path]:
    return [out.with_name(f".{out.name}.{kind}") for kind in ("new", "old")]


def _assert_owned(out: Path) -> None:
    """輸出目錄會被整個換掉，所以只接受空目錄或先前的匯入結果（只有 .toml）。"""
    if out.exists() and not out.is_dir():
        raise SystemExit(f"{out} 不是目錄")
    stray = [p for p in out.rglob("*") if p.is_file() and p.suffix != ".toml"] if out.is_dir() else []
    if stray:
        raise SystemExit(f"{out} 裡有不是 .toml 的檔案（{stray[0]}），拒絕整個換掉；請指定一個專屬的輸出目錄")


def write_tree(out: Path, recipes: Iterable[RecipeBase]) -> int:
    out = out.expanduser().absolute()
    _assert_owned(out)
    new, old = _leftovers(out)
    for p in (new, old):
        shutil.rmtree(p, ignore_errors=True)
    new.mkdir(parents=True)
    count = 0
    try:
        for recipe in sorted(recipes, key=lambda r: r.id):
            path = new / relative_path(recipe.id)
            if path.exists():
                raise ValueError(f"id {recipe.id} 重複，產生了同一個檔案 {path.name}")
            path.parent.mkdir(parents=True, exist_ok=True)
            text = to_toml(recipe)
            if RECIPE_ADAPTER.validate_python(tomllib.loads(text)) != recipe:
                raise ValueError(f"{recipe.id} 序列化後再讀回來不一致")
            path.write_text(text, encoding="utf-8")
            count += 1
        if out.exists():
            out.rename(old)
        new.rename(out)
    except BaseException:
        shutil.rmtree(new, ignore_errors=True)
        raise
    shutil.rmtree(old, ignore_errors=True)
    return count
