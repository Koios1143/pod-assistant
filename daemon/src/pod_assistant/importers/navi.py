"""navi 的 .cheat 檔 → command recipe（trust = imported）。

格式：`% 標籤`、`# 描述`、指令行（結尾 `\\` 接下一行）、`<變數>` 佔位符、
`$ 變數: 指令` 給出變數的選項（同一個檔案內的指令都看得到）。`;` 開頭是註解。
"""

import os
import re
import shutil
import subprocess
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from ..template import REF
from ..recipe import CommandRecipe, EnumSlot, Exec, Explain, Match, Requires, Risk, Slot, Source, StringSlot
from .emit import Imported, is_installed, SlugPool, slugify, source_time
from .shellcmd import infer_risk, program_of, to_form

SOURCE_PREFIX = "navi"
FALLBACK_CHEATS = Path("~/.local/share/navi/cheats")
_PLACEHOLDER = re.compile(r"<([A-Za-z_][A-Za-z0-9_-]*)>")
_VAR_DEF = re.compile(r"^\$\s*([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.+)$")


@dataclass(frozen=True)
class Cheat:
    line: int
    tags: tuple[str, ...]
    description: str
    command: str


@dataclass
class CheatFile:
    path: Path
    cheats: list[Cheat] = field(default_factory=list)
    variables: dict[str, str] = field(default_factory=dict)


def parse_cheat(text: str, path: Path) -> CheatFile:
    out = CheatFile(path)
    tags: tuple[str, ...] = ()
    description, start, lines = "", 0, []

    def flush() -> None:
        if description and lines:
            out.cheats.append(Cheat(start, tags, description, "\n".join(lines)))

    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if lines and lines[-1].endswith("\\"):
            lines[-1] = lines[-1][:-1].rstrip() + " " + line.strip()
        elif line.startswith("%"):
            flush()
            description, lines = "", []
            tags = tuple(t.strip() for t in line[1:].split(",") if t.strip())
        elif line.startswith("#"):
            flush()
            description, start, lines = line[1:].strip(), n, []
        elif line.startswith((";", "@")) or not line.strip():
            continue
        elif m := _VAR_DEF.match(line):
            out.variables[m[1]] = m[2].split(" --- ")[0].strip()
        elif description:
            lines.append(line.strip())
    flush()
    return out


def _slot_name(var: str) -> str:
    name = re.sub(r"[^a-z0-9_]+", "_", var.lower()).strip("_") or "value"
    return name if re.match(r"[a-z_]", name) else f"arg_{name}"


def to_recipe(cheat: Cheat, cf: CheatFile, rel: str, file_id: str, slug: str, stamp: datetime) -> CommandRecipe | str:
    slots: dict[str, Slot] = {}

    def replace(m: re.Match[str]) -> str:
        name = _slot_name(m[1])
        if name not in slots:
            slots[name] = _make_slot(m[1], cf.variables.get(m[1]))
        return "{" + name + "}"

    template = _PLACEHOLDER.sub(replace, cheat.command)
    stripped = template
    for name in slots:
        stripped = stripped.replace("{" + name + "}", "")
    if literal := REF.search(stripped):
        return f"指令裡有字面的 {literal[0]}，會被當成模板引用"
    form = Exec(shell=template) if "\n" in template else _exec(template)
    prog = program_of(template)
    return CommandRecipe(
        schema=1,
        kind="command",
        id=f"{SOURCE_PREFIX}/{file_id}/{slug}",
        title=cheat.description,
        summary=cheat.description,
        tags=list(dict.fromkeys([*cheat.tags, "navi"])),
        trust="imported",
        source=Source(type="navi", ref=f"navi:{rel}:{cheat.line}", generated_at=stamp),
        match=Match(
            examples=[cheat.description],
            keywords=list(dict.fromkeys([*cheat.tags, *([prog] if prog and re.fullmatch(r"[\w.+-]+", prog) else []), "navi"])),
        ),
        requires=Requires(cmd=[prog] if prog and re.fullmatch(r"[\w.+-]+", prog) else []),
        slots=slots,
        run=form,
        risk=Risk(level=infer_risk(template)),
        explain=Explain(see_also=[f"file:{rel}:{cheat.line}"]),
    )


def _exec(template: str) -> Exec:
    form = to_form(template)
    return Exec(argv=form.argv, shell=form.shell)


def _make_slot(var: str, choices_cmd: str | None) -> Slot:
    if choices_cmd:
        return EnumSlot(type="enum", required=True, ask=f"請選擇 {var}", choices_cmd=["sh", "-c", choices_cmd])
    return StringSlot(type="string", required=True, ask=f"請提供 {var}")


def cheat_dirs() -> list[Path]:
    try:
        out = subprocess.run(["navi", "info", "cheats-path"], capture_output=True, text=True, timeout=5, check=True).stdout
        found = [Path(p) for p in out.strip().split(os.pathsep) if p]
        if found:
            return found
    except (OSError, subprocess.SubprocessError):
        pass
    return [FALLBACK_CHEATS.expanduser()]


def import_navi(dirs: list[Path] | None = None, which: Callable[[str], str | None] = shutil.which) -> Imported:
    dirs = [d.expanduser() for d in (dirs if dirs is not None else cheat_dirs())]
    files = sorted({p for d in dirs if d.is_dir() for p in d.rglob("*.cheat")})
    ids, recipes, skipped = SlugPool(), [], []
    missing: Counter[str] = Counter()
    for path in files:
        base = next(d for d in dirs if d in path.parents)
        rel = str(path.relative_to(base))
        file_id = ids.take(slugify(rel.removesuffix(".cheat").replace("/", "-"), 60) or "cheats")
        cf = parse_cheat(path.read_text(encoding="utf-8"), path)
        stamp, slugs = source_time(path), SlugPool()
        for cheat in cf.cheats:
            slug = slugs.take(slugify(" ".join(cheat.description.split()[:6])) or f"line-{cheat.line}")
            result = to_recipe(cheat, cf, rel, file_id, slug, stamp)
            if isinstance(result, str):
                skipped.append(f"{rel}:{cheat.line}：{result}")
            elif absent := [c for c in result.requires.cmd if not is_installed(c, which)]:
                missing.update(absent)
            else:
                recipes.append(result)
    where = "、".join(str(d) for d in dirs)
    if not files:
        notes = [f"navi：在 {where} 找不到任何 .cheat 檔，產生 0 份 recipe（目錄{'存在' if any(d.is_dir() for d in dirs) else '不存在'}）"]
    else:
        notes = [f"navi：在 {where} 找到 {len(files)} 個 .cheat 檔，產生 {len(recipes)} 份 recipe"]
    if missing:
        top = "、".join(f"{c}×{n}" for c, n in missing.most_common(30))
        more = f"…（共 {len(missing)} 種指令）" if len(missing) > 30 else ""
        notes.append(f"沒有安裝指令而略過 {sum(missing.values())} 個：{top}{more}")
    if skipped:
        notes.append(f"略過 {len(skipped)} 個：" + "；".join(skipped[:5]))
    return Imported(recipes, notes)
