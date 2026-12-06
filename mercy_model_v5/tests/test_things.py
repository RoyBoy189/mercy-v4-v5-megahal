import pytest

from mercy_v5.things import OPEN, Chain, RelProb, ThingsIndex, windows


def test_things_chain_matches_frozen_two_level_distribution():
    chain = Chain()
    chain.add("left", "left two", "x")
    chain.add("left", "left two", "x")
    chain.add("left", "left two", "y")
    assert chain.dist("left", "left two", ["x", "y"]) == pytest.approx(
        {"x": 0.625, "y": 0.375}
    )
    assert sum(chain.dist("left", "left two", ["x", "y"]).values()) == pytest.approx(
        1.0
    )


def test_things_relation_windows_cover_both_sides_and_index_records_source():
    assert windows("I happily visit Bristol during winter.", "bristol", window=2) == [
        ["happily", "visit", "during", "winter"]
    ]
    index = ThingsIndex()
    row = index.add(
        "Bristol", text="I happily visit Bristol during winter.", session="s1", turn=3
    )
    assert row["session"] == "s1"
    assert index.get("bristol").mentions == [row]


def test_things_relprob_matches_kp1b_partner_and_global_backoff():
    model = RelProb()
    model.add_mention("dana", "dana", "pepper", ["likes", "likes"])
    model.add_mention("teo", "teo", "pepper", ["likes", "cooks"])
    dist = model.dist("dana", "pepper")
    assert dist == pytest.approx(
        {"likes": 7 / 12, "cooks": 1 / 12, OPEN: 1 / 3}
    )
    assert sum(dist.values()) == pytest.approx(1.0)
