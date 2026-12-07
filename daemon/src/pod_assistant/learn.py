"""自我更新的第二步（design.md §4.11）：確認過、執行成功的模型指令，使用者同意後記成 draft recipe。

- 寫到 `private_data/recipes/learned/<slug>.toml`，trust 是 draft：之後每次一樣要使用者確認（安全模型不變）
- 例句就是使用者當時說的那句；指令照執行的原文；風險照當時 vet 的結果（read／write）
- 指令裡有 `{…}` 時不記（recipe 的模板會把它當成 slot，例如 find -exec 的 {}）
- 下次同樣的要求直接走 recipe，不用再叫模型；不要了就刪掉那個檔案
"""

import re
import tomllib
from datetime import datetime
from pathlib import Path

from . import lint
from .recipe import RecipeBase
from .template import REF

DIR = "learned"
LATIN = re.compile(r"[A-Za-z][A-Za-z0-9._+-]{1,}")
PROGRAM = re.compile(r"(?:^|[|;&]\s*)(?:sudo\s+)?([A-Za-z0-9._+-]+)")


def learnable(command: str) -> bool:
    return bool(command.strip()) and REF.search(command) is None and "'''" not in command


def _toml_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def draft_toml(query: str, command: str, level: str, explain: str | None, now: datetime) -> str:
    programs = list(dict.fromkeys(PROGRAM.findall(command)))
    words = list(dict.fromkeys([*programs, *(w.lower() for w in LATIN.findall(query))]))[:8] or ["learned"]
    title = query.strip()[:40]
    concept = f"{now:%Y-%m-%d} 從對話學來的作法：使用者說「{query.strip()[:80]}」，Pod 的本地模型提了這個指令，使用者確認後執行成功。"
    if explain:
        concept += "\n" + explain.strip()
    return "\n".join([
        "schema  = 1",
        f'id      = "learned/{now:%Y%m%d-%H%M%S}"',
        'kind    = "command"',
        f"title   = {_toml_str(title)}",
        f"summary = {_toml_str('學來的作法：' + command.strip()[:80])}",
        'tags    = ["learned"]',
        'trust   = "draft"',
        "",
        "[source]",
        'type = "learned"',
        "",
        "[match]",
        f"examples = [{_toml_str(query.strip())}]",
        "keywords = [" + ", ".join(_toml_str(w) for w in words) + "]",
        "",
        "[run]",
        f"shell = '''{command.strip()}'''",
        "",
        "[risk]",
        f'level = "{level}"',
        "",
        "[explain]",
        f"concept = '''{concept.replace(chr(39) * 3, '')}'''",
        "",
    ])


def save(private: Path, query: str, command: str, level: str, explain: str | None, now: datetime) -> tuple[Path, RecipeBase]:
    """寫檔並用和 lint 一樣的載入檢查；不合格就不留檔、丟出 ValueError。"""
    text = draft_toml(query, command, level, explain, now)
    tomllib.loads(text)  # 先確定是合法的 TOML
    folder = private / "recipes" / DIR
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{now:%Y%m%d-%H%M%S}.toml"
    path.write_text(text, encoding="utf-8")
    loaded = lint.load_files([path])
    if any(f.severity == "error" for f in loaded.findings) or not loaded.loaded:
        path.unlink(missing_ok=True)
        raise ValueError("; ".join(str(f) for f in loaded.findings) or "載入失敗")
    return path, loaded.loaded[0].recipe
