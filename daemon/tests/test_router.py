from dataclasses import replace

from pod_assistant.router import Clarify, Direct, NoMatch, Recall, Thresholds, decide, rrf

TH = Thresholds(t_abs=30, ratio=2, t_min=20, clarify_k=3, c_abs=0.7, c_margin=0.05, c_min=0.5, agree_boost=0.05, fused_t_min=20)


def fts(ranked):
    return decide(Recall(ranked), TH)


def test_fts_direct_needs_both_absolute_score_and_lead():
    assert fts([("a", 40), ("b", 19)]) == Direct("a")
    assert fts([("a", 40)]) == Direct("a")
    assert fts([("a", 40), ("b", 21), ("c", 5), ("d", 1)]) == Clarify(("a", "b", "c"))
    assert fts([("a", 29), ("b", 1)]) == Clarify(("a", "b"))


def test_fts_below_minimum_or_empty_is_no_match():
    assert fts([("a", 19.9), ("b", 1)]) == NoMatch()
    assert fts([]) == NoMatch()


def test_without_the_semantic_leg_every_fusion_uses_the_fts_rule():
    for fusion in ("semantic", "rrf", "hybrid"):
        assert decide(Recall([("a", 40), ("b", 19)], None), replace(TH, fusion=fusion)) == Direct("a")


def test_rrf_orders_by_summed_reciprocal_ranks():
    fused = rrf([[("a", 9), ("b", 8)], [("b", 0.9), ("c", 0.8)]], k=60)
    assert [rid for rid, _ in fused] == ["b", "a", "c"]


def test_semantic_decides_on_cosine_and_margin_alone():
    th = replace(TH, fusion="semantic")
    assert decide(Recall([], [("a", 0.80), ("b", 0.70)]), th) == Direct("a")
    assert decide(Recall([("z", 99)], [("a", 0.80), ("b", 0.78)]), th) == Clarify(("a", "b"))
    assert decide(Recall([("z", 99)], [("a", 0.45)]), th) == NoMatch()


def test_hybrid_lowers_both_cosine_thresholds_when_fts_agrees():
    th = replace(TH, fusion="hybrid")
    sem = [("a", 0.66), ("b", 0.55)]
    assert decide(Recall([("a", 10)], sem), th) == Direct("a")
    assert decide(Recall([("x", 10)], sem), th) == Clarify(("a", "x", "b"))
    assert decide(Recall([("a", 10)], [("a", 0.47)]), th) == Clarify(("a",))
    assert decide(Recall([("x", 10)], [("a", 0.47)]), th) == NoMatch()


def test_hybrid_lets_either_leg_go_direct_and_rejects_only_when_both_are_weak():
    th = replace(TH, fusion="hybrid")
    assert decide(Recall([("x", 40), ("y", 5)], [("a", 0.60), ("b", 0.58)]), th) == Direct("x")
    assert decide(Recall([("x", 25), ("y", 20)], [("a", 0.60), ("b", 0.58)]), th) == Clarify(("a", "x", "b"))
    assert decide(Recall([("x", 19)], [("a", 0.45)]), th) == NoMatch()


def test_rrf_needs_both_legs_on_the_same_top_and_rejects_only_when_both_are_weak():
    th = replace(TH, fusion="rrf")
    assert decide(Recall([("a", 25), ("b", 5)], [("a", 0.75), ("b", 0.7)]), th) == Direct("a")
    assert decide(Recall([("b", 25)], [("a", 0.75)]), th) == Clarify(("a", "b"))
    assert decide(Recall([("b", 25)], [("a", 0.3)]), th) == Clarify(("a", "b"))
    assert decide(Recall([("b", 10)], [("a", 0.3)]), th) == NoMatch()


def test_hybrid_rescue_sends_mutually_confirmed_weak_hits_to_the_judge_instead_of_no_match():
    weak_agree = Recall([("a", 10), ("y", 5)], [("a", 0.40), ("b", 0.30)])
    top2_only = Recall([("x", 10), ("a", 9)], [("a", 0.40), ("y", 0.30)])
    no_overlap = Recall([("x", 10)], [("a", 0.40)])
    base = replace(TH, fusion="hybrid")
    assert [decide(r, base) for r in (weak_agree, top2_only, no_overlap)] == [NoMatch()] * 3

    top1 = replace(base, rescue="top1")
    assert decide(weak_agree, top1) == Clarify(("a", "b", "y"))
    assert decide(top2_only, top1) == NoMatch()

    top2 = replace(base, rescue="top2")
    assert decide(weak_agree, top2) == Clarify(("a", "b", "y"))
    assert decide(top2_only, top2) == Clarify(("a", "x", "y"))
    assert decide(no_overlap, top2) == NoMatch()


def test_hybrid_rescue_floor_keeps_very_low_cosine_as_no_match():
    th = replace(TH, fusion="hybrid", rescue="top1", rescue_c_floor=0.45)
    assert decide(Recall([("a", 10)], [("a", 0.40)]), th) == NoMatch()
    assert decide(Recall([("a", 10)], [("a", 0.46)]), th) == Clarify(("a",))


def test_a_change_request_does_not_go_straight_to_a_lookup():
    """2026-12-08 #207：「把 git 使用者名稱改成 pod」階段一直接採用了唯讀的 dev/git-identity。"""
    from pod_assistant.router import Clarify, Direct, Recall, Thresholds, demote_lookup_for_change
    rc = Recall([("look", 42.0), ("set", 20.0)], [("look", 0.76), ("set", 0.72)])
    lookup = lambda rid: rid == "look"
    d = demote_lookup_for_change(Direct("look"), rc, Thresholds(), "把名稱改成 pod", lookup)
    assert isinstance(d, Clarify) and set(d.pool) >= {"look", "set"}
    assert demote_lookup_for_change(Direct("look"), rc, Thresholds(), "名稱是什麼", lookup) == Direct("look")
    assert demote_lookup_for_change(Direct("set"), rc, Thresholds(), "把名稱改成 pod", lookup) == Direct("set")
