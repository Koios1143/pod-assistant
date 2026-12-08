"""tldr-pages（tlrc 的快取）→ command recipe（trust = imported）。

只匯入這台機器上有安裝指令的頁面。一個範例一份 recipe；描述保留英文原文，
中文說法和翻譯留給之後的 LLM 增補階段（spec §13）。
"""

import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from ..template import REF
from ..recipe import (
    AnswerBlock,
    AnswerRecipe,
    CommandRecipe,
    Exec,
    Explain,
    IntSlot,
    FloatSlot,
    Match,
    PathSlot,
    Requires,
    Risk,
    Say,
    Slot,
    Source,
    StringSlot,
)
from .emit import Imported, SlugPool, is_installed, slugify, source_time
from .shellcmd import infer_risk, to_form

DEFAULT_PAGES = Path("~/.cache/tlrc/pages.en")
DEFAULT_PAGES_ZH = Path("~/.cache/tlrc/pages.zh_TW")
PLATFORMS = ("common", "linux")
SOURCE_PREFIX = "tldr"

_PLACEHOLDER = re.compile(r"\{\{(.+?)\}\}")
_OPTION = re.compile(r"^\[(.+)\]$")
_EXAMPLE_MARK = re.compile(r"\[(\w)\]")
_EXTENSION = re.compile(r"(?:\*|\w)\.([a-z][a-z0-9]{1,4})\b")


@dataclass(frozen=True)
class Example:
    index: int
    description: str
    command: str
    zh: str | None = None


@dataclass(frozen=True)
class Page:
    platform: str
    name: str
    path: Path
    examples: tuple[Example, ...]
    has_zh: bool = False


def parse_page(text: str) -> tuple[str, list[Example]]:
    """`# name`、`> 說明`、之後一組 `- 描述:` 加一行 `` `指令` ``。"""
    name = ""
    examples: list[Example] = []
    pending: str | None = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("# ") and not name:
            name = line[2:].strip()
        elif line.startswith("- "):
            pending = _EXAMPLE_MARK.sub(r"\1", line[2:]).strip().rstrip(":：").strip()
        elif pending and len(line) > 2 and line.startswith("`") and line.endswith("`"):
            examples.append(Example(len(examples) + 1, pending, line[1:-1]))
            pending = None
    return name, examples


def _shape(command: str) -> str:
    """佔位符換成固定記號：譯文可以改佔位符的字，其餘部分必須一字不差。"""
    return _PLACEHOLDER.sub("{{}}", command)


def pair_zh(examples: list[Example], zh_examples: list[Example]) -> tuple[Example, ...]:
    """同一個序號、指令的形狀相同才配對；落後的翻譯（數量或順序不同）配不上就維持英文。"""
    out = []
    for ex in examples:
        zh = zh_examples[ex.index - 1] if ex.index <= len(zh_examples) else None
        paired = zh is not None and _shape(zh.command) == _shape(ex.command)
        out.append(replace(ex, zh=zh.description) if paired else ex)
    return tuple(out)


def load_pages(root: Path, zh_root: Path | None = None) -> list[Page]:
    """common 與 linux；同名頁面 linux 優先。英文頁是依據，zh_TW 只補說明文字。"""
    chosen: dict[str, Page] = {}
    for platform in PLATFORMS:
        for path in sorted((root / platform).glob("*.md")):
            name, examples = parse_page(path.read_text(encoding="utf-8"))
            if not examples:
                continue
            zh_path = zh_root / platform / path.name if zh_root else None
            has_zh = zh_path is not None and zh_path.is_file()
            if has_zh:
                _, zh_examples = parse_page(zh_path.read_text(encoding="utf-8"))
                examples = list(pair_zh(examples, zh_examples))
            chosen[path.stem] = Page(platform, path.stem, path, tuple(examples), has_zh)
    return [chosen[k] for k in sorted(chosen)]


# ---------------------------------------------------------------- 佔位符


@dataclass(frozen=True)
class Placeholder:
    raw: str
    kind: str  # option | value
    text: str  # option：要寫進指令的字面；value：slot 名稱
    variadic: bool = False


def _slot_name(raw: str) -> str:
    first = (raw.split() or ["value"])[0]
    last = first.rstrip(".").split("/")[-1]
    name = re.sub(r"[^a-z0-9_]+", "_", last.lower()).strip("_") or "value"
    if not re.match(r"[a-z_]", name):
        name = f"arg_{name}"
    return name


def _option_literal(inner: str) -> str:
    alternatives = inner.split("|")
    return max(alternatives, key=lambda a: (a.startswith("--"), len(a)))


def _slot_type(raw: str) -> str:
    if re.fullmatch(r"\d+", raw):
        return "int"
    if re.fullmatch(r"\d+\.\d+", raw):
        return "float"
    if "path/to" in raw or raw.startswith(("/", "./", "~/")):
        return "path"
    return "string"


@dataclass
class Converted:
    template: str
    slots: dict[str, Slot]
    variadic: list[str]


def convert_placeholders(command: str) -> Converted:
    """`{{...}}` 換成 `{slot}`；選項型的 `{{[-c|--create]}}` 直接換成它的長選項。"""
    slots: dict[str, Slot] = {}
    by_raw: dict[str, str] = {}
    variadic: list[str] = []

    def replace(m: re.Match[str]) -> str:
        raw = m[1].strip()
        if opt := _OPTION.match(raw):
            return _option_literal(opt[1])
        if raw in by_raw:
            return "{" + by_raw[raw] + "}"
        name = _slot_name(raw)
        base, n = name, 2
        while name in slots:
            name, n = f"{base}_{n}", n + 1
        by_raw[raw] = name
        slots[name] = _make_slot(raw)
        if " " in raw or raw.endswith("..."):
            variadic.append(name)
        return "{" + name + "}"

    template = _PLACEHOLDER.sub(replace, command)
    return Converted(template, slots, variadic)


def _make_slot(raw: str) -> Slot:
    ask = f"請提供 {raw}"
    kind = "string" if (" " in raw or raw.endswith("...")) else _slot_type(raw)
    if kind == "int":
        return IntSlot(type="int", default=int(raw))
    if kind == "float":
        return FloatSlot(type="float", default=float(raw))
    if kind == "path":
        return PathSlot(type="path", required=True, ask=ask, **{"from": ["selection.file", "clipboard.file"]})
    return StringSlot(type="string", required=True, ask=ask)


# ---------------------------------------------------------------- 映射


def git_subcommands() -> frozenset[str] | None:
    """這台的 git 有的子指令（內建、PATH 上的 git-*、alias）；git 不在時是 None。"""
    try:
        out = subprocess.run(["git", "--list-cmds=main,others,alias"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return frozenset(out.split()) or None


def page_command(
    page: Page, which: Callable[[str], str | None], subcommands: Callable[[], frozenset[str] | None] = git_subcommands,
) -> str | None:
    """頁面對應的指令：頁名本身，或（git-commit 這類子指令頁）所有範例共同的第一個字。
    git 的子指令頁要這台的 git 真的有那個子指令（#322：「git 怎麼取消上一個 commit」提案 git undo，那是 git-extras 的，沒裝）。"""
    if is_installed(page.name, which):
        return page.name
    firsts = {ex.command.split()[0] for ex in page.examples if ex.command.split()}
    if len(firsts) == 1 and (only := next(iter(firsts))) and is_installed(only, which):
        if only == "git" and page.name.startswith("git-") and (subs := subcommands()) is not None and page.name[4:] not in subs:
            return None
        return only
    return None


def _keywords(command: str, ex: Example, template: str) -> list[str]:
    words = template.split()
    sub = next((w for w in words[1:2] if re.fullmatch(r"[a-z][a-z0-9-]*", w)), None)
    flags = [w for w in re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", template)][:4]
    exts = _EXTENSION.findall(f"{template} {ex.description}")
    return list(dict.fromkeys([command, *([sub] if sub else []), *flags, *exts]))


@dataclass(frozen=True)
class Mapped:
    recipe: CommandRecipe | AnswerRecipe
    variadic: bool


def to_recipe(page: Page, command: str, ex: Example, slug: str, page_id: str, stamp: datetime) -> Mapped | str:
    """回傳 Mapped；不能轉的回傳原因字串。"""
    if ex.command.lstrip().startswith("{{"):
        return _keys_answer(page, command, ex, slug, page_id, stamp)
    converted = convert_placeholders(ex.command)
    if literal := REF.search(_strip_slots(converted.template, converted.slots)):
        return f"指令裡有字面的 {literal[0]}，會被當成模板引用"
    form = to_form(converted.template)
    note = None
    if converted.variadic:
        note = f"原本的 {'、'.join(converted.variadic)} 可以接多個值，這份 recipe 的 slot 只收一個值。"
    recipe = CommandRecipe(
        schema=1,
        kind="command",
        id=f"{SOURCE_PREFIX}/{page_id}/{slug}",
        title=f"{page.name}：{ex.zh or ex.description}",
        summary=ex.zh or ex.description,
        tags=list(dict.fromkeys([command, "tldr"])),
        trust="imported",
        source=Source(type="tldr", ref=f"tldr:{page.platform}/{page.name}.md#{ex.index}", generated_at=stamp),
        match=Match(examples=[ex.zh, ex.description] if ex.zh else [ex.description], keywords=_keywords(command, ex, converted.template)),
        requires=Requires(cmd=[command]),
        slots=converted.slots,
        run=Exec(argv=form.argv, shell=form.shell),
        risk=Risk(level=infer_risk(converted.template)),
        explain=Explain(concept=note, see_also=[f"tldr:{page.name}", f"man:{command}"]),
    )
    return Mapped(recipe, bool(converted.variadic))


def _keys_answer(page: Page, command: str, ex: Example, slug: str, page_id: str, stamp: datetime) -> Mapped:
    """範例整個是佔位符（vim 的 `{{<Esc><:>wq<Enter>}}`、less 的按鍵）：在程式裡按的鍵，不是終端機指令。
    #236：原本轉成 argv 只有一個 slot 的 command，「vim 怎麼存檔離開」被問「要填什麼？（範例是 <Esc><Z><Z>|…）」。改成 answer。"""
    keys = " 或 ".join(k.strip() for k in ex.command.replace("{{", "").replace("}}", "").split("|") if k.strip())
    what = ex.zh or ex.description
    recipe = AnswerRecipe(
        schema=1,
        kind="answer",
        id=f"{SOURCE_PREFIX}/{page_id}/{slug}",
        title=f"{page.name}：{what}",
        summary=what,
        tags=list(dict.fromkeys([command, "tldr", "keys"])),
        trust="imported",
        source=Source(type="tldr", ref=f"tldr:{page.platform}/{page.name}.md#{ex.index}", generated_at=stamp),
        match=Match(examples=[ex.zh, ex.description] if ex.zh else [ex.description], keywords=[command]),
        answer=AnswerBlock(say=[Say(tag="report", text=f"{page.name}：{what}——在 {page.name} 裡按 {keys}（是按鍵，不是終端機指令）。")]),
        explain=Explain(see_also=[f"tldr:{page.name}"]),
    )
    return Mapped(recipe, False)


def _strip_slots(template: str, slots: dict[str, Slot]) -> str:
    for name in slots:
        template = template.replace("{" + name + "}", "")
    return template


def import_tldr(
    root: Path = DEFAULT_PAGES,
    which: Callable[[str], str | None] = shutil.which,
    zh_root: Path | None = None,
) -> Imported:
    root = root.expanduser()
    zh_root = zh_root.expanduser() if zh_root else None
    if zh_root is not None and not zh_root.is_dir():
        zh_root = None
    pages = load_pages(root, zh_root)
    recipes: list[CommandRecipe] = []
    skipped_pages = 0
    skipped: list[str] = []
    page_ids = SlugPool()
    variadic = 0
    zh_pages = zh_unpaired = 0
    subs = git_subcommands()  # 只查一次
    for page in pages:
        command = page_command(page, which, lambda: subs)
        if command is None:
            skipped_pages += 1
            continue
        if page.has_zh:
            zh_pages += 1
            zh_unpaired += not any(ex.zh for ex in page.examples)
        page_id = page_ids.take(slugify(page.name.replace("+", "p"), max_len=60) or "page")
        slugs, stamp = SlugPool(), source_time(page.path)
        for ex in page.examples:
            slug = slugs.take(slugify(" ".join(ex.description.split()[:6])) or f"example-{ex.index}")
            result = to_recipe(page, command, ex, slug, page_id, stamp)
            if isinstance(result, str):
                skipped.append(f"{page.platform}/{page.name}.md#{ex.index}：{result}")
            else:
                recipes.append(result.recipe)
                variadic += result.variadic
    notes = [
        f"{root}：{len(pages)} 頁（common + linux），{len(pages) - skipped_pages} 頁有安裝指令，產生 {len(recipes)} 份 recipe",
        f"其中 {variadic} 份的佔位符原本可接多個值（variadic），slot 只收一個值，已在 explain.concept 註明",
    ]
    if zh_root is None:
        notes.append("沒有 zh_TW 頁面目錄，說明維持英文")
    else:
        paired = sum(len(r.match.examples) == 2 for r in recipes)
        notes.append(
            f"{zh_root}：已安裝的頁面中 {zh_pages} 頁有 zh_TW 版，{paired} 份 recipe 配對到中文說明；"
            f"{zh_unpaired} 頁一個範例都配不上（範例數、順序或指令不同），維持英文。簡體的 pages.zh 不用（需要 OpenCC）"
        )
    if skipped:
        notes.append(f"略過 {len(skipped)} 個範例：" + "；".join(skipped[:5]) + ("…" if len(skipped) > 5 else ""))
    return Imported(recipes, notes)
