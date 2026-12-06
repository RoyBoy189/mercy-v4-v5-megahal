"""2026-11-09 RETRIEVAL-V2 promotion (Roy: "I agree lets do this"). Evidence: experiments/retrieval_v2_20261109/."""
from __future__ import annotations

import socket

import numpy as np
import pytest

from mercy_v5 import ConversationContext, EventLog, NoFactsRuntime, PoolRow, WitnessedPoolSource
from mercy_v5.pool_pin import VECTORS_SHA256, vectors_path
from mercy_v5.repetition import ConversationSurfaces, rejection_reason
from mercy_v5.retrieval import (DEFAULT_LIMIT, DENSE_SUFFIX, RETRIEVAL_VERSION, context_coverage,
                                sentence_queries)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("no network")
    monkeypatch.setattr(socket.socket, "connect", fail)


def rows():
    return [PoolRow("t", "milw", 1, "i live in milwaukee i am in quality", "the school i teach at is far away", "a->b"),
            PoolRow("t", "morning", 1, "how has your morning been going so far", "pretty relaxed, coffee and a nap", "a->b"),
            PoolRow("t", "x", 1, "unrelated chatter about trains", "trains are loud", "a->b")]


def test_sentence_queries_weight_questions_and_the_last_sentence():
    q = sentence_queries("Hi Mercy. It's a quiet Saturday in Milwaukee. How's your morning going?")
    assert [w for _, w in q] == [0.5, 0.5, 1.0]
    assert sentence_queries("at spoke. the bike shop i work at.")[-1][1] == 1.0
    assert sentence_queries("") == []


def test_two_way_coverage_is_the_share_of_context_words_the_partner_said():
    assert context_coverage("i work at a coffee shop but i hate it", {"work", "shop", "bike"}) == 2 / 4
    assert context_coverage("how so ?", {"work"}) == 0.0


def test_the_question_outranks_a_rare_detail_word():
    ctx = ConversationContext("s", 1, "It's a quiet Saturday here in Milwaukee. How's your morning going?")
    assert WitnessedPoolSource(rows()).retrieve(ctx)[0].source_id == "t:morning:1"


def test_default_depth_is_200_and_every_line_is_legal():
    many = [PoolRow("t", str(i), 1, "tell me about your weekend", f"line number {i} went well", "a->b")
            for i in range(300)]
    ctx = ConversationContext("s", 1, "tell me about your weekend")
    got = WitnessedPoolSource(many).retrieve(ctx)
    assert DEFAULT_LIMIT == 200 and len(got) == 200
    surfaces = ConversationSurfaces.from_state(ctx, None)
    assert all(rejection_reason(c, surfaces) is None for c in got)


class FakeEncoder:
    """Maps texts to fixed 2-d directions: anything about mornings/days vs anything else."""
    def vectors(self, texts):
        out = [[1.0, 0.0] if any(w in t.lower() for w in ("morning", "day")) else [0.0, 1.0] for t in texts]
        return np.asarray(out, dtype=np.float32)


def test_meaning_match_finds_a_context_with_no_shared_words():
    pool = [PoolRow("t", "a", 1, "how was your day", "fine, a slow one", "a->b"),
            PoolRow("t", "b", 1, "zebra crossings confuse me", "they confuse everyone", "a->b")]
    dense = np.asarray([[1.0, 0.0], [0.0, 1.0]], dtype=np.float16)
    source = WitnessedPoolSource(pool, dense=dense, encoder=FakeEncoder())
    assert source.version == RETRIEVAL_VERSION + DENSE_SUFFIX
    ctx = ConversationContext("s", 1, "Good morning!")
    query = FakeEncoder().vectors(["Good morning!"])[0]
    assert source._dense_ranking(query, 2)[0][0] == 0  # "how was your day" shares no word with the turn
    without = WitnessedPoolSource(pool).fused_scores(ctx, 8)
    with_dense = source.fused_scores(ctx, 8)
    assert with_dense[0] > without.get(0, 0.0)


def test_vectors_must_match_the_pool():
    with pytest.raises(ValueError):
        WitnessedPoolSource(rows(), dense=np.zeros((2, 2), np.float16), encoder=FakeEncoder())
    with pytest.raises(ValueError):
        WitnessedPoolSource(rows(), dense=np.zeros((3, 2), np.float16))


def test_runtime_logs_the_retrieval_version(tmp_path):
    log = EventLog(tmp_path / "events.jsonl")
    with NoFactsRuntime(log, WitnessedPoolSource(rows()), auto_start_idle=False) as runtime:
        runtime.respond(session="s", turn=1, partner_text="How's your morning going?")
    mercy = [e for e in log.replay() if e.kind == "mercy_turn"][0]
    assert mercy.provenance["retrieval_version"] == RETRIEVAL_VERSION


def test_pinned_vectors_match_when_present():
    if VECTORS_SHA256 is None or not vectors_path().exists():
        pytest.skip("pool context vectors not built on this machine")
    from mercy_v5.pool_vectors import load
    assert load().shape[1] == 384
