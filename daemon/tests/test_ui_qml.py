"""ui/*.qml 的靜態檢查：犯過、而且看不出來的錯。"""

import re

from pod_assistant import lint

ROOT = lint.find_repo_root()


def test_no_animation_runs_on_parent_visible():
    """2026-12-07 #43：連網徽章的閃爍寫成 `SequentialAnimation on opacity { running: parent.visible }`。
    動畫物件裡的 parent 是徽章的父項目（一直可見），所以 Pod 隱藏時動畫照跑，全螢幕的視窗每 6 ms 重畫一次，
    閒置的 Pod UI 用掉約 13% 的 CPU。動畫的 running 要綁在有 id 的項目上。"""
    bad = [
        f"{path.name}:{n}"
        for path in sorted((ROOT / "ui").glob("*.qml"))
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        if re.search(r"\brunning:\s*parent\.", line)
    ]
    assert bad == []
