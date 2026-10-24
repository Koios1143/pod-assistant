"""離線 Arch Wiki（arch-wiki-lite）當知識庫：工具模式的 search_wiki 與 read_section（design.md §6）。

- 來源是 `/usr/share/doc/arch-wiki/text/`：`index` 每行「語言/標題 頁碼」，`arch-wiki.txt.gz` 每行「頁碼:文字」，
  是整頁 HTML 轉成的純文字（含目錄、側欄），連結寫成 `@@b…@@w`
- 只收英文頁：正體中文只有 45 頁，而且中文查詢的二字詞在 FTS 裡會讓它們不論內容都排在前面（2026-10-24 實測）。
  跳過 Category:、Help: 這類命名空間的頁面、消歧義頁，以及別的廠商的硬體頁（約 420 頁筆電、掌機型號，每頁好幾節「See …」，
  會佔滿搜尋結果）；這台電腦的廠商（DMI sys_vendor）的留著
- 章節以目錄為準：目錄列出每個標題的編號與文字，內文裡依序出現的同一行就是標題。內文沒有標題標記，這是唯一可靠的切法
- 不是 recipe：不進 router，只給工具模式查。內容和網頁一樣是資料，不是指令
"""

import gzip
import json
import logging
import re
import sqlite3
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from . import embed, index, lint  # embed 先設好 OPENBLAS_NUM_THREADS 才載入 numpy

import numpy as np  # noqa: E402

log = logging.getLogger("pod.wiki")

WIKI_DIR = Path("/usr/share/doc/arch-wiki/text")
LANGS = ("en",)
DMI_VENDOR = Path("/sys/class/dmi/id/sys_vendor")
# 硬體頁的分類就是廠商名稱（2026-10-24 的 arch-wiki-lite：Lenovo 186 頁、Dell 68、HP 52、ASUS 48 …）
VENDORS = frozenset({
    "Acer", "Apple", "ASUS", "Chrome OS devices", "Clevo", "Dell", "Framework", "Fujitsu", "Gigabyte", "Google", "HP", "Huawei",
    "Lenovo", "LG", "Microsoft", "MSI", "Panasonic", "Razer", "Samsung", "Sony", "System76", "Toshiba", "TUXEDO", "Xiaomi", "Alienware", "GPD",
})
SKIPPED_CATEGORIES = frozenset({"Disambiguation pages"})
_NAMESPACE = re.compile(r"[A-Za-z ]+:")
_LINK = re.compile(r"@@[bw]")
_HASH_TITLE = re.compile(r"[0-9a-f]{32}")
_PACKAGE_LINK = re.compile(r"@@b([a-z0-9][a-z0-9._+-]*)@@w")
_NUMBER = re.compile(r"\d+(?:\.\d+)*")
_BODY_END = ("@@bCategories@@w:", "@@bCategory@@w:", "Hidden categories:", "Retrieved from ")


@dataclass(frozen=True)
class Section:
    """page 是頁面名稱（英文頁不帶語言前綴，底線換成空格）；heading 空字串是導言（第一個標題之前）。
    parents 是上層標題，children 是直接的子標題；body 只有這一節自己的文字，不含子章節。
    links 是這一節裡只有一個小寫字的連結文字：套件連結是這種寫法（`@@bbbswitch@@w`），文章連結多半大寫開頭，
    純文字裡分不出哪個字是程式，所以在拿掉連結標記之前留下來（localize.mentioned 用）。"""

    page: str
    heading: str
    number: str
    parents: tuple[str, ...]
    children: tuple[str, ...]
    body: str
    links: tuple[str, ...] = ()

    @property
    def path(self) -> str:
        return " › ".join((self.page, *self.parents, self.heading) if self.heading else (self.page,))


def page_name(lang: str, title: str) -> str:
    name = title.replace("_", " ")
    return name if lang == "en" else f"{lang}/{name}"


def read_index(wiki_dir: Path = WIKI_DIR, langs: Iterable[str] = LANGS) -> dict[str, str]:
    """頁碼 → 頁面名稱，只留要收的語言與一般頁面。"""
    wanted = set(langs)
    pages: dict[str, str] = {}
    for line in (wiki_dir / "index").read_text(encoding="utf-8", errors="replace").splitlines():
        key, _, number = line.rpartition(" ")
        lang, _, title = key.partition("/")
        if lang in wanted and title and not _NAMESPACE.match(title):
            pages[number] = page_name(lang, title)
    return pages


def read_pages(wiki_dir: Path = WIKI_DIR, langs: Iterable[str] = LANGS) -> Iterator[tuple[str, list[str]]]:
    """(頁面名稱, 原始的行)；頁面在 gz 裡是連續的。"""
    pages = read_index(wiki_dir, langs)
    current, lines = None, []
    with gzip.open(wiki_dir / "arch-wiki.txt.gz", "rt", encoding="utf-8", errors="replace") as f:
        for raw in f:
            number, _, text = raw.rstrip("\n").partition(":")
            if number != current:
                if current in pages:
                    yield pages[current], lines
                current, lines = number, []
            lines.append(text)
    if current in pages:
        yield pages[current], lines


def categories(lines: list[str]) -> tuple[str, ...]:
    """頁尾的分類：只有一個時寫在同一行（`Category: X`），多個時一行一個接在 `Categories:` 後面。"""
    for k, line in enumerate(lines):
        text = line.strip()
        if text.startswith("@@bCategory@@w:"):
            return (_LINK.sub("", text.split(":", 1)[1]).strip(),)
        if text.startswith("@@bCategories@@w:"):
            found: list[str] = []
            for following in lines[k + 1 :]:
                text = following.strip()
                if not text:
                    continue
                if not text.startswith("@@b"):
                    break
                found.append(_LINK.sub("", text))
            return tuple(found)
    return ()


def machine_vendor(path: Path = DMI_VENDOR) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def wanted(page: str, cats: Iterable[str], lead: str, vendor: str) -> bool:
    """不收消歧義頁、標題是雜湊值的頁（其他語言的頁面混進 en/），以及別的廠商的硬體頁。
    硬體頁：分類是廠商，或導言裡有硬體表（「Hardware PCI/USB ID Working?」，廠商不在 VENDORS 時靠它認出來）。"""
    cats = set(cats)
    if cats & SKIPPED_CATEGORIES or _HASH_TITLE.fullmatch(page):
        return False
    if not (cats & VENDORS or "PCI/USB ID" in lead):
        return True
    v = vendor.casefold()
    return bool(v) and (page.casefold().startswith(v) or any(c.casefold() == v for c in cats))


def _toc(lines: list[str]) -> tuple[list[tuple[str, str]], int]:
    """目錄的 (編號, 標題)，以及目錄結束的位置；沒有目錄時回 ([], 0)。
    目錄每一項是 `@@b`、編號、標題、`@@w` 各一行（中間夾著空行）；導言那一項沒有編號。"""
    try:
        end = next(i for i, line in enumerate(lines) if line.strip() == "Toggle the table of contents")
    except StopIteration:
        return [], 0
    entries: list[tuple[str, str]] = []
    item: list[str] | None = None
    for line in lines[:end]:
        text = line.strip()
        if text == "@@b":
            item = []
        elif text == "@@w":
            if item and len(item) >= 2 and _NUMBER.fullmatch(item[0]):
                entries.append((item[0], " ".join(item[1:])))
            item = None
        elif item is not None and text:
            item.append(text)
    return entries, end


def _clean(lines: list[str]) -> str:
    """去掉連結標記與多餘的空行；保留行首縮排（設定檔、程式碼）。"""
    out: list[str] = []
    for line in lines:
        line = _LINK.sub("", line).rstrip()
        if line.strip() or (out and out[-1]):
            out.append(line if line.strip() else "")
    return "\n".join(out).strip("\n")


def parse_page(page: str, lines: list[str]) -> list[Section]:
    toc, toc_end = _toc(lines)
    try:
        start = next(i for i in range(toc_end, len(lines)) if lines[i].strip() == "From ArchWiki") + 1
    except StopIteration:
        return []
    end = next((i for i in range(start, len(lines)) if lines[i].strip().startswith(_BODY_END)), len(lines))
    headings = [_LINK.sub("", title) for _, title in toc]
    # 內文依序切開：下一個要找的標題出現時開新的一節
    bodies: list[list[str]] = [[]]
    j = 0
    for line in lines[start:end]:
        if j < len(headings) and _LINK.sub("", line).strip() == headings[j]:
            bodies.append([])
            j += 1
        else:
            bodies[-1].append(line)
    numbers = [number for number, _ in toc[:j]]
    by_number = dict(zip(numbers, headings))
    def links(lines: list[str]) -> tuple[str, ...]:
        return tuple(dict.fromkeys(m for line in lines for m in _PACKAGE_LINK.findall(line)))

    top = tuple(h for n, h in zip(numbers, headings) if "." not in n)
    sections = [Section(page, "", "", (), top, _clean(bodies[0]), links(bodies[0]))]
    for k, number in enumerate(numbers):
        parts = number.split(".")
        parents = tuple(by_number[".".join(parts[:i])] for i in range(1, len(parts)) if ".".join(parts[:i]) in by_number)
        children = tuple(h for n, h in zip(numbers, headings) if n.rpartition(".")[0] == number)
        sections.append(Section(page, headings[k], number, parents, children, _clean(bodies[k + 1]), links(bodies[k + 1])))
    return sections


def parse(wiki_dir: Path = WIKI_DIR, langs: Iterable[str] = LANGS, vendor: str | None = None) -> Iterator[Section]:
    """vendor 是這台電腦的廠商（預設讀 DMI）；別的廠商的硬體頁不收。"""
    vendor = machine_vendor() if vendor is None else vendor
    for page, lines in read_pages(wiki_dir, langs):
        sections = parse_page(page, lines)
        if sections and wanted(page, categories(lines), sections[0].body, vendor):
            yield from sections


# ── 索引 ──────────────────────────────────────────────────────────────────────
# private_data/index/ 底下三個檔案，都可以刪掉重建（`pod-dev wiki build`）：
# - wiki.sqlite：章節表與 FTS5（bigram 斷詞，和 recipe 的關鍵字路一樣；正體中文的頁面也查得到）
# - wiki-vectors.npy：每一節一列的 embedding，列號＝章節表的 rowid − 1；daemon 以 mmap 讀，不佔常駐記憶體
# - wiki-embeddings.sqlite：向量快取（embed.VectorCache），wiki 更新後重建只算改過的章節
# 2026-10-24：2179 頁、34984 節；CPU 上每秒約 1.7 節（約 6 小時），dGPU 上另開一個 llama-server 約 5 分鐘，
# 兩邊的向量 cosine 0.9997，查詢仍走 CPU 的常駐服務

EMBED_CHARS = 1200  # 每一節送去 embedding 的長度：路徑加內文的開頭（常駐服務每個 slot 512 token）
SUMMARY_CHARS = 160
SEARCH_K = 5
PER_PAGE = 2  # 結果裡同一頁最多幾節，其餘留給別的頁面
POOL = 50
RRF_K = 60
# 查詢對章節是不對稱的比對（問句對說明文字），照 Qwen3-Embedding 的建議加 instruct；recipe 的語意路不加（embed.py）。
# 2026-10-24 十句中文、英文查詢的前 4 名：不加時「關閉獨顯」全是無關的頁面，加了之後是 Hybrid graphics › Fully power down
# discrete GPU；自己寫的 Arch 專用說法沒有比較好，用官方的通用寫法
QUERY_INSTRUCT = "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: {}"
# 只有一句「See 別的頁面」的小節（硬體頁、總覽頁很多）：讀得到，但不佔搜尋結果的名額
_POINTER = re.compile(r"(?:See|Main article:|For more information,? see)\b[^\n]{0,150}$", re.IGNORECASE)


def index_paths(root: Path) -> tuple[Path, Path, Path]:
    base = lint.private_data_dir(root) / "index"
    return base / "wiki.sqlite", base / "wiki-vectors.npy", base / "wiki-embeddings.sqlite"


def embed_text(s: Section) -> str:
    body = s.body or ("Subsections: " + "; ".join(s.children) if s.children else "")
    return f"{s.path}\n{body}"[:EMBED_CHARS]


def summary(body: str) -> str:
    text = " ".join(body.split())
    return text if len(text) <= SUMMARY_CHARS else text[: SUMMARY_CHARS - 1] + "…"


# 小寫連結有的是程式（bbswitch、gdisk），有的是連到別頁某一節的普通字（install、restart、enable 各出現兩、三百次）。
# 2026-10-24 量的：普通字在整份 Wiki 的純文字裡出現上千次（install 2967、enable 2010），程式少（bbswitch 36、light 99、gdisk 72）
COMMON_WORD = 50
_WORD = re.compile(r"(?<![\w./-])[a-z][a-z0-9._+-]*[a-z0-9]")
_AUR_MARK = re.compile(r"\b([a-z0-9][a-z0-9._+-]*)AUR\b")
_COMMAND = re.compile(r"^\s*[$#]\s+(?:sudo\s+)?([a-z0-9][a-z0-9._+-]*)", re.MULTILINE)


def program_links(sections: Sequence[Section], repo_names: frozenset[str]) -> list[tuple[str, ...]]:
    """每一節的連結裡算程式的：不是任何一頁的名稱，而且是官方套件、在 Wiki 某處以套件的方式出現過
    （「XAUR」、指令行的第一個字），或在純文字裡少見（COMMON_WORD）。會留下少數概念詞（swappiness），擋掉 install、restart 這類。"""
    pages = {s.page.casefold() for s in sections}
    counts: dict[str, int] = {}
    package_like: set[str] = set()
    for s in sections:
        for w in _WORD.findall(s.body):
            counts[w] = counts.get(w, 0) + 1
        package_like.update(_AUR_MARK.findall(s.body), _COMMAND.findall(s.body))

    def keep(word: str) -> bool:
        return word.casefold() not in pages and (word in repo_names or word in package_like or counts.get(word, 0) < COMMON_WORD)

    return [tuple(w for w in s.links if keep(w)) for s in sections]


def build(
    sections: Sequence[Section], embedder: embed.Embedder, root: Path, batch: int = 32,
    progress: Callable[[int, int], None] | None = None, repo_names: frozenset[str] = frozenset(),
) -> int:
    """寫出三個索引檔，回傳新算的向量數。中斷後重跑只補沒算的（向量快取）；索引檔寫完才換上，daemon 不會讀到一半的。"""
    db_path, vec_path, cache_path = index_paths(root)
    cache = embed.VectorCache(cache_path)
    texts = [embed_text(s) for s in sections]
    have = cache.get(embedder.model, texts)
    todo = list(dict.fromkeys(t for t in texts if t not in have))
    for i in range(0, len(todo), batch):
        chunk = todo[i : i + batch]
        cache.put(embedder.model, chunk, embedder.embed(chunk))
        if progress:
            progress(min(i + batch, len(todo)), len(todo))
    vectors = cache.get(embedder.model, texts)
    matrix = np.vstack([vectors[t] for t in texts]) if texts else np.zeros((0, 0), dtype=np.float32)

    tmp_db, tmp_vec = db_path.with_suffix(".sqlite.tmp"), vec_path.with_suffix(".tmp.npy")
    tmp_db.unlink(missing_ok=True)
    tok = index.TOKENIZERS["bigram"]
    links = program_links(sections, repo_names)
    with closing(sqlite3.connect(tmp_db)) as db:
        db.execute(
            "CREATE TABLE sections (id INTEGER PRIMARY KEY, page TEXT NOT NULL, heading TEXT NOT NULL, number TEXT NOT NULL, "
            "parents TEXT NOT NULL, children TEXT NOT NULL, body TEXT NOT NULL, links TEXT NOT NULL)"
        )
        db.execute("CREATE INDEX sections_page ON sections (page COLLATE NOCASE)")
        db.execute("CREATE VIRTUAL TABLE sections_fts USING fts5(path, body, tokenize='unicode61')")
        db.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.executemany("INSERT INTO meta VALUES (?, ?)", [("model", embedder.model), ("count", str(len(sections)))])
        for i, s in enumerate(sections, start=1):
            db.execute(
                "INSERT INTO sections VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    i, s.page, s.heading, s.number, json.dumps(s.parents, ensure_ascii=False), json.dumps(s.children, ensure_ascii=False),
                    s.body, json.dumps(links[i - 1]),
                ),
            )
            db.execute("INSERT INTO sections_fts (rowid, path, body) VALUES (?, ?, ?)", (i, tok.doc_text(s.path), tok.doc_text(s.body)))
        db.commit()
    np.save(tmp_vec, matrix.astype(np.float32))
    tmp_db.replace(db_path)
    tmp_vec.replace(vec_path)
    return len(todo)


@dataclass(frozen=True)
class Hit:
    page: str
    section: str  # 標題的路徑（不含頁面名稱）；導言是空字串
    summary: str


class Ambiguous(Exception):
    """同一頁有好幾節同名（例如兩個 Troubleshooting），candidates 是它們的路徑。"""

    def __init__(self, candidates: list[str]) -> None:
        super().__init__(candidates)
        self.candidates = candidates


@dataclass(frozen=True)
class Found:
    page: str
    section: str
    text: str  # 這一節與它所有子章節的內文，子章節前面加「## 路徑」
    children: tuple[str, ...]
    parents: tuple[str, ...] = ()
    heading: str = ""
    links: tuple[str, ...] = ()  # 這一節與收進 text 的子章節裡算程式的連結（program_links）
    skipped: tuple[str, ...] = ()  # skip 拿掉的子章節（路徑）


# (頁面, 上層標題, 標題) → 要不要拿掉；local 問題用它拿掉和這台衝突的章節（localize.conflicts）
Skip = Callable[[str, tuple[str, ...], str], bool]


def _section_path(parents: Sequence[str], heading: str) -> str:
    return " › ".join((*parents, heading)) if heading else ""


class WikiIndex:
    """daemon 用的查詢端：FTS5 與 embedding 各取前 POOL 名，RRF 合併。embedder 不通時只用 FTS。"""

    def __init__(self, db_path: Path, vec_path: Path, embedder: embed.Embedder | None) -> None:
        self._db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, check_same_thread=False)
        self._matrix = np.load(vec_path, mmap_mode="r")
        self._embedder = embedder
        self._tok = index.TOKENIZERS["bigram"]
        self._pages: frozenset[str] | None = None
        model = self._db.execute("SELECT value FROM meta WHERE key = 'model'").fetchone()
        if embedder is not None and model and model[0] != embedder.model:
            log.warning("wiki vectors were built with %s, queries use %s; matching with FTS only", model[0], embedder.model)
            self._embedder = None

    @classmethod
    def open(cls, root: Path, embedder: embed.Embedder | None) -> "WikiIndex | None":
        db_path, vec_path, _ = index_paths(root)
        if not (db_path.is_file() and vec_path.is_file()):
            return None
        return cls(db_path, vec_path, embedder)

    def _fts(self, query: str) -> list[int]:
        expr = index.match_expr(self._tok.query_tokens(query))
        if not expr:
            return []
        rows = self._db.execute(
            "SELECT rowid FROM sections_fts WHERE sections_fts MATCH ? ORDER BY bm25(sections_fts, 3.0, 1.0) LIMIT ?", (expr, POOL),
        )
        return [r for (r,) in rows]

    def _semantic(self, query: str) -> list[int]:
        if self._embedder is None or not len(self._matrix):
            return []
        try:
            qvec = self._embedder.embed([QUERY_INSTRUCT.format(query)])[0]
        except embed.EmbedError as e:
            log.warning("embedding unavailable, searching the wiki with FTS only: %s", e)
            return []
        scores = self._matrix @ qvec
        k = min(POOL, len(scores))
        top = np.argpartition(-scores, k - 1)[:k]
        return [int(i) + 1 for i in top[np.argsort(-scores[top])]]

    def is_page(self, name: str) -> bool:
        """name 是不是某一頁的名稱（不分大小寫）：小寫連結指向文章（kernel → Kernel）時就不是程式。"""
        if self._pages is None:
            self._pages = frozenset(p.casefold() for (p,) in self._db.execute("SELECT DISTINCT page FROM sections"))
        return name.replace("_", " ").casefold() in self._pages

    def vector(self, page: str, parents: Sequence[str], heading: str) -> np.ndarray | None:
        row = self._db.execute(
            "SELECT id FROM sections WHERE page = ? AND heading = ? AND parents = ?", (page, heading, json.dumps(list(parents), ensure_ascii=False)),
        ).fetchone()
        return np.asarray(self._matrix[row[0] - 1]) if row else None

    def search(self, query: str, k: int = SEARCH_K, skip: Skip | None = None) -> list[Hit]:
        fused: dict[int, float] = {}
        for ranked in (self._fts(query), self._semantic(query)):
            for rank, rowid in enumerate(ranked):
                fused[rowid] = fused.get(rowid, 0.0) + 1 / (RRF_K + rank + 1)
        hits: list[Hit] = []
        per_page: dict[str, int] = {}
        for rowid in sorted(fused, key=lambda r: (-fused[r], r)):
            page, heading, parents, body, children = self._db.execute(
                "SELECT page, heading, parents, body, children FROM sections WHERE id = ?", (rowid,),
            ).fetchone()
            if per_page.get(page, 0) >= PER_PAGE or (_POINTER.match(body) and not json.loads(children)):
                continue
            if skip is not None and skip(page, tuple(json.loads(parents)), heading):
                continue
            per_page[page] = per_page.get(page, 0) + 1
            text = body or ("子章節：" + "；".join(json.loads(children)) if json.loads(children) else "")
            hits.append(Hit(page, _section_path(json.loads(parents), heading), summary(text)))
            if len(hits) == k:
                break
        return hits

    def pages_like(self, page: str, limit: int = 5) -> list[str]:
        words = [w for w in re.split(r"[\s_]+", page) if w][:4]
        if not words:
            return []
        where = " AND ".join("page LIKE ?" for _ in words)
        rows = self._db.execute(
            f"SELECT DISTINCT page FROM sections WHERE {where} ORDER BY length(page) LIMIT ?", (*(f"%{w}%" for w in words), limit),
        )
        return [p for (p,) in rows]

    def read(self, page: str, section: str = "", skip: Skip | None = None) -> Found | None:
        """page 不分大小寫、底線當空格；section 可以是標題、標題的路徑（「A › B」或「A/B」）或編號，空字串是導言。
        找不到頁面或章節回 None；同名的章節不只一個時丟 Ambiguous。skip 只拿掉子章節（連同它的子章節），
        要讀的那一節本身衝突時由呼叫端決定怎麼辦。"""
        page = page.replace("_", " ").strip()
        rows = self._db.execute(
            "SELECT id, page, heading, number, parents, children, body, links FROM sections WHERE page = ? COLLATE NOCASE ORDER BY id", (page,),
        ).fetchall()
        if not rows:
            return None
        secs = [(rid, p, h, n, tuple(json.loads(ps)), tuple(json.loads(cs)), b) for rid, p, h, n, ps, cs, b, _ in rows]
        links_of = {rid: tuple(json.loads(ls)) for rid, *_, ls in rows}
        if not section.strip():
            match = [s for s in secs if not s[2]]
        else:
            # 標題本身可能有「/」（「Headset via Bluez5/PulseAudio」）：先只認「›」，找不到才把「/」「>」也當成分隔
            match = []
            for seps in (r"›", r"›|/|>"):
                want = " › ".join(p.strip() for p in re.split(seps, section) if p.strip()).casefold()
                paths = [(s, _section_path(s[4], s[2]).casefold()) for s in secs if s[2]]
                match = (
                    [s for s, _ in paths if s[3] == want] or [s for s, path in paths if path == want]
                    or [s for s, path in paths if (" › " + path).endswith(" › " + want)]
                )
                if match:
                    break
        if not match:
            return None
        if len(match) > 1:
            raise Ambiguous([_section_path(s[4], s[2]) for s in match])
        rid, page_name_, heading, number, parents, children, body = match[0]
        parts = [body] if body else []
        links = list(links_of[rid])
        skipped: list[str] = []
        dropped: list[str] = []  # 拿掉的子章節的編號，它們底下的也不收
        if number:  # 子章節依編號接在後面；導言（沒有編號）只有自己的內文，否則就是整頁
            for sid, _, h, n, ps, _, b in secs:
                if not n.startswith(number + ".") or any(n.startswith(d + ".") for d in dropped):
                    continue
                if skip is not None and skip(page_name_, ps, h):
                    dropped.append(n)
                    skipped.append(_section_path(ps, h))
                    continue
                parts.append(f"## {_section_path(ps, h)}\n{b}".rstrip())
                links += links_of[sid]
        return Found(
            page_name_, _section_path(parents, heading), "\n\n".join(parts), children, parents, heading,
            tuple(dict.fromkeys(links)), tuple(skipped),
        )
