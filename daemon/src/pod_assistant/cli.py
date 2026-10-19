import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from dataclasses import replace

from . import evalset, index, lint, recall, route_eval, router
from .importers import emit, hyprland, navi, tldr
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
    summary = f"共檢查 {result.files} 個檔案：{len(result.errors)} 個錯誤、{len(result.warnings)} 個警告"
    if result.awaiting_examples:
        summary += f"、{result.awaiting_examples} 份 recipe 待 LLM 增補 examples"
    print(summary)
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

    known = lint.known_ids(index.router_roots(root))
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


def cmd_eval_recall(args: argparse.Namespace) -> int:
    root = _require_root()
    if root is None:
        return 2
    path = root / "eval" / "router.jsonl"
    report = evalset.check_file(path)
    if report.errors:
        print(f"{_display(path, root)} 有 {len(report.errors)} 個錯誤，請先跑 pod-dev eval check", file=sys.stderr)
        return 1
    try:
        parts = [float(x) for x in args.weights.split(",")]
        if len(parts) != len(index.FIELDS):
            raise ValueError
        weights = index.Weights(*parts)
    except ValueError:
        print("--weights 需要 5 個以逗號分隔的數字（id,title,summary,keywords,examples）", file=sys.stderr)
        return 2

    recipes = index.load_recipes([Path(p) for p in args.root] or index.router_roots(root))
    names = list(index.TOKENIZERS) if args.tokenizer == "all" else [args.tokenizer]
    for i, name in enumerate(names):
        idx = index.RecipeIndex(recipes, name, weights)
        result = recall.evaluate(report.entries, recipes, idx, args.k)
        if i:
            print()
        print("\n".join(recall.render(result, name)))
    return 0


def cmd_eval_route(args: argparse.Namespace) -> int:
    root = _require_root()
    if root is None:
        return 2
    path = root / "eval" / "router.jsonl"
    report = evalset.check_file(path)
    if report.errors:
        print(f"{_display(path, root)} 有 {len(report.errors)} 個錯誤，請先跑 pod-dev eval check", file=sys.stderr)
        return 1
    recipes = index.load_recipes([Path(p) for p in args.root] or index.router_roots(root))
    known = {r.id for r in recipes}
    idx = index.RecipeIndex(recipes)
    th = router.Thresholds()
    overrides = {k: v for k, v in (("t_abs", args.t_abs), ("ratio", args.ratio), ("t_min", args.t_min)) if v is not None}
    if args.imported_prior is not None:
        overrides["prior"] = index.TrustPrior(imported=args.imported_prior, draft=args.imported_prior)
    th = replace(th, **overrides)
    print(f"語料 {len(recipes)} 份 recipe；分數是 bm25，會隨語料改變")
    if args.grid:
        print("\n".join(route_eval.render_grid(route_eval.grid(report.entries, idx, known, th))))
        print()
    rows = route_eval.evaluate(report.entries, route_eval.rank_all(report.entries, idx, th), known, th)
    print("\n".join(route_eval.render(rows, th, verbose=not args.quiet)))
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    root = _require_root()
    if root is None:
        return 2
    if args.source == "hyprland":
        config = Path(args.config or hyprland.DEFAULT_CONFIG).expanduser()
        if not config.is_file():
            print(f"找不到 Hyprland 設定檔：{config}", file=sys.stderr)
            return 2
        result = hyprland.import_hyprland(config, hyprctl=hyprland.read_hyprctl_binds())
    elif args.source == "tldr":
        pages = Path(args.pages or tldr.DEFAULT_PAGES).expanduser()
        if not (pages / "common").is_dir():
            print(f"找不到 tldr 頁面目錄：{pages}（需要 common/ 子目錄）", file=sys.stderr)
            return 2
        result = tldr.import_tldr(pages, zh_root=Path(args.pages_zh))
    else:
        result = navi.import_navi([Path(p) for p in args.cheats] or None)
    out = Path(args.out) if args.out else lint.private_recipes_dir(root) / args.source
    for note in result.notes:
        print(note)
    count = emit.write_tree(out, result.recipes)
    print(f"已寫入 {count} 份 recipe 到 {out}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from . import server

    if args.fake:
        from .fake_brain import FakeBrain

        brain: server.Brain = FakeBrain()
    else:
        from . import brain as router_brain

        root = _require_root()
        if root is None:
            return 2
        brain = router_brain.build(root)
        print(f"已載入 {len(brain.recipes)} 份 recipe", file=sys.stderr)
    server.run(brain, Path(args.socket) if args.socket else None)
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
    p = ev.add_parser("recall", help="量階段一關鍵字路（FTS5）的 recall")
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--tokenizer", choices=[*index.TOKENIZERS, "all"], default="bigram")
    p.add_argument("--root", action="append", default=[], help="改用這些 recipe 目錄當語料（可重複）；預設為 recipes/ 與 private_data/recipes/")
    p.add_argument("--weights", default="1,1,1,1,1", help="bm25 欄位權重：id,title,summary,keywords,examples")
    p.set_defaults(func=cmd_eval_recall)

    p = ev.add_parser("route", help="量 router 的判斷（Direct／Clarify／NoMatch），可掃門檻")
    p.add_argument("--grid", action="store_true", help="掃 T_abs、R、T_min 與 imported 倍數，列出代價最低的組合")
    p.add_argument("--t-abs", type=float)
    p.add_argument("--ratio", type=float)
    p.add_argument("--t-min", type=float)
    p.add_argument("--imported-prior", type=float, help="imported 與 draft 的分數倍數")
    p.add_argument("--quiet", action="store_true", help="不列逐句結果")
    p.add_argument("--root", action="append", default=[], help="改用這些 recipe 目錄當語料（可重複）")
    p.set_defaults(func=cmd_eval_route)

    imp = top.add_parser("import", help="從本機設定或外部知識產生 recipe").add_subparsers(dest="source", required=True)
    for name, helptext in (("hyprland", "hyprland.lua 的快捷鍵"), ("tldr", "tldr-pages（只匯入已安裝的指令）"), ("navi", "navi 的 .cheat 檔")):
        p = imp.add_parser(name, help=helptext)
        p.add_argument("--out", help=f"輸出目錄（整個目錄會被換掉）；預設 <專案根目錄>/private_data/recipes/{name}/")
        p.set_defaults(func=cmd_import)
        if name == "hyprland":
            p.add_argument("--config", help="預設 ~/.config/hypr/hyprland.lua")
        elif name == "tldr":
            p.add_argument("--pages", help="預設 ~/.cache/tlrc/pages.en")
            p.add_argument("--pages-zh", default=str(tldr.DEFAULT_PAGES_ZH), help="繁體中文頁面，預設 ~/.cache/tlrc/pages.zh_TW；目錄不存在就只用英文")
        else:
            p.add_argument("--cheats", action="append", default=[], help="cheat 目錄（可重複）；預設問 navi info cheats-path")

    p = top.add_parser("serve", help="啟動 daemon：召回＋門檻的 router 大腦（還沒有 LLM）")
    p.add_argument("--fake", action="store_true", help="改用劇本式假大腦（UI 開發用）")
    p.add_argument("--socket", help="預設為 $XDG_RUNTIME_DIR/pod/daemon.sock")
    p.set_defaults(func=cmd_serve)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
