"""Unit tests for the contradiction-benchmark bridge (no LLM required)."""

from __future__ import annotations

import json
from pathlib import Path

from experiments.benchmark.run import LastWriteWins, StagedRecency, evaluate, ingest_ops
from experiments.benchmark.util import exact_match, token_f1


def test_token_f1_and_exact_match():
    assert token_f1("25:50", "25 minutes and 50 seconds (or 25:50)") > 0
    assert exact_match("Blue", "blue")
    assert token_f1(None, "x") == 0.0


def test_lww_overwrites():
    s = LastWriteWins()
    s.observe("city", "bergen", 3.0, subject="user:roy")
    s.observe("city", "oslo", 1.0, subject="user:roy")
    assert s.active_value("city", "user:roy") == "oslo"


def test_staged_recency_uses_latest_surface_for_canonical_equivalents():
    store = StagedRecency()
    store.observe("duration", "9 month", 3.0)
    store.observe("duration", "9 months", 3.0)
    assert store.active_value("duration") == "9 months"


def test_staged_recency_preserves_reader_facing_text():
    for value in (
        "Kansas City Masterpiece",
        "10-12 hours",
        "three times a week",
        "$400,000",
    ):
        store = StagedRecency()
        store.observe("fact", value, 3.0)
        assert store.active_value("fact") == value


def test_staged_recency_tie_uses_recency_but_close_rival_holds():
    tied = StagedRecency()
    tied.observe("plant", "fern", 3.0)
    tied.observe("plant", "cactus", 3.0)
    assert tied.active_value("plant") == "cactus"

    held = StagedRecency()
    held.observe("plant", "fern", 3.0)
    held.observe("plant", "cactus", 2.5)
    assert held.active_value("plant") is None


def test_staged_recency_ratio_accepts_stronger_winner():
    store = StagedRecency()
    store.observe("plant", "fern", 3.0)
    store.observe("plant", "cactus", 1.0)
    assert store.active_value("plant") == "fern"


def test_v4_ingest_keeps_stronger_incumbent_over_weak_challenger():
    from mercy_v4 import BeliefStore

    store = BeliefStore(capacity=64)
    ops = [
        {"op": "observe", "key": "color", "value": "blue", "strength": "confirmed",
         "subject": "user"},
        {"op": "observe", "key": "color", "value": "green", "strength": "weak",
         "subject": "user"},
    ]
    ingest_ops(store, ops)
    # subject token for "user" is user("speaker")
    from mercy_v4.subject import user
    b = store.active_for("color", user("speaker"))
    assert b is not None
    assert b.value == "blue"


def test_evaluate_delta_on_toy_cache(tmp_path: Path):
    subset = [{
        "question_id": "q1",
        "answer": "bergen",
        "question_type": "knowledge-update",
    }]
    cache = {
        "q1": {
            "question_id": "q1",
            "history_ops": [
                {"op": "observe", "turn_id": "t0", "subject": "user",
                 "key": "city", "value": "oslo", "strength": "confirmed"},
                {"op": "observe", "turn_id": "t1", "subject": "user",
                 "key": "city", "value": "bergen", "strength": "correction"},
            ],
            "query": {"op": "query", "subject": "user", "key": "city"},
        }
    }
    result = evaluate(subset, cache)
    s = result["summary"]
    assert s["scored"] == 1
    assert s["v4"]["token_f1"] == 1.0
    assert s["lww"]["token_f1"] == 1.0
    assert s["staged_recency"]["token_f1"] == 1.0
    assert s["delta_v4_minus_lww"]["token_f1"] == 0.0


def test_evaluate_counts_staged_abstention():
    subset = [{"question_id": "q1", "answer": "fern"}]
    cache = {
        "q1": {
            "history_ops": [
                {
                    "op": "observe",
                    "subject": "user",
                    "key": "plant",
                    "value": "fern",
                    "strength": "confirmed",
                },
                {
                    "op": "observe",
                    "subject": "user",
                    "key": "plant",
                    "value": "cactus",
                    "strength": "confirmed",
                    "frequency": 0.9,
                },
            ],
            "query": {"subject": "user", "key": "plant"},
        }
    }
    result = evaluate(subset, cache)
    assert result["summary"]["staged_recency"]["abstention_rate"] == 1.0


def test_prepare_filters_knowledge_update(tmp_path: Path):
    from experiments.benchmark.prepare import prepare

    oracle = [
        {"question_id": "a", "question_type": "knowledge-update", "answer": "1",
         "haystack_sessions": [], "haystack_session_ids": [], "question": "q"},
        {"question_id": "b", "question_type": "multi-session", "answer": "2",
         "haystack_sessions": [], "haystack_session_ids": [], "question": "q"},
    ]
    src = tmp_path / "oracle.json"
    out = tmp_path / "ku.jsonl"
    src.write_text(json.dumps(oracle), encoding="utf-8")
    meta = prepare(src, out)
    assert meta["n"] == 1
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["question_id"] == "a"
