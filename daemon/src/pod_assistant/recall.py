"""階段一關鍵字路的評估：用 eval/router.jsonl 量 recall 與「沒有 recipe」時的分數分佈。"""

import statistics
from dataclasses import dataclass, field

from .evalset import EvalEntry
from .index import RecipeIndex
from .recipe import RecipeBase


@dataclass(frozen=True)
class Query:
    entry: EvalEntry
    ranked: list[tuple[str, float]]

    @property
    def top1(self) -> float:
        return self.ranked[0][1] if self.ranked else 0.0

    def rank_of(self, recipe_id: str) -> int | None:
        for i, (rid, _) in enumerate(self.ranked, start=1):
            if rid == recipe_id:
                return i
        return None


@dataclass
class RecallResult:
    k: int
    corpus_size: int
    hits: list[Query] = field(default_factory=list)
    none: list[Query] = field(default_factory=list)
    pending: list[Query] = field(default_factory=list)
    verbatim: set[str] = field(default_factory=set)

    def recall_at(self, n: int, queries: list[Query] | None = None) -> float:
        qs = self.hits if queries is None else queries
        ok = sum(1 for q in qs if (r := q.rank_of(q.entry.expect)) is not None and r <= n)
        return ok / len(qs) if qs else float("nan")

    def mrr(self, queries: list[Query] | None = None) -> float:
        qs = self.hits if queries is None else queries
        total = sum(1 / r for q in qs if (r := q.rank_of(q.entry.expect)) is not None)
        return total / len(qs) if qs else float("nan")

    def is_verbatim(self, q: Query) -> bool:
        return q.entry.query in self.verbatim

    def negatives(self) -> list[Query]:
        return self.none + self.pending

    def confident_wrong(self, threshold: float) -> list[Query]:
        return [q for q in self.negatives() if q.top1 >= threshold]


def auc(positives: list[float], negatives: list[float]) -> float:
    """隨機抽一個命中句與一個負例，命中句 top-1 分數較高的機率（平手算一半）。"""
    if not positives or not negatives:
        return float("nan")
    wins = sum((p > n) + 0.5 * (p == n) for p in positives for n in negatives)
    return wins / (len(positives) * len(negatives))


def evaluate(
    entries: list[EvalEntry], recipes: list[RecipeBase], index: RecipeIndex, k: int
) -> RecallResult:
    known = {r.id for r in recipes}
    result = RecallResult(
        k=k,
        corpus_size=len(known),
        verbatim={ex for r in recipes for ex in r.match.examples},
    )
    for e in entries:
        q = Query(e, index.search(e.query, max(k, 3)))
        if e.expect in known:
            result.hits.append(q)
        elif e.expect == "none":
            result.none.append(q)
        else:
            result.pending.append(q)
    return result


def _dist(values: list[float]) -> str:
    if not values:
        return "n=0"
    return (
        f"n={len(values)} min={min(values):.2f} median={statistics.median(values):.2f} "
        f"max={max(values):.2f}"
    )


def _top3(q: Query) -> str:
    return ", ".join(f"{rid} {s:.2f}" for rid, s in q.ranked[:3]) or "(沒有任何匹配)"


def render(result: RecallResult, tokenizer: str) -> list[str]:
    k = result.k
    out = [f"== tokenizer: {tokenizer} =="]
    out.append(f"語料 {result.corpus_size} 份 recipe；context 欄位尚未使用（情境路之後才做）")

    fresh = [q for q in result.hits if not result.is_verbatim(q)]
    leaked = [q for q in result.hits if result.is_verbatim(q)]
    out.append(f"\n[預期命中已有 recipe] n={len(result.hits)}")
    out.append(f"  recall@1 {result.recall_at(1):.2f}  recall@{k} {result.recall_at(k):.2f}  MRR {result.mrr():.2f}")
    out.append(
        f"  其中句子逐字出現在該 recipe 的 examples（等於查自己）：{len(leaked)} 句；"
        f"其餘 {len(fresh)} 句 recall@1 {result.recall_at(1, fresh):.2f}"
        f"、recall@{k} {result.recall_at(k, fresh):.2f}、MRR {result.mrr(fresh):.2f}"
    )
    out.append(f"  top-1 分數 {_dist([q.top1 for q in result.hits])}")

    out.append(f"\n[預期 none] {_dist([q.top1 for q in result.none])}")
    out.append(f"[預期的 recipe 尚未寫] {_dist([q.top1 for q in result.pending])}")
    for label, qs in (("none", result.none), ("尚未寫", result.pending)):
        out.append(f"  {label}：沒有任何匹配 {sum(1 for q in qs if not q.ranked)}/{len(qs)}")

    hit_scores = [q.top1 for q in result.hits]
    negs = result.negatives()
    neg_scores = [q.top1 for q in negs]
    out.append(
        f"\n[top-1 分數的可分性] AUC 全部命中句 vs 負例 {auc(hit_scores, neg_scores):.2f}"
        f"、只看非逐字句 {auc([q.top1 for q in fresh], neg_scores):.2f}"
        f"（0.5 = 分不開，1.0 = 完全分開；{len(hit_scores)} 對 {len(neg_scores)} 句，只是方向參考）"
    )
    if hit_scores and negs:
        out.append("\n[門檻能不能分開「有 recipe」與「沒有」] 負例 top-1 分數不低於下列門檻的句數")
        for name, thr in (("命中句 top-1 最小值", min(hit_scores)), ("命中句 top-1 中位數", statistics.median(hit_scores))):
            wrong = result.confident_wrong(thr)
            out.append(f"  門檻 = {name} {thr:.2f}：{len(wrong)}/{len(negs)} 句（沒有 recipe 卻 top-1 分數過門檻）")

    out.append("\n[失敗的命中句]（預期 vs 前三名）")
    failed = [q for q in result.hits if q.rank_of(q.entry.expect) != 1]
    for q in failed:
        out.append(f"  {q.entry.id} {q.entry.query!r} 預期 {q.entry.expect} 得 {_top3(q)}")
    if not failed:
        out.append("  （無）")

    out.append("\n[負例的 top-1，由高到低，前 10]")
    for q in sorted(negs, key=lambda q: -q.top1)[:10]:
        tag = "none" if q in result.none else f"預期 {q.entry.expect}"
        out.append(f"  {q.entry.id} {q.entry.query!r} ({tag}) 得 {_top3(q)}")
    return out
