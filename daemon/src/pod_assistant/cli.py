import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from . import evalset, lint
from .recipe import recipe_json_schema

_SEVERITY_ZH = {"error": "錯誤", "warning": "警告"}


def _display(path: Path, root: Path | None) -> str:
    if root is not None:
        try:
            return str(path.resolve().relative_to(root))
        except ValueError:
            pass
    return str(path)


def _require_root() -> Path | None:
    root = lint.find_repo_root()
    if root is None:
        print("找不到專案根目錄（沒有 schema/recipe.md），請在 pod-assistant 底下執行。", file=sys.stderr)
    return root


def cmd_recipe_lint(args: argparse.Namespace) -> int:
    root = _require_root()
    if root is None:
        return 2
    roots = lint.default_roots(root)
    targets = [Path(p) for p in args.paths] or roots
    missing = [p for p in targets if not p.exists()]
    if missing:
        for p in missing:
            print(f"找不到路徑：{p}", file=sys.stderr)
        return 2

    result = lint.lint_paths(targets, reference_roots=roots)
    for f in result.findings:
        where = _display(f.path, root) + (f":{f.loc}" if f.loc else "")
        print(f"{where}: {_SEVERITY_ZH[f.severity]} [{f.code}] {f.message}")
    print(f"共檢查 {result.files} 個檔案：{len(result.errors)} 個錯誤、{len(result.warnings)} 個警告")
    return 1 if result.errors else 0


def cmd_recipe_schema(args: argparse.Namespace) -> int:
    print(json.dumps(recipe_json_schema(), ensure_ascii=False, indent=2))
    return 0


def cmd_eval_check(args: argparse.Namespace) -> int:
    root = _require_root()
    if root is None:
        return 2
    path = Path(args.file) if args.file else root / "eval" / "router.jsonl"
    if not path.is_file():
        print(f"找不到評估資料集：{path}", file=sys.stderr)
        return 2

    report = evalset.check_file(path)
    for e in report.errors:
        print(f"{_display(path, root)}:{e.line}: 錯誤 {e.message}")
    if report.errors:
        print(f"共 {len(report.entries)} 筆有效、{len(report.errors)} 個錯誤")
        return 1

    known = lint.known_ids(lint.default_roots(root))
    print(f"共 {len(report.entries)} 筆")
    print("依意圖：" + "、".join(f"{k} {v}" for k, v in sorted(report.by_intent().items())))
    pending = report.pending(known)
    print(
        f"預期命中：已有的 recipe {report.expect_existing(known)} 筆、"
        f"尚未寫的 recipe {sum(n for _, n in pending)} 筆、none {report.expect_none()} 筆"
    )
    if pending:
        print("尚未寫的 recipe（需要的句數）：")
        for rid, n in pending:
            print(f"  {rid}  {n}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from . import server

    server.run(Path(args.socket) if args.socket else None)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pod-dev", description="Pod 虛擬助理")
    top = parser.add_subparsers(dest="group", required=True)

    recipe = top.add_parser("recipe", help="recipe 相關工具").add_subparsers(dest="cmd", required=True)
    p = recipe.add_parser("lint", help="檢查 recipe 的格式與語意")
    p.add_argument("paths", nargs="*", help="檔案或目錄；省略時檢查 recipes/、private_data/recipes/、schema/examples/")
    p.set_defaults(func=cmd_recipe_lint)
    p = recipe.add_parser("schema", help="輸出 recipe 的 JSON Schema")
    p.set_defaults(func=cmd_recipe_schema)

    ev = top.add_parser("eval", help="評估資料集工具").add_subparsers(dest="cmd", required=True)
    p = ev.add_parser("check", help="驗證評估資料集並統計涵蓋率")
    p.add_argument("file", nargs="?", help="預設為 eval/router.jsonl")
    p.set_defaults(func=cmd_eval_check)

    p = top.add_parser("serve", help="啟動 daemon（目前只有 --fake 劇本大腦）")
    p.add_argument("--fake", action="store_true", required=True, help="使用劇本式假大腦")
    p.add_argument("--socket", help="預設為 $XDG_RUNTIME_DIR/pod/daemon.sock")
    p.set_defaults(func=cmd_serve)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
