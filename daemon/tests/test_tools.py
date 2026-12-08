import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from test_brain import FakeExecutor

from pod_assistant import fallback as fb, tools
from pod_assistant.executor import ProcessExecutor, Result, Shell
from pod_assistant.sandbox import NOTE, Sandbox

pytestmark = pytest.mark.asyncio

ASKED = tools.Asked("怎麼做", {})


def box(tmp_path: Path, executor: FakeExecutor | None = None, found=(), **kw) -> tools.Toolbox:
    async def search(query, k):
        return list(found)[:k]

    roots = (tmp_path / "pages.zh_TW", tmp_path / "pages.en")
    return tools.Toolbox(search, executor or FakeExecutor(), tldr_roots=roots, home=tmp_path, **kw)


def page(tmp_path: Path, lang: str, platform: str, name: str, text: str) -> None:
    path = tmp_path / f"pages.{lang}" / platform / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


async def call(b: tools.Toolbox, name: str, **args) -> tools.ToolResult:
    return await b.call(name, json.dumps(args), ASKED)


@pytest.mark.parametrize("command", [
    "rm -rf ~", "ls ~/.ssh", "du -sh ~/* | sort -h", "nmcli radio wifi off", "sudo pacman -Syu", "hyprctl dispatch exit",
    "cat /etc/passwd", "ls a\nrm b", "systemctl --user stop pod-daemon.service",
])
async def test_run_readonly_refuses_everything_that_is_not_ready(tmp_path, command):
    ex = FakeExecutor()
    r = await call(box(tmp_path, ex), "run_readonly", command=command)
    assert r.text.startswith(tools.NOT_ALLOWED) and not r.ok
    assert ex.calls == []


async def test_run_readonly_runs_a_ready_command_as_argv_and_returns_its_output(tmp_path):
    ex = FakeExecutor(outputs={"hyprctl": "Monitor eDP-1 (ID 0)\n"})
    r = await call(box(tmp_path, ex), "run_readonly", command="hyprctl monitors")
    assert ex.calls == [["hyprctl", "monitors"]]
    assert r == tools.ToolResult("Monitor eDP-1 (ID 0)", True)


async def test_run_readonly_does_not_wake_the_dgpu(tmp_path):
    ex = FakeExecutor()
    r = await call(box(tmp_path, ex), "run_readonly", command="nvidia-smi")
    assert "獨顯" in r.text and not r.ok and ex.calls == []


async def test_run_readonly_reports_a_failed_command(tmp_path):
    ex = FakeExecutor(outputs={"systemctl": Result(3, "inactive\n", "Unit x not found.\n")})
    r = await call(box(tmp_path, ex), "run_readonly", command="systemctl --user status x")
    assert r.text == "exit 3\ninactive\nstderr：Unit x not found." and not r.ok


FAKE_BWRAP = "/fake/bwrap"


@pytest.mark.parametrize("command", ["du -sh ~/* | sort -h", "rm -rf /tmp/pod-x", "cat /etc/passwd", "lscpu | grep -i model"])
async def test_run_readonly_runs_what_is_not_ready_inside_the_sandbox(tmp_path, command):
    ex = FakeExecutor()
    await call(box(tmp_path, ex, sandbox=Sandbox(FAKE_BWRAP, tmp_path)), "run_readonly", command=command)
    [argv] = ex.calls
    assert argv[0] == FAKE_BWRAP and "--unshare-all" in argv and argv[argv.index("--") + 1:][-1].endswith(command.split()[-1])


@pytest.mark.parametrize("command", ["sudo pacman -Syu", "ls a\nrm b", "not-installed-tool --x", "vim ~/.bashrc"])
async def test_run_readonly_never_runs_copy_only_commands_even_with_a_sandbox(tmp_path, command):
    ex = FakeExecutor()
    r = await call(box(tmp_path, ex, sandbox=Sandbox(FAKE_BWRAP, tmp_path)), "run_readonly", command=command)
    assert r.text.startswith(tools.NOT_ALLOWED) and ex.calls == []


@pytest.mark.parametrize(("command", "blind"), [
    ("lsof -i :8080", "網路"), ("ss -tlnp | grep 8080 | head -1", "網路"), ("cat /proc/net/tcp", "網路"), ("sh -c 'netstat -tln'", "網路"),
    ("df -h | grep home | head -1", "磁碟"), ("hyprctl clients | grep firefox | head -1", "服務"), ("bluetoothctl devices", "服務"),
    ("nvidia-smi --query-gpu=name --format=csv | head -1", "獨顯"),
    ("nm-online", "網路"), ("ping -c1 archlinux.org", "網路"), ("ip addr show dev wlan0 2>&1 || echo none", "網路"),
])
async def test_run_readonly_does_not_pass_off_the_sandbox_view_as_the_machine(tmp_path, command, blind):
    ex = FakeExecutor()
    r = await call(box(tmp_path, ex, sandbox=Sandbox(FAKE_BWRAP, tmp_path)), "run_readonly", command=command)
    assert r.text.startswith(tools.NOT_ALLOWED) and blind in r.text and ex.calls == []


@pytest.mark.parametrize("command, argv", [
    ("ss -tlnp | grep 8080", ["ss", "-tlnp"]), ("df -h | grep home", ["df", "-h"]), ("hyprctl clients | grep firefox", ["hyprctl", "clients"]),
])
async def test_a_single_grep_after_an_allowlisted_command_runs_outside(tmp_path, command, argv):
    """#206：這三個以前被拒絕（沙箱看不到）；左邊在白名單上時拆開，在沙箱外跑。"""
    ex = FakeExecutor()
    await call(box(tmp_path, ex, sandbox=Sandbox(FAKE_BWRAP, tmp_path)), "run_readonly", command=command)
    assert ex.calls == [argv]


async def test_network_refusal_points_at_allowlisted_network_queries(tmp_path):
    ex = FakeExecutor()
    r = await call(box(tmp_path, ex, sandbox=Sandbox(FAKE_BWRAP, tmp_path)), "run_readonly", command="nm-online")
    assert "nmcli general status" in r.text and "2>&1" in r.text
    assert isinstance(fb.vet("nmcli general status", lambda _: True), fb.Ready)


@pytest.mark.parametrize(("command", "noted"), [
    ("nmcli -f SSID,SIGNAL dev wifi", True), ("nmcli --fields=SSID device wifi list", True), ("nmcli -t -f SSID dev wifi", True),
    ("nmcli -f ACTIVE,SSID dev wifi", False), ("nmcli -f IN-USE,SSID dev wifi", False), ("nmcli dev wifi", False), ("nmcli device status", False),
])
async def test_wifi_scan_without_a_state_column_says_it_is_not_the_connection(tmp_path, command, noted):
    r = await call(box(tmp_path, FakeExecutor()), "run_readonly", command=command)
    assert (tools.WIFI_SCAN_NOTE in r.text) == noted, r.text


async def test_run_readonly_keeps_ready_commands_outside_the_sandbox(tmp_path):
    ex = FakeExecutor()
    await call(box(tmp_path, ex, sandbox=Sandbox(FAKE_BWRAP, tmp_path)), "run_readonly", command="hyprctl monitors")
    assert ex.calls == [["hyprctl", "monitors"]]


@pytest.mark.parametrize(("stderr", "blamed"), [
    ("Failed to connect to bus: No such file or directory", True), ("touch: cannot touch 'x': Read-only file system", True),
    ("grep: warning: stray \\ before d", False), ("lscpu: unrecognized option '--x'", False),
])
async def test_only_a_failure_that_looks_like_the_sandbox_is_blamed_on_it(tmp_path, stderr, blamed):
    ex = FakeExecutor(outputs={FAKE_BWRAP: Result(1, "", stderr)})
    r = await call(box(tmp_path, ex, sandbox=Sandbox(FAKE_BWRAP, tmp_path)), "run_readonly", command="journalctl --user -b | grep -i fail | head -5")
    assert (NOTE in r.text) == blamed and not r.ok


needs_bwrap = pytest.mark.skipif(shutil.which("bwrap") is None, reason="bwrap is not installed")


async def sandboxed(home: Path, script: str) -> Result:
    sandbox = Sandbox.find(home)
    assert sandbox is not None
    return await ProcessExecutor().run(sandbox.wrap(Shell(script)), home, 10.0)


@needs_bwrap
async def test_the_sandbox_cannot_write_anywhere_but_reads_files(tmp_path):
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    r = await sandboxed(tmp_path, "cat ~/notes.txt; touch ~/new || rm ~/notes.txt || echo /var/log/x >/var/log/x || echo blocked")
    assert r.stdout.startswith("hello") and "blocked" in r.stdout
    assert sorted(p.name for p in tmp_path.iterdir()) == ["notes.txt"]


@needs_bwrap
async def test_the_sandbox_hides_secrets_sockets_and_the_network(tmp_path):
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "id_ed25519").write_text("SECRET", encoding="utf-8")
    (tmp_path / ".bash_history").write_text("SECRET", encoding="utf-8")
    r = await sandboxed(tmp_path, "cat ~/.ssh/id_ed25519 ~/.bash_history; ls -A /run; getent hosts example.com || echo offline")
    assert "SECRET" not in r.stdout and r.stdout.strip() == "offline"


@needs_bwrap
async def test_the_sandbox_cannot_reach_hidden_paths_through_host_proc_links(tmp_path):
    pid = os.getpid()
    r = await sandboxed(tmp_path, f"ls /proc/{pid}/root/run /proc/{pid}/cwd; readlink /proc/{pid}/fd/0 || echo denied")
    assert r.stdout.strip() == "denied"


@needs_bwrap
async def test_the_sandbox_sees_processes_but_cannot_signal_them(tmp_path):
    sleeper = subprocess.Popen(["sleep", "30"])
    try:
        r = await sandboxed(tmp_path, f"ps -p {sleeper.pid} -o comm=; kill {sleeper.pid}")
        await asyncio.sleep(0.1)
        assert r.stdout.strip() == "sleep" and sleeper.poll() is None
    finally:
        sleeper.kill()


@pytest.mark.parametrize("name", ["-Syu", "foo;rm", "../x", "a b", "", "Foo$"])
async def test_pacman_info_rejects_names_that_are_not_package_names(tmp_path, name):
    ex = FakeExecutor()
    r = await call(box(tmp_path, ex), "pacman_info", pkg=name)
    assert r.text.startswith("錯誤") and ex.calls == []


QI = """Name            : envycontrol
Version         : 3.5.2-2
Description     : CLI tool for Nvidia Optimus graphics mode switching on Linux
Architecture    : any
Depends On      : python
Install Date    : 2026-09-01
"""


async def test_pacman_info_keeps_a_few_fields_of_the_installed_package(tmp_path):
    ex = FakeExecutor(outputs={"pacman": QI})
    r = await call(box(tmp_path, ex), "pacman_info", pkg="envycontrol")
    assert ex.calls == [["pacman", "-Qi", "envycontrol"]]
    assert r.text == (
        "已安裝：\nName：envycontrol\nVersion：3.5.2-2\nDescription：CLI tool for Nvidia Optimus graphics mode switching on Linux\nDepends On：python\nInstall Date：2026-09-01"
    )


async def test_pacman_info_falls_back_to_the_sync_database_then_says_it_is_nowhere(tmp_path):
    def pacman(argv):
        return Result(0, "Name : yt-dlp\nVersion : 1\n", "") if argv[1] == "-Si" else Result(1, "", "error: package not found")

    ex = FakeExecutor(outputs={"pacman": pacman})
    r = await call(box(tmp_path, ex), "pacman_info", pkg="yt-dlp")
    assert ex.calls == [["pacman", "-Qi", "yt-dlp"], ["pacman", "-Si", "yt-dlp"]]
    assert r.text.startswith("沒有安裝；官方套件庫裡有：\nName：yt-dlp")
    gone = await call(box(tmp_path, FakeExecutor(outputs={"pacman": Result(1, "", "")})), "pacman_info", pkg="nothing")
    assert "沒有安裝" in gone.text and not gone.ok


async def test_tldr_prefers_the_zh_tw_page_and_reads_only_the_cache(tmp_path):
    page(tmp_path, "en", "linux", "envycontrol", "# envycontrol\n\n- Switch GPU mode:\n\n`sudo envycontrol -s integrated`\n")
    b = box(tmp_path)
    assert (await call(b, "tldr", cmd="envycontrol")).text.startswith("# envycontrol")
    page(tmp_path, "zh_TW", "common", "envycontrol", "# envycontrol\n\n- 切換顯示卡模式：")
    assert (await call(b, "tldr", cmd="EnvyControl")).text == "# envycontrol\n\n- 切換顯示卡模式："
    assert (await call(b, "tldr", cmd="git commit")).text == "本機的 tldr 快取裡沒有 git-commit 的頁面。"


@pytest.mark.parametrize("cmd", ["../../etc/passwd", "/etc/passwd", "a/b", "..", "rm -rf /;", "x" * 70])
async def test_tldr_only_takes_command_names(tmp_path, cmd):
    (tmp_path / "secret.md").write_text("secret")
    r = await call(box(tmp_path), "tldr", cmd=cmd)
    assert r.text.startswith("錯誤") and "secret" not in r.text


async def test_which_uses_the_executor(tmp_path):
    b = box(tmp_path, FakeExecutor(missing=("docker",)))
    b.pacman_local = tmp_path / "no-packages"
    assert (await call(b, "which", cmd="docker")).text == "docker：沒有安裝（PATH 上找不到，也沒有同名的套件）"
    assert (await call(b, "which", cmd="sh")).text.startswith("sh：已安裝")
    assert (await call(b, "which", cmd="sh; rm")).text.startswith("錯誤")


async def test_search_packages_ranks_packages_matching_more_keywords_first(tmp_path):
    lists = {
        "nvidia": "local/envycontrol 3.5\n    CLI tool for Nvidia Optimus graphics mode switching\nlocal/cuda 13\n    NVIDIA's GPU toolkit\n",
        "switching": "local/envycontrol 3.5\n    CLI tool for Nvidia Optimus graphics mode switching\n",
    }
    ex = FakeExecutor(outputs={"pacman": lambda argv: Result(0, lists.get(argv[-1], ""), "")})
    r = await call(box(tmp_path, ex), "search_packages", keywords="nvidia switching")
    assert ex.calls == [["pacman", "-Qs", "--", "nvidia"], ["pacman", "-Qs", "--", "switching"]]
    assert r.text.splitlines()[:2] == ["envycontrol 3.5：CLI tool for Nvidia Optimus graphics mode switching", "cuda 13：NVIDIA's GPU toolkit"]
    assert (await call(box(tmp_path), "search_packages", keywords="顯示卡")).text.startswith("錯誤")
    assert (await call(box(tmp_path), "search_packages", keywords="-Syu")).text.startswith("錯誤")


async def test_search_recipes_lists_titles_and_commands(tmp_path):
    from test_brain import CURATED_READ, Harness, DIRECT

    h = Harness(tmp_path, FakeExecutor(), DIRECT, texts=[CURATED_READ])
    r = await call(box(tmp_path, found=h.brain.recipes.values()), "search_recipes", query="狀態")
    assert r.text == "[1] demo-status：demo-status（demo-status）\n指令：statuser"
    assert (await call(box(tmp_path), "search_recipes", query="x")).text == "沒有找到相關的 recipe。"


@pytest.mark.parametrize("name, raw, expect", [
    ("rm", '{"x": 1}', "錯誤：沒有 'rm' 這個工具"),
    ("tldr", "not json", "錯誤：tldr 的參數不是 JSON"),
    ("tldr", '["tar"]', "錯誤：tldr 需要字串參數 cmd"),
    ("tldr", '{"cmd": 3}', "錯誤：tldr 需要字串參數 cmd"),
    ("tldr", '{"command": "tar"}', "錯誤：tldr 需要字串參數 cmd"),
])
async def test_malformed_calls_become_error_text_for_the_model(tmp_path, name, raw, expect):
    r = await box(tmp_path).call(name, raw, ASKED)
    assert r.text.startswith(expect) and not r.ok


async def test_a_tool_that_raises_does_not_raise(tmp_path):
    async def broken(query, k):
        raise RuntimeError("boom")

    b = tools.Toolbox(broken, FakeExecutor(), home=tmp_path)
    assert (await b.call("search_recipes", '{"query": "x"}', ASKED)) == tools.ToolResult("錯誤：search_recipes 執行失敗（RuntimeError）。", False)


async def test_results_are_truncated_to_the_token_budget(tmp_path):
    page(tmp_path, "en", "common", "big", "# big\n" + "x" * 5000)
    r = await call(box(tmp_path, result_tokens=100), "tldr", cmd="big")
    assert r.text.endswith("…（後面截掉了）") and len(r.text) < 400
    page(tmp_path, "en", "common", "wide", "# 寬\n" + "字" * 500)
    wide = await call(box(tmp_path, result_tokens=100), "tldr", cmd="wide")
    assert len(wide.text) < 110


async def test_every_tool_has_one_required_string_parameter_and_only_optional_string_ones_besides():
    for t in tools.TOOLS.values():
        params = t.schema()["function"]["parameters"]
        assert params["required"] == [t.param] and list(params["properties"]) == [t.param, *(k for k, _ in t.optional)]
        assert all(p["type"] == "string" for p in params["properties"].values())


async def test_has_page_needs_an_installed_program_and_a_cached_page(tmp_path):
    page(tmp_path, "en", "linux", "envycontrol", "# envycontrol")
    b = box(tmp_path, FakeExecutor(missing=("gone",)))
    page(tmp_path, "en", "linux", "gone", "# gone")
    assert b.has_page("envycontrol") and not b.has_page("gone") and not b.has_page("nopage") and not b.has_page("../x")


async def test_which_says_a_package_is_installed_when_its_command_has_another_name(tmp_path):
    """2026-12-08 #85：`which systemd` 回「沒有安裝」，模型說這台沒有 systemd。"""
    b = box(tmp_path, FakeExecutor(missing=("systemd", "nosuch")))
    b.pacman_local = tmp_path / "local"
    (b.pacman_local / "systemd-259.1-1").mkdir(parents=True)
    (b.pacman_local / "systemd-libs-259.1-1").mkdir()
    r = await call(b, "which", cmd="systemd")
    assert "套件有裝" in r.text and "沒有安裝" not in r.text
    assert "沒有安裝" in (await call(b, "which", cmd="nosuch")).text


async def test_a_hidden_directory_is_reported_as_hidden_not_empty(tmp_path):
    # #120：沙箱把 ~/.ssh 換成空的，模型回答「~/.ssh 為空，沒有金鑰」
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "id_ed25519.pub").write_text("ssh-ed25519 AAAA x\n")
    ex = FakeExecutor()
    r = await call(box(tmp_path, ex, sandbox=Sandbox(FAKE_BWRAP, tmp_path)), "run_readonly", command="ls -la ~/.ssh")
    assert "~/.ssh 在沙箱裡被換成空的" in r.text and "id_ed25519" not in r.text
    r = await call(box(tmp_path, ex, sandbox=Sandbox(FAKE_BWRAP, tmp_path)), "run_readonly", command="ls -la ~/Pictures")
    assert "沙箱裡被換成空的" not in r.text


@pytest.mark.parametrize("command", ["find . -name '*.pyc' -delete", "rm -rf build"])
async def test_a_destructive_trial_in_the_sandbox_says_nothing_was_changed(tmp_path, command):
    # #152：模型把唯讀沙箱裡試跑的失敗說成「無法刪除…唯讀檔案系統」
    ex = FakeExecutor()
    r = await call(box(tmp_path, ex, sandbox=Sandbox(FAKE_BWRAP, tmp_path)), "run_readonly", command=command)
    assert ex.calls and "試跑" in r.text and "沒有被動到" in r.text
    r = await call(box(tmp_path, ex, sandbox=Sandbox(FAKE_BWRAP, tmp_path)), "run_readonly", command="lscpu | grep -i model")
    assert "試跑" not in r.text


async def test_similar_units_match_other_distros_names():
    units = ["NetworkManager.service", "NetworkManager-dispatcher.service", "sshd.service", "bluetooth.service"]
    assert tools.similar_units("network-manager", units)[0] == "NetworkManager.service"
    assert tools.similar_units("ssh", units) == []  # 太短不猜
    assert tools.similar_units("openssh-server", units) == []


async def test_a_missing_unit_is_not_a_stopped_service(tmp_path):
    """2026-12-08 #177：「ssh 連不上」→ systemctl status network-manager → 「NetworkManager 服務未啟動」。"""
    def systemctl(argv):
        if "list-unit-files" in argv:
            return Result(0, "" if "--user" in argv else "NetworkManager.service enabled enabled\nsshd.service disabled disabled\n", "")
        return Result(4, "", "Unit network-manager.service could not be found.")
    r = await call(box(tmp_path, FakeExecutor(outputs={"systemctl": systemctl})), "run_readonly", command="systemctl status network-manager")
    assert "NetworkManager.service" in r.text and "不代表服務沒啟動" in r.text, r.text


async def test_a_system_unit_asked_with_user_scope_says_so(tmp_path):
    def systemctl(argv):
        if "list-unit-files" in argv:
            return Result(0, "" if "--user" in argv else "sshd.service disabled disabled\n", "")
        return Result(4, "", "Unit sshd.service could not be found.")
    r = await call(box(tmp_path, FakeExecutor(outputs={"systemctl": systemctl})), "run_readonly", command="systemctl status sshd --user")
    assert "sshd.service（系統服務，查的時候不要加 --user）" in r.text, r.text


async def test_a_readonly_command_piped_to_grep_runs_outside_the_sandbox(tmp_path):
    """2026-12-08 #206：`hyprctl devices | grep -E 'mouse|pointer'` 進了沙箱、連不到 Hyprland；左邊 Ready 就在外面跑，grep 由 Pod 做。"""
    ex = FakeExecutor(outputs={"hyprctl": "Mouse at 0x1\nkeyboard k\npointer p\n"})
    r = await call(box(tmp_path, ex), "run_readonly", command="hyprctl devices | grep -iE 'mouse|pointer'")
    assert ex.calls == [["hyprctl", "devices"]] and r.ok and r.text == "Mouse at 0x1\npointer p", r.text
    assert tools.split_grep("ls | grep x | wc -l") is None and tools.split_grep("cat a | grep b c") is None
    assert tools.apply_grep("a\nb\na", ["c"], "a") == "2"


async def test_search_packages_names_an_uninstalled_package_from_the_official_repos(tmp_path):
    class Repo:
        class db:
            @staticmethod
            def repo_names():
                return frozenset({"obsidian", "cuda"})
    b = box(tmp_path, FakeExecutor(outputs={"pacman": lambda argv: Result(0, "", "")}))
    b.collector = Repo()
    r = await call(b, "search_packages", keywords="obsidian")
    assert "官方套件庫裡有、還沒裝的：obsidian" in r.text and "sudo pacman -S obsidian" in r.text
    b.collector = None
    assert "官方套件庫" not in (await call(b, "search_packages", keywords="obsidian")).text
