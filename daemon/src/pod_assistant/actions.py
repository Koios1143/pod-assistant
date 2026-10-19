"""把 recipe 的指令渲染成 Command、決定要不要確認（§5），以及「解說」要說的內容（§6）。全部是純函式。"""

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


def gate(trust: str, level: RiskLevel, confirm: str = "auto", from_judge: bool = False) -> Gate:
    """§5 的表：sudo 永遠不代為執行；imported／draft 一律確認；其餘 auto 時只有 read 直接執行。
    有任何 slot 值來自小模型的判斷時也一律確認（§12 小模型判斷），不管 recipe 寫 never 還是 auto。"""
    if level == "sudo":
        return Gate.MANUAL
    if trust in ("imported", "draft") or confirm == "always" or from_judge:
        return Gate.CONFIRM
    if confirm == "never":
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


def explain_lines(explain: Explain | None, cmds: tuple[Command, ...], include_concept: bool) -> list[str]:
    """選「解說」時的 report 段落：完整指令、概念、指令裡實際出現的參數、替代工具、參考資料。"""
    lines = [f"完整指令：{display(cmds)}"] if cmds else []
    if explain is None:
        return lines
    if include_concept and explain.concept:
        lines.append(explain.concept.strip())
    tokens = _tokens(cmds)
    lines.extend(f"{arg}：{desc}" for arg, desc in explain.args.items() if arg in tokens)
    lines.extend(f"替代方案 {alt.tool}：{alt.when}" for alt in explain.alternatives)
    if explain.see_also:
        lines.append("參考：" + "、".join(explain.see_also))
    return lines
