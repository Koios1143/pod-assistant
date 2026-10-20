"""▸ 複製 and ▸ 強制執行… on the commands the fallback model proposes (schema/recipe.md §12)."""

import pytest
from test_brain import FakeExecutor, option_ids, say_of, texts
from test_fallback import FakeServer, harness, propose
from test_forceable import PNG

from pod_assistant.executor import Result
from pod_assistant.protocol import State

pytestmark = pytest.mark.asyncio

FORCE_QUESTION = "alert:這個指令不在唯讀清單，可能會寫入或改變系統。確定要執行嗎？"


async def test_ready_command_offers_copy_which_hands_the_displayed_text_to_wl_copy_as_one_argument(tmp_path):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose("ls -la", explain="-l 長格式")), ex)
    say = say_of(await h.query("這裡有什麼"))
    assert option_ids(say) == ["run", "copy", "explain", "cancel"]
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


async def test_forceable_command_runs_only_after_the_second_confirmation_and_is_logged_as_forced(tmp_path):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose("nmcli radio wifi off")), ex)
    say = say_of(await h.query("把 wifi 關掉"))
    assert texts(say)[-1] == (
        "report:這個指令 Pod 不會直接執行（會開關無線網路）；可以複製，或選「強制執行…」再確認一次。指令：nmcli radio wifi off"
    )
    assert option_ids(say) == ["copy", "force", "ok"]
    assert await h.choose(say.turn, "run") == [State(pod="idle")]
    assert ex.calls == []

    confirm = say_of(await h.choose(say.turn, "force"))
    assert texts(confirm) == ["report:完整指令：nmcli radio wifi off", FORCE_QUESTION]
    assert option_ids(confirm) == ["cancel", "confirm"], "the UI lands on the first option, so one stray Enter must cancel"
    assert ex.calls == []

    done = say_of(await h.choose(say.turn, "confirm"))
    assert ex.calls == [["nmcli", "radio", "wifi", "off"]]
    assert texts(done)[0] == "report:已執行完成。"
    [action] = h.actions()
    assert action | {"ts": "", "cwd": ""} == {
        "ts": "", "recipe": "model-fallback", "trust": "draft", "query": "把 wifi 關掉", "argv": ["nmcli", "radio", "wifi", "off"],
        "cwd": "", "exit": 0, "risk": "write", "undo": None, "forced": True,
    }


async def test_extraction_shows_and_runs_the_keep_old_files_flag_pod_adds(tmp_path):
    (tmp_path / "d").mkdir()
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose(f"tar -xf {tmp_path}/d/a.tar -C {tmp_path}/d")), ex)
    say = say_of(await h.query(f"解壓縮 {tmp_path}/d/a.tar"))
    runs = f"tar -k -xf {tmp_path}/d/a.tar -C {tmp_path}/d"
    assert texts(say)[-1].endswith(f"指令：{runs}")
    confirm = say_of(await h.choose(say.turn, "force"))
    assert texts(confirm)[0] == f"report:完整指令：{runs}"
    await h.choose(say.turn, "confirm")
    assert ex.calls == [runs.split()]




@pytest.mark.parametrize(("result", "kept"), [(Result(-9, "", "", timed_out=True), False), (Result(1, "", "boom"), False), (Result(0, "", ""), True)])
async def test_a_failed_or_timed_out_forced_conversion_leaves_no_partial_output(tmp_path, result, kept):
    (tmp_path / "a.png").write_bytes(PNG)
    out = tmp_path / "a.jpg"

    def half_written(argv):
        out.write_bytes(b"\xff\xd8partial")
        return result

    ex = FakeExecutor({"magick": half_written})
    h = harness(tmp_path, FakeServer(propose(f"magick {tmp_path}/a.png {out}")), ex)
    say = say_of(await h.query(f"把 {tmp_path}/a.png 轉成 jpg"))
    await h.choose(say.turn, "force")
    await h.choose(say.turn, "confirm")
    assert ex.calls and ex.calls[0][:7] == ["magick", "-limit", "memory", "1GiB", "-limit", "disk", "2GiB"]
    assert out.exists() == kept


async def test_cancelling_the_second_confirmation_runs_nothing(tmp_path):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose("nmcli radio wifi off")), ex)
    say = say_of(await h.query("把 wifi 關掉"))
    await h.choose(say.turn, "force")
    assert texts(say_of(await h.choose(say.turn, "cancel"))) == ["report:已取消。"]
    assert await h.choose(say.turn, "confirm") == [State(pod="idle")]
    assert ex.calls == [] and h.actions() == []


async def test_allowlisted_runs_are_logged_as_read_and_not_forced(tmp_path):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose("df -h")), ex)
    say = say_of(await h.query("磁碟空間"))
    await h.choose(say.turn, "run")
    [action] = h.actions()
    assert (action["risk"], action["forced"]) == ("read", False)


@pytest.mark.parametrize(
    "command",
    [
        "sudo pacman -Syu", "rm -rf ~/x", "cat ~/.ssh/id_ed25519", "ssh username@ip_address", "systemctl restart NetworkManager",
        "du -sh ~/* | sort -h", "python3 -c pass", "xargs -a list.txt rm", "if true; then shred -u notes.txt; fi",
    ],
)
async def test_root_destructive_secret_invented_and_shell_commands_can_never_be_forced(tmp_path, command):
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose(command)), ex)
    say = say_of(await h.query("做這件事"))
    assert option_ids(say) == ["copy", "ok"]
    assert await h.choose(say.turn, "force") == [State(pod="idle")]
    assert await h.choose(say.turn, "confirm") == [State(pod="idle")]
    assert await h.choose(say.turn, "run") == [State(pod="idle")]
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


async def test_shown_command_explains_the_full_text(tmp_path):
    h = harness(tmp_path, FakeServer(propose("du -sh ~/* | sort -h", explain="du 算大小")))
    say = say_of(await h.query("最大的資料夾"))
    assert option_ids(say) == ["copy", "explain", "ok"]
    explained = say_of(await h.choose(say.turn, "explain"))
    assert texts(explained) == ["report:完整指令：du -sh ~/* | sort -h", "report:（以下由本地模型撰寫，未經確認）du 算大小"]
    assert option_ids(explained) == ["copy", "ok"]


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



CHANGED = "alert:目的地或輸出檔在提案後有變動，為了安全不執行。請重新提出要求。"


async def test_an_output_created_between_the_proposal_and_the_confirmation_is_not_overwritten(tmp_path):
    (tmp_path / "a.png").write_bytes(PNG)
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose(f"magick {tmp_path}/a.png {tmp_path}/a.jpg")), ex)
    say = say_of(await h.query(f"把 {tmp_path}/a.png 轉成 jpg"))
    await h.choose(say.turn, "force")
    (tmp_path / "a.jpg").write_bytes(b"precious")
    done = say_of(await h.choose(say.turn, "confirm"))
    assert ex.calls == [] and h.actions() == []
    assert CHANGED in texts(done)
    assert (tmp_path / "a.jpg").read_bytes() == b"precious"


async def test_a_symlink_planted_in_the_destination_between_the_proposal_and_the_confirmation_stops_the_run(tmp_path):
    (tmp_path / "d").mkdir()
    ex = FakeExecutor()
    h = harness(tmp_path, FakeServer(propose(f"tar -xf {tmp_path}/d/a.tar -C {tmp_path}/d")), ex)
    say = say_of(await h.query(f"解壓縮 {tmp_path}/d/a.tar"))
    await h.choose(say.turn, "force")
    (tmp_path / "d" / "lnk").symlink_to(tmp_path / "elsewhere")
    done = say_of(await h.choose(say.turn, "confirm"))
    assert ex.calls == [] and h.actions() == []
    assert CHANGED in texts(done)
