import json
from datetime import datetime
from pathlib import Path

from fake_embed import FakeEmbedder

from pod_assistant import refresh as rf

HYPR = 'local mainMod = "SUPER"\nhl.bind(mainMod .. " + Q", hl.dsp.exec_cmd("kitty"))\n'


def setup(tmp_path: Path, monkeypatch) -> tuple[Path, Path, Path]:
    root = tmp_path / "repo"
    (root / "schema").mkdir(parents=True)
    (root / "schema" / "recipe.md").write_text("x")
    (root / "recipes").mkdir()
    private = tmp_path / "private"
    monkeypatch.setenv("POD_PRIVATE_DATA", str(private))
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    monkeypatch.setenv("PATH", str(bin_))
    hypr = tmp_path / "hyprland.lua"
    hypr.write_text(HYPR, encoding="utf-8")
    monkeypatch.setattr(rf.hyprland, "read_hyprctl_binds", lambda: None)
    return root, bin_, hypr


def exe(bin_: Path, name: str) -> None:
    p = bin_ / name
    p.write_text("#!/bin/sh\n")
    p.chmod(0o755)


def clock(t: str):
    return lambda: datetime.fromisoformat(t)


def test_first_run_only_records_the_snapshot(tmp_path, monkeypatch):
    root, bin_, hypr = setup(tmp_path, monkeypatch)
    exe(bin_, "kitty")
    s = rf.refresh(root, clock("2026-12-07T10:00:00"), FakeEmbedder(), hypr_config=hypr, tldr_pages=tmp_path / "none")
    assert s.first and not s.changed


def test_a_changed_hyprland_config_is_imported_again_and_announced_once(tmp_path, monkeypatch):
    root, bin_, hypr = setup(tmp_path, monkeypatch)
    rf.refresh(root, clock("2026-12-07T10:00:00"), FakeEmbedder(), hypr_config=hypr, tldr_pages=tmp_path / "none")
    hypr.write_text(HYPR + 'hl.bind(mainMod .. " + E", hl.dsp.exec_cmd("dolphin"))\n', encoding="utf-8")
    s = rf.refresh(root, clock("2026-12-07T11:00:00"), FakeEmbedder(), hypr_config=hypr, tldr_pages=tmp_path / "none")
    assert s.hyprland_changed and s.recipes_after > 0 and s.embedded is not None
    private = tmp_path / "private"
    assert (private / "recipes" / "hyprland").is_dir()
    assert rf.unseen_note(private) == "Hyprland 的快捷鍵改過了，Pod 已經重新讀過。"
    rf.mark_seen(private, clock("2026-12-07T12:00:00"))
    assert rf.unseen_note(private) is None  # 說過一次就不再說


def test_new_commands_are_listed_with_what_was_learned(tmp_path, monkeypatch):
    root, bin_, hypr = setup(tmp_path, monkeypatch)
    rf.refresh(root, clock("2026-12-07T10:00:00"), FakeEmbedder(), hypr_config=hypr, tldr_pages=tmp_path / "none")
    exe(bin_, "obs")
    s = rf.refresh(root, clock("2026-12-07T11:00:00"), FakeEmbedder(), hypr_config=hypr, tldr_pages=tmp_path / "none")
    assert s.new_commands == ["obs"] and s.changed
    log = [json.loads(line) for line in (tmp_path / "private" / "history" / "refresh.jsonl").read_text().splitlines()]
    assert log[-1]["new_commands"] == ["obs"]


def test_the_note_names_what_was_learned(tmp_path):
    private = tmp_path / "p"
    (private / "history").mkdir(parents=True)
    rec = {"ts": "2026-12-07T11:00:00", "learned": {"obs": 6, "ffmpeg": 9}, "hyprland_changed": False}
    (private / "history" / rf.LOG).write_text(json.dumps(rec) + "\n")
    assert rf.unseen_note(private) == "你新裝了 ffmpeg、obs，Pod 從它們的說明學會了 15 種用法。"


def test_refresh_uses_the_daemons_path_not_the_terminals(tmp_path):
    root = tmp_path / "repo"
    (root / "config" / "systemd").mkdir(parents=True)
    (root / "config" / "systemd" / "pod-daemon.service").write_text("[Service]\nEnvironment=PATH=%h/.local/bin:/usr/bin\n")
    assert rf.daemon_path(root) == f"{Path.home()}/.local/bin:/usr/bin"
