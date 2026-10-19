"""載入 recipe 並做語意檢查（模型擋不住的跨欄位規則）。"""

import os
import re
import tomllib
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from . import template
from .errors import describe_errors
from .recipe import RECIPE_ADAPTER, CommandRecipe, PlaybookRecipe, RecipeBase

Severity = Literal["error", "warning"]


@dataclass(frozen=True)
class Finding:
    path: Path
    severity: Severity
    code: str
    message: str
    loc: str = ""


@dataclass(frozen=True)
class Loaded:
    path: Path
    private: bool
    recipe: RecipeBase

    def dump(self) -> dict[str, Any]:
        return self.recipe.model_dump(by_alias=True, exclude_none=True)

    def finding(self, severity: Severity, code: str, message: str, loc: Iterable[Any] = ()) -> Finding:
        return Finding(self.path, severity, code, message, ".".join(map(str, loc)))


@dataclass
class Corpus:
    items: list[Loaded]
    known_ids: set[str]
    by_id: dict[str, list[Loaded]] = field(init=False)

    def __post_init__(self) -> None:
        self.by_id = defaultdict(list)
        for item in self.items:
            self.by_id[item.recipe.id].append(item)


Check = Callable[[Loaded, Corpus], Iterable[Finding]]
CHECKS: list[Check] = []


def check(fn: Check) -> Check:
    CHECKS.append(fn)
    return fn


def find_repo_root(start: Path | None = None) -> Path | None:
    for base in (start or Path.cwd(), Path(__file__).resolve()):
        for d in (base, *base.parents):
            if (d / "schema" / "recipe.md").is_file():
                return d
    return None


def private_data_dir(root: Path) -> Path:
    env = os.environ.get("POD_PRIVATE_DATA")
    return Path(env) if env else root / "private_data"


def private_recipes_dir(root: Path) -> Path:
    return private_data_dir(root) / "recipes"


def default_roots(root: Path) -> list[Path]:
    candidates = [root / "recipes", private_recipes_dir(root), root / "schema" / "examples"]
    return [p for p in candidates if p.is_dir()]


def _is_private(path: Path) -> bool:
    env = os.environ.get("POD_PRIVATE_DATA")
    if env and path.resolve().is_relative_to(Path(env).resolve()):
        return True
    parts = path.parts
    return any(parts[i : i + 2] == ("private_data", "recipes") for i in range(len(parts) - 1))


def toml_files(paths: Iterable[Path]) -> list[Path]:
    out: list[Path] = []
    for p in paths:
        out.extend(sorted(p.rglob("*.toml")) if p.is_dir() else [p])
    return out


@dataclass
class LoadResult:
    loaded: list[Loaded] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    raw_ids: set[str] = field(default_factory=set)


def load_files(files: Iterable[Path]) -> LoadResult:
    result = LoadResult()
    for path in files:
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError, OSError) as exc:
            result.findings.append(Finding(path, "error", "toml-syntax", f"無法讀取 TOML：{exc}"))
            continue
        if isinstance(data.get("id"), str):
            result.raw_ids.add(data["id"])
        try:
            recipe = RECIPE_ADAPTER.validate_python(data)
        except ValidationError as exc:
            result.findings.extend(
                Finding(path, "error", "schema", msg, loc) for loc, msg in describe_errors(exc)
            )
            continue
        result.loaded.append(Loaded(path, _is_private(path), recipe))
    return result


def known_ids(roots: Iterable[Path]) -> set[str]:
    result = load_files(toml_files(roots))
    return result.raw_ids | {item.recipe.id for item in result.loaded}


MIN_EXAMPLES = 3


def needs_examples(recipe: RecipeBase) -> bool:
    return len(recipe.match.examples) < MIN_EXAMPLES


@dataclass
class LintResult:
    files: int
    findings: list[Finding]
    awaiting_examples: int = 0
    stale_overlays: int = 0

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "warning"]


# 載入後、檢查前對 recipe 做的轉換（套用 overlay.py 的增補）：回傳轉換後的 recipe、額外的 finding、過期的增補數。
Prepare = Callable[[list[Loaded]], tuple[list[Loaded], list[Finding], int]]


def lint_paths(paths: Iterable[Path], reference_roots: Iterable[Path] = (), prepare: Prepare | None = None) -> LintResult:
    files = toml_files(paths)
    result = load_files(files)
    loaded, extra, stale = prepare(result.loaded) if prepare else (result.loaded, [], 0)
    corpus = Corpus(loaded, result.raw_ids | known_ids(reference_roots))
    findings = [*result.findings, *extra]
    for item in corpus.items:
        for fn in CHECKS:
            findings.extend(fn(item, corpus))
    awaiting = sum(1 for i in corpus.items if i.recipe.trust != "curated" and needs_examples(i.recipe))
    return LintResult(len(files), findings, awaiting, stale)


def walk(node: Any, loc: tuple = (), key: str = "") -> Iterator[tuple[tuple, str, Any]]:
    """走訪 dump 出來的結構；key 是最近一層的欄位名稱（陣列元素沿用外層的）。"""
    yield loc, key, node
    if isinstance(node, dict):
        for k, v in node.items():
            yield from walk(v, (*loc, k), k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk(v, (*loc, i), key)


# 模板與 regex 都出現在這些區塊；match 區塊的 examples 是自然語言，不檢查。
_TEMPLATE_SECTIONS = {"slots", "run", "risk", "steps", "conclusions", "answer", "after"}
_TEMPLATE_KEYS = {"text", "argv", "shell", "default", "focus", "undo", "exists", "match", "regex"}
_REGEX_KEYS = {"match", "regex", "grep"}


def _template_strings(dump: dict[str, Any]) -> Iterator[tuple[tuple, str]]:
    for loc, key, value in walk(dump):
        if (
            isinstance(value, str)
            and loc[0] in _TEMPLATE_SECTIONS
            and key in _TEMPLATE_KEYS
            and "data" not in loc
        ):
            yield loc, value


@check
def template_refs(item: Loaded, corpus: Corpus) -> Iterable[Finding]:
    names = item.recipe.scope_names()
    for loc, text in _template_strings(item.dump()):
        for ref in template.refs(text):
            if ref.name not in names:
                yield item.finding("error", "template-ref", f"模板引用了不存在的名稱 {{{ref.name}}}", loc)
            if ref.filter and ref.filter not in template.FILTERS:
                yield item.finding(
                    "error", "template-filter", f"不支援的 filter「{ref.filter}」（只有 {'、'.join(sorted(template.FILTERS))}）", loc
                )


@check
def conditional_argv_slots(item: Loaded, corpus: Corpus) -> Iterable[Finding]:
    for loc, _, value in walk(item.dump()):
        if isinstance(value, dict) and "if" in value and value["if"] not in item.recipe.slots:
            yield item.finding("error", "if-slot", f"if 指向不存在的 slot「{value['if']}」", (*loc, "if"))


@check
def regexes_compile(item: Loaded, corpus: Corpus) -> Iterable[Finding]:
    for loc, key, value in walk(item.dump()):
        if isinstance(value, str) and key in _REGEX_KEYS and loc[0] != "match":
            try:
                re.compile(template.REF.sub(re.escape("SLOT"), value))
            except re.error as exc:
                yield item.finding("error", "regex", f"regex 無法編譯：{exc}", loc)


@check
def playbook_flow(item: Loaded, corpus: Corpus) -> Iterable[Finding]:
    r = item.recipe
    if not isinstance(r, PlaybookRecipe):
        return
    seen: set[str] = set()
    used: set[str] = set()
    for i, step in enumerate(r.model_dump(by_alias=True, exclude_none=True)["steps"]):
        at = ("steps", i)
        match step["do"]:
            case "collect":
                if step["var"] in seen:
                    yield item.finding("warning", "var-redefined", f"變數「{step['var']}」重複收集", (*at, "var"))
                if step["var"] in r.slots:
                    yield item.finding("warning", "var-slot-clash", f"變數「{step['var']}」與 slot 同名，{{{step['var']}}} 會有歧義", (*at, "var"))
                seen.add(step["var"])
            case "rule":
                for loc, key, value in walk(step):
                    if key == "var" and value not in seen:
                        yield item.finding("error", "var-order", f"變數「{value}」還沒有在前面的步驟收集", (*at, *loc))
                    if key == "goto":
                        used.add(value)
                        if value not in r.conclusions:
                            yield item.finding("error", "goto", f"goto 指向不存在的結論「{value}」", (*at, *loc))
            case "interpret":
                for j, var in enumerate(step["inputs"]):
                    if var not in seen:
                        yield item.finding("error", "var-order", f"變數「{var}」還沒有在前面的步驟收集", (*at, "inputs", j))
            case "ask":
                if step["slot"] not in r.slots:
                    yield item.finding("error", "ask-slot", f"ask 指向不存在的 slot「{step['slot']}」", (*at, "slot"))
    for name in r.conclusions:
        if name not in used:
            yield item.finding("warning", "unused-conclusion", f"結論「{name}」沒有任何規則會 goto 它", ("conclusions", name))


@check
def risk_confirm(item: Loaded, corpus: Corpus) -> Iterable[Finding]:
    risk = item.recipe.risk
    if risk is None:
        if isinstance(item.recipe, CommandRecipe):
            yield item.finding("warning", "missing-risk", "command 沒有 [risk]，無法判斷是否需要確認")
        return
    if risk.level == "sudo" and risk.confirm == "never":
        yield item.finding("error", "sudo-never", "sudo 永遠要確認，不能設成 confirm = \"never\"", ("risk", "confirm"))
    if item.recipe.trust in ("imported", "draft") and risk.confirm == "never":
        yield item.finding(
            "warning", "untrusted-never", f"trust = {item.recipe.trust} 一律視為 confirm = \"always\"，\"never\" 不會生效", ("risk", "confirm")
        )


@check
def curated_examples(item: Loaded, corpus: Corpus) -> Iterable[Finding]:
    # 其他 trust 的 recipe 在 LLM 增補前可以只有 1 句（spec 已決定），所以只擋 curated。
    if item.recipe.trust == "curated" and needs_examples(item.recipe):
        yield item.finding(
            "error", "examples-count", f"curated 的 match.examples 至少 {MIN_EXAMPLES} 句", ("match", "examples")
        )


@check
def duplicate_ids(item: Loaded, corpus: Corpus) -> Iterable[Finding]:
    # private 與共用的同 id 是刻意的覆蓋（spec「已決定」），只有同一層重複才算錯。
    peers = [x for x in corpus.by_id[item.recipe.id] if x.private == item.private]
    if peers[0] is not item:
        yield item.finding("error", "duplicate-id", f"id「{item.recipe.id}」與 {peers[0].path} 重複", ("id",))


@check
def fix_recipe_exists(item: Loaded, corpus: Corpus) -> Iterable[Finding]:
    for loc, key, value in walk(item.dump()):
        if key == "recipe" and isinstance(value, str) and value not in corpus.known_ids:
            yield item.finding("warning", "fix-recipe", f"fix 指向的 recipe「{value}」目前不存在", loc)


@check
def generated_at_present(item: Loaded, corpus: Corpus) -> Iterable[Finding]:
    s = item.recipe.source
    if s.type not in ("manual", "learned") and s.generated_at is None:
        yield item.finding("warning", "generated-at", f"source.type = {s.type} 需要 generated_at，update 才能判斷是否過期", ("source",))


@check
def explain_args_appear(item: Loaded, corpus: Corpus) -> Iterable[Finding]:
    explain = item.recipe.explain
    if explain is None or not explain.args:
        return
    tokens = [v for _, key, v in walk(item.dump()) if key in ("argv", "shell") and isinstance(v, str)]
    for arg in explain.args:
        if not any(arg in t for t in tokens):
            yield item.finding("warning", "explain-arg", f"explain.args 的「{arg}」沒有出現在任何指令裡", ("explain", "args", arg))


@check
def slot_fillable(item: Loaded, corpus: Corpus) -> Iterable[Finding]:
    for name, slot in item.recipe.slots.items():
        if slot.required and not (slot.from_ or slot.default is not None or slot.ask):
            yield item.finding("warning", "slot-unfillable", f"必填 slot「{name}」沒有 from、default 或 ask，沒有任何方式能填值", ("slots", name))
        if "window.cwd_pick" in slot.from_ and getattr(slot, "glob", None) is None:
            yield item.finding("warning", "cwd-pick-glob", f"slot「{name}」用了 window.cwd_pick，但沒有 glob 可以拿來挑檔案", ("slots", name, "from"))

