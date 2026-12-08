import os
from pathlib import Path

from pod_assistant import facts


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def package(local: Path, name: str, desc: str, explicit: bool, provides: str = "") -> None:
    text = f"%NAME%\n{name}\n\n%DESC%\n{desc}\n\n"
    if not explicit:
        text += "%REASON%\n1\n\n"
    if provides:
        text += f"%PROVIDES%\n{provides}\n\n"
    write(local / f"{name}-1.0-1" / "desc", text)


def machine(tmp_path: Path, procs: list[str]) -> facts.Collector:
    proc, pci, root, local = tmp_path / "proc", tmp_path / "pci", tmp_path / "root", tmp_path / "local"
    for pid, comm in enumerate(procs, start=100):
        write(proc / str(pid) / "comm", comm + "\n")
    write(proc / "self" / "comm", "python")  # 不是數字的目錄不算
    write(proc / "cpuinfo", "processor\t: 0\nvendor_id\t: GenuineIntel\n")
    for dev, vendor, boot_vga, power in (("0000:00:02.0", "0x8086", "1", "active"), ("0000:01:00.0", "0x10de", "0", "suspended")):
        write(pci / dev / "class", "0x030000")
        write(pci / dev / "vendor", vendor)
        write(pci / dev / "boot_vga", boot_vga)
        write(pci / dev / "power" / "runtime_status", power)
    write(pci / "0000:00:1f.3" / "class", "0x040300")  # 音效卡不是顯示卡
    write(root / "boot" / "grub" / "grub.cfg", "")
    package(local, "envycontrol", "CLI tool for Nvidia Optimus graphics mode switching", True)
    package(local, "pipewire-pulse", "Low-latency audio/video router and processor - PulseAudio replacement", False, "pulse-native-provider")
    return facts.Collector(facts.PackageDb(local, tmp_path / "sync"), proc, pci, root)


def test_collects_what_is_running_and_the_hardware(tmp_path):
    f = machine(tmp_path, ["Hyprland", "Xwayland", "pipewire", "pipewire-pulse", "wireplumber", "NetworkManager", "fcitx5", "bluetoothd"]).collect()
    assert (f.compositor, f.display, f.xwayland, f.audio, f.network, f.boot, f.cpu) == (
        "Hyprland", "Wayland", True, "PipeWire", ("NetworkManager",), "GRUB", "Intel",
    )
    assert f.audio_extras == ("pipewire-pulse", "wireplumber") and f.input_method == "fcitx5" and f.bluetooth and f.power == ()
    assert [(g.vendor, g.power, g.boot_vga) for g in f.gpus] == [("Intel", "active", True), ("NVIDIA", "suspended", False)]
    assert f.installed("envycontrol") and f.installed("pulse-native-provider") and not f.installed("bbswitch")
    text = f.text()
    assert text.startswith(f"本機狀態（Pod 剛查的，{f.checked_at:%H:%M:%S}；以這裡為準）")
    assert "顯示卡：Intel（內顯，active）、NVIDIA（獨顯，suspended）" in text and "沒有在跑的電源管理服務" in text
    assert "套件：2 個已安裝（自己裝的 1 個）" in text


def test_facts_are_read_again_every_time(tmp_path):
    c = machine(tmp_path, ["pipewire"])
    assert c.collect().audio == "PipeWire"
    write(tmp_path / "proc" / "100" / "comm", "pulseaudio\n")
    assert c.collect().audio == "PulseAudio"


def test_the_package_list_is_reread_when_pacman_changes_it(tmp_path):
    c = machine(tmp_path, [])
    assert not c.collect().installed("bbswitch")
    local = tmp_path / "local"
    package(local, "bbswitch", "Kernel module allowing to switch dedicated graphics card on Optimus laptops", True)
    os.utime(local, (1e9, 1e9))  # 目錄的 mtime 變了（安裝、移除、升級都會）
    assert c.collect().installed("bbswitch")


def test_unknown_things_are_left_out(tmp_path):
    f = facts.Collector(facts.PackageDb(tmp_path / "none", tmp_path / "none"), tmp_path / "none", tmp_path / "none", tmp_path).collect()
    assert f.audio is None and f.gpus == () and f.boot is None
    assert not any(line.startswith(("顯示", "音訊", "開機")) for line in f.lines())


def test_a_package_named_in_the_question_comes_with_its_own_description(tmp_path):
    f = machine(tmp_path, []).collect()
    assert "- 你問到的 envycontrol：這台有裝，套件說明「CLI tool for Nvidia Optimus graphics mode switching」" in f.text("envycontrol 是什麼")
    assert "你問到的" not in f.text("bbswitch 是什麼")


def test_the_battery_name_and_disk_kinds_are_facts(tmp_path):
    # #131：模型讀 BAT0（這台是 BAT1）就說「沒有電池」；「硬碟是 SSD 嗎」說「無法確認」
    c = machine(tmp_path, ["Hyprland"])
    root = tmp_path / "root"
    write(root / "sys" / "class" / "power_supply" / "BAT1" / "type", "Battery\n")
    write(root / "sys" / "class" / "power_supply" / "AC" / "type", "Mains\n")
    write(root / "sys" / "block" / "nvme0n1" / "queue" / "rotational", "0\n")
    write(root / "sys" / "block" / "sda" / "queue" / "rotational", "1\n")
    write(root / "sys" / "block" / "loop0" / "queue" / "rotational", "0\n")
    text = c.collect().text()
    assert "電池：/sys/class/power_supply/BAT1" in text and "AC" not in text
    assert "磁碟：nvme0n1（SSD，NVMe）、sda（傳統硬碟（HDD））" in text and "loop0" not in text


def test_tlp_counts_without_a_process(tmp_path):
    """#320：TLP 是 oneshot 服務，沒有行程；模型照「沒有在跑的電源管理服務」說這台沒啟動 TLP。"""
    c = machine(tmp_path, ["Hyprland"])
    assert c.collect().power == ()
    (tmp_path / "root" / "run" / "tlp").mkdir(parents=True)
    assert c.collect().power == ("TLP",)
