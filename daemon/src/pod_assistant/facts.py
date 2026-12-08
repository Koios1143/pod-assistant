"""本機事實（design.md §6「① 收集事實」）：工具模式回答與 Arch Wiki 對照（localize.py）用的這台電腦目前的狀態。

事實會變（換音訊伺服器、裝新套件、獨顯休眠），所以不存檔、每次提問時重讀，並記下查詢時間：
- 正在跑的程式（音訊伺服器、compositor、網路管理）：讀 /proc/*/comm，不叫子行程，約 10 ms
- CPU、GPU：讀 /proc/cpuinfo 與 /sys/bus/pci；獨顯的 runtime_status 只是 sysfs 檔案，讀它不會叫醒獨顯
- 開機程式：看 /boot、/efi 底下的設定檔
- 套件：讀 pacman 的本機資料庫（/var/lib/pacman/local/*/desc），資料庫目錄的 mtime 變了才重讀；
  官方套件庫的名稱（判斷 Wiki 提到的字是不是套件）讀 sync 資料庫，同樣看 mtime
"""

import os
import re
import tarfile
import threading
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

PACMAN_LOCAL = Path("/var/lib/pacman/local")
PACMAN_SYNC = Path("/var/lib/pacman/sync")
PCI = Path("/sys/bus/pci/devices")
PROC = Path("/proc")
GPU_VENDORS = {"0x8086": "Intel", "0x10de": "NVIDIA", "0x1002": "AMD"}

# comm（最多 15 個字元）→ 這台在用的東西
AUDIO = {"pipewire": "PipeWire", "pulseaudio": "PulseAudio"}
COMPOSITORS = {
    "Hyprland": "Hyprland", "sway": "Sway", "kwin_wayland": "KDE Plasma", "kwin_x11": "KDE Plasma", "gnome-shell": "GNOME",
    "niri": "niri", "river": "river", "labwc": "labwc", "wayfire": "Wayfire", "xfwm4": "Xfce", "i3": "i3", "openbox": "Openbox",
    "bspwm": "bspwm", "dwm": "dwm", "awesome": "awesome", "qtile": "Qtile", "cinnamon": "Cinnamon", "marco": "MATE",
}
WAYLAND_COMPOSITORS = {"Hyprland", "Sway", "niri", "river", "labwc", "Wayfire"}
NETWORK = {
    "NetworkManager": "NetworkManager", "systemd-network": "systemd-networkd", "iwd": "iwd", "connmand": "ConnMan",
    "netctl": "netctl", "wicd": "Wicd", "dhcpcd": "dhcpcd",
}
INPUT_METHODS = {"fcitx5": "fcitx5", "fcitx": "fcitx", "ibus-daemon": "IBus"}
POWER = {"tlp": "TLP", "power-profiles-": "power-profiles-daemon", "auto-cpufreq": "auto-cpufreq", "thermald": "thermald", "tuned": "TuneD"}
BOOT = (  # (設定檔, 開機程式)；依序，第一個存在的算
    ("boot/loader/loader.conf", "systemd-boot"), ("efi/loader/loader.conf", "systemd-boot"), ("boot/efi/loader/loader.conf", "systemd-boot"),
    ("boot/grub/grub.cfg", "GRUB"), ("boot/limine.conf", "Limine"), ("boot/limine/limine.conf", "Limine"),
    ("boot/EFI/refind/refind.conf", "rEFInd"), ("efi/EFI/refind/refind.conf", "rEFInd"), ("boot/efi/EFI/refind/refind.conf", "rEFInd"),
    ("boot/syslinux/syslinux.cfg", "Syslinux"),
)


@dataclass(frozen=True)
class Package:
    name: str
    description: str
    explicit: bool  # 使用者自己裝的（不是依賴）
    provides: tuple[str, ...] = ()


@dataclass(frozen=True)
class Gpu:
    vendor: str
    power: str  # active／suspended／…（runtime_status）
    boot_vga: bool  # 開機時顯示用的那張，筆電上通常是內顯


@dataclass(frozen=True)
class Facts:
    checked_at: datetime
    audio: str | None = None
    audio_extras: tuple[str, ...] = ()  # pipewire-pulse、wireplumber
    compositor: str | None = None
    display: str | None = None  # Wayland／Xorg
    xwayland: bool = False
    network: tuple[str, ...] = ()
    boot: str | None = None
    cpu: str | None = None
    gpus: tuple[Gpu, ...] = ()
    input_method: str | None = None
    power: tuple[str, ...] = ()
    bluetooth: bool = False
    batteries: tuple[str, ...] = ()  # /sys/class/power_supply 裡 type 是 Battery 的（BAT1）
    disks: tuple[str, ...] = ()  # 「nvme0n1（SSD，NVMe）」
    kernel: str = ""
    packages: Mapping[str, Package] = field(default_factory=dict)

    def installed(self, name: str) -> bool:
        return name in self.packages or any(name in p.provides for p in self.packages.values())

    def lines(self) -> list[str]:
        """給模型看的事實，一行一項；只列查得到的。"""
        out = []
        if self.display or self.compositor:
            out.append(f"顯示：{self.display or '不明'}，{self.compositor or '不明的 compositor'}" + ("（Xwayland 有在跑，X11 程式可以用）" if self.xwayland else ""))
        if self.audio:
            # 只寫「PipeWire」時模型會說 pactl 不能用（2026-10-24 bench 的 t7，3/3），所以寫出 pipewire-pulse 代表什麼
            extras = {"pipewire-pulse": "pipewire-pulse（PulseAudio 的指令 pactl、pavucontrol 照樣能用）", "wireplumber": "wireplumber（wpctl）"}
            out.append(f"音訊：{self.audio}" + (f"；{'、'.join(extras.get(e, e) for e in self.audio_extras)}" if self.audio_extras else ""))
        if self.network:
            out.append("網路：" + "、".join(self.network))
        if self.gpus:
            out.append("顯示卡：" + "、".join(
                f"{g.vendor}（{'內顯' if g.boot_vga and len(self.gpus) > 1 else '獨顯' if len(self.gpus) > 1 else '唯一的顯示卡'}，{g.power}）"
                for g in self.gpus
            ))
        if self.cpu:
            out.append(f"CPU：{self.cpu}")
        if self.boot:
            out.append(f"開機程式：{self.boot}")
        if self.input_method:
            out.append(f"輸入法：{self.input_method}")
        out.append("電源管理：" + ("、".join(self.power) if self.power else "沒有在跑的電源管理服務（TLP、power-profiles-daemon 等）"))
        if self.bluetooth:
            out.append("藍牙：bluetoothd 有在跑")
        # #131：「還有多少電」模型讀 BAT0（這台是 BAT1），讀不到就說「沒有電池」；「硬碟是 SSD 嗎」說「無法確認」
        out.append("電池：" + ("、".join(f"/sys/class/power_supply/{b}" for b in self.batteries) if self.batteries else "沒有（桌機或電池沒被偵測到）"))
        if self.disks:
            out.append("磁碟：" + "、".join(self.disks))
        if self.kernel:
            out.append(f"核心：{self.kernel}")
        if self.packages:
            out.append(f"套件：{len(self.packages)} 個已安裝（自己裝的 {sum(p.explicit for p in self.packages.values())} 個）")
        return out

    def text(self, query: str = "") -> str:
        """query：使用者的句子。裡面提到的名字是這台裝的套件時，附上它的說明（2026-10-24：問「envycontrol 是什麼」，
        Wiki 搜到同名不同物的 envy24control，模型照著說這台沒裝；本機對照裡的「可能相關」它沒用上）。"""
        lines = self.lines()
        for name in dict.fromkeys(re.findall(r"[A-Za-z0-9][A-Za-z0-9._+-]*", query)):
            pkg = self.packages.get(name.lower())
            if pkg is not None:
                lines.append(f"你問到的 {pkg.name}：這台有裝，套件說明「{pkg.description}」")
        return f"本機狀態（Pod 剛查的，{self.checked_at:%H:%M:%S}；以這裡為準）：\n" + "\n".join(f"- {line}" for line in lines)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def running(proc: Path = PROC) -> set[str]:
    """看得到的行程的 comm。別的使用者的行程也看得到 comm（除非 /proc 掛了 hidepid）。"""
    names = set()
    for entry in proc.iterdir() if proc.is_dir() else ():
        if entry.name.isdigit():
            comm = _read(entry / "comm")
            if comm:
                names.add(comm)
    return names


def _cpu(proc: Path) -> str | None:
    m = re.search(r"^vendor_id\s*:\s*(\S+)", _read(proc / "cpuinfo"), re.MULTILINE)
    return {"GenuineIntel": "Intel", "AuthenticAMD": "AMD"}.get(m.group(1), m.group(1)) if m else None


def _gpus(pci: Path) -> tuple[Gpu, ...]:
    found = []
    for dev in sorted(pci.iterdir()) if pci.is_dir() else ():
        if _read(dev / "class").startswith("0x03"):
            vendor = GPU_VENDORS.get(_read(dev / "vendor"), _read(dev / "vendor"))
            found.append(Gpu(vendor, _read(dev / "power" / "runtime_status") or "不明", _read(dev / "boot_vga") == "1"))
    return tuple(found)


def _boot(root: Path) -> str | None:
    return next((name for path, name in BOOT if (root / path).is_file()), None)


def _desc_fields(text: str) -> dict[str, list[str]]:
    fields: dict[str, list[str]] = {}
    key = None
    for line in text.splitlines():
        if line.startswith("%") and line.endswith("%"):
            key = line.strip("%")
            fields[key] = []
        elif key and line:
            fields[key].append(line)
    return fields


def _provided(entries: Iterable[str]) -> tuple[str, ...]:
    return tuple(re.split(r"[<>=]", e, maxsplit=1)[0] for e in entries)


class PackageDb:
    """pacman 的本機資料庫與官方套件庫的名稱；目錄的 mtime 變了才重讀（安裝、移除、升級都會改到）。"""

    def __init__(self, local: Path = PACMAN_LOCAL, sync: Path = PACMAN_SYNC) -> None:
        self.local, self.sync = local, sync
        self._lock = threading.Lock()
        self._local_key: float | None = None
        self._local: dict[str, Package] = {}
        self._sync_key: tuple[float, ...] | None = None
        self._sync: frozenset[str] = frozenset()

    def installed(self) -> dict[str, Package]:
        with self._lock:
            key = _mtime(self.local)
            if key != self._local_key:
                self._local, self._local_key = self._read_local(), key
            return self._local

    def _read_local(self) -> dict[str, Package]:
        packages = {}
        for entry in self.local.iterdir() if self.local.is_dir() else ():
            f = _desc_fields(_read(entry / "desc"))
            if f.get("NAME"):
                name = f["NAME"][0]
                packages[name] = Package(name, " ".join(f.get("DESC", [])), f.get("REASON", ["0"])[0] != "1", _provided(f.get("PROVIDES", [])))
        return packages

    def repo_names(self) -> frozenset[str]:
        """官方套件庫（core、extra、multilib）的套件名稱。"""
        with self._lock:
            dbs = sorted(self.sync.glob("*.db")) if self.sync.is_dir() else []
            key = tuple(_mtime(db) or 0.0 for db in dbs)
            if key != self._sync_key:
                names = set()
                for db in dbs:
                    try:
                        with tarfile.open(db) as tar:
                            names.update(m.name.rsplit("-", 2)[0] for m in tar if m.isdir())
                    except (OSError, tarfile.TarError):
                        continue
                self._sync, self._sync_key = frozenset(names), key
            return self._sync


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def _batteries(root: Path) -> tuple[str, ...]:
    base = root / "sys" / "class" / "power_supply"
    try:
        return tuple(sorted(d.name for d in base.iterdir() if _read(d / "type") == "Battery"))
    except OSError:
        return ()


def _disks(root: Path) -> tuple[str, ...]:
    """實體磁碟與種類；loop、zram、ram 這類虛擬裝置不列。"""
    base = root / "sys" / "block"
    out = []
    try:
        devs = sorted(base.iterdir())
    except OSError:
        return ()
    for d in devs:
        if d.name.startswith(("loop", "zram", "ram", "dm-", "sr")):
            continue
        rot = _read(d / "queue" / "rotational")
        kind = "SSD，NVMe" if d.name.startswith("nvme") else "SSD" if rot == "0" else "傳統硬碟（HDD）" if rot == "1" else "不明"
        out.append(f"{d.name}（{kind}）")
    return tuple(out)


def _power(procs: set[str], root: Path) -> tuple[str, ...]:
    """在跑的電源管理。TLP 是 oneshot 服務：開機時套用設定就結束，沒有行程（#320：模型說「沒有啟動 TLP」，其實有）；
    它在 /run/tlp/ 留下這次開機的狀態，以那個為準。"""
    found = [name for comm, name in POWER.items() if comm in procs]
    if "TLP" not in found and (root / "run" / "tlp").is_dir():
        found.insert(0, "TLP")
    return tuple(found)


class Collector:
    def __init__(self, db: PackageDb | None = None, proc: Path = PROC, pci: Path = PCI, root: Path = Path("/")) -> None:
        self.db = db or PackageDb()
        self.proc, self.pci, self.root = proc, pci, root

    def collect(self) -> Facts:
        procs = running(self.proc)
        audio = next((name for comm, name in AUDIO.items() if comm in procs), None)
        compositor = next((name for comm, name in COMPOSITORS.items() if comm in procs), None)
        display = "Wayland" if compositor in WAYLAND_COMPOSITORS or "kwin_wayland" in procs else "Xorg" if "Xorg" in procs else None
        return Facts(
            checked_at=datetime.now().astimezone(),
            audio=audio,
            audio_extras=tuple(n for n in ("pipewire-pulse", "wireplumber") if n in procs) if audio == "PipeWire" else (),
            compositor=compositor,
            display=display,
            xwayland="Xwayland" in procs,
            network=tuple(name for comm, name in NETWORK.items() if comm in procs) + (("wpa_supplicant",) if "wpa_supplicant" in procs else ()),
            boot=_boot(self.root),
            cpu=_cpu(self.proc),
            gpus=_gpus(self.pci),
            input_method=next((name for comm, name in INPUT_METHODS.items() if comm in procs), None),
            power=_power(procs, self.root),
            bluetooth="bluetoothd" in procs,
            batteries=_batteries(self.root),
            disks=_disks(self.root),
            kernel=os.uname().release,
            packages=self.db.installed(),
        )
