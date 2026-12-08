import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from . import embed, enrich, evalset, facts, index, judge, label, lint, overlay, recall, route_eval, router, wiki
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

    result = lint.lint_paths(targets, reference_roots=roots, prepare=overlay.preparer(overlay.OverlayDirs.for_root(root)))
    for f in result.findings:
        where = _display(f.path, root) + (f":{f.loc}" if f.loc else "")
        print(f"{where}: {_SEVERITY_ZH[f.severity]} [{f.code}] {f.message}")
    summary = f"共檢查 {result.files} 個檔案：{len(result.errors)} 個錯誤、{len(result.warnings)} 個警告"
    if result.awaiting_examples:
        summary += f"、{result.awaiting_examples} 份 recipe 待 LLM 增補 examples"
    if result.stale_overlays:
        summary += f"、{result.stale_overlays} 份 recipe 改過了，待重新增補（pod-dev enrich）"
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


def cmd_eval_label(args: argparse.Namespace) -> int:
    root = _require_root()
    if root is None:
        return 2
    private = lint.private_data_dir(root)
    routing = Path(args.routing) if args.routing else private / "history" / "routing.jsonl"
    out = Path(args.file) if args.file else private / "eval" / "real.jsonl"
    records = label.read_routing(routing)
    if not records:
        print(f"{routing} 沒有紀錄（要先用 Pod 問幾句）", file=sys.stderr)
        return 2
    corpus = {r.id: label.RecipeInfo(r.title, r.kind) for r in index.router_corpus(root)}
    label.run(records, label.Session(label.EntryStore(out), corpus, input, print))
    print(f"標好的在 {out}")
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

    recipes = index.router_corpus(root, [Path(p) for p in args.root], enriched=args.enrich)
    names = list(index.TOKENIZERS) if args.tokenizer == "all" else [args.tokenizer]
    for i, name in enumerate(names):
        idx = index.RecipeIndex(recipes, name, weights)
        result = recall.evaluate(report.entries, recipes, idx, args.k)
        if i:
            print()
        print("\n".join(recall.render(result, name)))
    return 0


def _semantic_for_eval(root: Path, recipes: list, url: str) -> route_eval.SemanticSearch | None:
    """查詢句的向量只算一次（掃門檻時同一句會查很多次）；llama-swap 不通就回 None。"""
    embedder = embed.HttpEmbedder(url)
    cache = embed.VectorCache(embed.cache_path(root))
    sem, missing = embed.load_index(recipes, embedder.model, cache)
    if missing:
        # 2026-12-08 #106：新 recipe 沒有向量時語意路看不到它，量出來的代價偏低（量到 7，補上之後其實是 10）。
        # 原本只在 stderr 提醒，很容易漏看；直接補算（通常只有幾份），補不了才提醒
        try:
            n = embed.fill_missing(recipes, embedder, cache)
            print(f"補算了 {n} 份 recipe 的向量（新加或改過的）", file=sys.stderr)
            sem, missing = embed.load_index(recipes, embedder.model, cache)
        except embed.EmbedError as e:
            print(f"注意：{len(missing)} 份 recipe 沒有完整向量，語意路看不到它們，結果偏低（補算失敗：{e}）", file=sys.stderr)
    leg = embed.SemanticLeg(embedder, sem)
    memo: dict[tuple[str, int], router.Ranked | None] = {}

    def search(query: str, k: int) -> router.Ranked | None:
        if (query, k) not in memo:
            memo[(query, k)] = leg.search(query, k)
        return memo[(query, k)]

    if search("截圖", 1) is None:
        print("語意路不通（llama-swap 沒有回應），只能量 fts 模式", file=sys.stderr)
        return None
    return search


def _judge_for_eval(cache_path: Path, url: str, fresh_ms: list[float]) -> judge.StableJudge:
    """回應以請求內容的雜湊快取在 cache_path：掃門檻、重跑都不會再呼叫模型。錯誤不快取。"""
    import time

    cache: dict[str, dict] = json.loads(cache_path.read_text()) if cache_path.is_file() else {}
    post = judge.http_transport(url, timeout=60.0)

    def transport(body: dict) -> dict:
        key = judge.body_key(body)
        if key not in cache:
            start = time.perf_counter()
            resp = post(body)
            ms = (time.perf_counter() - start) * 1000
            fresh_ms.append(ms)
            cache[key] = {**resp, "_wall_ms": ms}
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cache, ensure_ascii=False))
        return cache[key]

    return judge.StableJudge(judge.HttpJudge(url, transport=transport))  # 和 daemon 一樣（#144）


def cmd_eval_route(args: argparse.Namespace) -> int:
    root = _require_root()
    if root is None:
        return 2
    paths = [Path(f) for f in args.file] or [root / "eval" / "router.jsonl"]
    report = evalset.check_files(paths)
    if report.errors:
        print(f"{'、'.join(_display(p, root) for p in paths)} 有 {len(report.errors)} 個錯誤，請先跑 pod-dev eval check", file=sys.stderr)
        return 1
    recipes = index.router_corpus(root, [Path(p) for p in args.root], enriched=args.enrich)
    known = {r.id for r in recipes}
    idx = index.RecipeIndex(recipes)
    fields = ("t_abs", "ratio", "t_min", "c_abs", "c_margin", "c_min", "agree_boost", "fused_t_min")
    overrides = {k: getattr(args, k) for k in fields if getattr(args, k) is not None}
    if args.imported_prior is not None:
        overrides["prior"] = index.TrustPrior(imported=args.imported_prior, draft=args.imported_prior)
    if args.rescue is not None:
        overrides["rescue"] = args.rescue
    if args.rescue_c_floor is not None:
        overrides["rescue_c_floor"] = args.rescue_c_floor
    if args.judge_k is not None:
        overrides["judge_k"] = args.judge_k
    th = replace(router.Thresholds(), **overrides)
    accept = {**(json.loads(Path(args.accept).read_text()) if args.accept else {}), **evalset.also_accept(report.entries)} or None
    modes = route_eval.MODES if args.mode == "all" else (args.mode,)
    semantic = _semantic_for_eval(root, recipes, args.url) if modes != ("fts",) else None
    if semantic is None:
        modes = ("fts",)
    print(f"語料 {len(recipes)} 份 recipe；FTS 分數是 bm25（隨語料改變），語意分數是 cosine")

    entries = report.entries
    if args.judge:
        return _eval_route_judge(args, root, entries, recipes, idx, known, th, semantic, accept, modes[0])
    by_id = {r.id: r for r in recipes}
    baseline = route_eval.evaluate(entries, route_eval.rank_all(entries, idx, th, recipes=by_id), known, th, "fts", accept=accept)
    for mode in modes:
        chosen = th
        if args.grid:
            points = route_eval.grid(mode, entries, idx, known, th, semantic)
            print()
            print("\n".join(route_eval.render_grid(points)))
            chosen = points[0].th
        recalls = route_eval.rank_all(entries, idx, chosen, None if mode == "fts" else semantic, recipes=by_id)
        rows = route_eval.evaluate(entries, recalls, known, chosen, mode, accept=accept, use_rules=args.rules)
        print()
        print("\n".join(route_eval.render(rows, chosen, verbose=not args.quiet, mode=mode)))
        if mode != "fts":
            print()
            print("\n".join(route_eval.render_diff(baseline, rows, mode)))
    return _cost_gate(args, rows)


def _cost_gate(args: argparse.Namespace, rows: list) -> int:
    """--max-cost：總代價超過就以 1 結束，驗證的指令串可以直接拿它當 commit 的條件（2026-12-08 #106：只印出數字，10 也照樣 push 了）。"""
    cost = sum(r.cost for r in rows)
    if args.max_cost is not None and cost > args.max_cost:
        print(f"總代價 {cost} 超過 --max-cost {args.max_cost}", file=sys.stderr)
        return 1
    return 0


def _eval_route_judge(args, root, entries, recipes, idx, known, th, semantic, accept, mode) -> int:
    """階段一單獨 vs 加上模型判斷；每句都先問一次模型（候選與門檻無關），掃門檻時重複使用。"""
    from . import brain as brain_mod
    by_id = {r.id: r for r in recipes}
    fresh_ms: list[float] = []
    cache = Path(args.judge_cache) if args.judge_cache else lint.private_data_dir(root) / "index" / "judge-cache.json"
    j = _judge_for_eval(cache, args.judge_url, fresh_ms)
    recalls = route_eval.rank_all(entries, idx, th, None if mode == "fts" else semantic, recipes={r.id: r for r in recipes})
    verdicts: dict[str, route_eval.Judged] = {}
    for e, rc in zip(entries, recalls, strict=True):
        pool = [by_id[i] for i in route_eval.pool_for(mode, rc, th)]
        # daemon 一樣：說故障的句子只讓判斷挑診斷類的 recipe，沒有就交給 fallback（brain.PROBLEM，#202；#225 讓評估一致）
        if pool and brain_mod.PROBLEM.search(e.query):
            pool = [r for r in pool if brain_mod._diagnoses(r)]
        try:
            verdicts[e.id] = j.judge(e.query, e.context or {}, pool) if pool else judge.Verdict(None)
        except judge.JudgeError as err:
            verdicts[e.id] = judge.JudgeFailure(str(err))
    failures = sum(isinstance(v, judge.JudgeFailure) for v in verdicts.values())
    print(f"模型判斷：k={th.judge_k}，{len(verdicts)} 句，失敗 {failures}；快取 {cache}")

    stage1_th = judged_th = th
    if args.grid:
        for label, vs in (("只有階段一", None), ("加上模型判斷", verdicts)):
            points = route_eval.grid(mode, entries, idx, known, th, semantic, vs, accept)
            print(f"\n（{label}）")
            print("\n".join(route_eval.render_grid(points)))
            if vs is None:
                stage1_th = points[0].th
            else:
                judged_th = points[0].th
    base = route_eval.evaluate(entries, recalls, known, stage1_th, mode, accept=accept)
    rows = route_eval.evaluate(entries, recalls, known, judged_th, mode, verdicts, accept, use_rules=args.rules, is_lookup=route_eval.lookup_only({r.id: r for r in recipes}))
    print()
    print("\n".join(route_eval.render(base, stage1_th, verbose=False, mode=mode, label="（只有階段一）")))
    print()
    print("\n".join(route_eval.render(rows, judged_th, verbose=not args.quiet, mode=mode, label=f"（加上模型判斷 k={th.judge_k}）")))
    print()
    print("\n".join(route_eval.render_diff(base, rows, "加上模型判斷", "只有階段一")))
    print()
    all_judged = route_eval.evaluate(entries, recalls, known, th, mode, verdicts, accept, use_rules=args.rules, is_lookup=route_eval.lookup_only({r.id: r for r in recipes}))
    print("\n".join(route_eval.render_judge(all_judged, fresh_ms)))

    def extract(e, recipe):
        try:
            return j.judge(e.query, e.context or {}, [recipe], allow_none=False)
        except judge.JudgeError as err:
            return judge.JudgeFailure(str(err))

    print()
    print("\n".join(route_eval.render_slots(route_eval.slot_cases(rows, by_id, extract))))
    return _cost_gate(args, rows)


def _daemon_which(root: Path, args: argparse.Namespace):
    """匯入只收「daemon 找得到」的指令：用 pod-daemon.service 的 PATH，不是終端機的（2026-12-08 #80：終端機的 PATH 多了幾個資料夾，
    手動匯入把 tldr 從 9206 份變成 9248 份，蓋掉了 refresh 建的，eval 跟著動）。--terminal-path 改用呼叫者的 PATH。"""
    import shutil
    from .refresh import daemon_path
    path = None if args.terminal_path else daemon_path(root)
    return lambda name: shutil.which(name, path=path)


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
        result = tldr.import_tldr(pages, _daemon_which(root, args), zh_root=Path(args.pages_zh))
    else:
        result = navi.import_navi([Path(p) for p in args.cheats] or None, _daemon_which(root, args))
    out = Path(args.out) if args.out else lint.private_recipes_dir(root) / args.source
    for note in result.notes:
        print(note)
    count = emit.write_tree(out, result.recipes)
    print(f"已寫入 {count} 份 recipe 到 {out}")
    return 0


def cmd_refresh(args: argparse.Namespace) -> int:
    """design.md §4.11：這台變了（新指令、Hyprland 設定）就重跑那部分的匯入、補 embedding，有變時重新啟動 daemon。"""
    from . import refresh as rf

    root = _require_root()
    if root is None:
        return 2
    s = rf.refresh(root)
    from . import feedback as fbk

    if bad := fbk.worst(lint.private_data_dir(root)):
        print("使用者說過答錯、選了都不是或取消最多的：" + "、".join(f"{rid}（{n} 次）" for rid, n in bad)
              + "；用 pod-dev eval label 標記這些句子，再 eval route 看看")
    if s.first:
        print(f"第一次：記下目前的快照（{s.recipes_after} 份匯入的 recipe），之後有變再更新")
        return 0
    if not s.changed:
        print("沒有變化")
        return 0
    print(f"新的指令 {len(s.new_commands)} 個、移除 {s.gone_commands} 個；Hyprland 設定{'改過' if s.hyprland_changed else '沒變'}")
    print(f"匯入的 recipe {s.recipes_before} → {s.recipes_after}；新算 embedding：{'服務不通，交給 daemon' if s.embedded is None else s.embedded}")
    for cmd, n in sorted(s.learned.items(), key=lambda kv: -kv[1])[:10]:
        print(f"  {cmd}：{n} 種用法")
    if not args.no_restart:
        rf.restart_daemon()
    return 0


def cmd_index_build(args: argparse.Namespace) -> int:
    import time

    root = _require_root()
    if root is None:
        return 2
    recipes = index.router_corpus(root)
    enriched = index.router_corpus(root, enriched=True)
    embedder = embed.HttpEmbedder(args.url, args.model, timeout=120.0)
    cache = embed.VectorCache(embed.cache_path(root))

    def progress(done: int, total: int) -> None:
        print(f"\r  {done}/{total}", end="", file=sys.stderr, flush=True)

    start = time.perf_counter()
    try:
        n = embed.fill_missing([*recipes, *enriched], embedder, cache, args.batch, progress)
    except embed.EmbedError as e:
        print(f"\n無法取得 embedding：{e}\n請確認 llama-swap 在執行（systemctl --user status llama-swap.service）", file=sys.stderr)
        return 1
    elapsed = time.perf_counter() - start
    if n:
        print(file=sys.stderr)
    sem, missing = embed.load_index(recipes, embedder.model, cache)
    _, missing_enriched = embed.load_index(enriched, embedder.model, cache)
    rate = f"，每秒 {n / elapsed:.0f} 句" if n else ""
    print(f"新算 {n} 句（含增補的文字），耗時 {elapsed:.1f} 秒{rate}；{len(sem)}/{len(recipes)} 份 recipe 有完整向量"
          f"（{len(missing)} 份缺少；套用增補時缺 {len(missing_enriched)} 份）")
    print(f"快取：{cache.path}")
    return 0


def cmd_wiki_build(args: argparse.Namespace) -> int:
    import time

    root = _require_root()
    if root is None:
        return 2
    wiki_dir = Path(args.wiki_dir)
    if not (wiki_dir / "index").is_file():
        print(f"找不到 {wiki_dir}/index；請先安裝 arch-wiki-lite", file=sys.stderr)
        return 1
    sections = list(wiki.parse(wiki_dir))
    pages = len({s.page for s in sections})
    print(f"{pages} 頁、{len(sections)} 節", file=sys.stderr)

    def progress(done: int, total: int) -> None:
        print(f"\r  {done}/{total}", end="", file=sys.stderr, flush=True)

    start = time.perf_counter()
    try:
        n = wiki.build(
            sections, embed.HttpEmbedder(args.url, args.model, timeout=300.0), root, args.batch, progress, facts.PackageDb().repo_names(),
        )
    except embed.EmbedError as e:
        print(f"\n無法取得 embedding：{e}", file=sys.stderr)
        return 1
    elapsed = time.perf_counter() - start
    if n:
        print(file=sys.stderr)
    print(f"新算 {n} 節的向量，耗時 {elapsed:.1f} 秒；索引：{wiki.index_paths(root)[0].parent}")
    print("daemon 要重新啟動才會用新的索引：systemctl --user restart pod-daemon.service")
    return 0


def cmd_enrich(args: argparse.Namespace) -> int:
    import time

    root = _require_root()
    if root is None:
        return 2
    if not (args.force or args.dry_run or enrich.on_ac_power()):
        print("沒有插電：增補會讓獨顯一直醒著跑很久，插電後再執行，或加 --force", file=sys.stderr)
        return 3
    dirs = overlay.OverlayDirs.for_root(root)
    ids: set[str] | None = None
    if args.ids or args.ids_from:
        ids = set(args.ids)
        for f in args.ids_from:
            ids |= {line.strip() for line in Path(f).read_text().splitlines() if line.strip()}
    items = lint.load_files(lint.toml_files([dirs.recipes])).loaded if dirs.recipes.is_dir() else []
    plan = enrich.plan(items, dirs, args.source, ids, args.limit)
    print(f"選到 {plan.selected} 份 recipe：已是最新 {plan.up_to_date}、這次要增補 {len(plan.todo)}；overlay 寫到 {dirs.enrich}")
    if args.dry_run or not plan.todo:
        if plan.todo:
            job = plan.todo[0]
            print(f"\n第一份（{job.recipe.id}）的提示：\n{enrich.user_message(job.recipe, job.want_text)}")
        return 0

    post = enrich.http_transport(args.url)
    start = time.perf_counter()
    written = completion = dropped = 0
    failed: list[enrich.Done] = []
    for n, done in enumerate(enrich.run(plan.todo, post, args.model, args.workers), start=1):
        if done.overlay is None:
            failed.append(done)
        else:
            written += 1
            completion += done.completion_tokens
            dropped += done.dropped
        elapsed = time.perf_counter() - start
        eta = elapsed / n * (len(plan.todo) - n)
        print(f"\r  {n}/{len(plan.todo)}  每分鐘 {n / elapsed * 60:.0f} 份  剩約 {eta / 60:.0f} 分  失敗 {len(failed)}", end="", file=sys.stderr, flush=True)
    print(file=sys.stderr)
    elapsed = time.perf_counter() - start
    print(f"寫入 {written} 份、失敗 {len(failed)}；耗時 {elapsed:.0f} 秒，每分鐘 {written / elapsed * 60:.1f} 份，"
          f"生成 {completion / elapsed:.0f} token/s（同時 {args.workers} 個請求）；過濾掉 {dropped} 個例句或關鍵字")
    for done in failed[:10]:
        print(f"  失敗 {done.job.recipe.id}：{done.error}")
    if failed and not written:
        print("全部失敗：請確認 llama-swap 在執行（systemctl --user status llama-swap.service）", file=sys.stderr)
    return 1 if failed else 0


def leave_own_venv(environ: dict[str, str], prefix: str, base_prefix: str) -> None:
    """daemon 由 uv run 啟動時，PATH 最前面是它自己的 .venv/bin：recipe 與模型執行的指令看到的 python 會是 Pod 的，
    「python 裝在哪」答成 daemon/.venv/bin/python（2026-12-08 #171）。子行程都繼承 os.environ，所以在這裡把它拿掉。"""
    if prefix == base_prefix:
        return
    own = str(Path(prefix) / "bin")
    environ["PATH"] = ":".join(p for p in environ.get("PATH", "").split(":") if p and p.rstrip("/") != own)
    if environ.get("VIRTUAL_ENV", "").rstrip("/") == prefix.rstrip("/"):
        del environ["VIRTUAL_ENV"]


def cmd_serve(args: argparse.Namespace) -> int:
    import os

    from . import server

    leave_own_venv(os.environ, sys.prefix, sys.base_prefix)  # type: ignore[arg-type]

    if args.fake:
        from .fake_brain import FakeBrain

        brain: server.Brain = FakeBrain()
    else:
        from . import brain as router_brain

        root = _require_root()
        if root is None:
            return 2
        from . import fallback

        brain = router_brain.build(
            root, enriched=args.enrich, fallback_model=fallback.MODELS[args.fallback_model] if args.fallback_model else None,
            fallback_tools=args.fallback_tools == "on",
        )
        if args.dry_run:
            # 情境測試用：唯讀照常，會改東西的不執行；也不碰使用者的紀錄（路由、回饋、學來的作法、更新的提示）
            brain.dry_run = True
            from .actionlog import StderrLog
            brain.routing = StderrLog()  # 路由與工具軌跡印到 stderr，不寫檔
            brain.feedback = None
            brain.private = None
            print("dry-run：會改東西的指令不執行，不寫任何紀錄", file=sys.stderr)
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
    p = ev.add_parser("label", help="逐筆標記 routing.jsonl 的真實句子，存成 private_data/eval/real.jsonl")
    p.add_argument("--routing", help="預設 private_data/history/routing.jsonl")
    p.add_argument("--file", help="標記的輸出；預設 private_data/eval/real.jsonl")
    p.set_defaults(func=cmd_eval_label)
    p = ev.add_parser("recall", help="量階段一關鍵字路（FTS5）的 recall")
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--tokenizer", choices=[*index.TOKENIZERS, "all"], default="bigram")
    p.add_argument("--root", action="append", default=[], help="改用這些 recipe 目錄當語料（可重複）；預設為 recipes/ 與 private_data/recipes/")
    p.add_argument("--weights", default="1,1,1,1,1", help="bm25 欄位權重：id,title,summary,keywords,examples")
    p.add_argument("--enrich", action="store_true", help="套用 private_data/enrich/ 的 LLM 增補（§13；daemon 預設不套用）")
    p.set_defaults(func=cmd_eval_recall)

    p = ev.add_parser("route", help="量 router 的判斷（Direct／Clarify／NoMatch），可掃門檻")
    p.add_argument("--mode", choices=[*route_eval.MODES, "all"], default=router.Thresholds().fusion,
                   help="fts＝只用關鍵字路；semantic／rrf／hybrid＝與語意路的組合方式；預設為 daemon 目前用的組合")
    p.add_argument("--grid", action="store_true", help="掃該模式的門檻，列出代價最低的組合，並用最低點量逐句結果")
    p.add_argument("--url", default=embed.DEFAULT_URL, help="embedding API")
    p.add_argument("--t-abs", type=float)
    p.add_argument("--ratio", type=float)
    p.add_argument("--t-min", type=float)
    p.add_argument("--c-abs", type=float)
    p.add_argument("--c-margin", type=float)
    p.add_argument("--c-min", type=float)
    p.add_argument("--agree-boost", type=float)
    p.add_argument("--fused-t-min", type=float, help="有語意路時 FTS 的 NoMatch 門檻（rrf、hybrid）")
    p.add_argument("--rescue", choices=["off", "top1", "top2"], help="hybrid：兩路互相佐證時不套用 NoMatch，交給判斷")
    p.add_argument("--rescue-c-floor", type=float, help="rescue 要求的 cosine 第一名下限；--grid 時會掃")
    p.add_argument("--imported-prior", type=float, help="imported 與 draft 的分數倍數")
    p.add_argument("--quiet", action="store_true", help="不列逐句結果")
    p.add_argument("--root", action="append", default=[], help="改用這些 recipe 目錄當語料（可重複）")
    p.add_argument("--enrich", action="store_true", help="套用 private_data/enrich/ 的 LLM 增補（§13；daemon 預設不套用）")
    p.add_argument("--file", action="append", default=[], help="評估資料集（可重複，合起來評估）；預設 eval/router.jsonl")
    p.add_argument("--accept", help="第二種標記：JSON {句子 id: [也算對的 recipe id]}，給「recipe 尚未寫」的句子")
    p.add_argument("--judge", action="store_true", help="加上階段二的模型判斷（呼叫 llama-swap；回應會快取）")
    p.add_argument("--max-cost", type=int, help="總代價超過這個數字就以 1 結束（給驗證的指令串當條件）")
    p.add_argument("--rules", action="store_true", help="先套規則層的直接路由（rules.py），和 daemon 一樣；預設不套，基準才能和以前比")
    p.add_argument("--judge-k", type=int, help="交給模型的候選數，預設 Thresholds.judge_k")
    p.add_argument("--judge-url", default=judge.DEFAULT_URL)
    p.add_argument("--judge-cache", help="預設 private_data/index/judge-cache.json")
    p.set_defaults(func=cmd_eval_route)

    ref = top.add_parser("refresh", help="這台變了（新指令、Hyprland 設定）就重跑匯入與 embedding（design.md §4.11）")
    ref.add_argument("--no-restart", action="store_true", help="有變時不要重新啟動 pod-daemon.service")
    ref.set_defaults(func=cmd_refresh)
    imp = top.add_parser("import", help="從本機設定或外部知識產生 recipe").add_subparsers(dest="source", required=True)
    for name, helptext in (("hyprland", "hyprland.lua 的快捷鍵"), ("tldr", "tldr-pages（只匯入已安裝的指令）"), ("navi", "navi 的 .cheat 檔")):
        p = imp.add_parser(name, help=helptext)
        p.add_argument("--out", help=f"輸出目錄（整個目錄會被換掉）；預設 <專案根目錄>/private_data/recipes/{name}/")
        p.set_defaults(func=cmd_import)
        if name != "hyprland":
            p.add_argument("--terminal-path", action="store_true", help="只收這個終端機的 PATH 上有的指令（預設用 daemon 的 PATH，和 refresh 一樣）")
        if name == "hyprland":
            p.add_argument("--config", help="預設 ~/.config/hypr/hyprland.lua")
        elif name == "tldr":
            p.add_argument("--pages", help="預設 ~/.cache/tlrc/pages.en")
            p.add_argument("--pages-zh", default=str(tldr.DEFAULT_PAGES_ZH), help="繁體中文頁面，預設 ~/.cache/tlrc/pages.zh_TW；目錄不存在就只用英文")
        else:
            p.add_argument("--cheats", action="append", default=[], help="cheat 目錄（可重複）；預設問 navi info cheats-path")

    ix = top.add_parser("index", help="router 的索引").add_subparsers(dest="cmd", required=True)
    p = ix.add_parser("build", help="補算 recipe 文字的 embedding 到 private_data/index/embeddings.sqlite")
    p.add_argument("--url", default=embed.DEFAULT_URL, help=f"OpenAI 相容的 API，預設 {embed.DEFAULT_URL}")
    p.add_argument("--model", default=embed.DEFAULT_MODEL)
    p.add_argument("--batch", type=int, default=64)
    p.set_defaults(func=cmd_index_build)

    wk = top.add_parser("wiki", help="離線 Arch Wiki 知識庫（arch-wiki-lite）").add_subparsers(dest="cmd", required=True)
    p = wk.add_parser("build", help="切成章節、算 embedding，寫到 private_data/index/wiki*（可重複執行，只補沒算的）")
    p.add_argument("--wiki-dir", default=str(wiki.WIKI_DIR))
    p.add_argument(
        "--url", default=embed.DEFAULT_URL,
        help=f"OpenAI 相容的 embedding API，預設 {embed.DEFAULT_URL}（CPU 上約 6 小時；可在 dGPU 上另開一個 llama-server，約 5 分鐘）",
    )
    p.add_argument("--model", default=embed.DEFAULT_MODEL, help="寫進索引的模型名稱，daemon 查詢用的要相同")
    p.add_argument("--batch", type=int, default=32)
    p.set_defaults(func=cmd_wiki_build)

    p = top.add_parser("enrich", help="用本地 Instruct 模型替匯入的 recipe 補繁中 title、summary、examples、keywords（§13）")
    p.add_argument("--source", action="append", default=[], help="只做這個來源（private_data/recipes/ 底下的目錄名，例如 tldr；可重複）")
    p.add_argument("--ids", nargs="+", default=[], help="只做這些 recipe id")
    p.add_argument("--ids-from", action="append", default=[], help="從檔案讀 recipe id（一行一個；可重複）")
    p.add_argument("--limit", type=int, help="最多做幾份（跳過已是最新的之後）")
    p.add_argument("--dry-run", action="store_true", help="只列出要做幾份與第一份的提示，不呼叫模型")
    p.add_argument("--force", action="store_true", help="沒有插電也執行")
    p.add_argument("--workers", type=int, default=enrich.DEFAULT_WORKERS, help=f"同時送出的請求數，預設 {enrich.DEFAULT_WORKERS}（模型的 --parallel）")
    p.add_argument("--url", default=enrich.DEFAULT_URL)
    p.add_argument("--model", default=enrich.DEFAULT_MODEL)
    p.set_defaults(func=cmd_enrich)

    p = top.add_parser("serve", help="啟動 daemon：召回＋門檻＋模型判斷的 router 大腦，NoMatch 時改由本地模型回答")
    p.add_argument("--fake", action="store_true", help="改用劇本式假大腦（UI 開發用）")
    p.add_argument("--dry-run", action="store_true", help="情境測試用：唯讀的指令照常執行，會改東西的不執行；不寫路由紀錄、回饋與學來的作法")
    p.add_argument("--socket", help="預設為 $XDG_RUNTIME_DIR/pod/daemon.sock")
    p.add_argument("--enrich", action="store_true", help="套用 private_data/enrich/ 的 LLM 增補（§13；評估變差，預設不套用）")
    p.add_argument("--fallback-model", choices=["qwen3-4b-instruct", "qwen3-4b-thinking", "hermes-3-8b", "qwen35-9b-fable", "qwen35-4b"], default=None, help="NoMatch 時回答的模型；預設見 fallback.DEFAULT")
    p.add_argument("--fallback-tools", choices=["on", "off"], default="on", help="NoMatch 時讓模型先呼叫唯讀工具查資料再回答（工具模式，agent.py）")
    p.set_defaults(func=cmd_serve)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
