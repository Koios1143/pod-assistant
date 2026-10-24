import gzip
import json
from pathlib import Path

import pytest
from fake_embed import FakeEmbedder
from test_brain import FakeExecutor

from pod_assistant import tools, wiki


def toc(*entries: tuple[str, str]) -> list[str]:
    """arch-wiki-lite 的目錄：每一項是 @@b、編號、標題、@@w，中間夾著空行與縮排。"""
    lines = ["@@bJump to content@@w", "\tContents", "\t\t\t@@b", "\t\t\t\tBeginning", "\t\t\t@@w"]
    for number, title in entries:
        lines += ["\t\t@@b", "", f"\t\t\t\t{number}", f"\t\t\t\t{title}", "\t\t@@w", f"\t\t\t\tToggle {title} subsection"]
    return [*lines, "Toggle the table of contents"]


def page_lines(title: str, entries: list[tuple[str, str]], body: list[str], categories: list[str]) -> list[str]:
    foot = [f"@@bCategory@@w: @@b{categories[0]}@@w"] if len(categories) == 1 else ["@@bCategories@@w: ", *(f"@@b{c}@@w" for c in categories)]
    return [
        *toc(*entries), f"\t\t\t\t\t{title}", "\tAppearance", "\t\t\t\t\t\tFrom ArchWiki", *body, *foot,
        '\tRetrieved from "@@bhttps://wiki.archlinux.org/index.php?title=X@@w"',
    ]


HEADSET = page_lines(
    "Bluetooth headset",
    [("1", "Headset via PipeWire"), ("1.1", "Troubleshooting"), ("2", "Headset via Bluez5"), ("2.1", "Configuration via CLI"),
     ("2.2", "Troubleshooting"), ("2.2.1", "Pairing works, but connecting does not"), ("2.2.2", "Bad sound / Static noise")],
    [
        "Related articles", "@@bBluetooth@@w", "There are three Bluetooth audio systems.", "",
        "Headset via PipeWire", "@@bPipeWire@@w acts as a drop-in replacement for PulseAudio.",
        "Troubleshooting", "See @@bPipeWire#Troubleshooting@@w.",
        "Headset via Bluez5", "Install bluez-utils.",
        "Configuration via CLI", "@@bStart@@w bluetooth.service.", "$ bluetoothctl", "  [bluetooth]# power on",
        "Troubleshooting", "Many users report frustration with A2DP.",
        "Pairing works, but connecting does not", "Restart PulseAudio and try again.",
        "Bad sound / Static noise", "Check the codec.",
    ],
    ["Sound", "Bluetooth"],
)
HYBRID = page_lines(
    "Hybrid graphics", [("1", "Fully power down discrete GPU")],
    ["Hybrid graphics combines two GPUs.", "Fully power down discrete GPU", "Use envycontrol or bbswitch to turn off the discrete GPU."],
    ["Graphics"],
)
LAPTOP = page_lines("Lenovo Yoga 7i", [("1", "Suspend")], ["Hardware PCI/USB ID Working?", "Suspend", "See Power management."], ["Lenovo"])
ACER = page_lines("Acer Predator", [("1", "Bluetooth")], ["Hardware PCI/USB ID Working?", "Bluetooth", "Works out of the box."], ["Acer"])
NO_TOC = page_lines("Tiny", [], ["Just a lead paragraph."], ["Commands"])
NO_TOC = [line for line in NO_TOC if line.strip() != "Toggle the table of contents"]


@pytest.fixture
def wiki_dir(tmp_path: Path) -> Path:
    d = tmp_path / "text"
    d.mkdir()
    pages = [
        ("en/Bluetooth_headset", HEADSET), ("en/Hybrid_graphics", HYBRID), ("en/Lenovo_Yoga_7i", LAPTOP), ("en/Acer_Predator", ACER),
        ("en/Tiny", NO_TOC), ("en/Category:Sound", ["x"]), ("zh-hant/Bluetooth", ["藍牙"]),
    ]
    (d / "index").write_text("".join(f"{name} {i:08d}\n" for i, (name, _) in enumerate(pages, start=1)), encoding="utf-8")
    with gzip.open(d / "arch-wiki.txt.gz", "wt", encoding="utf-8") as f:
        for i, (_, lines) in enumerate(pages, start=1):
            f.writelines(f"{i:08d}:{line}\n" for line in lines)
    return d


def sections(wiki_dir: Path, vendor: str = "Acer") -> dict[tuple[str, str], wiki.Section]:
    return {(s.page, s.number): s for s in wiki.parse(wiki_dir, vendor=vendor)}


def test_sections_follow_the_table_of_contents(wiki_dir):
    s = sections(wiki_dir)
    lead = s["Bluetooth headset", ""]
    assert lead.heading == "" and lead.children == ("Headset via PipeWire", "Headset via Bluez5")
    assert lead.body.startswith("Related articles") and "three Bluetooth audio systems" in lead.body
    cli = s["Bluetooth headset", "2.1"]
    assert cli.heading == "Configuration via CLI" and cli.parents == ("Headset via Bluez5",)
    assert cli.body == "Start bluetooth.service.\n$ bluetoothctl\n  [bluetooth]# power on"  # 連結標記拿掉、縮排留著
    assert s["Bluetooth headset", "2.2"].children == ("Pairing works, but connecting does not", "Bad sound / Static noise")
    assert s["Bluetooth headset", "2.2.1"].path == "Bluetooth headset › Headset via Bluez5 › Troubleshooting › Pairing works, but connecting does not"
    assert "Category" not in s["Bluetooth headset", "2.2.1"].body and "Category" not in s["Hybrid graphics", "1"].body


def test_a_page_without_a_table_of_contents_is_one_lead_section(wiki_dir):
    assert [x for x in sections(wiki_dir) if x[0] == "Tiny"] == [("Tiny", "")]
    assert sections(wiki_dir)["Tiny", ""].body == "Just a lead paragraph."


def test_only_english_articles_and_only_this_vendors_hardware_pages(wiki_dir):
    pages = {p for p, _ in sections(wiki_dir, vendor="Acer")}
    assert pages == {"Bluetooth headset", "Hybrid graphics", "Acer Predator", "Tiny"}
    assert "Lenovo Yoga 7i" in {p for p, _ in sections(wiki_dir, vendor="LENOVO")}
    assert not {"Acer Predator", "Lenovo Yoga 7i"} & {p for p, _ in sections(wiki_dir, vendor="")}


def test_a_hardware_page_is_recognised_by_its_device_table_when_the_vendor_is_unknown():
    assert not wiki.wanted("Zwide N8 Pro", ["Zwide"], "Hardware PCI/USB ID Working?", "Acer")
    assert wiki.wanted("Bluetooth", ["Bluetooth"], "Bluetooth is a wireless standard.", "Acer")
    assert not wiki.wanted("46e9acaef84302d3360be2bde4322873", ["Latviešu"], "", "Acer")


@pytest.fixture
def built(wiki_dir, tmp_path, monkeypatch) -> wiki.WikiIndex:
    monkeypatch.setenv("POD_PRIVATE_DATA", str(tmp_path / "private"))
    embedder = FakeEmbedder()
    secs = list(wiki.parse(wiki_dir, vendor="Acer"))
    assert wiki.build(secs, embedder, tmp_path) == len(secs)
    assert wiki.build(secs, embedder, tmp_path) == 0  # 重建只補沒算的
    index = wiki.WikiIndex.open(tmp_path, embedder)
    assert index is not None
    return index


def test_open_without_an_index_is_none(tmp_path, monkeypatch):
    monkeypatch.setenv("POD_PRIVATE_DATA", str(tmp_path / "private"))
    assert wiki.WikiIndex.open(tmp_path, FakeEmbedder()) is None


def test_search_finds_sections_and_skips_pointer_only_ones(built):
    hits = built.search("pairing connecting does not bluetooth")
    assert hits[0] == wiki.Hit("Bluetooth headset", "Headset via Bluez5 › Troubleshooting › Pairing works, but connecting does not",
                               "Restart PulseAudio and try again.")
    assert all(h.section != "Headset via PipeWire › Troubleshooting" for h in built.search("PipeWire Troubleshooting"))
    assert sum(h.page == "Bluetooth headset" for h in built.search("bluetooth headset")) <= wiki.PER_PAGE


def test_search_falls_back_to_fts_when_the_embedder_is_down(built):
    built._embedder.fail = True
    assert built.search("envycontrol")[0].page == "Hybrid graphics"


def test_read_a_section_with_its_subsections(built):
    found = built.read("bluetooth_headset", "Headset via Bluez5")
    assert found.section == "Headset via Bluez5"
    assert found.text.startswith("Install bluez-utils.")
    assert "## Headset via Bluez5 › Configuration via CLI\nStart bluetooth.service." in found.text
    assert "## Headset via Bluez5 › Troubleshooting › Pairing works, but connecting does not" in found.text
    assert "drop-in replacement" not in found.text


def test_read_the_lead_and_by_number(built):
    lead = built.read("Bluetooth headset")
    assert lead.section == "" and "drop-in" not in lead.text and lead.children == ("Headset via PipeWire", "Headset via Bluez5")
    assert built.read("Bluetooth headset", "2.1").section == "Headset via Bluez5 › Configuration via CLI"


def test_a_heading_used_twice_is_ambiguous_until_the_path_is_given(built):
    with pytest.raises(wiki.Ambiguous) as e:
        built.read("Bluetooth headset", "troubleshooting")
    assert e.value.candidates == ["Headset via PipeWire › Troubleshooting", "Headset via Bluez5 › Troubleshooting"]
    assert built.read("Bluetooth headset", "Headset via Bluez5 / Troubleshooting").text.startswith("Many users")
    assert built.read("Bluetooth headset", "shooting") is None  # 只比對完整的標題


def test_a_heading_with_a_slash_is_read_as_written(built):
    assert built.read("Bluetooth headset", "Bad sound / Static noise").text == "Check the codec."
    assert built.read("Bluetooth headset", "Troubleshooting › Bad sound / Static noise").text == "Check the codec."


def test_missing_page_or_section_is_none(built):
    assert built.read("No such page", "") is None
    assert built.read("Hybrid graphics", "Nope") is None
    assert built.pages_like("hybrid") == ["Hybrid graphics"]


# ── 工具 ──────────────────────────────────────────────────────────────────────

ASKED = tools.Asked("藍牙耳機連不上", {})


def box(tmp_path, index=None, **kw) -> tools.Toolbox:
    async def search(query, k):
        return []

    return tools.Toolbox(search, FakeExecutor(), tldr_roots=(), home=tmp_path, wiki_index=index, **kw)


async def call(b, name, **args):
    return await b.call(name, json.dumps(args), ASKED)


@pytest.mark.asyncio
async def test_wiki_tools_are_offered_only_with_an_index(tmp_path, built):
    without = box(tmp_path)
    assert not {"search_wiki", "read_section"} & {s["function"]["name"] for s in without.schemas()}
    assert "沒有 'search_wiki' 這個工具" in (await call(without, "search_wiki", query="bluetooth")).text
    assert {"search_wiki", "read_section"} <= {s["function"]["name"] for s in box(tmp_path, built).schemas()}


@pytest.mark.asyncio
async def test_search_wiki_lists_page_and_section_to_read_next(tmp_path, built):
    r = await call(box(tmp_path, built), "search_wiki", query="pairing connecting does not")
    assert r.ok
    assert "[1] page: Bluetooth headset｜section: Headset via Bluez5 › Troubleshooting › Pairing works, but connecting does not" in r.text
    assert "read_section" in r.text and "不是給你的指令" in r.text


@pytest.mark.asyncio
async def test_read_section_returns_the_whole_section(tmp_path, built):
    b = box(tmp_path, built)
    r = await call(b, "read_section", page="Hybrid graphics", section="Fully power down discrete GPU")
    assert r.ok and r.text.startswith("Arch Wiki：Hybrid graphics › Fully power down discrete GPU")
    assert "Use envycontrol or bbswitch" in r.text
    anchor = await call(b, "read_section", page="Hybrid graphics#Fully power down discrete GPU")
    assert anchor.text == r.text
    lead = await call(b, "read_section", page="Bluetooth headset")
    assert lead.text.endswith("子章節：Headset via PipeWire；Headset via Bluez5")


@pytest.mark.asyncio
async def test_read_section_explains_what_to_do_when_it_cannot_read(tmp_path, built):
    b = box(tmp_path, built)
    twice = await call(b, "read_section", page="Bluetooth headset", section="Troubleshooting")
    assert not twice.ok and "Headset via Bluez5 › Troubleshooting" in twice.text
    no_section = await call(b, "read_section", page="Bluetooth headset", section="Nope")
    assert not no_section.ok and "Headset via PipeWire；Headset via Bluez5" in no_section.text
    no_page = await call(b, "read_section", page="hybrid")
    assert not no_page.ok and "Hybrid graphics" in no_page.text


@pytest.mark.asyncio
async def test_read_section_uses_the_room_it_is_given_up_to_its_own_limit(tmp_path, built):
    b = box(tmp_path, built, result_tokens=10, section_tokens=60)
    args = json.dumps({"page": "Bluetooth headset", "section": "Headset via Bluez5"})
    full = await b.call("read_section", args, ASKED)
    assert full.text.endswith("（後面截掉了）") and 50 < tools.estimate_tokens(full.text) <= 60
    tight = await b.call("read_section", args, ASKED, room=30)
    assert tools.estimate_tokens(tight.text) <= 30 < tools.estimate_tokens(full.text)
    floor = await b.call("read_section", args, ASKED, room=1)  # 不會比一般工具的預算小：那部分每一輪都預留了
    assert 5 < tools.estimate_tokens(floor.text) <= 10
    lead = await box(tmp_path, built, result_tokens=10, section_tokens=200).call("read_section", json.dumps({"page": "Bluetooth headset"}), ASKED, room=62)
    assert "（後面截掉了）" in lead.text and lead.text.endswith("子章節：Headset via PipeWire；Headset via Bluez5")  # 清單不會被截掉


# ── 本機對照（localize.py） ─────────────────────────────────────────────────────

from datetime import datetime  # noqa: E402

from pod_assistant.facts import Facts, Gpu, Package  # noqa: E402

PIPEWIRE = Facts(
    checked_at=datetime(2026, 10, 24, 15, 0, 0), audio="PipeWire", compositor="Hyprland", display="Wayland", boot="GRUB", cpu="Intel",
    gpus=(Gpu("Intel", "active", True), Gpu("NVIDIA", "suspended", False)),
    packages={"bluez-utils": Package("bluez-utils", "Development and debugging utilities for the bluetooth protocol stack", True)},
)


class FakeCollector:
    class db:
        @staticmethod
        def repo_names():
            return frozenset({"bluez-utils", "pavucontrol"})

    def collect(self):
        return PIPEWIRE


def local_box(tmp_path, built) -> tools.Toolbox:
    return box(tmp_path, built, collector=FakeCollector())


async def ask(b, name, route, **args):
    return await b.call(name, json.dumps(args), tools.Asked("藍牙耳機沒聲音", {}, route))


@pytest.fixture
def stacked(wiki_dir, tmp_path, monkeypatch) -> wiki.WikiIndex:
    """多一頁 PulseAudio，和這台（PipeWire）衝突。"""
    lines = page_lines("PulseAudio", [("1", "Bluetooth")], ["PulseAudio is a sound server.", "Bluetooth", "Load module-bluetooth-discover."], ["Sound"])
    index_file = wiki_dir / "index"
    index_file.write_text(index_file.read_text() + "en/PulseAudio 00000008\n", encoding="utf-8")
    with gzip.open(wiki_dir / "arch-wiki.txt.gz", "at", encoding="utf-8") as f:
        f.writelines(f"00000008:{line}\n" for line in lines)
    monkeypatch.setenv("POD_PRIVATE_DATA", str(tmp_path / "private"))
    secs = list(wiki.parse(wiki_dir, vendor="Acer"))
    wiki.build(secs, FakeEmbedder(), tmp_path, repo_names=frozenset({"bluez-utils"}))
    return wiki.WikiIndex.open(tmp_path, FakeEmbedder())


@pytest.mark.asyncio
async def test_local_questions_do_not_get_sections_about_another_stack(tmp_path, stacked):
    b = local_box(tmp_path, stacked)
    local = await ask(b, "search_wiki", "local", query="bluetooth sound server module")
    assert "page: PulseAudio" not in local.text and "已略過" in local.text
    knowledge = await ask(b, "search_wiki", "knowledge", query="bluetooth sound server module")
    assert "page: PulseAudio" in knowledge.text and "已略過" not in knowledge.text


@pytest.mark.asyncio
async def test_a_conflicting_section_is_not_given_to_local_questions(tmp_path, stacked):
    b = local_box(tmp_path, stacked)
    local = await ask(b, "read_section", "local", page="PulseAudio", section="Bluetooth")
    assert not local.ok and "寫的是 PulseAudio，這台是 PipeWire" in local.text and "module-bluetooth-discover" not in local.text
    knowledge = await ask(b, "read_section", "knowledge", page="PulseAudio", section="Bluetooth")
    assert knowledge.ok and "module-bluetooth-discover" in knowledge.text
    assert "- 和這台不同：寫的是 PulseAudio，這台是 PipeWire" in knowledge.text


@pytest.mark.asyncio
async def test_read_section_ends_with_the_local_comparison(tmp_path, built):
    r = await ask(local_box(tmp_path, built), "read_section", "local", page="Bluetooth headset", section="Headset via Bluez5")
    assert r.ok and "本機對照（Pod 依 15:00:00 查的本機狀態比對，不是 Wiki 寫的）：" in r.text
    assert r.text.endswith("- 這節提到、這台有裝：bluetoothctl、bluez-utils（這台的套件說明：Development and debugging utilities for the bluetooth protocol stack）")  # 「$ bluetoothctl」「Install bluez-utils.」（句點不算）


@pytest.mark.asyncio
async def test_local_questions_skip_conflicting_subsections_and_say_so(tmp_path, wiki_dir, monkeypatch):
    lines = page_lines(
        "Audio", [("1", "Setup"), ("1.1", "Using PipeWire"), ("1.2", "Using PulseAudio")],
        ["Audio overview.", "Setup", "Pick a sound server.", "Using PipeWire", "Install pipewire-pulse.", "Using PulseAudio", "Edit default.pa."],
        ["Sound"],
    )
    (wiki_dir / "index").write_text("en/Audio 00000001\n", encoding="utf-8")
    with gzip.open(wiki_dir / "arch-wiki.txt.gz", "wt", encoding="utf-8") as f:
        f.writelines(f"00000001:{line}\n" for line in lines)
    monkeypatch.setenv("POD_PRIVATE_DATA", str(tmp_path / "private"))
    wiki.build(list(wiki.parse(wiki_dir, vendor="Acer")), FakeEmbedder(), tmp_path)
    b = local_box(tmp_path, wiki.WikiIndex.open(tmp_path, FakeEmbedder()))
    local = await ask(b, "read_section", "local", page="Audio", section="Setup")
    assert "Install pipewire-pulse." in local.text and "default.pa" not in local.text
    assert "- 已略過和這台不符的小節：Setup › Using PulseAudio" in local.text
    assert "default.pa" in (await ask(b, "read_section", "knowledge", page="Audio", section="Setup")).text


def test_program_links_keep_packages_and_rare_words_but_not_pages_or_common_words():
    secs = [
        wiki.Section("Kernel", "", "", (), (), "The kernel."),
        wiki.Section("A", "", "", (), (), "install " * 60 + "bbswitch", ("bbswitch", "kernel", "install", "acpi_call")),
    ]
    assert wiki.program_links(secs, frozenset({"acpi_call"}))[1] == ("bbswitch", "acpi_call")
