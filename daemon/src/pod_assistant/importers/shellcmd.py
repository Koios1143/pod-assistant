"""匯入來源（tldr、navi）共用的指令字串處理：要不要經 shell、風險等級、程式名稱。"""

import re
import shlex
from dataclasses import dataclass

from ..recipe import RiskLevel

_SHELL_OPERATORS = set("|&;<>()`$")
_GLOB = set("*?[")
_READ_ONLY = frozenset(
    "ls cat grep rg head tail wc pwd date whoami id uname df du stat file which echo uptime free "
    "lsblk hostname tree less diff sort uniq cut tr basename dirname realpath".split()
)
_WRITING_FLAGS = ("-delete", "-exec", "-ok", "-i", "--in-place", "-o", "--output")
_SEGMENT_SPLIT = re.compile(r"\|\||&&|[|;]")


def needs_shell(command: str) -> bool:
    """指令字串用到 shell 語法（pipe、重導向、展開、glob、變數指定）就要經過 shell。"""
    quote = ""
    word_start = True
    i = 0
    while i < len(command):
        ch = command[i]
        if quote == "'":
            if ch == "'":
                quote = ""
        elif ch == "\\":
            i += 1
        elif quote == '"':
            if ch == '"':
                quote = ""
            elif ch in "$`":
                return True
        elif ch in "'\"":
            quote = ch
        elif ch in _SHELL_OPERATORS or ch in _GLOB or (ch == "~" and word_start):
            return True
        elif ch == "{" and re.match(r"\{[^{}\s]*,[^{}\s]*\}", command[i:]):
            return True
        elif ch == "=" and word_start is False and _is_assignment(command, i):
            return True
        word_start = ch.isspace() and not quote
        i += 1
    return False


def _is_assignment(command: str, eq: int) -> bool:
    """`VAR=value cmd` 開頭的環境變數指定只有 shell 看得懂。"""
    head = command[:eq]
    return re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", head) is not None


def split_argv(command: str) -> list[str] | None:
    """能乾淨切成 argv 就回傳，否則回 None（空字串元素、引號不成對等，交給 shell）。"""
    try:
        argv = shlex.split(command)
    except ValueError:
        return None
    return argv if argv and all(argv) else None


@dataclass(frozen=True)
class Form:
    argv: list[str] | None
    shell: str | None

    @property
    def words(self) -> list[str]:
        return self.argv if self.argv is not None else shlex.split(self.shell or "", posix=True)


def to_form(command: str) -> Form:
    if not needs_shell(command):
        argv = split_argv(command)
        if argv is not None:
            return Form(argv, None)
    return Form(None, command)


_LAUNCH_WORDS = {"command", "env", "sudo", "exec", "nohup"}


def program_of(command: str) -> str | None:
    """指令實際要執行的程式：略過 command、env、sudo 這類前綴、選項和 VAR=value。"""
    for word in words_of(command):
        if word in _LAUNCH_WORDS or word.startswith("-") or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", word):
            continue
        return word
    return None


def infer_risk(command: str) -> RiskLevel:
    """保守推測：只有明確唯讀的指令算 read，sudo 一律 sudo，其餘都是 write。"""
    words = words_of(command)
    if "sudo" in words or "doas" in words:
        return "sudo"
    if _is_read_only(command):
        return "read"
    return "write"


def words_of(command: str) -> list[str]:
    try:
        return shlex.split(command, posix=True)
    except ValueError:
        return command.split()


def _is_read_only(command: str) -> bool:
    if any(c in command for c in (">", "`", "$(")):
        return False
    if "--help" in command.split() or "--version" in command.split():
        return True
    segments = [s.strip() for s in _SEGMENT_SPLIT.split(command) if s.strip()]
    for segment in segments:
        words = words_of(segment)
        if not words or words[0] not in _READ_ONLY or any(w in _WRITING_FLAGS for w in words[1:]):
            return False
    return bool(segments)
