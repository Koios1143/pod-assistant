"""Arch Wiki 的內容對照本機事實（facts.py）：哪些小節和這台在事實上衝突、提到的程式有沒有裝、這台有裝的相關套件。

使用者的原則（2026-10-24）：
- 跟本機相關的事實性問題（local）：Wiki 是參考。和這台事實上衝突、沒有參考價值的小節（PulseAudio 但這台是 PipeWire、
  Xorg 但這台是 Wayland、別的開機程式、別的網路管理、別的桌面環境、沒有的 GPU／CPU 廠商）拿掉；
  需要額外安裝的作法留著，只標出沒裝
- 知識性問題（knowledge）：Wiki 是答案的來源，什麼都不拿掉
- 兩種都附上本機對照，標出 Wiki 與這台的差異，讓小模型自己判斷

全部是程式比對，不經過模型。衝突只看章節的路徑（頁面與標題），不看內文：內文常常順帶提到別的系統，用來刪會刪掉太多。
"""

import logging
import re
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from . import embed
from .facts import Facts

import numpy as np  # noqa: E402  (embed 先設好 OPENBLAS_NUM_THREADS)

log = logging.getLogger("pod.localize")

# Wiki 的頁面、標題裡代表某個技術棧的字。只在路徑的一段「就是它」時算：整段等於名稱、名稱開頭的子頁面（PulseAudio/Troubleshooting）、
# 「Using X」「X configuration」這類短語、或「via A/B」裡的一項。不收太常見、會誤判的字（AMD、Intel 單獨出現時多半是 CPU）
AUDIO_NAMES = {"PulseAudio": "PulseAudio", "PipeWire": "PipeWire"}
DISPLAY_NAMES = {"Xorg": "Xorg", "X.org": "Xorg", "X.Org": "Xorg", "X11": "Xorg", "X server": "Xorg", "xorg.conf": "Xorg", "xinit": "Xorg", "xrandr": "Xorg", "Wayland": "Wayland"}
DESKTOPS = (
    "GNOME", "KDE", "KDE Plasma", "Plasma", "Xfce", "Cinnamon", "MATE", "LXQt", "LXDE", "Budgie", "Deepin", "Deepin Desktop Environment",
    "Enlightenment", "i3", "Sway", "dwm", "awesome", "Openbox", "bspwm", "Qtile", "Spectrwm", "xmonad", "Wayfire", "river", "niri",
    "labwc", "Hyprland", "Fluxbox", "IceWM", "herbstluftwm", "Unity", "Pantheon", "COSMIC",
)
BOOT_NAMES = {
    "GRUB": "GRUB", "systemd-boot": "systemd-boot", "rEFInd": "rEFInd", "Syslinux": "Syslinux", "Limine": "Limine", "EFISTUB": "EFISTUB",
}
NETWORK_NAMES = {
    "NetworkManager": "NetworkManager", "systemd-networkd": "systemd-networkd", "netctl": "netctl", "ConnMan": "ConnMan", "Wicd": "Wicd",
}
GPU_NAMES = {"AMDGPU": "AMD", "ATI": "AMD", "Radeon": "AMD", "Intel graphics": "Intel", "i915": "Intel", "NVIDIA": "NVIDIA"}
CPU_NAMES = {"AMD P-State": "AMD", "amd_pstate": "AMD", "amd-pstate": "AMD", "intel_pstate": "Intel", "Intel P-State": "Intel"}


def _segments(page: str, parents: Sequence[str], heading: str) -> list[str]:
    parts = [page, *page.split("/")[:1], *parents, heading]
    out = []
    for part in parts:
        if not part:
            continue
        out.append(part)
        # 「Headset via Bluez5/PulseAudio」→ Bluez5、PulseAudio；「Bluetooth headset via PipeWire」→ PipeWire
        m = re.search(r"\b(?:via|with|using|for|on|in|under)\s+(.+)$", part, re.IGNORECASE)
        if m:
            out.extend(p.strip() for p in m.group(1).split("/"))
    return out


def _names(segment: str, names: Sequence[str]) -> list[str]:
    s = segment.strip()
    found = []
    for name in names:
        pat = re.escape(name)
        if re.fullmatch(rf"(?:(?:Using|With|In|On|Under|Configuring|Configure)\s+)?{pat}(?:\s+(?:configuration|settings|support|method|setup|only|session|desktop|tips and tricks))?", s, re.IGNORECASE):
            found.append(name)
    return found


@dataclass(frozen=True)
class Conflict:
    wiki: str  # Wiki 這段寫的
    machine: str  # 這台是什麼

    def __str__(self) -> str:
        return f"寫的是 {self.wiki}，這台是 {self.machine}"


def conflicts(facts: Facts, page: str, parents: Sequence[str] = (), heading: str = "") -> list[Conflict]:
    """章節的路徑和這台的事實衝突的地方；查不到的事實（None）不算衝突。"""
    segs = _segments(page, parents, heading)
    found: list[Conflict] = []

    def check(table: dict[str, str], current: str | None, label: Callable[[str], str] = lambda v: v) -> None:
        if current is None:
            return
        for seg in segs:
            for name in _names(seg, list(table)):
                value = table[name]
                if value != current:
                    found.append(Conflict(label(name), label(current)))

    check(AUDIO_NAMES, facts.audio)
    check(DISPLAY_NAMES, facts.display)
    if facts.compositor is not None:
        for seg in segs:
            for name in _names(seg, DESKTOPS):
                if name.casefold() != facts.compositor.casefold() and not facts.compositor.casefold().startswith(name.casefold()):
                    found.append(Conflict(name, facts.compositor))
    check(BOOT_NAMES, facts.boot)
    if facts.network:
        for seg in segs:
            for name in _names(seg, list(NETWORK_NAMES)):
                if NETWORK_NAMES[name] not in facts.network:
                    found.append(Conflict(name, "、".join(facts.network)))
    vendors = {g.vendor for g in facts.gpus}
    if vendors:
        for seg in segs:
            for name in _names(seg, list(GPU_NAMES)):
                if GPU_NAMES[name] not in vendors:
                    found.append(Conflict(f"{name}（{GPU_NAMES[name]} 顯示卡）", "、".join(sorted(vendors)) + " 顯示卡"))
    if facts.cpu:
        for seg in segs:
            for name in _names(seg, list(CPU_NAMES)):
                if CPU_NAMES[name] != facts.cpu:
                    found.append(Conflict(f"{name}（{CPU_NAMES[name]} CPU）", f"{facts.cpu} CPU"))
    return list(dict.fromkeys(found))


# 章節裡提到的程式：指令行（「$ 指令」「# 指令」）的第一個字、「Install X, Y and Z」、「the X package」、「XAUR」（AUR 套件，
# 連結文字和 AUR 標記黏在一起），以及只有一個小寫字的連結（wiki.Section.links）。內文裡和套件同名的普通英文字太多
# （the most、the usage 都是官方套件），所以不從純文字猜
_NAME = r"[a-z0-9](?:[a-z0-9._+-]*[a-z0-9+])?"  # 不以「.」「-」結尾：句尾的句點不是名稱的一部分
_COMMAND_LINE = re.compile(r"^\s*[$#]\s+(?:sudo\s+)?(" + _NAME + ")", re.MULTILINE)
_LIST = r"((?:" + _NAME + r"(?:AUR)?)(?:(?:,\s*|,?\s+and\s+|,?\s+or\s+)" + _NAME + r"(?:AUR)?)*)"
_INSTALL = re.compile(r"\b[Ii]nstall(?:ing)?\s+(?:the\s+)?" + _LIST)
_THE_PACKAGE = re.compile(r"\bthe\s+" + _LIST + r"\s+packages?\b")
_AUR = re.compile(r"\b(" + _NAME + r")AUR\b")
_NOT_PROGRAMS = {"the", "a", "an", "and", "or", "to", "it", "this", "that", "your", "following", "package", "packages"}


def mentioned(text: str, links: Sequence[str], repo_names: frozenset[str], known: Callable[[str], bool]) -> tuple[list[str], list[str]]:
    """(提到的程式或套件, 其中的 AUR 套件)，依出現的順序。links 是建索引時篩過的連結（wiki.program_links）；
    known：這台有裝（套件或 PATH 上的指令）。"""
    aur = list(dict.fromkeys(_AUR.findall(text)))
    names = list(_COMMAND_LINE.findall(text))
    for pattern in (_INSTALL, _THE_PACKAGE):
        for m in pattern.finditer(text):
            for word in re.split(r",\s*|,?\s+and\s+|,?\s+or\s+", m.group(1)):
                word = word.strip().removesuffix("AUR")
                if word in repo_names or word in aur or known(word):
                    names.append(word)
    names += aur
    names += links
    return [n for n in dict.fromkeys(names) if n not in _NOT_PROGRAMS], aur


@dataclass(frozen=True)
class Related:
    name: str
    description: str
    score: float


RELATED_K = 3
# 2026-10-24 量的：章節對自己裝的套件說明的 cosine 集中在 0.4–0.75，對的那個常在前三（Using bbswitch → envycontrol 0.57 第一、
# Fully power down discrete GPU → envycontrol 0.52 第三、Screen capture › Wayland → wf-recorder 0.73、grim 0.70）
RELATED_FLOOR = 0.5
PACKAGE_INSTRUCT = "Instruct: Given a question, retrieve installed software packages that can do it\nQuery: {}"
HAVE_DESCRIBED = 4  # 「這台有裝」附上套件說明的個數


def package_text(name: str, description: str) -> str:
    return f"{name}: {description}"


class PackageVectors:
    """使用者自己裝的套件（不含依賴）的「名稱: 說明」向量，找「這台有裝、可能相關」的套件。
    向量存在 recipe 的向量快取（embeddings.sqlite）；新裝的套件第一次用到時才算（CPU 上 187 份約十秒，之後幾毫秒）。"""

    def __init__(self, embedder: embed.Embedder, cache: embed.VectorCache) -> None:
        self.embedder, self.cache = embedder, cache
        self._lock = threading.Lock()

    def _matrix(self, facts: Facts) -> tuple[list[tuple[str, str]], np.ndarray] | None:
        pkgs = sorted((p.name, p.description) for p in facts.packages.values() if p.explicit)
        texts = [package_text(n, d) for n, d in pkgs]
        with self._lock:
            have = self.cache.get(self.embedder.model, texts)
            todo = [t for t in texts if t not in have]
            try:
                for i in range(0, len(todo), 16):
                    chunk = todo[i : i + 16]
                    self.cache.put(self.embedder.model, chunk, self.embedder.embed(chunk))
            except embed.EmbedError as e:
                log.warning("could not embed installed packages: %s", e)
            if todo:
                have = self.cache.get(self.embedder.model, texts)
        rows = [(pkg, have[t]) for pkg, t in zip(pkgs, texts) if t in have]
        if not rows:
            return None
        return [p for p, _ in rows], np.vstack([v for _, v in rows])

    def related(self, vec: np.ndarray, facts: Facts, exclude: Sequence[str] = ()) -> list[Related]:
        found = self._matrix(facts)
        if found is None:
            return []
        pkgs, matrix = found
        scores = matrix @ vec
        out = []
        for i in np.argsort(-scores):
            if scores[i] < RELATED_FLOOR or len(out) == RELATED_K:
                break
            name, desc = pkgs[i]
            if name not in exclude:
                out.append(Related(name, desc, float(scores[i])))
        return out

    def related_to_text(self, text: str, facts: Facts, exclude: Sequence[str] = ()) -> list[Related]:
        """text 是使用者的問句。2026-10-24 量 10 句：不加 instruct 時「關閉獨顯的程式是什麼」前幾名是 wlogout、swayosd、nwg-displays
        （模型照著改答 nwg-displays），加了之後 envycontrol 第一；其餘 9 句一樣好或更好。"""
        try:
            vec = self.embedder.embed([PACKAGE_INSTRUCT.format(text)])[0]
        except embed.EmbedError:
            return []
        return self.related(vec, facts, exclude)


# 到處都有的指令：「這節提到、這台有裝」不列它們，免得重要的被淹掉
COMMON_COMMANDS = frozenset({
    "echo", "cat", "dd", "ls", "cp", "mv", "rm", "mkdir", "chmod", "chown", "grep", "sed", "awk", "tee", "find", "sort", "head", "tail",
    "less", "watch", "modprobe", "lsblk", "systemctl", "journalctl", "mount", "umount", "ln", "touch", "install", "sudo", "su", "env",
})


def note(
    facts: Facts, conflict: Sequence[Conflict], programs: Sequence[str], aur: Sequence[str], has_command: Callable[[str], bool],
    related: Sequence[Related], skipped: Sequence[str] = (),
) -> str:
    """附在 Wiki 內容後面的本機對照。"""
    lines = [f"本機對照（Pod 依 {facts.checked_at:%H:%M:%S} 查的本機狀態比對，不是 Wiki 寫的）："]
    if conflict:
        lines.append("- 和這台不同：" + "；".join(map(str, conflict)))
    have = [p for p in programs if facts.installed(p) or has_command(p)]
    missing = [p for p in programs if p not in have]
    shown_have = [p for p in have if p not in COMMON_COMMANDS]
    if shown_have:
        # 附上這台的套件說明：Wiki 講的可能是同名的另一個程式（2026-10-24：Wiki 的 envycontrol 是 alsa-tools 裡的音效卡工具，
        # 這台裝的是 NVIDIA Optimus 切換工具，模型照 Wiki 說這台沒裝）
        described = [p for p in shown_have if p in facts.packages][:HAVE_DESCRIBED]
        lines.append("- 這節提到、這台有裝：" + "、".join(
            f"{p}（這台的套件說明：{facts.packages[p].description}）" if p in described else p for p in shown_have
        ))
    if missing:
        lines.append("- 這節提到、這台沒裝：" + "、".join(f"{p}（AUR）" if p in aur else p for p in missing) + "（要用就得先安裝）")
    shown = [r for r in related if r.name not in have]
    if shown:
        lines.append("- 這台有裝、可能相關：" + "；".join(f"{r.name}（{r.description}）" for r in shown))
    if skipped:
        lines.append("- 已略過和這台不符的小節：" + "；".join(skipped))
    if len(lines) == 1:
        lines.append("- 這節沒有提到特定的程式或系統")
    return "\n".join(lines)
