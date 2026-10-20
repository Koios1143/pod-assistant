import os
import signal
import time

import pytest

from pod_assistant.executor import TAIL_BYTES, Argv, ProcessExecutor, Shell, _Tail

pytestmark = pytest.mark.asyncio


async def test_argv_and_shell_capture_output_in_cwd(tmp_path):
    ex = ProcessExecutor()
    r = await ex.run(Argv(("pwd",)), tmp_path)
    assert r.ok and r.stdout.strip() == str(tmp_path)
    r = await ex.run(Shell("echo out; echo err >&2; exit 3"), tmp_path)
    assert (r.exit, r.stdout, r.stderr) == (3, "out\n", "err\n")


async def test_no_terminal_input_and_missing_command(tmp_path):
    ex = ProcessExecutor()
    r = await ex.run(Shell("read x; echo $?"), tmp_path)
    assert r.stdout.strip() == "1"
    r = await ex.run(Argv(("definitely-not-a-command-xyz",)), tmp_path)
    assert r.exit == 127 and not ex.has_command("definitely-not-a-command-xyz")


async def test_timeout_kills_the_process(tmp_path):
    r = await ProcessExecutor().run(Shell("sleep 5"), tmp_path, timeout=0.2)
    assert r.timed_out and not r.ok


async def test_an_argument_the_os_cannot_take_is_a_failed_result_not_an_exception(tmp_path):
    r = await ProcessExecutor().run(Argv(("ls", "a\x00b")), tmp_path)
    assert r.exit == 127 and not r.ok and "null" in r.stderr


async def test_a_child_that_backgrounds_itself_does_not_hold_the_run(tmp_path):
    """wl-copy forks to serve the clipboard and keeps stderr open; waiting on the pipes would hang until the timeout."""
    pidfile = tmp_path / "bg.pid"
    r = await ProcessExecutor().run(Shell(f"sleep 30 & echo $! > {pidfile}; echo done; echo note >&2"), tmp_path, timeout=5)
    try:
        assert (r.ok, r.stdout, r.stderr, r.timed_out) == (True, "done\n", "note\n", False)
    finally:
        os.kill(int(pidfile.read_text()), signal.SIGTERM)


async def test_endless_output_is_stopped_quickly_and_only_its_tail_is_kept(tmp_path):
    start = time.monotonic()
    r = await ProcessExecutor().run(Argv(("yes",)), tmp_path, timeout=30)
    assert r.flooded and not r.ok and not r.timed_out
    assert time.monotonic() - start < 10
    assert 0 < len(r.stdout) <= TAIL_BYTES and set(r.stdout) == {"y", "\n"}


async def test_long_output_keeps_whole_last_lines(tmp_path):
    r = await ProcessExecutor().run(Argv(("seq", "1", "200000")), tmp_path)
    assert r.ok and not r.flooded
    lines = r.stdout.splitlines()
    assert lines[-1] == "200000" and len(r.stdout) <= TAIL_BYTES
    assert [int(n) for n in lines] == list(range(int(lines[0]), 200001))


async def test_a_single_line_longer_than_the_tail_keeps_its_last_bytes_on_a_character_boundary():
    tail = _Tail()
    tail.add("檔".encode() * (TAIL_BYTES // 3 + 10) + b"END")
    text = tail.text()
    assert text.endswith("檔檔END") and "\ufffd" not in text and len(text.encode()) <= TAIL_BYTES


async def test_a_cut_first_line_is_still_dropped_when_there_is_a_newline():
    tail = _Tail()
    tail.add(b"x" * TAIL_BYTES + b"\nlast line")
    assert tail.text() == "last line"
