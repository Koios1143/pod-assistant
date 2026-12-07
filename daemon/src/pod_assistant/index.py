"""Router 階段一的關鍵字路：recipe 語料上的 SQLite FTS5 索引。

三種斷詞，差別在中文：
- trigram：FTS5 內建，直接吃原文；少於 3 字的詞比對不到（多數中文詞是 2 字）。
- bigram：中文切成相鄰兩字、ASCII 單字整個保留並轉小寫，交給 unicode61。
- char：中文逐字切，其餘同 bigram。
"""

import re
import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from . import lint, overlay
from .recipe import RecipeBase

_RUN = re.compile(r"[A-Za-z0-9]+|[㄀-ㄯ㐀-䶿一-鿿豈-﫿]+")
_ASCII = re.compile(r"[A-Za-z0-9]+$")

FIELDS = ("id", "title", "summary", "keywords", "examples")


@dataclass(frozen=True)
class Weights:
    """bm25 的欄位權重，順序同 FIELDS。"""

    id: float = 1.0
    title: float = 1.0
    summary: float = 1.0
    keywords: float = 1.0
    examples: float = 1.0

    def as_tuple(self) -> tuple[float, ...]:
        return (self.id, self.title, self.summary, self.keywords, self.examples)


@dataclass(frozen=True)
class TrustPrior:
    """bm25 分數之後再乘上的倍數，依 recipe 的 trust。預設值由 `pod-dev eval route --grid` 量出來。"""

    curated: float = 1.0
    config: float = 1.0
    imported: float = 1.0
    draft: float = 1.0

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.curated, self.config, self.imported, self.draft)


def _cjk_grams(run: str, n: int) -> list[str]:
    if len(run) <= n:
        return [run]
    return [run[i : i + n] for i in range(len(run) - n + 1)]


def _segment(text: str, n: int) -> list[str]:
    tokens: list[str] = []
    for run in _RUN.findall(text):
        tokens.extend([run.lower()] if _ASCII.match(run) else _cjk_grams(run, n))
    return tokens


def _trigram_terms(text: str) -> list[str]:
    tokens: list[str] = []
    for run in _RUN.findall(text):
        if len(run) >= 3:
            tokens.extend(run[i : i + 3] for i in range(len(run) - 2))
    return tokens


@dataclass(frozen=True)
class Tokenizer:
    fts: str
    doc_text: Callable[[str], str]
    query_tokens: Callable[[str], list[str]]


def _spaced(n: int) -> Tokenizer:
    return Tokenizer("unicode61", lambda t: " ".join(_segment(t, n)), lambda q: _segment(q, n))


TOKENIZERS: dict[str, Tokenizer] = {
    "trigram": Tokenizer("trigram", lambda t: t, _trigram_terms),
    "bigram": _spaced(2),
    "char": _spaced(1),
}


def match_expr(tokens: Iterable[str]) -> str:
    """每個 token 加引號成為字面字串，再用 OR 串起來；token 只會是字母數字或漢字，引號跳脫只是保險。"""
    unique = dict.fromkeys(tokens)
    return " OR ".join('"' + t.replace('"', '""') + '"' for t in unique)


def recipe_fields(recipe: RecipeBase) -> dict[str, str]:
    return {
        "id": recipe.id,
        "title": recipe.title,
        "summary": recipe.summary,
        "keywords": "\n".join(recipe.match.keywords),
        "examples": "\n".join(recipe.match.examples),
    }


def router_roots(root: Path) -> list[Path]:
    """Router 實際會查的語料。schema/examples 是文件，不在其中（它們的 id 和真實產生的 recipe 重複）。"""
    return [p for p in (root / "recipes", lint.private_recipes_dir(root)) if p.is_dir()]


def load_recipes(roots: Iterable[Path], overlays: overlay.OverlayDirs | None = None) -> list[RecipeBase]:
    """載入通過 schema 驗證的 recipe，套用符合的增補（§13）；同 id 時 private_data 勝出，同層重複取第一個。"""
    items = lint.load_files(lint.toml_files(roots)).loaded
    if overlays is not None:
        items = overlay.apply(items, overlays).items
    chosen: dict[str, lint.Loaded] = {}
    for item in items:
        current = chosen.get(item.recipe.id)
        if current is None or (item.private and not current.private):
            chosen[item.recipe.id] = item
    return [item.recipe for item in chosen.values()]


def router_corpus(root: Path, roots: Iterable[Path] = (), enriched: bool = False) -> list[RecipeBase]:
    """Router、評估、向量快取用的語料：recipes/ 與 private_data/recipes/（或指定的 roots）。
    enriched 才套用 §13 的增補：2026-10-20 的試跑讓評估代價從 18 變成 61（重掃門檻後 36），所以 daemon 預設不用。"""
    return load_recipes(list(roots) or router_roots(root), overlay.OverlayDirs.for_root(root) if enriched else None)


class RecipeIndex:
    def __init__(
        self,
        recipes: Iterable[RecipeBase],
        tokenizer: str = "bigram",
        weights: Weights = Weights(),
        path: str | Path = ":memory:",
    ) -> None:
        self._tok = TOKENIZERS[tokenizer]
        self._weights = weights.as_tuple()
        self._db = sqlite3.connect(str(path))
        self._db.execute("DROP TABLE IF EXISTS recipes")
        self._db.execute(
            f"CREATE VIRTUAL TABLE recipes USING fts5(recipe_id UNINDEXED, trust UNINDEXED, {', '.join(FIELDS)}, "
            f"tokenize='{self._tok.fts}')"
        )
        for r in recipes:
            fields = recipe_fields(r)
            self._db.execute(
                f"INSERT INTO recipes VALUES (?, ?{', ?' * len(FIELDS)})",
                (r.id, r.trust, *(self._tok.doc_text(fields[f]) for f in FIELDS)),
            )
        self._db.commit()

    def add(self, r: RecipeBase) -> None:
        """執行中加入一份 recipe（學來的作法，design.md §4.11）。"""
        fields = recipe_fields(r)
        self._db.execute(
            f"INSERT INTO recipes VALUES (?, ?{', ?' * len(FIELDS)})",
            (r.id, r.trust, *(self._tok.doc_text(fields[f]) for f in FIELDS)),
        )
        self._db.commit()

    def remove(self, recipe_id: str) -> None:
        self._db.execute("DELETE FROM recipes WHERE recipe_id = ?", (recipe_id,))
        self._db.commit()

    def search(self, query: str, k: int = 5, prior: TrustPrior = TrustPrior()) -> list[tuple[str, float]]:
        """回傳 [(recipe_id, score)]，分數越大越相關（bm25 取負再乘 trust 倍數）；沒有任何 token 可查就回空。"""
        expr = match_expr(self._tok.query_tokens(query))
        if not expr:
            return []
        weights = ", ".join(str(w) for w in (0.0, 0.0, *self._weights))
        rows = self._db.execute(
            f"SELECT recipe_id, -bm25(recipes, {weights}) * CASE trust "
            "WHEN 'curated' THEN ? WHEN 'config' THEN ? WHEN 'imported' THEN ? ELSE ? END AS score "
            "FROM recipes WHERE recipes MATCH ? ORDER BY score DESC, recipe_id LIMIT ?",
            (*prior.as_tuple(), expr, k),
        ).fetchall()
        return [(rid, float(score)) for rid, score in rows]
