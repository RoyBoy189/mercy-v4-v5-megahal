"""PAIR-FIT-1 (2026-11-09).  Roy: "Receipt only for now"; "Not a hint".

The pair-fit score is logged on every turn and must never change what Mercy says.
"""
from __future__ import annotations

import socket

import numpy as np
import pytest

from mercy_v5 import ConversationContext, EventLog, NoFactsRuntime, PoolRow, WitnessedPoolSource
from mercy_v5.pair_fit import PAIR_FIT_VERSION, PairFitTable
from mercy_v5.pool_pin import PAIR_FIT_SHA256, POOL_ROWS, pair_fit_path
from mercy_v5.retrieval import PAIR_FIT_SUFFIX, RETRIEVAL_VERSION


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("no network")
    monkeypatch.setattr(socket.socket, "connect", fail)


def toy_table():
    contexts = ["why did you leave"] * 6 + ["where do you live"] * 6 + ["nice weather today"] * 6
    replies = ["because it rained"] * 6 + ["at the lake"] * 6 + ["sunny and warm"] * 6
    return PairFitTable(contexts, replies, min_df=2, min_joint=2)


def test_answer_shaped_pairs_get_positive_npmi():
    table = toy_table()
    assert table.pair_value("why", "because") > 0.5
    assert table.row("why did you leave", "because it rained")[0] > table.row("why did you leave", "at the lake")[0]


def test_pairs_that_share_a_word_earn_nothing():
    contexts = ["my dog barks"] * 5 + ["the sky"] * 5
    replies = ["dog food please"] * 5 + ["blue color"] * 5
    table = PairFitTable(contexts, replies, min_df=2, min_joint=2)
    assert table.pair_value("dog", "dog") is None
    assert table.pair_value("my dog", "dog food") is None
    assert table.pair_value("barks", "food") is not None


def test_a_row_with_no_kept_pair_scores_zero():
    assert toy_table().row("zebra quantum", "flute oboe") == (0.0, 0)


def pool():
    return [PoolRow("t", "a", 1, "how is your morning going", "pretty relaxed, coffee and a nap", "a->b"),
            PoolRow("t", "b", 1, "how has your morning been", "storms against a window sound peaceful", "a->b"),
            PoolRow("t", "c", 1, "unrelated chatter about trains", "trains are loud", "a->b")]


def say(tmp_path, name, source):
    log = EventLog(tmp_path / f"{name}.jsonl")
    with NoFactsRuntime(log, source, auto_start_idle=False) as runtime:
        reply = runtime.respond(session="s", turn=1, partner_text="How's your morning?")
    mercy = [e for e in log.replay() if e.kind == "mercy_turn"][0]
    return reply.text, mercy.provenance


def test_receipt_only_the_said_line_is_identical(tmp_path):
    rows = pool()
    plain, plain_prov = say(tmp_path, "plain", WitnessedPoolSource(rows))
    # Scores chosen to favour the line that is NOT said: it must still not be said.
    with_fit, prov = say(tmp_path, "fit", WitnessedPoolSource(rows, pair_fit=np.array([0.0, 0.9, 0.5], np.float32)))
    assert with_fit == plain
    assert "pair_fit" not in plain_prov
    assert prov["pair_fit_version"] == PAIR_FIT_VERSION
    assert prov["pair_fit_best_top10"] >= prov["pair_fit"]
    assert prov["retrieval_version"] == RETRIEVAL_VERSION + PAIR_FIT_SUFFIX


def test_pair_fit_must_match_the_pool():
    with pytest.raises(ValueError):
        WitnessedPoolSource(pool(), pair_fit=np.zeros(2, np.float32))


def test_pinned_pair_fit_matches_when_present():
    if PAIR_FIT_SHA256 is None or not pair_fit_path().exists():
        pytest.skip("pair fit scores not built on this machine")
    from mercy_v5.pair_fit import load
    assert load().shape == (POOL_ROWS,)
