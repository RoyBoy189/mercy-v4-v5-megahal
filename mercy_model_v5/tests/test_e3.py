from pathlib import Path

from experiments.e3.evaluate import REQUIRED_TOPICS, evaluate, load_operator_events
from mercy_v5 import Event


def operator_events():
    return [
        Event(
            event_id=f"operator-{index}",
            kind="operator_commitment",
            session="operator-v1",
            turn=index,
            actor="operator",
            observed_at=float(index),
            payload={"topic": topic, "commitment": f"Roy commitment for {topic}."},
            provenance={"author": "Roy"},
            authorization="roy_operator_policy",
        )
        for index, topic in enumerate(sorted(REQUIRED_TOPICS))
    ]


def test_e3_typed_operator_path_and_counterfactual_replay() -> None:
    population = [
        (
            "fixture.jsonl",
            [
                {"them": "tell me something", "mercy": "take your time"},
                {"them": "you always say take your time", "mercy": "what changed?"},
            ],
        )
    ]
    receipt = evaluate(population, operator_events(), w0_pass=True)
    assert receipt["pass"] is True
    assert receipt["partner_response_claim"] is False
    assert receipt["firing_counts"]["named_move"] == 1
    assert receipt["invariants"]["retired_identities_emitted"] == 0
    assert set(receipt["invariants"]["operator_topics_reached"]) == REQUIRED_TOPICS
    assert len(receipt["emissions"]) == 6
    assert all(row["move_identity"] and row["provenance"] for row in receipt["emissions"])
    assert set(receipt["firing_counts"]["operator_probe_by_topic"]) == REQUIRED_TOPICS
    diagnostic = receipt["supplemental_retirement_reachability"]
    assert diagnostic == {
        "postrun_diagnostic": True,
        "attempted": 1,
        "blocked_as_retired": 1,
        "unexpectedly_emitted": 0,
        "all_reached_retirements_blocked": True,
    }


def test_checked_in_roy_operator_fixture_is_valid_and_hash_sealed() -> None:
    directory = Path(__file__).resolve().parents[1] / "experiments" / "e3"
    events = load_operator_events(
        directory / "operator_events_v1.json",
        directory / "operator_events_v1_HASH.txt",
    )
    assert len(events) == 6
    assert {event.payload["topic"] for event in events} == REQUIRED_TOPICS

