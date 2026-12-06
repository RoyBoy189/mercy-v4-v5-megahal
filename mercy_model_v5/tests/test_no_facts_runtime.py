from __future__ import annotations

import json

import pytest

from mercy_v5 import (
    Candidate,
    CandidateResourceError,
    ConversationContext,
    DeterministicChooser,
    Event,
    EventLog,
    IdleWorker,
    NoFactsRuntime,
    PoolRow,
    PreparedCandidate,
    ProcessMemory,
    WitnessedPoolSource,
)
from mercy_v5.process_memory import state_receipt
from mercy_v5.text import content_anchors, response_family


def event(
    event_id: str,
    kind: str,
    actor: str,
    text: str,
    turn: int,
    *,
    session: str = "s1",
    move_identity: str | None = None,
) -> Event:
    payload = {"text": text}
    if move_identity:
        payload["move_identity"] = move_identity
    return Event(
        event_id=event_id,
        kind=kind,
        session=session,
        turn=turn,
        actor=actor,
        observed_at=float(turn),
        payload=payload,
        provenance={"route": "test_observation"},
    )


def rows() -> list[PoolRow]:
    return [
        PoolRow("test", "d1", 1, "my cat sleeps in sunlight", "That sounds peaceful.", "a->b"),
        PoolRow("test", "d2", 1, "I finished a wooden shelf", "I'd enjoy that moment.", "a->b"),
        PoolRow("test", "d3", 1, "the night sky is clear", "I'd choose the whole sky.", "a->b"),
    ]


def test_surface_helpers_are_not_fact_records():
    assert "wooden shelf" in content_anchors("My wooden shelf is finished")
    assert response_family("I like the amber light") == "i _ the _"


def test_retrieval_always_returns_witnessed_text_and_replenishes_retired():
    source = WitnessedPoolSource(rows())
    context = ConversationContext("s", 1, "I finished my shelf")
    first = source.retrieve(context, limit=2)
    assert first
    assert all(item.source_kind == "witnessed_pool" for item in first)
    second = source.retrieve(context, limit=2, retired={first[0].move_identity})
    assert second[0].move_identity != first[0].move_identity
    all_moves = {item.move_identity for item in source.retrieve(context, limit=3)}
    with pytest.raises(CandidateResourceError, match="no legal witnessed"):
        source.retrieve(context, limit=3, retired=all_moves)


def test_zero_overlap_still_guesses_from_witnessed_pool():
    source = WitnessedPoolSource(rows())
    result = source.retrieve(ConversationContext("s", 1, "zxqv jklm"), limit=1)
    assert result[0].text in {row.response for row in rows()}


def test_idle_worker_builds_threads_one_job_at_a_time():
    memory = ProcessMemory()
    memory.observe(event("p1", "partner_turn", "partner", "Orbit likes the window", 1))
    memory.observe(event("m1", "mercy_turn", "mercy", "That sounds peaceful", 1))
    memory.observe(event("p2", "partner_turn", "partner", "Orbit left the window", 2))
    worker = IdleWorker(memory)
    first = worker.tick()
    assert first.changed and first.pending == 2
    worker.tick()
    worker.tick()
    assert any(thread.anchor == "orbit" for thread in memory.state.active_threads("s1"))


def test_rebuild_is_byte_equivalent_and_contains_no_truth_state():
    events = [
        event("p1", "partner_turn", "partner", "The shelf is finished", 1),
        event("m1", "mercy_turn", "mercy", "I'd enjoy that moment", 1),
        event("p2", "partner_turn", "partner", "The shelf feels settled", 2),
    ]
    left = ProcessMemory()
    left.rebuild(events)
    right = ProcessMemory()
    right.rebuild(events)
    receipt = state_receipt(left.state)
    assert receipt == state_receipt(right.state)
    serialized = json.dumps(receipt, sort_keys=True)
    assert '"truth"' not in serialized
    assert '"belief"' not in serialized


def test_prepared_candidate_cannot_claim_evidence_origin():
    candidate = Candidate(
        candidate_id="c1",
        text="I'd choose the whole sky.",
        source_context="planet or whole sky",
        source_kind="witnessed_pool",
        source_id="pool:1",
        move_identity="move:1",
        family_identity="i'd _ the _ _",
        provenance=("pool:1",),
    )
    memory = ProcessMemory()
    with pytest.raises(ValueError, match="non-evidence"):
        memory.prepare(PreparedCandidate(candidate, ("p1",), origin="evidence"))
    memory.prepare(PreparedCandidate(candidate, ("p1",)))
    assert memory.state.observed_event_ids == []


def test_repetition_and_stop_retire_exact_identity():
    memory = ProcessMemory()
    items = [
        event("p1", "partner_turn", "partner", "hello", 1),
        event("m1", "mercy_turn", "mercy", "What happened?", 1, move_identity="move:x"),
        event("p2", "partner_turn", "partner", "still here", 2),
        event("m2", "mercy_turn", "mercy", "What happened?", 2, move_identity="move:x"),
    ]
    memory.rebuild(items)
    assert "move:x" in memory.state.retired_identities
    memory.observe(event("p3", "partner_turn", "partner", "stop repeating", 3))
    IdleWorker(memory).tick()
    assert "move:x" in memory.state.retired_identities


def test_chooser_never_returns_retired_candidate():
    candidates = WitnessedPoolSource(rows()).retrieve(
        ConversationContext("s", 1, "shelf"), limit=3
    )
    state = ProcessMemory().state
    state.retired_identities.add(candidates[0].move_identity)
    receipt = DeterministicChooser().choose(
        ConversationContext("s", 1, "shelf"), state, candidates
    )
    assert receipt.selected.move_identity != candidates[0].move_identity
    assert receipt.exclusions[candidates[0].candidate_id] == "retired_exact_identity"


def test_runtime_speaks_and_persists_only_observed_surface(tmp_path):
    log = EventLog(tmp_path / "events.jsonl")
    runtime = NoFactsRuntime(log, WitnessedPoolSource(rows()), auto_start_idle=False)
    reply = runtime.respond(session="casey", turn=1, partner_text="Which view would you choose?")
    assert reply.text
    saved = [item.to_dict() for item in log.replay()]
    assert [item["kind"] for item in saved] == ["partner_turn", "mercy_turn"]
    assert all("belief" not in json.dumps(item).lower() for item in saved)
    assert all("truth" not in json.dumps(item).lower() for item in saved)


def test_idle_checkpoint_is_append_only(tmp_path):
    memory = ProcessMemory()
    memory.observe(event("p1", "partner_turn", "partner", "Orbit likes sunlight", 1))
    checkpoint = tmp_path / "checkpoints.jsonl"
    worker = IdleWorker(memory, checkpoint_path=checkpoint, checkpoint_every_jobs=1)
    worker.tick()
    first = checkpoint.read_bytes()
    memory.observe(event("p2", "partner_turn", "partner", "Orbit found sunlight", 2))
    worker.tick()
    second = checkpoint.read_bytes()
    assert second.startswith(first)
    assert len(second.splitlines()) == 2


def test_missing_pool_is_startup_failure(tmp_path):
    with pytest.raises(CandidateResourceError, match="missing"):
        WitnessedPoolSource.from_jsonl(tmp_path / "missing.jsonl")

