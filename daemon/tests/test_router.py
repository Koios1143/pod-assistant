from pod_assistant.router import Clarify, Direct, NoMatch, Thresholds, decide

TH = Thresholds(t_abs=30, ratio=2, t_min=20, clarify_k=3)


def test_direct_needs_both_absolute_score_and_lead():
    assert decide([("a", 40), ("b", 19)], TH) == Direct("a")
    assert decide([("a", 40)], TH) == Direct("a")
    assert decide([("a", 40), ("b", 21), ("c", 5), ("d", 1)], TH) == Clarify(("a", "b", "c"))
    assert decide([("a", 29), ("b", 1)], TH) == Clarify(("a", "b"))


def test_below_minimum_or_empty_is_no_match():
    assert decide([("a", 19.9), ("b", 1)], TH) == NoMatch()
    assert decide([], TH) == NoMatch()
