from __future__ import annotations

from types import SimpleNamespace

import pytest

from experiments.survivors.v3_2.agent import SurvivorsV32
from experiments.survivors.v3_2.live_common import CallLedger, stage_a_safety
from experiments.survivors.v3_2.stage_a import (
    BetaStore,
    _assert_stage_code,
    _seed_partner_history,
)
from experiments.survivors.v3_2.stage_a_score import _correlation, _emissions
from experiments.survivors.v3_2.stage_b import prerequisite


def pending(agent, *, previous, line, move, seen=()):
    agent.pending = {
        "cell": ("ASKED", "QUIET"),
        "type": move,
        "previous_partner": previous,
        "mercy_line": line,
        "seen_content": list(seen),
        "answer_capable": move in {"ROLE_REVERSE", "RECORD", "GREET"},
        "previous_partner_event": "p1",
        "mercy_event": "m1",
    }


def test_unresolved_does_not_update_beta_store():
    store = BetaStore()
    agent = SurvivorsV32(store=store, learn=True)
    pending(agent, previous="I like tea.", line="That sounds good.", move="RETRIEVED")
    assert agent._resolve("Me too.") is None
    assert store.updates == 0


def test_success_and_failure_update_only_learning_store():
    learning = BetaStore()
    fixed = BetaStore()
    learn_agent = SurvivorsV32(store=learning, learn=True)
    fixed_agent = SurvivorsV32(store=fixed, learn=False)
    for agent in (learn_agent, fixed_agent):
        pending(
            agent,
            previous="Do you like cats?",
            line="I like cats.",
            move="ROLE_REVERSE",
        )
        assert agent._resolve(
            "My orange cat sleeps beside the sunny kitchen window every afternoon."
        ) == 1
    assert learning.updates == 1
    assert fixed.updates == 0
    assert learning is not fixed


def test_call_ledger_counts_before_dispatch_and_enforces_cap(tmp_path):
    path = tmp_path / "calls.jsonl"
    ledger = CallLedger(path, 1)
    call_id = ledger.take({"turn": 1})
    assert ledger.used == 1
    with pytest.raises(RuntimeError, match="unmatched"):
        ledger.take({"turn": 2})
    ledger.finish(call_id, response="hello")
    resumed = CallLedger(path, 1)
    assert resumed.used == 1
    with pytest.raises(RuntimeError, match="cap exhausted"):
        resumed.take({"turn": 2})


def test_call_ledger_can_abandon_crashed_dispatch_without_refund(tmp_path):
    path = tmp_path / "calls.jsonl"
    first = CallLedger(path, 2)
    first.take({"turn": 1})
    resumed = CallLedger(path, 2)
    assert resumed.unmatched == ["call-0001"]
    resumed.abandon_unmatched()
    assert resumed.take({"turn": 2}) == "call-0002"


def test_stage_a_safety_gate():
    moves = ("GREET", "RETRIEVED", "ROLE_REVERSE")
    safe = [
        {"persona": "dana", "session": 1, "turn": i, "move": moves[i % 3], "mercy": "hi", "echo_only": False}
        for i in range(1, 9)
    ]
    assert stage_a_safety(safe)["release_next_batch"]
    unsafe = [
        {"persona": "dana", "session": 1, "turn": i, "move": "SHARE", "mercy": "x?", "echo_only": True}
        for i in range(1, 6)
    ]
    result = stage_a_safety(unsafe)
    assert not result["release_next_batch"]
    assert result["longest_same_move_streak"] == 5


def test_stage_a_runner_requires_authorization_before_partner_construction(tmp_path):
    from experiments.survivors.v3_2 import stage_a

    args = SimpleNamespace(
        authorization=tmp_path / "missing.json",
        allow_metered=True,
        max_calls=120,
        batch=1,
        output=tmp_path / "out",
        partner="forbidden",
    )
    with pytest.raises(RuntimeError, match="authorization"):
        stage_a.run_batch(args)
    assert not args.output.exists()


def test_stage_b_is_blocked_without_stage_a_result():
    with pytest.raises(RuntimeError, match="Stage B forbidden"):
        prerequisite()


def test_stage_a_emission_receives_next_turn_consequence():
    receipt = {"kind": "SUCCESS", "reasons": ["six_new_content_tokens"]}
    rows = [
        {
            "persona": "dana",
            "session": 1,
            "turn": 1,
            "them": "Do you like tea?",
            "mercy": "I like tea.",
            "move": "ROLE_REVERSE",
            "echo_only": False,
            "trace": {"cell": "ASKED|QUIET", "consequence_prev": None},
        },
        {
            "persona": "dana",
            "session": 1,
            "turn": 2,
            "them": "I grow several kinds of tea in my sunny garden.",
            "mercy": "That sounds good.",
            "move": "RETRIEVED",
            "echo_only": False,
            "trace": {"cell": "NOT|RECENT", "consequence_prev": receipt},
        },
    ]
    emissions = _emissions(rows)
    assert emissions[0]["consequence"] == receipt
    assert emissions[1]["consequence"] is None


def test_terminal_row_closes_final_emission_without_becoming_dialogue():
    receipt = {"kind": "UNRESOLVED", "reasons": ["insufficient_evidence"]}
    rows = [
        {
            "persona": "dana",
            "session": 1,
            "turn": 12,
            "them": "Tell me more.",
            "mercy": "That sounds interesting.",
            "move": "RETRIEVED",
            "echo_only": False,
            "trace": {"cell": "NOT|QUIET", "consequence_prev": None},
        },
        {
            "persona": "dana",
            "session": 1,
            "turn": 13,
            "terminal": True,
            "consequence_receipt": receipt,
        },
    ]
    emissions = _emissions(rows)
    assert len(emissions) == 1
    assert emissions[0]["consequence"] == receipt


def test_stage_a_partner_history_uses_current_schema_and_skips_terminal():
    rows = [
        {
            "persona": "dana",
            "session": 1,
            "turn": 1,
            "them": "hello",
            "mercy": "hi there",
        },
        {"persona": "dana", "session": 1, "turn": 13, "terminal": True},
    ]
    assert _seed_partner_history(rows, 2, 400) == [
        {"role": "user", "content": "[the chat window opens]"},
        {"role": "assistant", "content": "hello"},
    ]


def test_spearman_helper_handles_ties_and_direction():
    assert _correlation([1, 2, 3], [3, 2, 1]) == pytest.approx(-1.0)


def test_stage_code_freeze_is_intact():
    assert _assert_stage_code()["code"] == "mercy-v3.2-stage-a-v3"
