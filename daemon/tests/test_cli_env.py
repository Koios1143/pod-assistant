"""2026-12-08 #171：daemon 自己的 venv 不能出現在子行程的 PATH 上。"""

from pod_assistant.cli import leave_own_venv


def test_the_daemons_own_venv_is_removed_from_path():
    env = {"PATH": "/home/u/pod/daemon/.venv/bin:/home/u/.local/bin:/usr/bin", "VIRTUAL_ENV": "/home/u/pod/daemon/.venv", "HOME": "/home/u"}
    leave_own_venv(env, "/home/u/pod/daemon/.venv", "/usr")
    assert env == {"PATH": "/home/u/.local/bin:/usr/bin", "HOME": "/home/u"}


def test_outside_a_venv_nothing_changes():
    env = {"PATH": "/home/u/other/.venv/bin:/usr/bin", "VIRTUAL_ENV": "/home/u/other/.venv"}
    leave_own_venv(env, "/usr", "/usr")
    assert env == {"PATH": "/home/u/other/.venv/bin:/usr/bin", "VIRTUAL_ENV": "/home/u/other/.venv"}
