from datetime import datetime

import pytest

from pod_assistant import localize
from pod_assistant.facts import Facts, Gpu, Package

HERE = Facts(
    checked_at=datetime(2026, 10, 24, 15, 0, 0), audio="PipeWire", compositor="Hyprland", display="Wayland", network=("NetworkManager",),
    boot="GRUB", cpu="Intel", gpus=(Gpu("Intel", "active", True), Gpu("NVIDIA", "suspended", False)),
    packages={"envycontrol": Package("envycontrol", "CLI tool for Nvidia Optimus graphics mode switching", True)},
)


@pytest.mark.parametrize(("page", "parents", "heading", "wiki"), [
    ("PulseAudio", (), "", "PulseAudio"),
    ("PulseAudio/Troubleshooting", ("Bluetooth",), "No sound", "PulseAudio"),
    ("Bluetooth headset", (), "Headset via Bluez5/PulseAudio", "PulseAudio"),
    ("Backlight", ("Color correction",), "Xorg configuration", "Xorg"),
    ("Activating numlock on bootup", ("X.org",), "GNOME", "X.org"),
    ("Screen capture", ("Desktop environment specific",), "KDE", "KDE"),
    ("Kernel parameters", ("Boot loader configuration",), "systemd-boot", "systemd-boot"),
    ("IPv6", ("Static configuration",), "systemd-networkd", "systemd-networkd"),
    ("AMDGPU", (), "Installation", "AMDGPU（AMD 顯示卡）"),
    ("CPU frequency scaling", ("Scaling drivers",), "amd_pstate", "amd_pstate（AMD CPU）"),
])
def test_sections_about_another_stack_conflict(page, parents, heading, wiki):
    assert wiki in [c.wiki for c in localize.conflicts(HERE, page, parents, heading)]


@pytest.mark.parametrize(("page", "parents", "heading"), [
    ("PipeWire", (), "Bluetooth devices"),
    ("Bluetooth headset", (), "Headset via PipeWire"),
    ("Hyprland", ("Configuration",), "Screen backlight"),
    ("Kernel parameters", ("Boot loader configuration",), "GRUB"),
    ("NVIDIA", (), "Installation"),
    ("Hybrid graphics", ("Fully power down discrete GPU",), "Using bbswitch"),  # 要另外安裝的作法不是衝突
    ("GNOME Keyring", (), "Installation"),  # 名稱的一部分不算
    ("PulseAudio is mentioned", (), "Troubleshooting"),
])
def test_sections_that_fit_this_machine_do_not_conflict(page, parents, heading):
    assert localize.conflicts(HERE, page, parents, heading) == []


def test_an_unknown_fact_is_never_a_conflict():
    blank = Facts(checked_at=HERE.checked_at)
    assert localize.conflicts(blank, "PulseAudio", (), "") == [] and localize.conflicts(blank, "Xorg", (), "") == []


def test_conflict_reads_as_the_difference():
    assert str(localize.conflicts(HERE, "PulseAudio", (), "")[0]) == "寫的是 PulseAudio，這台是 PipeWire"


REPO = frozenset({"bluez-utils", "pavucontrol", "acpi_call", "most", "usage", "tlp"})


def test_mentioned_programs_come_from_commands_install_lists_aur_marks_and_package_links():
    text = (
        "Install the bluez-utils and pavucontrol packages.\n$ bluetoothctl\n# modprobe acpi_call\n"
        "Install lightAUR and add your user to the video group. This is the most common setup; the usage is simple."
    )
    names, aur = localize.mentioned(text, ("bbswitch",), REPO, lambda n: n == "bluetoothctl")
    assert names == ["bluetoothctl", "modprobe", "bluez-utils", "pavucontrol", "light", "bbswitch"] and aur == ["light"]


def test_note_marks_what_is_missing_what_is_installed_and_what_differs():
    related = [localize.Related("envycontrol", "CLI tool for Nvidia Optimus graphics mode switching", 0.57)]
    conflict = localize.conflicts(HERE, "Bluetooth headset", (), "Headset via Bluez5/PulseAudio")
    text = localize.note(HERE, conflict, ["bbswitch", "light", "cat", "envycontrol"], ["light"], lambda n: n == "cat", related, ["Using acpi_call"])
    assert text.splitlines() == [
        "本機對照（Pod 依 15:00:00 查的本機狀態比對，不是 Wiki 寫的）：",
        "- 和這台不同：寫的是 PulseAudio，這台是 PipeWire",
        "- 這節提到、這台有裝：envycontrol（這台的套件說明：CLI tool for Nvidia Optimus graphics mode switching）",  # cat 到處都有，不列
        "- 這節提到、這台沒裝：bbswitch、light（AUR）（要用就得先安裝）",
        "- 已略過和這台不符的小節：Using acpi_call",
    ]  # envycontrol 這節已經提到，不再列成「可能相關」
    alone = localize.note(HERE, [], ["bbswitch"], [], lambda n: False, related)
    assert "- 這台有裝、可能相關：envycontrol（CLI tool for Nvidia Optimus graphics mode switching）" in alone


def test_note_says_so_when_there_is_nothing_to_compare():
    assert localize.note(HERE, [], [], [], lambda n: False, []).endswith("- 這節沒有提到特定的程式或系統")
