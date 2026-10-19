"""Router 階段一的語意路：recipe 文字的 embedding、向量快取、查詢的相似度（§12）。

- 模型由 llama-swap 提供（`config/llama-swap.yaml` 的 qwen3-embedding），走 OpenAI 相容的 /v1/embeddings
- 查詢與 recipe 文字都原樣送出。Qwen3-Embedding 建議查詢加 `Instruct: …\nQuery: …` 前綴，但在評估資料上
  不加前綴的代價較低（7 vs 8）、命中句 recall@1 較高（9 vs 8／11），查詢也從約 36 個 token 降到 9 個，
  CPU 上快約 3 倍（2026-10-19，schema/recipe.md §12）。recipe 的 examples 本身就是使用者會說的句子，
  比對是對稱的，大概因此不需要前綴
- 向量一律 L2 正規化，所以內積就是 cosine
- 每份 recipe 的分數是查詢對它每一句文字（examples、title、summary）的最高相似度
- 向量快取在 `<private_data>/index/embeddings.sqlite`，以 sha256(模型名＋文字) 為鍵；隨時可以刪掉重建
"""

import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
import urllib.request
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

# The embedding model runs on the same CPU. OpenBLAS worker threads keep spinning after each matrix
# product and slowed the llama-server query embedding about 4x (118 ms → 31 ms median when limited to
# one thread); one thread does the 18k×1024 product in about 3 ms anyway.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np  # noqa: E402

from . import lint
from .recipe import RecipeBase

log = logging.getLogger("pod.embed")

DEFAULT_URL = "http://127.0.0.1:8080/v1"
DEFAULT_MODEL = "qwen3-embedding"

Ranked = list[tuple[str, float]]


def cache_path(root: Path) -> Path:
    return lint.private_data_dir(root) / "index" / "embeddings.sqlite"


class EmbedError(Exception):
    pass


class Embedder(Protocol):
    model: str

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """回傳 (len(texts), dim) 的 float32 矩陣，每列已 L2 正規化；失敗時丟 EmbedError。"""
        ...


def normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    return (m / np.where(norms == 0, 1, norms)).astype(np.float32)


@dataclass
class HttpEmbedder:
    base_url: str = DEFAULT_URL
    model: str = DEFAULT_MODEL
    timeout: float = 30.0

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        body = json.dumps({"model": self.model, "input": list(texts)}).encode()
        req = urllib.request.Request(f"{self.base_url}/embeddings", body, {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                rows = sorted(json.load(resp)["data"], key=lambda d: d["index"])
            m = np.array([r["embedding"] for r in rows], dtype=np.float32)
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise EmbedError(f"{self.base_url}: {e}") from e
        if m.ndim != 2 or m.shape[0] != len(texts):
            raise EmbedError(f"{self.base_url}: 回傳 {m.shape}，送出 {len(texts)} 句")
        return normalize(m)


def recipe_texts(recipe: RecipeBase) -> list[str]:
    return list(dict.fromkeys([*recipe.match.examples, recipe.title, recipe.summary]))


class VectorCache:
    """sha256(模型名＋文字) → float32 向量。只是快取：刪掉後 `pod-dev index build` 會重算。"""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS vectors (key BLOB PRIMARY KEY, vec BLOB NOT NULL) WITHOUT ROWID")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=30)

    @staticmethod
    def key(model: str, text: str) -> bytes:
        return hashlib.sha256(f"{model}\n{text}".encode()).digest()

    def get(self, model: str, texts: Iterable[str]) -> dict[str, np.ndarray]:
        by_key = {self.key(model, t): t for t in texts}
        found: dict[str, np.ndarray] = {}
        keys = list(by_key)
        with self._connect() as db:
            for i in range(0, len(keys), 500):
                chunk = keys[i : i + 500]
                rows = db.execute(f"SELECT key, vec FROM vectors WHERE key IN ({','.join('?' * len(chunk))})", chunk)
                for k, blob in rows:
                    found[by_key[k]] = np.frombuffer(blob, dtype=np.float32)
        return found

    def put(self, model: str, texts: Sequence[str], vectors: np.ndarray) -> None:
        with self._connect() as db:
            db.executemany(
                "INSERT OR REPLACE INTO vectors VALUES (?, ?)",
                ((self.key(model, t), v.astype(np.float32).tobytes()) for t, v in zip(texts, vectors, strict=True)),
            )


def fill_missing(
    recipes: Iterable[RecipeBase],
    embedder: Embedder,
    cache: VectorCache,
    batch: int = 64,
    progress: Callable[[int, int], None] | None = None,
) -> int:
    """把快取裡還沒有的 recipe 文字算好存進去，回傳新算的句數。中斷後重跑只會補剩下的。"""
    texts = list(dict.fromkeys(t for r in recipes for t in recipe_texts(r)))
    have = cache.get(embedder.model, texts)
    todo = [t for t in texts if t not in have]
    for i in range(0, len(todo), batch):
        chunk = todo[i : i + batch]
        cache.put(embedder.model, chunk, embedder.embed(chunk))
        if progress:
            progress(min(i + batch, len(todo)), len(todo))
    return len(todo)


@dataclass(frozen=True)
class SemanticIndex:
    """每份 recipe 的文字向量排成一個矩陣；同一份 recipe 的列相鄰，用 reduceat 取各自的最大值。"""

    ids: tuple[str, ...]
    starts: np.ndarray
    matrix: np.ndarray

    @classmethod
    def build(cls, recipes: Iterable[RecipeBase], vectors: Mapping[str, np.ndarray]) -> "tuple[SemanticIndex, list[RecipeBase]]":
        """只收文字全部有向量的 recipe；其餘回傳給呼叫端補算。"""
        ids: list[str] = []
        starts: list[int] = []
        rows: list[np.ndarray] = []
        missing: list[RecipeBase] = []
        for r in recipes:
            texts = recipe_texts(r)
            if not all(t in vectors for t in texts):
                missing.append(r)
                continue
            ids.append(r.id)
            starts.append(len(rows))
            rows.extend(vectors[t] for t in texts)
        matrix = np.vstack(rows) if rows else np.zeros((0, 0), dtype=np.float32)
        return cls(tuple(ids), np.array(starts, dtype=np.intp), matrix), missing

    def __len__(self) -> int:
        return len(self.ids)

    def search(self, qvec: np.ndarray, k: int) -> Ranked:
        if not self.ids:
            return []
        best = np.maximum.reduceat(self.matrix @ qvec, self.starts)
        k = min(k, len(best))
        top = np.argpartition(-best, k - 1)[:k]
        top = top[np.lexsort((top, -best[top]))]
        return [(self.ids[i], float(best[i])) for i in top]


def load_index(recipes: list[RecipeBase], embedder_model: str, cache: VectorCache) -> "tuple[SemanticIndex, list[RecipeBase]]":
    texts = {t for r in recipes for t in recipe_texts(r)}
    return SemanticIndex.build(recipes, cache.get(embedder_model, texts))


class SemanticLeg:
    """daemon 查詢時用的語意路。

    embedder 失敗時 search 回 None，router 就只用 FTS；之後每隔 retry_after 秒再試一次，
    狀態改變時各記一行 log。index 可以在背景補算完後整個換掉（換參考本身是原子的）。
    """

    def __init__(
        self,
        embedder: Embedder,
        index: SemanticIndex,
        retry_after: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.embedder = embedder
        self.index = index
        self.retry_after = retry_after
        self._clock = clock
        self._down_until: float | None = None

    @property
    def available(self) -> bool:
        return self._down_until is None

    def search(self, query: str, k: int) -> Ranked | None:
        if self._down_until is not None and self._clock() < self._down_until:
            return None
        try:
            qvec = self.embedder.embed([query])[0]
        except EmbedError as e:
            if self._down_until is None:
                log.warning("embedding unavailable, matching with FTS only: %s", e)
            self._down_until = self._clock() + self.retry_after
            return None
        if self._down_until is not None:
            log.info("embedding available again")
            self._down_until = None
        return self.index.search(qvec, k)

    def fill_in_background(self, recipes: list[RecipeBase], cache: VectorCache) -> threading.Thread:
        """補算缺少的向量，算完換上新的 index；embedder 不通時等 retry_after 秒再試。
        每批只送幾句，查詢的 embedding 才不會排在一大批後面。"""

        def work() -> None:
            while True:
                try:
                    n = fill_missing(recipes, self.embedder, cache, batch=8)
                except EmbedError as e:
                    log.warning("could not embed the missing recipe texts, retrying in %.0fs: %s", self.retry_after, e)
                    time.sleep(self.retry_after)
                    continue
                self.index, missing = load_index(recipes, self.embedder.model, cache)
                log.info("embedded %d texts; semantic index covers %d recipes (%d missing)", n, len(self.index), len(missing))
                return

        thread = threading.Thread(target=work, name="embed-fill", daemon=True)
        thread.start()
        return thread
