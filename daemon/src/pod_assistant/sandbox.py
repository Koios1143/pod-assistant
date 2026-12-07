"""工具模式的唯讀沙箱（bwrap）：run_readonly 收到白名單以外的指令時，在這裡面執行，沒有人確認。

擋的是「改變任何東西」，不是「讀」：
- 整個檔案系統唯讀綁入（子掛載點也是唯讀）；/tmp、/run 換成空的 tmpfs，執行完就丟掉
- /run 換掉之後連不到 D-Bus（系統與使用者）、Hyprland、Wayland、pipewire 的 socket：
  socket 檔案在唯讀的檔案系統上照樣連得上，`hyprctl dispatch exec`、`nmcli`、`systemctl --user stop` 都會真的生效
- 沒有網路（--unshare-net，連 127.0.0.1 的 llama-swap 與抽象 socket 也看不到）
- 主機的 /proc 唯讀綁入、行程在自己的 PID namespace：ps、top 看得到所有行程，但 kill 打不到外面，
  也讀不到別的行程的 /proc/<pid>/environ（2026-10-21 在這台實測）
- /dev 只有 null、zero、tty 這類基本裝置，沒有 /dev/nvidia*（不會叫醒獨顯）、沒有輸入裝置
- 環境變數清空，只留 PATH、HOME、語系
- HIDDEN 裡的家目錄路徑換成空的：讀得到其他檔案，但不該讓模型讀到金鑰、密碼庫、瀏覽器資料、shell 歷史

HIDDEN 換成空的也讓 `du ~`、`find ~ -size` 少算那些目錄（v6 量測時 du -sh /home 偏小）。
擋不住的：讀取 HIDDEN 以外的檔案、CPU 與記憶體（只有 Executor 的逾時與輸出上限）、
`keyctl add … @s` 寫進呼叫者的 session keyring（只在記憶體；使用者的 @u 在另一個 user namespace，寫不到；要擋得加 seccomp）。
讀 PCI config（lspci）可能叫醒休眠的獨顯，但工具模式期間 4B 模型就在獨顯上，它本來就醒著（schema/recipe.md §12「安全檢視」）。
"""

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from .executor import Argv, Command

HIDDEN = (
    ".ssh", ".gnupg", ".password-store", ".local/share/keyrings", ".pki", ".netrc", ".git-credentials",
    ".aws", ".kube", ".docker", ".config/gh", ".config/rclone", ".cargo/credentials.toml",
    ".claude", ".claude.json", ".mozilla", ".zen", ".config/chromium", ".config/google-chrome", ".config/BraveSoftware",
    ".thunderbird", ".config/Signal", ".config/discord", ".local/share/TelegramDesktop",
    ".bash_history", ".zsh_history", ".python_history", ".local/share/fish", ".local/share/atuin",
)
KEPT_ENV = ("PATH", "LANG", "LANGUAGE", "LC_ALL", "LC_CTYPE", "LC_MESSAGES", "USER", "LOGNAME")
# 給模型看：失敗可能是沙箱造成的，不代表這台電腦查不到（工具模式的模型被擋下後常說「查不到」）。
# 只在錯誤像是沙箱造成的時候才加：每次失敗都加時，模型連 grep 的 regex 寫錯也說成「沙箱不能執行 top」（v7 量測）
NOTE = "（這個指令在沙箱裡執行，沙箱連不到網路與桌面、系統服務，也不能寫檔；這個錯誤可能是沙箱造成的，不代表這台電腦有問題或查不到）"
SANDBOX_ERRORS = re.compile(
    r"connect|socket|d-?bus|\bbus\b|read-only file system|permission denied|operation not permitted|resolve|network is unreachable|wayland|display",
    re.IGNORECASE,
)


def explains(stderr: str) -> bool:
    """這個錯誤訊息像是沙箱造成的（連不到服務、不能寫、沒有網路）。"""
    return SANDBOX_ERRORS.search(stderr) is not None


@dataclass(frozen=True)
class Sandbox:
    bwrap: str
    home: Path

    @classmethod
    def find(cls, home: Path | None = None) -> "Sandbox | None":
        bwrap = shutil.which("bwrap")
        return cls(bwrap, home or Path.home()) if bwrap else None

    def hidden_note(self, command: str) -> str:
        """指令提到 HIDDEN 裡、實際上有東西的路徑時，告訴模型那裡被遮住了（#120：「我的 ssh 金鑰在哪」回答「~/.ssh 為空」）。
        只說有沒有東西，不說裡面有什麼。"""
        hidden = []
        for rel in HIDDEN:
            path = self.home / rel
            if rel in command and (path.is_file() or (path.is_dir() and any(path.iterdir()))):
                hidden.append(f"~/{rel}")
        if not hidden:
            return ""
        return (f"（注意：{'、'.join(hidden)} 在沙箱裡被換成空的，Pod 刻意不讀金鑰、密碼這類資料。那裡其實有東西："
                "不要說成「沒有」或「是空的」；請使用者自己在終端機看，例如 ls -l ~/.ssh）")

    def wrap(self, cmd: Command) -> Argv:
        args = [
            self.bwrap, "--unshare-all", "--die-with-parent", "--new-session",
            "--ro-bind", "/", "/", "--ro-bind", "/proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/run",
            "--ro-bind", str(self.home), str(self.home),  # 家目錄在 /tmp 底下時（測試）會被上面的 tmpfs 蓋掉
        ]
        for rel in HIDDEN:
            path = self.home / rel
            if path.is_dir() and not path.is_symlink():
                args += ["--tmpfs", str(path)]
            elif path.exists() or path.is_symlink():
                args += ["--ro-bind", "/dev/null", str(path)]
        args += ["--clearenv", "--setenv", "HOME", str(self.home), "--setenv", "TERM", "dumb"]
        for name in KEPT_ENV:
            if name in os.environ:
                args += ["--setenv", name, os.environ[name]]
        return Argv((*args, "--chdir", str(self.home), "--", *cmd.argv()))
