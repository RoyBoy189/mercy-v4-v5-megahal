import pytest

from experiments.ctp_hard_foil.model import CTPModel
from experiments.portability import auroc, plain_overlap, portability, split_source


def model() -> CTPModel:
    return CTPModel().fit(
        [
            ("i live above a grocery store", "is it on the corner"),
            ("i heard a squishy noise while walking", "did you step in dog poop"),
            ("the rain is at the window", "that sounds peaceful"),
        ]
    )


def test_portability_splits_shared_without_double_counting():
    shared, unshared = split_source(
        "i live above a grocery store", ["I live above the bike store"]
    )
    assert set(shared) == {"i", "live", "above", "store"}
    assert set(unshared) == {"a", "grocery"}
    assert not set(shared) & set(unshared)


def test_portability_returns_attribution_count_and_overlap_control():
    score, attributed = portability(
        model(),
        "is it on the corner",
        "i live above a grocery store",
        ["I live above the bike store"],
    )
    assert 0.0 <= score <= 1.0
    assert attributed >= 0
    assert plain_overlap("the bike store", ["I live above the bike store"]) == 1.0


def test_auroc_counts_ties_as_half():
    assert auroc([True, True, False, False], [1.0, 0.5, 0.5, 0.0]) == pytest.approx(0.875)
