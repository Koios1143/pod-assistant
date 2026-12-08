"""`pod-dev eval route`：在 eval/router.jsonl 上量 router 的判斷，並掃門檻。

每句的結果分成六類；「預期的 recipe 尚未寫」與 none 一樣，正確答案都是 NoMatch。
四種模式：fts（只用關鍵字路，語意路不通時 daemon 的行為）與 router.FUSIONS 的三種組合。

`--judge` 時每句先問一次小模型（候選是該模式排序的前 judge_k 名，與門檻無關），掃門檻時重複使用；
階段一是 Clarify 的句子改用模型的選擇（`judge.resolve`，與 daemon 相同）。

第二種標記（`--accept`）：「recipe 尚未寫」的句子，如果某份已有的 recipe（多半是 tldr）真的能完成，
列在 accept 檔裡，選到它就算對；這些句子的正確答案從 NoMatch 變成那幾份 recipe。
"""

import itertools
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from enum import Enum
from typing import Literal

from .evalset import EvalEntry
from .index import RecipeIndex, TrustPrior
from .contextroute import drop_mismatched
from .judge import JudgeFailure, Verdict, asked_slots, resolve
from .recipe import RecipeBase
from .router import FUSIONS, Clarify, Decision, Direct, NoMatch, Ranked, Recall, Thresholds, decide_fts, demote_lookup_for_change, rrf
from . import rules
from .slots import Values, accept, apply_defaults, base_dir, prefill, user_words

Mode = Literal["fts", "semantic", "rrf", "hybrid"]
MODES: tuple[Mode, ...] = ("fts", "semantic", "rrf", "hybrid")
SemanticSearch = Callable[[str, int], Ranked | None]
Judged = Verdict | JudgeFailure


class Outcome(Enum):
    DIRECT_CORRECT = "Direct 正確"
    DIRECT_WRONG = "Direct 錯誤"
    CLARIFY_HIT = "Clarify 含正解"
    CLARIFY_MISS = "Clarify 不含正解"
    NOMATCH_CORRECT = "NoMatch 正確"
    NOMATCH_WRONG = "NoMatch 錯誤"


# 代價：Direct 錯誤最糟（直接回答或提案了別的東西）；漏掉已有的 recipe 次之；多問一次最輕。
# 期待 NoMatch 的句子落到 Clarify，使用者選「都不是」就到正確結果，所以只算 1。
COST = {
    ("hit", Outcome.DIRECT_CORRECT): 0,
    ("hit", Outcome.CLARIFY_HIT): 1,
    ("hit", Outcome.CLARIFY_MISS): 2,
    ("hit", Outcome.NOMATCH_WRONG): 2,
    ("hit", Outcome.DIRECT_WRONG): 3,
    ("none", Outcome.NOMATCH_CORRECT): 0,
    ("none", Outcome.CLARIFY_MISS): 1,
    ("none", Outcome.DIRECT_WRONG): 3,
}


@dataclass(frozen=True)
class Row:
    entry: EvalEntry
    group: str  # hit | none | pending
    answers: frozenset[str]  # 算對的 recipe；空集合代表正確答案是 NoMatch
    recall: Recall
    pool: tuple[str, ...]  # 交給模型的候選
    stage1: Decision
    verdict: Judged | None
    decision: Decision
    outcome: Outcome

    @property
    def cost(self) -> int:
        return COST[("hit" if self.answers else "none", self.outcome)]


def classify(answers: frozenset[str], decision: Decision) -> Outcome:
    match decision:
        case Direct(recipe_id=rid):
            return Outcome.DIRECT_CORRECT if rid in answers else Outcome.DIRECT_WRONG
        case Clarify(candidates=cands):
            return Outcome.CLARIFY_HIT if answers & set(cands) else Outcome.CLARIFY_MISS
        case NoMatch():
            return Outcome.NOMATCH_WRONG if answers else Outcome.NOMATCH_CORRECT


def group_of(entry: EvalEntry, known: set[str]) -> str:
    if entry.expect in known:
        return "hit"
    return "none" if entry.expect == "none" else "pending"


Accept = dict[str, list[str]]


def answers_of(entry: EvalEntry, known: set[str], accept: Accept | None) -> frozenset[str]:
    extra = frozenset(rid for rid in (accept or {}).get(entry.id, []) if rid in known)
    return extra | {entry.expect} if entry.expect in known else extra


def pool_for(mode: Mode, rc: Recall, th: Thresholds) -> tuple[str, ...]:
    """與 router 的 Clarify 同一個排序：fts 用 bm25、semantic 用 cosine、rrf 與 hybrid 用 RRF。"""
    match mode:
        case "fts":
            ranked = rc.fts
        case "semantic":
            ranked = rc.sem or []
        case _:
            ranked = rrf([rc.fts, rc.sem or []], th.rrf_k)
    return tuple(rid for rid, _ in ranked[: th.judge_k])


def rank_all(
    entries: list[EvalEntry], index: RecipeIndex, th: Thresholds, semantic: SemanticSearch | None = None,
    recipes: Mapping[str, RecipeBase] | None = None,
) -> list[Recall]:
    """recipes 給了就套情境（contextroute：選取的檔案格式不合的 recipe 拿掉），和 daemon 一樣。"""
    out = []
    for e in entries:
        fts = index.search(e.query, th.recall_k, th.prior)
        sem = semantic(e.query, th.recall_k) if semantic else None
        if recipes is not None:
            fts = drop_mismatched(fts, recipes, e.context) or []
            sem = drop_mismatched(sem, recipes, e.context)
        out.append(Recall(fts, sem))
    return out


def decide_as(mode: Mode, rc: Recall, th: Thresholds) -> Decision:
    return decide_fts(rc, th) if mode == "fts" else FUSIONS[mode](rc, th)


def evaluate(
    entries: list[EvalEntry],
    recalls: list[Recall],
    known: set[str],
    th: Thresholds,
    mode: Mode = "fts",
    verdicts: dict[str, Judged] | None = None,
    accept: Accept | None = None,
    use_rules: bool = False,
    is_lookup: Callable[[str], bool] | None = None,
) -> list[Row]:
    """use_rules：先套 daemon 的規則層直接路由（rules.py），和 daemon 一樣（#102；預設不套，基準才能和以前比）。"""
    rows = []
    for e, rc in zip(entries, recalls, strict=True):
        stage1 = decide_as(mode, rc, th)
        if is_lookup is not None:
            stage1 = demote_lookup_for_change(stage1, rc, th, e.query, is_lookup)
        verdict = (verdicts or {}).get(e.id)
        d = resolve(stage1, verdict)
        if use_rules and (hit := rules.match(e.query)) is not None and hit.recipe in known:
            d = Direct(hit.recipe)
        answers = answers_of(e, known, accept)
        pool = pool_for(mode, rc, th)
        rows.append(Row(e, group_of(e, known), answers, rc, pool, stage1, verdict, d, classify(answers, d)))
    return rows


@dataclass(frozen=True)
class GridPoint:
    mode: Mode
    th: Thresholds
    cost: int
    counts: Counter

    def key(self) -> tuple:
        # 代價相同時：Direct 錯誤少的優先，其次 Direct 正確多的，最後門檻寬鬆（t_min 低）的。
        loose = self.th.t_min if self.mode == "fts" else self.th.c_min
        return (self.cost, self.counts[Outcome.DIRECT_WRONG], -self.counts[Outcome.DIRECT_CORRECT], loose)


T_ABS = (15.0, 20.0, 24.0, 27.0, 30.0, 35.0, 40.0, 50.0)
RATIOS = (1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 2.0, 2.5)
T_MIN = (0.0, 5.0, 8.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0, 25.0, 30.0)
IMPORTED_PRIOR = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)
COS = tuple(round(0.50 + 0.025 * i, 3) for i in range(19))  # 0.50 … 0.95
MARGIN = (0.0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.07, 0.1, 0.15)
BOOST = (0.0, 0.025, 0.05, 0.075, 0.1)
RESCUE_FLOOR = (0.0, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8)
FUSED_T_MIN = (18.0, 22.0, 25.0, 30.0, 35.0, 40.0)


def _point(
    mode: Mode, entries: list[EvalEntry], recalls: list[Recall], known: set[str], th: Thresholds,
    verdicts: dict[str, Judged] | None, accept: Accept | None,
) -> GridPoint:
    rows = evaluate(entries, recalls, known, th, mode, verdicts, accept)
    return GridPoint(mode, th, sum(r.cost for r in rows), Counter(r.outcome for r in rows))


def _candidates(mode: Mode, base: Thresholds) -> list[Thresholds]:
    match mode:
        case "fts":
            return [
                replace(base, t_abs=a, ratio=r, t_min=m)
                for a, r, m in itertools.product(T_ABS, RATIOS, T_MIN)
                if m <= a
            ]
        case "semantic":
            return [
                replace(base, c_abs=a, c_margin=g, c_min=m)
                for a, g, m in itertools.product(COS, MARGIN, COS)
                if m <= a
            ]
        case "rrf":
            return [
                replace(base, c_abs=a, c_min=m, fused_t_min=t)
                for a, m, t in itertools.product(COS, COS, FUSED_T_MIN)
                if m <= a
            ]
        case "hybrid":
            floors = RESCUE_FLOOR if base.rescue != "off" else (0.0,)
            return [
                replace(base, c_abs=a, c_margin=g, c_min=m, agree_boost=b, fused_t_min=t, rescue_c_floor=f)
                for a, g, m, b, t, f in itertools.product(COS, MARGIN, COS, BOOST, FUSED_T_MIN, floors)
                if m <= a
            ]


def grid(
    mode: Mode,
    entries: list[EvalEntry],
    index: RecipeIndex,
    known: set[str],
    base: Thresholds,
    semantic: SemanticSearch | None = None,
    verdicts: dict[str, Judged] | None = None,
    accept: Accept | None = None,
) -> list[GridPoint]:
    """fts 另外掃 imported 的 trust 倍數（要重新排 FTS）；其餘模式用同一份召回結果掃 cosine 門檻。
    有 verdicts 時不掃 trust 倍數：模型的判斷是用預設倍數的候選問的。"""
    priors = IMPORTED_PRIOR if mode == "fts" and verdicts is None else (base.prior.imported,)
    points = []
    for imp in priors:
        b = replace(base, prior=TrustPrior(imported=imp, draft=imp))
        recalls = rank_all(entries, index, b, None if mode == "fts" else semantic)
        points.extend(_point(mode, entries, recalls, known, th, verdicts, accept) for th in _candidates(mode, b))
    return sorted(points, key=GridPoint.key)


def _rescue(th: Thresholds) -> str:
    return "" if th.rescue == "off" else f" rescue={th.rescue}≥{th.rescue_c_floor:g}"


def _th(th: Thresholds, mode: Mode = "fts") -> str:
    match mode:
        case "fts":
            return f"T_abs={th.t_abs:g} R={th.ratio:g} T_min={th.t_min:g} imported×{th.prior.imported:g}"
        case "semantic":
            return f"C_abs={th.c_abs:g} margin={th.c_margin:g} C_min={th.c_min:g}"
        case "rrf":
            return f"C_abs={th.c_abs:g} C_min={th.c_min:g} T_min={th.fused_t_min:g}（RRF k={th.rrf_k}）"
        case "hybrid":
            return (
                f"C_abs={th.c_abs:g} margin={th.c_margin:g} C_min={th.c_min:g} boost={th.agree_boost:g} "
                f"T_min={th.fused_t_min:g}{_rescue(th)}（FTS Direct 用 T_abs={th.t_abs:g} R={th.ratio:g}）"
            )


def _top(r: Ranked | None, n: int = 3, fmt: str = ".1f") -> str:
    if r is None:
        return "（語意路不通）"
    return ", ".join(f"{rid} {s:{fmt}}" for rid, s in r[:n]) or "（沒有任何匹配）"


def _decision(d: Decision) -> str:
    match d:
        case Direct(recipe_id=rid):
            return f"Direct {rid}"
        case Clarify(candidates=c):
            return f"Clarify [{', '.join(c)}]"
        case NoMatch():
            return "NoMatch"


def _verdict(v: Judged | None) -> str:
    match v:
        case None:
            return ""
        case JudgeFailure(reason=reason):
            return f"判斷失敗：{reason}"
        case Verdict(choice=choice, slots=slots):
            extra = f" slots={dict(slots)}" if slots else ""
            return f"判斷 {choice or 'none'}{extra}（{v.latency_ms:.0f} ms）"


def render(rows: list[Row], th: Thresholds, verbose: bool = True, mode: Mode = "fts", label: str = "") -> list[str]:
    out = [f"模式 {mode}{label}；門檻：{_th(th, mode)}", ""]
    labels = {"hit": "預期已有的 recipe", "none": "預期 none", "pending": "預期的 recipe 尚未寫"}
    for group in ("hit", "none", "pending"):
        rs = [r for r in rows if r.group == group]
        counts = Counter(r.outcome for r in rs)
        summary = "、".join(f"{o.value} {counts[o]}" for o in Outcome if counts[o])
        out.append(f"[{labels[group]}] n={len(rs)}：{summary or '（無）'}")
    negatives = [r for r in rows if r.group != "hit"]
    counts = Counter(r.outcome for r in negatives)
    out.append(
        f"[none ＋ 尚未寫，一起算] n={len(negatives)}："
        + "、".join(f"{o.value} {counts[o]}" for o in Outcome if counts[o])
    )
    accepted = [r for r in rows if r.group == "pending" and r.answers]
    if accepted:
        out.append(f"[第二種標記] {len(accepted)} 句「尚未寫」改成以已有的 recipe 為正解：" + "、".join(r.entry.id for r in accepted))
    out.append(f"總代價 {sum(r.cost for r in rows)}（Direct 錯誤 3、漏掉已有 recipe 2、Clarify 不含正解 2/1、Clarify 含正解 1）")
    if verbose:
        out.append("\n[逐句]")
        for r in rows:
            out.append(f"  {r.entry.id} {r.outcome.value:<14} {r.entry.query!r} 預期 {r.entry.expect}")
            if r.stage1 != r.decision or r.verdict is not None:
                out.append(f"      階段一 {_decision(r.stage1)}；{_verdict(r.verdict) or '沒有判斷'}")
            out.append(f"      → {_decision(r.decision)}")
            out.append(f"        FTS {_top(r.recall.fts)}")
            if r.recall.sem is not None:
                out.append(f"        語意 {_top(r.recall.sem, fmt='.3f')}")
    return out


def render_grid(points: list[GridPoint], n: int = 15) -> list[str]:
    mode = points[0].mode
    out = [f"[掃描 {mode}] 共 {len(points)} 組；依代價排序的前 {n} 組", ""]
    head = (Outcome.DIRECT_CORRECT, Outcome.DIRECT_WRONG, Outcome.CLARIFY_HIT, Outcome.CLARIFY_MISS, Outcome.NOMATCH_CORRECT, Outcome.NOMATCH_WRONG)
    out.append("  代價  " + "  ".join(o.value for o in head) + "  門檻")
    for p in points[:n]:
        out.append(f"  {p.cost:>4}  " + "  ".join(f"{p.counts[o]:>{len(o.value) + 1}}" for o in head) + f"  {_th(p.th, mode)}")
    best = points[0].cost
    out.append(f"\n  代價 = 最低點 {best} 的組合共 {sum(1 for p in points if p.cost == best)} 組")
    if mode == "fts":
        best_by_prior: dict[float, GridPoint] = {}
        for p in points:
            best_by_prior.setdefault(p.th.prior.imported, p)
        out.append("\n[每個 imported 倍數的最佳點]")
        for imp, p in sorted(best_by_prior.items(), reverse=True):
            out.append(f"  imported×{imp:g}：代價 {p.cost}  {_th(p.th)}")
    return out


def render_diff(base: list[Row], rows: list[Row], label: str, base_label: str = "FTS 基準") -> list[str]:
    """逐句列出和基準結果不同的句子；代價變化為負代表變好。"""
    out = [f"[{label} 與{base_label}不同的句子]"]
    changed = [(b, r) for b, r in zip(base, rows, strict=True) if _decision(b.decision) != _decision(r.decision)]
    for b, r in changed:
        delta = r.cost - b.cost
        out.append(
            f"  {r.entry.id} {delta:+d} {r.entry.query!r} 預期 {r.entry.expect}："
            f"{_decision(b.decision)}（{b.outcome.value}） → {_decision(r.decision)}（{r.outcome.value}）"
        )
    better = sum(1 for b, r in changed if r.cost < b.cost)
    worse = sum(1 for b, r in changed if r.cost > b.cost)
    out.append(f"  共 {len(changed)} 句不同：變好 {better}、變差 {worse}、代價相同 {len(changed) - better - worse}")
    return out


def _pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))]


def render_judge(rows: list[Row], fresh_ms: list[float]) -> list[str]:
    """假設每一句都交給模型（不看門檻）時，它選得對不對；以及延遲。"""
    out = ["[模型判斷，假設每一句都交給它]"]
    tally: Counter[str] = Counter()
    for r in rows:
        v = r.verdict
        if not isinstance(v, Verdict):
            tally["判斷失敗"] += 1
            continue
        in_pool = bool(r.answers & set(r.pool))
        if not r.answers:
            tally["應 none：判 none" if v.choice is None else "應 none：選了某份（錯）"] += 1
        elif v.choice in r.answers:
            tally["應命中：選對"] += 1
        elif not in_pool:
            tally["應命中但正解不在候選裡：" + ("判 none" if v.choice is None else "選了別的")] += 1
        else:
            tally["應命中：" + ("判 none（錯）" if v.choice is None else "選錯")] += 1
    for k, n in sorted(tally.items()):
        out.append(f"  {k}：{n}")
    verdicts = [r.verdict for r in rows if isinstance(r.verdict, Verdict)]
    lat = [v.latency_ms for v in verdicts]
    toks = [v.prompt_tokens for v in verdicts if v.prompt_tokens is not None]
    if lat:
        out.append(f"  延遲（每句第一次呼叫時量的，n={len(lat)}）：中位數 {_pct(lat, 0.5):.0f} ms、p90 {_pct(lat, 0.9):.0f} ms、最大 {max(lat):.0f} ms")
    if fresh_ms:
        out.append(f"  這次實際呼叫 {len(fresh_ms)} 次：中位數 {_pct(fresh_ms, 0.5):.0f} ms、p90 {_pct(fresh_ms, 0.9):.0f} ms")
    if toks:
        out.append(f"  prompt token：中位數 {_pct(toks, 0.5):.0f}、最大 {max(toks)}")
    return out


@dataclass(frozen=True)
class SlotCase:
    entry: EvalEntry
    recipe_id: str
    source: str  # 判斷時一起抽 | 只抽 slot
    missing: list[str]  # 會問使用者、但確定的抽取與情境都填不到的 slot
    raw: Mapping[str, object] | None
    accepted: Values
    dropped: dict[str, str]


Extract = Callable[[EvalEntry, RecipeBase], Judged]


def slot_cases(rows: list[Row], recipes: Mapping[str, RecipeBase], extract: Extract | None) -> list[SlotCase]:
    """最後是 Direct 的句子：模型選的就看它一起抽的 slot；階段一 Direct 的，有該問的 slot 沒填到才另外問（extract）。"""
    out = []
    for r in rows:
        if not isinstance(r.decision, Direct):
            continue
        recipe = recipes[r.decision.recipe_id]
        ctx = r.entry.context or {}
        filled = apply_defaults(recipe.slots, prefill(recipe.slots, {}, r.entry.query, ctx)[0])
        missing = [n for n in asked_slots(recipe) if n not in filled]
        if isinstance(r.stage1, Clarify) and isinstance(r.verdict, Verdict):
            source, verdict = "判斷時一起抽", r.verdict
        elif missing and extract is not None:
            source, verdict = "只抽 slot", extract(r.entry, recipe)
        else:
            continue
        raw = dict(verdict.slots) if isinstance(verdict, Verdict) else None
        accepted, dropped = accept(recipe.slots, raw or {}, base_dir(ctx), user_words(r.entry.query, ctx))
        out.append(SlotCase(r.entry, recipe.id, source, missing, raw, accepted, dropped))
    return out


def render_slots(cases: list[SlotCase]) -> list[str]:
    out = ["[slot 抽取]"]
    for c in cases:
        still = [n for n in c.missing if n not in c.accepted]
        out.append(f"  {c.entry.id} {c.entry.query!r} → {c.recipe_id}（{c.source}）")
        out.append(f"      模型 {c.raw if c.raw is not None else '（失敗）'}；檢查後採用 {c.accepted}"
                   + (f"；丟掉 {c.dropped}" if c.dropped else ""))
        out.append(f"      本來會問 {c.missing or '（無）'}；仍要問 {still or '（無）'}；標記的 slots {c.entry.slots or '（無）'}")
    if len(out) == 1:
        out.append("  （沒有需要的句子）")
    return out


def lookup_only(recipes: Mapping[str, RecipeBase]) -> Callable[[str], bool]:
    """只會查看的 recipe：command、read、沒有必填的參數（#207，router.demote_lookup_for_change）。"""
    def check(rid: str) -> bool:
        r = recipes.get(rid)
        return (r is not None and r.kind == "command" and getattr(r, "risk", None) is not None and r.risk.level == "read"
                and not any(slot.required for slot in r.slots.values()))
    return check
