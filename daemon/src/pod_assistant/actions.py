"""把 recipe 的指令渲染成 Command、決定要不要確認（§5），以及「解說」要說的內容（§6）。全部是純函式。"""

import re
import shlex
from enum import Enum

from .executor import Argv, Command, Shell
from .recipe import Exec, Explain, Risk, RiskLevel, StepsRun
from .template import Scope, render_argv, render_shell


def command(exec_: Exec, scope: Scope) -> Command:
    if exec_.argv is not None:
        return Argv(tuple(render_argv(exec_.argv, scope)))
    assert exec_.shell is not None
    return Shell(render_shell(exec_.shell, scope))


def commands(run: Exec | StepsRun, scope: Scope) -> tuple[Command, ...]:
    if isinstance(run, StepsRun):
        return tuple(command(step, scope) for step in run.steps)
    return (command(run, scope),)


def display(cmds: tuple[Command, ...]) -> str:
    return "；然後 ".join(c.display() for c in cmds)


class Gate(Enum):
    AUTO = "auto"  # 直接執行
    CONFIRM = "confirm"  # 先提案，等 choose run
    MANUAL = "manual"  # sudo：Pod 不執行，只顯示完整指令


# 頂層沒有 [risk] 的 command 當成 write：寧可多問一次。
DEFAULT_RISK = Risk(level="write")


# 問作法的句子（「怎麼改預設瀏覽器」）：使用者想知道怎麼做，不一定要 Pod 現在做（#119：open-browser 被 Direct、直接打開了瀏覽器）
ASKS_HOW = re.compile(r"怎麼|怎樣|如何|方法|步驟|教我|how (?:do|to|can)", re.IGNORECASE)


def gate(trust: str, level: RiskLevel, confirm: str = "auto", from_judge: bool = False, asked_how: bool = False) -> Gate:
    """§5 的表：sudo 永遠不代為執行；imported／draft 一律確認；其餘 auto 時只有 read 直接執行。
    有任何 slot 值來自小模型的判斷時也一律確認（§12 小模型判斷），不管 recipe 寫 never 還是 auto。
    confirm = never 的寫入在句子是問作法時也改成確認（asked_how）。"""
    if level == "sudo":
        return Gate.MANUAL
    if trust in ("imported", "draft") or confirm == "always" or from_judge:
        return Gate.CONFIRM
    if confirm == "never" and not (asked_how and level != "read"):
        return Gate.AUTO
    return Gate.AUTO if level == "read" else Gate.CONFIRM


def _tokens(cmds: tuple[Command, ...]) -> list[str]:
    out: list[str] = []
    for c in cmds:
        if isinstance(c, Argv):
            out.extend(c.args)
        else:
            try:
                out.extend(shlex.split(c.script))
            except ValueError:
                out.extend(c.script.split())
    return out


def explain_lines(explain: Explain | None, cmds: tuple[Command, ...], include_concept: bool, show_command: bool = True) -> list[str]:
    """選「解說」時的 report 段落（2026-12-07 #51 重排）：原理 → 指令裡實際出現的參數（一段）→ 替代方案與參考（一段）→ 完整指令。
    原本完整指令在最前面（auto-run 的 boot-time 是十幾行 shell，原理被擠到後面），參數、替代方案、參考各自一段（office-to-pdf 要按 7 次 Enter）。
    show_command=False：提案那一段已經顯示過完整指令了（「執行 …」），不再重複。"""
    lines: list[str] = []
    if explain is not None:
        if include_concept and explain.concept:
            lines.append(explain.concept.strip())
        tokens = _tokens(cmds)
        args = [f"{arg}：{desc}" for arg, desc in explain.args.items() if arg in tokens]
        if args:
            lines.append("參數：\n" + "\n".join(args))
        more = [f"替代方案 {alt.tool}：{alt.when}" for alt in explain.alternatives]
        if explain.see_also:
            more.append("參考：" + "、".join(explain.see_also))
        if more:
            lines.append("\n".join(more))
    if cmds and show_command:
        lines.append(f"完整指令：{display(cmds)}")
    return lines
