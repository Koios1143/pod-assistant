"""Router 階段二的不用 LLM 版本：只看召回分數決定 Direct／Clarify／NoMatch（§12）。

Clarify 是小模型判斷的替身：本來該由 4B Instruct 從候選中選一個或判定 none，
現在改成把前幾名列給使用者選。LLM 裝好後，Clarify 的範圍就是該交給它的那一段。
"""

from dataclasses import dataclass

from .index import TrustPrior

Ranked = list[tuple[str, float]]


@dataclass(frozen=True)
class Thresholds:
    """分數是 bm25 取負（再乘 trust 倍數），會隨語料大小改變；換語料後要重跑 `pod-dev eval route --grid`。

    預設值是 2026-10-19 在 8225 份 recipe、60 句評估資料上掃出來的代價最低點（見 schema/recipe.md §12）。
    """

    t_abs: float = 30.0
    ratio: float = 2.0
    t_min: float = 22.0
    clarify_k: int = 3
    recall_k: int = 5
    prior: TrustPrior = TrustPrior()


@dataclass(frozen=True)
class Direct:
    recipe_id: str


@dataclass(frozen=True)
class Clarify:
    candidates: tuple[str, ...]


@dataclass(frozen=True)
class NoMatch:
    pass


Decision = Direct | Clarify | NoMatch


def decide(ranked: Ranked, th: Thresholds) -> Decision:
    if not ranked or ranked[0][1] < th.t_min:
        return NoMatch()
    top = ranked[0][1]
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    if top >= th.t_abs and (second <= 0 or top / second >= th.ratio):
        return Direct(ranked[0][0])
    return Clarify(tuple(rid for rid, _ in ranked[: th.clarify_k]))
