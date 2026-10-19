"""`pod-dev eval route`：在 eval/router.jsonl 上量 router.decide 的結果，並掃門檻與 trust 倍數。

每句的結果分成六類；「預期的 recipe 尚未寫」與 none 一樣，正確答案都是 NoMatch。
"""

import itertools
from collections import Counter
from dataclasses import dataclass, replace
from enum import Enum

from .evalset import EvalEntry
from .index import RecipeIndex, TrustPrior
from .router import Clarify, Decision, Direct, NoMatch, Ranked, Thresholds, decide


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
    ranked: Ranked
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


def rank_all(entries: list[EvalEntry], index: RecipeIndex, th: Thresholds) -> list[Ranked]:
    return [index.search(e.query, th.recall_k, th.prior) for e in entries]


def evaluate(entries: list[EvalEntry], ranked: list[Ranked], known: set[str], th: Thresholds) -> list[Row]:
    rows = []
    for e, r in zip(entries, ranked, strict=True):
        d = decide(r, th)
        g = group_of(e, known)
        rows.append(Row(e, g, r, d, classify(g == "hit", e.expect, d)))
    return rows


@dataclass(frozen=True)
class GridPoint:
    th: Thresholds
    cost: int
    counts: Counter

    def key(self) -> tuple:
        # 代價相同時：Direct 錯誤少的優先，其次 Direct 正確多的，最後門檻寬鬆（t_min 低）的。
        return (self.cost, self.counts[Outcome.DIRECT_WRONG], -self.counts[Outcome.DIRECT_CORRECT], self.th.t_min)


T_ABS = (15.0, 20.0, 24.0, 27.0, 30.0, 35.0, 40.0, 50.0)
RATIOS = (1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 2.0, 2.5)
T_MIN = (0.0, 5.0, 8.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0, 25.0, 30.0)
IMPORTED_PRIOR = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)


def grid(entries: list[EvalEntry], index: RecipeIndex, known: set[str], base: Thresholds) -> list[GridPoint]:
    points = []
    for imp in IMPORTED_PRIOR:
        prior = TrustPrior(imported=imp, draft=imp)
        ranked = rank_all(entries, index, replace(base, prior=prior))
        for t_abs, ratio, t_min in itertools.product(T_ABS, RATIOS, T_MIN):
            if t_min > t_abs:
                continue
            th = replace(base, t_abs=t_abs, ratio=ratio, t_min=t_min, prior=prior)
            rows = evaluate(entries, ranked, known, th)
            points.append(GridPoint(th, sum(r.cost for r in rows), Counter(r.outcome for r in rows)))
    return sorted(points, key=GridPoint.key)


def _th(th: Thresholds) -> str:
    return f"T_abs={th.t_abs:g} R={th.ratio:g} T_min={th.t_min:g} imported×{th.prior.imported:g}"


def _top(r: Ranked, n: int = 3) -> str:
    return ", ".join(f"{rid} {s:.1f}" for rid, s in r[:n]) or "（沒有任何匹配）"


def _decision(d: Decision) -> str:
    match d:
        case Direct(recipe_id=rid):
            return f"Direct {rid}"
        case Clarify(candidates=c):
            return f"Clarify [{', '.join(c)}]"
        case NoMatch():
            return "NoMatch"


def render(rows: list[Row], th: Thresholds, verbose: bool = True) -> list[str]:
    out = [f"門檻：{_th(th)}", ""]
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
            out.append(f"      → {_decision(r.decision)}；前三名 {_top(r.ranked)}")
    return out


def render_grid(points: list[GridPoint], n: int = 15) -> list[str]:
    out = [f"[掃描] 共 {len(points)} 組；依代價排序的前 {n} 組", ""]
    head = (Outcome.DIRECT_CORRECT, Outcome.DIRECT_WRONG, Outcome.CLARIFY_HIT, Outcome.CLARIFY_MISS, Outcome.NOMATCH_CORRECT, Outcome.NOMATCH_WRONG)
    out.append("  代價  " + "  ".join(o.value for o in head) + "  門檻")
    for p in points[:n]:
        out.append(f"  {p.cost:>4}  " + "  ".join(f"{p.counts[o]:>{len(o.value) + 1}}" for o in head) + f"  {_th(p.th)}")
    best_by_prior: dict[float, GridPoint] = {}
    for p in points:
        best_by_prior.setdefault(p.th.prior.imported, p)
    out.append("\n[每個 imported 倍數的最佳點]")
    for imp, p in sorted(best_by_prior.items(), reverse=True):
        out.append(f"  imported×{imp:g}：代價 {p.cost}  {_th(p.th)}")
    return out
