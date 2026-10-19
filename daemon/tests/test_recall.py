import math

from pod_assistant.recall import auc


def test_auc_separable_and_tied_and_empty():
    assert auc([3.0, 4.0], [0.0, 1.0]) == 1.0
    assert auc([1.0], [1.0]) == 0.5
    assert math.isnan(auc([], [1.0]))
