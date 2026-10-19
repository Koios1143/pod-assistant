"""`pod-dev eval route`：在 eval/router.jsonl 上量 router 的判斷，並掃門檻。

每句的結果分成六類；「預期的 recipe 尚未寫」與 none 一樣，正確答案都是 NoMatch。
四種模式：fts（只用關鍵字路，語意路不通時 daemon 的行為）與 router.FUSIONS 的三種組合。
"""

import itertools
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum
from typing import Literal

from .evalset import EvalEntry
from .index import RecipeIndex, TrustPrior
from .router import FUSIONS, Clarify, Decision, Direct, NoMatch, Ranked, Recall, Thresholds, decide_fts

Mode = Literal["fts", "semantic", "rrf", "hybrid"]
MODES: tuple[Mode, ...] = ("fts", "semantic", "rrf", "hybrid")
SemanticSearch = Callable[[str, int], Ranked | None]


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
    recall: Recall
    decision: Decision
    outcome: Outcome

    @property
    def cost(self) -> int:
        return COST[("hit" if self.group == "hit" else "none", self.outcome)]


def classify(expect_known: bool, expect: str, decision: Decision) -> Outcome:
    match decision:
        case Direct(recipe_id=rid):
            return Outcome.DIRECT_CORRECT if expect_known and rid == expect else Outcome.DIRECT_WRONG
        case Clarify(candidates=cands):
            return Outcome.CLARIFY_HIT if expect_known and expect in cands else Outcome.CLARIFY_MISS
        case NoMatch():
            return Outcome.NOMATCH_WRONG if expect_known else Outcome.NOMATCH_CORRECT


def group_of(entry: EvalEntry, known: set[str]) -> str:
    if entry.expect in known:
        return "hit"
    return "none" if entry.expect == "none" else "pending"


def rank_all(
    entries: list[EvalEntry], index: RecipeIndex, th: Thresholds, semantic: SemanticSearch | None = None
) -> list[Recall]:
    return [
        Recall(index.search(e.query, th.recall_k, th.prior), semantic(e.query, th.recall_k) if semantic else None)
        for e in entries
    ]


def decide_as(mode: Mode, rc: Recall, th: Thresholds) -> Decision:
    return decide_fts(rc, th) if mode == "fts" else FUSIONS[mode](rc, th)


def evaluate(entries: list[EvalEntry], recalls: list[Recall], known: set[str], th: Thresholds, mode: Mode = "fts") -> list[Row]:
    rows = []
    for e, rc in zip(entries, recalls, strict=True):
        d = decide_as(mode, rc, th)
        g = group_of(e, known)
        rows.append(Row(e, g, rc, d, classify(g == "hit", e.expect, d)))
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
FUSED_T_MIN = (18.0, 22.0, 25.0, 30.0, 35.0, 40.0)


def _point(mode: Mode, entries: list[EvalEntry], recalls: list[Recall], known: set[str], th: Thresholds) -> GridPoint:
    rows = evaluate(entries, recalls, known, th, mode)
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
            return [
                replace(base, c_abs=a, c_margin=g, c_min=m, agree_boost=b, fused_t_min=t)
                for a, g, m, b, t in itertools.product(COS, MARGIN, COS, BOOST, FUSED_T_MIN)
                if m <= a
            ]


def grid(
    mode: Mode,
    entries: list[EvalEntry],
    index: RecipeIndex,
    known: set[str],
    base: Thresholds,
    semantic: SemanticSearch | None = None,
) -> list[GridPoint]:
    """fts 另外掃 imported 的 trust 倍數（要重新排 FTS）；其餘模式用同一份召回結果掃 cosine 門檻。"""
    priors = IMPORTED_PRIOR if mode == "fts" else (base.prior.imported,)
    points = []
    for imp in priors:
        b = replace(base, prior=TrustPrior(imported=imp, draft=imp))
        recalls = rank_all(entries, index, b, None if mode == "fts" else semantic)
        points.extend(_point(mode, entries, recalls, known, th) for th in _candidates(mode, b))
    return sorted(points, key=GridPoint.key)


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
                f"T_min={th.fused_t_min:g}（FTS Direct 用 T_abs={th.t_abs:g} R={th.ratio:g}）"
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


def render(rows: list[Row], th: Thresholds, verbose: bool = True, mode: Mode = "fts") -> list[str]:
    out = [f"模式 {mode}；門檻：{_th(th, mode)}", ""]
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
    out.append(f"總代價 {sum(r.cost for r in rows)}（Direct 錯誤 3、漏掉已有 recipe 2、Clarify 不含正解 2/1、Clarify 含正解 1）")
    if verbose:
        out.append("\n[逐句]")
        for r in rows:
            out.append(f"  {r.entry.id} {r.outcome.value:<14} {r.entry.query!r} 預期 {r.entry.expect}")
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


def render_diff(base: list[Row], rows: list[Row], label: str) -> list[str]:
    """逐句列出和基準（只用 FTS）結果不同的句子；代價變化為負代表變好。"""
    out = [f"[{label} 與 FTS 基準不同的句子]"]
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
