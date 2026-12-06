import json
from pathlib import Path

from mercy_v5.beliefs import (
    CREATE_NEEDS_CHECK_PRESERVE_ACTIVE,
    SUPERSEDE_ACTIVE,
    BeliefLayer,
    BeliefStore,
)
from mercy_v5.parity import C5_EXPECTED, C6_EXPECTED, validate_metric_receipt


def test_beliefs_unlimited_capacity_never_silently_evicts_20000_entries():
    layer = BeliefLayer.genesis(capacity=None)
    for index in range(20_000):
        layer.tell(f"key-{index}", f"value-{index}")
    assert len(layer.store.by_id) == 20_000
    assert layer.what_is("key-0") == "value-0"
    assert layer.what_is("key-19999") == "value-19999"


def test_beliefs_strict_tie_preserves_incumbent_then_more_evidence_wins():
    layer = BeliefLayer.genesis()
    layer.tell("city", "Leeds")
    first = layer.tell("city", "Bristol", strength="weak")
    assert first["transition"] == CREATE_NEEDS_CHECK_PRESERVE_ACTIVE
    layer.tell("city", "Bristol", strength="weak")
    tied = layer.tell("city", "Bristol", strength="weak")
    assert tied["active"] == "Leeds"
    won = layer.tell("city", "Bristol", strength="weak")
    assert won["active"] == "Bristol"


def test_beliefs_correction_ratchet_and_retraction_restore_incumbent():
    layer = BeliefLayer.genesis()
    layer.tell("city", "Leeds")
    corrected = layer.correct("city", "Bristol")
    assert corrected == {"transition": SUPERSEDE_ACTIVE, "active": "Bristol"}
    retracted = layer.retract()
    assert retracted["value"] == "Bristol"
    assert layer.what_is("city") == "Leeds"


def test_beliefs_store_round_trip_and_operation_replay():
    layer = BeliefLayer.genesis()
    results = layer.replay(
        [
            {"op": "tell", "key": "city", "value": "Leeds"},
            {"op": "correct", "key": "city", "value": "Bristol"},
        ]
    )
    restored = BeliefStore.from_dict(layer.store.to_dict())
    assert results[-1]["active"] == "Bristol"
    assert restored.active_for("city").value == "Bristol"


def test_beliefs_historical_metrics_are_validated_not_claimed_recomputed():
    assert validate_metric_receipt(dict(C5_EXPECTED), C5_EXPECTED) == []
    assert validate_metric_receipt(dict(C6_EXPECTED), C6_EXPECTED) == []
    changed = dict(C6_EXPECTED, answer=0.5)
    assert validate_metric_receipt(changed, C6_EXPECTED) == [
        "answer: expected 0.325, got 0.500"
    ]


def test_beliefs_replay_frozen_c5_c6_mechanism_fixture():
    fixture = json.loads(
        (Path(__file__).parent / "fixtures" / "c5_c6_operations.json").read_text(encoding="utf-8")
    )
    for arm in ("c5", "c6"):
        layer = BeliefLayer.genesis(capacity=None)
        layer.replay(fixture[arm]["operations"])
        assert {
            key: layer.what_is(key)
            for key in fixture[arm]["expected"]
        } == fixture[arm]["expected"]
