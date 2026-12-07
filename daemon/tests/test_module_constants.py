"""模組層級的全大寫常數不可以定義兩次（2026-12-08：#97 的 QUESTION、#101 的 PLACEHOLDER 都是新加的同名常數，
後定義的那個悄悄蓋掉前一個，測試又剛好沒測到被蓋掉的那邊）。"""

import ast
from collections import Counter
from pathlib import Path

import pod_assistant

SRC = Path(pod_assistant.__file__).parent


def _constants(tree: ast.Module) -> list[str]:
    names = []
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        names += [t.id for t in targets if isinstance(t, ast.Name) and t.id.isupper()]
    return names


def test_no_module_constant_is_defined_twice():
    dupes = {}
    for path in sorted(SRC.rglob("*.py")):
        counts = Counter(_constants(ast.parse(path.read_text(encoding="utf-8"))))
        if twice := [n for n, c in counts.items() if c > 1]:
            dupes[str(path.relative_to(SRC))] = twice
    assert not dupes, f"同一個模組裡定義了兩次的常數（後面的會蓋掉前面的）：{dupes}"
