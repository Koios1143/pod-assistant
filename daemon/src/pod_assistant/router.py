"""Router 階段二的不用 LLM 版本：只看召回分數決定 Direct／Clarify／NoMatch（§12）。

Clarify 是規則沒有把握的那一段：brain 把它交給 4B Instruct（`judge.py`）從候選中選一個或判定 none；
模型不通時才把前幾名列給使用者選。這個檔案只做規則，保持純函式。

兩路召回：FTS（bm25 取負，沒有上限、隨語料大小改變）與 embedding（cosine，-1 到 1）。
語意路不通時（llama-swap 沒開）只用 FTS 的規則。其餘三種組合方式都留著，給 `pod-dev eval route` 比較；
`Thresholds.fusion` 決定 daemon 用哪一種。
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from .index import TrustPrior

Ranked = list[tuple[str, float]]
Fusion = Literal["semantic", "rrf", "hybrid"]
Rescue = Literal["off", "top1", "top2"]


@dataclass(frozen=True)
class Recall:
    fts: Ranked
    sem: Ranked | None = None


@dataclass(frozen=True)
class Thresholds:
    """門檻都由 `pod-dev eval route --grid` 掃出來（見 schema/recipe.md §12）；換語料或換模型後要重掃。

    t_abs／ratio／t_min 是 bm25 的尺度（只用 FTS 時），2026-10-19 在 8225 份 recipe 上掃的。
    c_abs／c_margin／c_min／agree_boost 是 cosine 的尺度；fused_t_min 是有語意路時 FTS 的 NoMatch 門檻。
    這組是 2026-10-19 在 8841 份 recipe、Qwen3-Embedding-0.6B Q8_0 上掃的。
    """

    t_abs: float = 30.0
    ratio: float = 2.0
    t_min: float = 22.0
    fusion: Fusion = "hybrid"
    c_abs: float = 0.825
    c_margin: float = 0.1
    c_min: float = 0.8
    agree_boost: float = 0.05
    fused_t_min: float = 27.0  # 2026-12-08 #204：28.5 → 27（✋ 17，使用者授權自行調整）。r006 一直貼著 28.5，加 recipe 就掉下去；#32 量過 27–30 代價相同
    rescue: Rescue = "off"
    rescue_c_floor: float = 0.0
    rrf_k: int = 60
    clarify_k: int = 3
    judge_k: int = 3
    recall_k: int = 10
    prior: TrustPrior = TrustPrior()


@dataclass(frozen=True)
class Direct:
    recipe_id: str


@dataclass(frozen=True)
class Clarify:
    """candidates 是列給使用者選的前 clarify_k 名；pool 是交給小模型判斷的前 judge_k 名（同一個排序）。"""

    candidates: tuple[str, ...]
    pool: tuple[str, ...] = field(default=(), compare=False)


@dataclass(frozen=True)
class NoMatch:
    pass


Decision = Direct | Clarify | NoMatch


def _top_two(ranked: Ranked) -> tuple[float, float]:
    return ranked[0][1], ranked[1][1] if len(ranked) > 1 else 0.0


def _ids(ranked: Ranked, n: int) -> tuple[str, ...]:
    return tuple(rid for rid, _ in ranked[:n])


def _clarify(ranked: Ranked, th: Thresholds) -> Clarify:
    return Clarify(_ids(ranked, th.clarify_k), _ids(ranked, th.judge_k))


def rrf(lists: list[Ranked], k: int) -> Ranked:
    """reciprocal rank fusion：每一路第 r 名得 1/(k+r)，加總後排序。分數只代表名次，沒有絕對的信心。"""
    scores: dict[str, float] = {}
    for ranked in lists:
        for r, (rid, _) in enumerate(ranked, start=1):
            scores[rid] = scores.get(rid, 0.0) + 1.0 / (k + r)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


def decide_fts(rc: Recall, th: Thresholds) -> Decision:
    ranked = rc.fts
    if not ranked or ranked[0][1] < th.t_min:
        return NoMatch()
    top, second = _top_two(ranked)
    if top >= th.t_abs and (second <= 0 or top / second >= th.ratio):
        return Direct(ranked[0][0])
    return _clarify(ranked, th)


def decide_semantic(rc: Recall, th: Thresholds) -> Decision:
    """只看 cosine：第一名夠高且領先第二名夠多 → Direct；第一名低於 c_min → NoMatch。"""
    ranked = rc.sem or []
    if not ranked or ranked[0][1] < th.c_min:
        return NoMatch()
    top, second = _top_two(ranked)
    if top >= th.c_abs and top - second >= th.c_margin:
        return Direct(ranked[0][0])
    return _clarify(ranked, th)


def decide_rrf(rc: Recall, th: Thresholds) -> Decision:
    """候選依 RRF 排序。RRF 分數沒有絕對意義，所以：兩路的第一名是同一份、且 cosine ≥ c_abs → Direct；
    兩路都弱（cosine < c_min 且 bm25 < fused_t_min）→ NoMatch。"""
    sem = rc.sem or []
    fused = rrf([rc.fts, sem], th.rrf_k)
    if not fused:
        return NoMatch()
    cos = sem[0][1] if sem else 0.0
    bm25 = rc.fts[0][1] if rc.fts else 0.0
    if cos < th.c_min and bm25 < th.fused_t_min:
        return NoMatch()
    if sem and rc.fts and sem[0][0] == rc.fts[0][0] == fused[0][0] and cos >= th.c_abs:
        return Direct(fused[0][0])
    return _clarify(fused, th)


def _rescued(fts: Ranked, sem: Ranked, th: Thresholds) -> bool:
    if th.rescue == "off" or not fts or not sem or sem[0][1] < th.rescue_c_floor:
        return False
    n = 1 if th.rescue == "top1" else 2
    return bool(set(_ids(fts, n)) & set(_ids(sem, n)))


def decide_hybrid(rc: Recall, th: Thresholds) -> Decision:
    """兩路各自可以 Direct，兩路都弱才 NoMatch，其餘 Clarify（候選依 RRF 排序）。

    - 語意 Direct：cosine 第一名 ≥ c_abs 且領先第二名 ≥ c_margin
    - FTS Direct：原本的 t_abs／ratio 規則
    - NoMatch：cosine 第一名 < c_min 且 bm25 第一名 < fused_t_min
    - 兩路第一名是同一份 recipe 時，c_abs 與 c_min 各降 agree_boost（FTS 當佐證）
    - rescue：兩路互相佐證（top1＝第一名相同；top2＝各自前二名有交集）且 cosine 第一名 ≥ rescue_c_floor 時，
      不套用 NoMatch，交給判斷（Clarify）
    """
    sem = rc.sem or []
    if not sem:
        return decide_fts(rc, th)
    agree = bool(rc.fts) and rc.fts[0][0] == sem[0][0]
    boost = th.agree_boost if agree else 0.0
    top, second = _top_two(sem)
    if top >= th.c_abs - boost and top - second >= th.c_margin:
        return Direct(sem[0][0])
    bm25 = rc.fts[0][1] if rc.fts else 0.0
    if top < th.c_min - boost and bm25 < th.fused_t_min and not _rescued(rc.fts, sem, th):
        return NoMatch()
    if rc.fts:
        b_top, b_second = _top_two(rc.fts)
        if b_top >= th.t_abs and (b_second <= 0 or b_top / b_second >= th.ratio):
            return Direct(rc.fts[0][0])
    return _clarify(rrf([rc.fts, sem], th.rrf_k), th)


FUSIONS: dict[Fusion, Callable[[Recall, Thresholds], Decision]] = {
    "semantic": decide_semantic,
    "rrf": decide_rrf,
    "hybrid": decide_hybrid,
}


def decide(rc: Recall, th: Thresholds) -> Decision:
    if rc.sem is None:
        return decide_fts(rc, th)
    return FUSIONS[th.fusion](rc, th)


# 「把 git 使用者名稱改成 pod」：階段一直接採用了唯讀、沒有參數的 dev/git-identity（#207：加了幾份 pod/ 的 recipe，第二名的分數一降，
# FTS 比值剛好過 2 倍）。句子明說要改成什麼，就不能直接採用只會查看的 recipe：降級成 Clarify，交給判斷。
CHANGE_VERB = re.compile(r"改成|改為|設成|設為|換成|調成|改到|設定成")


def demote_lookup_for_change(decision: Decision, rc: Recall, th: Thresholds, query: str, is_lookup: Callable[[str], bool]) -> Decision:
    if not isinstance(decision, Direct) or not CHANGE_VERB.search(query) or not is_lookup(decision.recipe_id):
        return decision
    ranked = rrf([r for r in (rc.fts, rc.sem) if r], th.rrf_k)
    return _clarify(ranked, th) if ranked else decision
