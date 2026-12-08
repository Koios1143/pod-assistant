"""repo 裡不放簡體字（#286，使用者：「務必避免使用簡體中文」「你剛剛寫的 code 裡面也要檢查」）。

程式、測試、recipe、文件都檢查。要測簡體輸入時用 conftest.simp("繁體字")，執行時才轉；要比對網頁上的簡體字時寫 \\uXXXX。
s2tw 會改的字，扣掉台灣本來就這樣寫的（台、游標的游、公里的里、不相干的干、占用的占、小丑的丑、划算的划）。
"""

import subprocess

import opencc

from pod_assistant import lint

TAIWAN_TOO = set("台游里干占丑划")
SKIP = (".png", ".jpg", ".glb", ".mp4", ".lock", ".sqlite", ".bin", ".ttf", ".blend")


def test_no_simplified_chinese_in_tracked_files():
    root = lint.find_repo_root()
    s2tw = opencc.OpenCC("s2tw")
    files = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True, check=True).stdout.split()
    found = []
    for f in files:
        if f.endswith(SKIP):
            continue
        try:
            text = (root / f).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            bad = {c for c in line if "一" <= c <= "鿿" and c not in TAIWAN_TOO and s2tw.convert(c) != c}
            if bad:
                found.append(f"{f}:{n} {''.join(sorted(bad))}")
    assert found == [], "簡體字：\n" + "\n".join(found[:30])
