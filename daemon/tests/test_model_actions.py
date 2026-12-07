"""▸ 複製, ▸ 執行 and ▸ 執行… on the commands the fallback model proposes (schema/recipe.md §12「警告與確認」)."""

from pathlib import Path

import pytest
from test_brain import FakeExecutor, option_ids, say_of, texts
from test_fallback import FakeServer, harness, propose

from pod_assistant import fallback as fb
from pod_assistant.executor import Result
from pod_assistant.protocol import State

pytestmark = pytest.mark.asyncio

QUESTION = "query:確定執行嗎？"
CWD_HOME = "report:在 ~ 執行"
CHANGED = "alert:提案之後檢查的結果變了，多了新的警告，請再確認一次。"


async def test_ready_command_offers_copy_which_hands_the_displayed_text_to_wl_copy_as_one_argument(tmp_path):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose("ls -la", explain="-l 長格式")), ex)
    say = say_of(await h.query("這裡有什麼"))
    assert option_ids(say) == ["run", "copy", "explain", "cancel"] and say.options[0].label == "執行"
    copied = say_of(await h.choose(say.turn, "copy"))
    assert texts(copied) == ["report:已複製指令。"]
    assert ex.calls == [["wl-copy", "--", "ls -la"]]
    assert h.actions() == []
    assert await h.choose(say.turn, "run") == [State(pod="idle")]


async def test_copy_of_a_ready_command_is_what_the_proposal_showed(tmp_path):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose("ls ~/")), ex)
    say = say_of(await h.query("家目錄有什麼"))
    shown = texts(say)[-1].removeprefix("proposal:執行 ")
    await h.choose(say.turn, "copy")
    assert ex.calls == [["wl-copy", "--", shown]] and "~" not in shown


async def test_a_command_starting_with_a_dash_is_still_text_to_wl_copy(tmp_path):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose("-rf /tmp/x")), ex)
    say = say_of(await h.query("x"))
    await h.choose(say.turn, "copy")
    assert ex.calls == [["wl-copy", "--", "-rf /tmp/x"]]


async def test_ready_runs_on_one_confirmation_and_is_logged_as_read(tmp_path):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose("df -h")), ex)
    say = say_of(await h.query("磁碟空間"))
    await h.choose(say.turn, "run")
    assert ex.calls == [["df", "-h"]]
    [action] = h.actions()
    assert (action["risk"], action["confirmed_with_warnings"]) == ("read", [])


async def test_a_warned_command_runs_only_after_the_second_confirmation_and_logs_the_warnings_shown(tmp_path):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose("nmcli radio wifi off")), ex)
    say = say_of(await h.query("把 wifi 關掉"))
    assert texts(say)[-2:] == ["proposal:執行 nmcli radio wifi off", "report:這個指令有 2 項要注意的地方；選「執行…」會先列出警告，再確認一次。"]
    assert option_ids(say) == ["run", "copy", "cancel"] and say.options[0].label == "執行…"

    confirm = say_of(await h.choose(say.turn, "run"))
    assert texts(confirm) == ["report:完整指令：nmcli radio wifi off", CWD_HOME, f"alert:{fb.NOT_VETTED}", f"alert:nmcli {fb.NETWORK_CHANGE}", QUESTION]
    assert option_ids(confirm) == ["cancel", "confirm"], "the UI lands on the first option, so one stray Enter must cancel"
    assert ex.calls == []

    done = say_of(await h.choose(say.turn, "confirm"))
    assert ex.calls == [["nmcli", "radio", "wifi", "off"]]
    assert texts(done)[0] == "report:已執行完成。"
    [action] = h.actions()
    assert action | {"ts": "", "cwd": ""} == {
        "ts": "", "recipe": "model-fallback", "trust": "draft", "query": "把 wifi 關掉", "argv": ["nmcli", "radio", "wifi", "off"],
        "cwd": "", "exit": 0, "risk": "write", "undo": None, "confirmed_with_warnings": [fb.NOT_VETTED, f"nmcli {fb.NETWORK_CHANGE}"],
    }


async def test_what_runs_is_what_the_proposal_and_the_confirmation_showed(tmp_path):
    (tmp_path / "d").mkdir()
    command = f"tar -xf {tmp_path}/d/a.tar -C {tmp_path}/d"
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose(command)), ex)
    say = say_of(await h.query(f"解壓縮 {tmp_path}/d/a.tar"))
    assert f"proposal:執行 {command}" in texts(say)
    confirm = say_of(await h.choose(say.turn, "run"))
    assert texts(confirm)[0] == f"report:完整指令：{command}"
    assert f"alert:{fb.EXTRACT_OVERWRITES}" in texts(confirm)
    await h.choose(say.turn, "confirm")
    assert ex.calls == [command.split()], "no flags added: the user confirmed the model's command as shown"


async def test_cancelling_the_second_confirmation_runs_nothing(tmp_path):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose("nmcli radio wifi off")), ex)
    say = say_of(await h.query("把 wifi 關掉"))
    await h.choose(say.turn, "run")
    assert texts(say_of(await h.choose(say.turn, "cancel"))) == ["report:已取消。"]
    assert await h.choose(say.turn, "confirm") == [State(pod="idle")]
    assert ex.calls == [] and h.actions() == []


@pytest.mark.parametrize(
    "command",
    ["rm -rf ~/x", "cat ~/.ssh/id_ed25519", "du -sh ~/* | sort -h", "python3 -c pass", "xargs -a list.txt rm", "if true; then shred -u notes.txt; fi"],
)
async def test_risky_commands_never_run_on_one_choice(tmp_path, command):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose(command)), ex)
    say = say_of(await h.query("做這件事"))
    assert option_ids(say) == ["run", "copy", "cancel"]
    assert await h.choose(say.turn, "confirm") == [State(pod="idle")]
    confirm = say_of(await h.choose(say.turn, "run"))
    assert option_ids(confirm) == ["cancel", "confirm"] and texts(confirm)[-1] == QUESTION
    assert ex.calls == [] and h.actions() == []


@pytest.mark.parametrize(
    "command", ["sudo pacman -Syu", "systemctl restart NetworkManager", "htop", "ssh username@ip_address", "not-installed-tool --x", "echo 'open"],
)
async def test_what_the_daemon_cannot_run_is_copy_only(tmp_path, command):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose(command)), ex)
    say = say_of(await h.query("做這件事"))
    assert option_ids(say) == ["copy", "ok"]
    for option in ("run", "confirm"):
        assert await h.choose(say.turn, option) == [State(pod="idle")]
    assert ex.calls == [] and h.actions() == []
    await h.choose(say.turn, "copy")
    assert ex.calls == [["wl-copy", "--", command]]


async def test_a_command_with_control_characters_is_not_offered_for_copying(tmp_path):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose("ls a\x1b[201~b")), ex)
    say = say_of(await h.query("x"))
    assert option_ids(say) is None
    assert await h.choose(say.turn, "copy") == [State(pod="idle")]
    assert ex.calls == []


async def test_a_warned_command_explains_the_full_text(tmp_path):
    h = harness(tmp_path, FakeServer(propose("du -sh ~/* | sort -h", explain="du 算大小")))
    say = say_of(await h.query("最大的資料夾"))
    assert option_ids(say) == ["run", "copy", "explain", "cancel"]
    explained = say_of(await h.choose(say.turn, "explain"))
    assert texts(explained) == ["report:（以下由本地模型撰寫，未經確認）du 算大小", "report:完整指令：du -sh ~/* | sort -h", "proposal:是否執行？"]
    assert option_ids(explained) == ["run", "copy", "cancel"]


async def test_copy_without_wl_copy_says_so(tmp_path):
    ex = FakeExecutor(missing=("wl-copy",))
    h = harness(tmp_path, FakeServer(propose("ls -la")), ex)
    say = say_of(await h.query("這裡有什麼"))
    assert texts(say_of(await h.choose(say.turn, "copy"))) == ["report:找不到 wl-copy（wl-clipboard 套件），沒辦法複製。"]
    assert ex.calls == []


async def test_a_failed_copy_is_reported(tmp_path):
    ex = FakeExecutor(outputs={"wl-copy": Result(1, "", "Failed to connect to a Wayland server")})
    h = harness(tmp_path, FakeServer(propose("ls -la")), ex)
    say = say_of(await h.query("這裡有什麼"))
    assert texts(say_of(await h.choose(say.turn, "copy"))) == [
        "alert:複製失敗（exit 1）。", "report:錯誤訊息的最後幾行：\nFailed to connect to a Wayland server",
    ]


async def test_a_command_stopped_for_endless_output_is_reported(tmp_path):
    ex = FakeExecutor(outputs={"df": Result(-9, "y\n" * 10, "", flooded=True)})
    h = harness(tmp_path, FakeServer(propose("df -h")), ex)
    say = say_of(await h.query("磁碟空間"))
    done = say_of(await h.choose(say.turn, "run"))
    assert texts(done)[0] == "alert:指令的輸出超過 16 MB，已經中止。"


async def test_an_output_created_after_the_proposal_is_warned_about_again_before_anything_runs(tmp_path):
    (tmp_path / "a.png").write_bytes(b"x")
    command = f"magick {tmp_path}/a.png {tmp_path}/a.jpg"
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose(command)), ex)
    say = say_of(await h.query(f"把 {tmp_path}/a.png 轉成 jpg"))
    await h.choose(say.turn, "run")
    (tmp_path / "a.jpg").write_bytes(b"precious")
    again = say_of(await h.choose(say.turn, "confirm"))
    assert ex.calls == [] and h.actions() == []
    assert texts(again)[0] == CHANGED
    assert f"alert:可能覆寫已有的檔案（{tmp_path}/a.jpg）" in texts(again)
    assert option_ids(again) == ["cancel", "confirm"]
    await h.choose(say.turn, "confirm")
    assert ex.calls == [command.split()]
    assert f"可能覆寫已有的檔案（{tmp_path}/a.jpg）" in h.actions()[0]["confirmed_with_warnings"]


async def test_a_command_that_cannot_run_any_more_at_the_confirmation_says_so(tmp_path):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose("nmcli radio wifi off")), ex)
    say = say_of(await h.query("把 wifi 關掉"))
    await h.choose(say.turn, "run")
    ex.missing.add("nmcli")
    done = say_of(await h.choose(say.turn, "confirm"))
    assert texts(done)[0].startswith("alert:提案之後情況變了，現在沒辦法執行（這個作法要用到 nmcli")
    assert ex.calls == [] and h.actions() == []


def fake_home(monkeypatch, path):
    path.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: path))


async def test_the_confirmation_says_where_the_command_runs_and_checks_relative_paths_there(tmp_path, monkeypatch):
    home = tmp_path / "home"
    fake_home(monkeypatch, home)
    h = harness(tmp_path, FakeServer(propose("touch .profile")), FakeExecutor())
    say = say_of(await h.query("建立 .profile", {"window.cwd": str(home)}))
    confirm = say_of(await h.choose(say.turn, "run"))
    assert texts(confirm)[:2] == ["report:完整指令：touch .profile", "report:在 ~ 執行（終端機目前的目錄）"]
    assert "alert:會碰到設定檔、自動啟動或 PATH 上的位置（.profile），放進這裡的東西之後可能自動執行" in texts(confirm)


async def test_the_confirmation_abbreviates_the_home_in_the_directory_it_names(tmp_path, monkeypatch):
    home = tmp_path / "home"
    fake_home(monkeypatch, home)
    (home / "proj").mkdir()
    (tmp_path / "elsewhere").mkdir()
    for cwd, shown in ((home / "proj", "~/proj"), (tmp_path / "elsewhere", str(tmp_path / "elsewhere"))):
        h = harness(tmp_path, FakeServer(propose("touch x")), FakeExecutor())
        say = say_of(await h.query("建立 x", {"window.cwd": str(cwd)}))
        confirm = say_of(await h.choose(say.turn, "run"))
        assert texts(confirm)[1] == f"report:在 {shown} 執行（終端機目前的目錄）"
    h = harness(tmp_path, FakeServer(propose("touch x")), FakeExecutor())
    confirm = say_of(await h.choose(say_of(await h.query("建立 x")).turn, "run"))
    assert texts(confirm)[1] == "report:在 ~ 執行"


async def test_a_reask_because_the_command_changed_does_not_claim_new_warnings(tmp_path, monkeypatch):
    fake_home(monkeypatch, tmp_path / "home-a")
    h = harness(tmp_path, FakeServer(propose("rm ~/old.txt")), FakeExecutor())
    say = say_of(await h.query("刪掉 ~/old.txt"))
    await h.choose(say.turn, "run")
    fake_home(monkeypatch, tmp_path / "home-b")
    again = say_of(await h.choose(say.turn, "confirm"))
    assert texts(again)[0] == "alert:提案之後要執行的指令變了，請看過現在的指令再確認一次。"
    assert f"report:完整指令：rm {tmp_path}/home-b/old.txt" in texts(again)


async def test_a_reask_where_both_changed_says_both(tmp_path, monkeypatch):
    fake_home(monkeypatch, tmp_path / "home-a")
    (tmp_path / "home-b").mkdir()
    (tmp_path / "home-b" / "a.jpg").write_bytes(b"precious")
    h = harness(tmp_path, FakeServer(propose("cp ~/a.png ~/a.jpg")), FakeExecutor())
    say = say_of(await h.query("複製 ~/a.png"))
    await h.choose(say.turn, "run")
    fake_home(monkeypatch, tmp_path / "home-b")
    again = say_of(await h.choose(say.turn, "confirm"))
    assert texts(again)[0] == "alert:提案之後要執行的指令變了，警告也不同了，請看過現在的指令再確認一次。"
