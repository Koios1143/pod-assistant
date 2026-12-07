"""自我更新的第一步（design.md §4.11）：這台變了，Pod 自己跟上。

`pod-dev refresh`（使用者的 systemd timer 每天與開機後跑一次）：
- 和上次的快照（private_data/index/refresh-state.json）比對：PATH 上的指令、Hyprland 設定檔的內容
- 只重跑有變的匯入：多了指令 → tldr（只會收 PATH 上有的）與 navi；Hyprland 設定改了 → hyprland
- 新的 recipe 算 embedding（index 本來就是增量；embedding 服務不通時跳過，daemon 啟動後會在背景補）
- 摘要寫到 private_data/history/refresh.jsonl；有變時重新啟動 daemon，下次叫出 Pod 時說一句（brain.refresh_note）

不需要 root、不連網（tldr 的頁面用本機快取；`tldr --update` 是使用者自己的事）。第一次跑只記下快照。
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from . import embed, index, lint
from .importers import emit, hyprland, navi, tldr

STATE = "refresh-state.json"
LOG = "refresh.jsonl"
SEEN = "refresh-seen"


def daemon_path(root: Path) -> str:
    """daemon 的 PATH（config/systemd/pod-daemon.service 的 Environment=PATH）。手動跑 refresh 時終端機的 PATH 多了幾個資料夾，
    快照就和 timer 跑的對不上（2026-12-07：第一次 timer 回報「移除 58 個指令」）；recipe 也是在 daemon 的 PATH 下執行，所以以它為準。"""
    try:
        text = (root / "config" / "systemd" / "pod-daemon.service").read_text(encoding="utf-8")
    except OSError:
        return os.environ.get("PATH", "")
    m = re.search(r"^Environment=PATH=(\S+)", text, re.M)
    return m[1].replace("%h", str(Path.home())) if m else os.environ.get("PATH", "")


def path_commands(path: str | None = None) -> set[str]:
    out: set[str] = set()
    for d in (path if path is not None else os.environ.get("PATH", "")).split(os.pathsep):
        try:
            for entry in os.scandir(d):
                if entry.is_file() and os.access(entry.path, os.X_OK):
                    out.add(entry.name)
        except OSError:
            continue
    return out


def file_hash(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


@dataclass
class Snapshot:
    commands: list[str]
    hyprland: str | None

    @classmethod
    def take(cls, hypr_config: Path = hyprland.DEFAULT_CONFIG, path: str | None = None) -> "Snapshot":
        return cls(sorted(path_commands(path)), file_hash(hypr_config.expanduser()))


@dataclass
class Summary:
    ts: str
    first: bool = False
    new_commands: list[str] = field(default_factory=list)
    gone_commands: int = 0
    hyprland_changed: bool = False
    learned: dict[str, int] = field(default_factory=dict)  # 新指令 → 它帶來幾份 recipe
    recipes_before: int = 0
    recipes_after: int = 0
    embedded: int | None = None  # None：embedding 服務不通，交給 daemon 在背景補

    @property
    def changed(self) -> bool:
        return bool(self.new_commands or self.gone_commands or self.hyprland_changed)


def _load_state(path: Path) -> Snapshot | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return Snapshot(list(raw["commands"]), raw.get("hyprland"))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _count(root: Path) -> int:
    return sum(1 for _ in root.rglob("*.toml")) if root.is_dir() else 0


def refresh(
    root: Path, now: Callable[[], datetime] = datetime.now, embedder: embed.Embedder | None = None,
    hypr_config: Path = hyprland.DEFAULT_CONFIG, tldr_pages: Path = tldr.DEFAULT_PAGES,
) -> Summary:
    private = lint.private_data_dir(root)
    state_path = private / "index" / STATE
    old = _load_state(state_path)
    path = os.environ.get("PATH", "") if os.environ.get("POD_REFRESH_PATH") == "env" else daemon_path(root)
    which = lambda name: shutil.which(name, path=path)  # noqa: E731
    cur = Snapshot.take(hypr_config, path)
    recipes_dir = lint.private_recipes_dir(root)
    summary = Summary(ts=now().isoformat(timespec="seconds"), recipes_before=_count(recipes_dir))
    if old is None:
        summary.first = True
    else:
        added = sorted(set(cur.commands) - set(old.commands))
        summary.new_commands = added
        summary.gone_commands = len(set(old.commands) - set(cur.commands))
        summary.hyprland_changed = cur.hyprland != old.hyprland
    if summary.new_commands or summary.gone_commands:
        pages = tldr_pages.expanduser()
        if (pages / "common").is_dir():
            emit.write_tree(recipes_dir / "tldr", tldr.import_tldr(pages, which, zh_root=tldr.DEFAULT_PAGES_ZH).recipes)
        emit.write_tree(recipes_dir / "navi", navi.import_navi(None, which).recipes)
        for cmd in summary.new_commands:
            n = _count(recipes_dir / "tldr" / cmd)
            if n:
                summary.learned[cmd] = n
    if summary.hyprland_changed and hypr_config.expanduser().is_file():
        result = hyprland.import_hyprland(hypr_config.expanduser(), hyprctl=hyprland.read_hyprctl_binds())
        emit.write_tree(recipes_dir / "hyprland", result.recipes)
    summary.recipes_after = _count(recipes_dir)
    if summary.changed:
        try:
            recipes = index.router_corpus(root)
            e = embedder or embed.HttpEmbedder(timeout=120.0)
            summary.embedded = embed.fill_missing(recipes, e, embed.VectorCache(embed.cache_path(root)))
        except embed.EmbedError:
            summary.embedded = None
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(asdict(cur), ensure_ascii=False), encoding="utf-8")
    log = private / "history" / LOG
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(summary), ensure_ascii=False) + "\n")
    return summary


def restart_daemon() -> None:
    subprocess.run(["systemctl", "--user", "try-restart", "pod-daemon.service"], check=False, timeout=30)


# ── daemon：下次叫出 Pod 時說一次 ──────────────────────────────────────────────

def unseen_note(private: Path) -> str | None:
    """上次說過之後，refresh 有學到新東西就回一句話（說完由 mark_seen 記下）。"""
    log, seen = private / "history" / LOG, private / "history" / SEEN
    try:
        lines = log.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    try:
        last_seen = seen.read_text(encoding="utf-8").strip()
    except OSError:
        last_seen = ""
    learned: dict[str, int] = {}
    hypr = False
    for line in lines:
        try:
            rec: dict[str, Any] = json.loads(line)
        except ValueError:
            continue
        if rec.get("ts", "") <= last_seen:
            continue
        learned |= rec.get("learned") or {}
        hypr = hypr or bool(rec.get("hyprland_changed"))
    parts = []
    if learned:
        names = sorted(learned, key=lambda c: -learned[c])
        shown = "、".join(names[:4]) + (f" 等 {len(names)} 個指令" if len(names) > 4 else "")
        parts.append(f"你新裝了 {shown}，Pod 從它們的說明學會了 {sum(learned.values())} 種用法")
    if hypr:
        parts.append("Hyprland 的快捷鍵改過了，Pod 已經重新讀過")
    return "；".join(parts) + "。" if parts else None


def mark_seen(private: Path, now: Callable[[], datetime] = datetime.now) -> None:
    path = private / "history" / SEEN
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(now().isoformat(timespec="seconds"), encoding="utf-8")
