"""Mechanical checks for the explicit ENA quotation session.

Authored fixtures only: no saved question, answer, reward, or outcome file.
The stub host mirrors the frozen host's exactly-once semantics; the real host
is exercised by the fixture demonstration command.
"""
from __future__ import annotations

import copy
import sys
import threading
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ena_study_20261013"))

import copy
import json
import pytest
import uuid

from ena import quote_renderer
from ena.synth.quote_fixtures import Snapshot, build_candidate, build_document, build_episode
from mercy_v5 import (
    Candidate,
    ConversationContext,
    EventLog,
    NoFactsRuntime,
    PoolRow,
    PreparedCandidate,
    ProcessMemory,
    WitnessedPoolSource,
)
from mercy_v5.events import Event
from mercy_v5.process_memory import QuoteIntegrityError
from mercy_v5.ena_session import ENASession, ENASessionError, make_quote_verifier

DOCUMENT = build_document(
    "c_0",
    "Fixture Gazette",
    "The committee did not approve the plan. A spokesperson denied that the plant was closing.",
    "https://example.invalid/fixture",
)
_SEED_ROW = PoolRow("test", "d1", 1, "seed", "seed reply", "a->b")
FIRST = "The committee did not approve the plan."
SECOND = "A spokesperson denied that the plant was closing."
QUESTION = "Did the committee approve the plan?"


def candidates():
    return [
        build_candidate("cand_1", DOCUMENT, FIRST, "approve"),
        build_candidate("cand_2", DOCUMENT, SECOND, "denied"),
    ]


def episode():
    return build_episode("ep_1", QUESTION, candidates())


class StubHost:
    """The frozen host's observable semantics, without the frozen package."""

    def __init__(self, bound=None, *, reward=True, feedback_error=False, opened=None):
        self.bound = copy.deepcopy(bound if bound is not None else episode())
        self.opened = copy.deepcopy(opened if opened is not None else self.bound)
        self.reward = reward
        self.feedback_error = feedback_error
        self.mode = None
        self.state = "idle"
        self.handle = None
        self.resets = []
        self.selects = []
        self.feedbacks = []

    def reset(self, episode_id, mode):
        self.resets.append((episode_id, mode))
        self.mode = mode
        self.state = "open"
        return copy.deepcopy(self.opened)

    def select(self, candidate_id):
        self.selects.append(candidate_id)
        if self.state != "open":
            raise RuntimeError("selection requires an open episode")
        chosen = next(
            item for item in self.bound["candidates"] if item["candidate_id"] == candidate_id
        )
        self.state = "selected"
        self.handle = "sel_" + uuid.uuid4().hex
        return {"selection_handle": self.handle, "selected": copy.deepcopy(chosen)}

    def feedback(self, handle):
        self.feedbacks.append(handle)
        if self.mode == "evaluation":
            raise RuntimeError("Evaluation labels are evaluator-only")
        if self.feedback_error:
            raise RuntimeError("fixture feedback failure")
        if self.state != "selected" or handle != self.handle:
            raise RuntimeError("unknown, stale, or consumed handle")
        self.state = "credited"
        if self.reward is None:
            return {"status": "unavailable", "reward": None}
        return {"status": "available", "reward": self.reward}


class FailingLog(EventLog):
    def append(self, event):
        raise RuntimeError("fixture append failure")


def make_session(tmp_path, *, host=None, log=None, memory=None, snapshot=None, lock=None):
    return ENASession(
        event_log=log if log is not None else EventLog(tmp_path / "events.jsonl"),
        memory=memory if memory is not None else ProcessMemory(),
        claim_world=host if host is not None else StubHost(),
        snapshot=snapshot if snapshot is not None else Snapshot([DOCUMENT]),
        renderer=quote_renderer,
        lock=lock,
    )


def fixture_selector(candidate_id):
    def select(observation):
        assert observation["episode_id"] == "ep_1"
        assert observation["question"] == QUESTION
        return candidate_id

    return select


def test_success_persists_one_verified_quote_event_without_feedback(tmp_path):
    host = StubHost()
    session = make_session(tmp_path, host=host)
    reply = session.respond_ena(
        episode=episode(), mode="evaluation", selector=fixture_selector("cand_2")
    )
    assert reply.delivery == "returned_to_caller"
    assert reply.feedback_status == "not_requested"
    assert not hasattr(reply, "reward")  # no reward-shaped value travels in the reply
    assert "A spokesperson denied that the plant was closing." in reply.text
    assert host.selects == ["cand_2"]
    assert host.feedbacks == []

    events = list(session.event_log.replay())
    assert len(events) == 1
    event = events[0]
    assert event.provenance["route"] == "ena_source_quote"
    assert event.provenance["sources"][0].startswith("ena:document:")
    assert event.payload["candidate_id"] == "cand_2"
    assert event.payload["episode_id"] == "ep_1"
    assert event.payload["quote_receipt"]["candidate_id"] == "cand_2"
    assert event.payload["quote_receipt"]["receipt_sha256"]
    assert event.payload["text"] == reply.text
    session.verify_event(event)


def test_train_mode_is_rejected_before_the_host_opens(tmp_path):
    # Training feedback was removed (2026-10-25, Roy: "don't use gold at all,
    # figure out an alternative."): "train" is no longer a mode.
    host = StubHost()
    session = make_session(tmp_path, host=host)
    with pytest.raises(ENASessionError) as error:
        session.respond_ena(episode=episode(), mode="train", selector=fixture_selector("cand_1"))
    assert error.value.code == "INPUT_INVALID"
    assert error.value.event_committed is False
    assert host.resets == [] and host.selects == [] and host.feedbacks == []
    assert list(session.event_log.replay()) == []


def test_an_unknown_candidate_is_refused_without_an_event(tmp_path):
    host = StubHost()
    session = make_session(tmp_path, host=host)
    with pytest.raises(ENASessionError) as error:
        session.respond_ena(episode=episode(), mode="evaluation", selector=lambda _: "cand_missing")
    assert error.value.code == "SELECTION_MISMATCH"
    assert error.value.event_committed is False
    assert host.selects == []
    assert list(session.event_log.replay()) == []


def test_a_changed_candidate_envelope_is_refused_without_an_event(tmp_path):
    host = StubHost()
    tampered = copy.deepcopy(episode())
    tampered["candidates"][1]["source"]["sentence"] = "A different sentence entirely."
    # A tampered input candidate breaks its document-slice binding, so
    # preflight refuses the episode with SOURCE_BINDING_MISMATCH before the
    # host ever opens.  (The host-vs-bound comparison at reset, a distinct
    # SELECTION_MISMATCH path, is covered by the next test.)
    session = make_session(tmp_path, host=host)
    with pytest.raises(ENASessionError) as error:
        session.respond_ena(
            episode=tampered, mode="evaluation", selector=fixture_selector("cand_2")
        )
    assert error.value.code == "SOURCE_BINDING_MISMATCH"
    assert error.value.event_committed is False
    assert host.resets == []
    assert host.selects == []
    assert list(session.event_log.replay()) == []


def test_a_host_episode_that_differs_from_the_bound_episode_is_refused(tmp_path):
    host = StubHost(opened=build_episode("ep_1", QUESTION, candidates()[:1]))
    session = make_session(tmp_path, host=host)
    with pytest.raises(ENASessionError) as error:
        session.respond_ena(episode=episode(), mode="evaluation", selector=fixture_selector("cand_1"))
    assert error.value.code == "SELECTION_MISMATCH"
    assert host.selects == []


def test_preflight_refuses_a_broken_document_before_the_host_opens(tmp_path):
    broken = copy.deepcopy(DOCUMENT)
    broken["document_sha256"] = "0" * 64
    host = StubHost()
    session = make_session(tmp_path, host=host, snapshot=Snapshot([broken]))
    with pytest.raises(ENASessionError) as error:
        session.respond_ena(episode=episode(), mode="evaluation", selector=fixture_selector("cand_1"))
    assert error.value.code == "DOCUMENT_HASH_MISMATCH"
    assert host.resets == []


def test_a_retired_action_fails_the_episode_before_the_host_opens(tmp_path):
    host = StubHost()
    memory = ProcessMemory()
    view = Snapshot([DOCUMENT])
    binding = quote_renderer.bind("ep_1", candidates()[0], view)
    memory.state.retired_identities.add(binding.move_identity)
    session = make_session(tmp_path, host=host, memory=memory)
    with pytest.raises(ENASessionError) as error:
        session.respond_ena(episode=episode(), mode="evaluation", selector=fixture_selector("cand_1"))
    assert error.value.code == "RETIRED_ACTION"
    assert host.resets == []


def test_an_append_failure_stops_the_session_without_reselection(tmp_path):
    host = StubHost()
    session = make_session(tmp_path, host=host, log=FailingLog(tmp_path / "events.jsonl"))
    with pytest.raises(ENASessionError) as error:
        session.respond_ena(episode=episode(), mode="evaluation", selector=fixture_selector("cand_1"))
    assert error.value.event_committed is False
    assert host.selects == ["cand_1"]
    assert host.feedbacks == []


def test_a_quote_turn_is_never_an_ordinary_self_history_candidate(tmp_path):
    session = make_session(tmp_path)
    reply = session.respond_ena(
        episode=episode(), mode="evaluation", selector=fixture_selector("cand_1")
    )
    history = session.memory.self_history(ConversationContext("ena", 1, QUESTION))
    assert all(item.text != reply.text for item in history)
    assert session.memory.state.ena_quote_events


def test_prepared_candidates_must_not_derive_from_a_quote_event(tmp_path):
    session = make_session(tmp_path)
    reply = session.respond_ena(
        episode=episode(), mode="evaluation", selector=fixture_selector("cand_1")
    )
    candidate = Candidate(
        candidate_id="prepared-1",
        text="a prepared line",
        source_context=QUESTION,
        source_kind="witnessed_pool",
        source_id="witnessed:1",
        move_identity="witnessed:1",
        family_identity="witnessed",
        provenance=("witnessed:1",),
    )
    with pytest.raises(ValueError, match="ENA quote event"):
        session.memory.prepare(
            PreparedCandidate(
                candidate=candidate, prepared_from_event_ids=(reply.event_id,)
            )
        )


def test_replay_reconstructs_the_quote_origin_and_still_excludes_it(tmp_path):
    session = make_session(tmp_path)
    reply = session.respond_ena(
        episode=episode(), mode="evaluation", selector=fixture_selector("cand_1")
    )
    replayed = ProcessMemory(
        quote_verifier=make_quote_verifier(quote_renderer, Snapshot([DOCUMENT]))
    )
    replayed.rebuild(list(session.event_log.replay()))
    assert reply.event_id in replayed.state.ena_quote_events
    history = replayed.self_history(ConversationContext("ena", 1, QUESTION))
    assert all(item.text != reply.text for item in history)


def test_the_witnessed_path_is_unaffected_by_a_quote(tmp_path):
    log = EventLog(tmp_path / "events.jsonl")
    rows = [PoolRow("test", "d1", 1, "my cat sleeps", "That sounds peaceful.", "a->b")]
    runtime = NoFactsRuntime(log, WitnessedPoolSource(rows), auto_start_idle=False)
    witnessed = runtime.respond(session="s1", turn=1, partner_text="my cat sleeps")
    assert witnessed.text == "That sounds peaceful."

    reply = runtime.respond_ena(
        episode=episode(),
        mode="evaluation",
        selector=fixture_selector("cand_1"),
        claim_world=StubHost(),
        snapshot=Snapshot([DOCUMENT]),
        renderer=quote_renderer,
    )
    assert reply.delivery == "returned_to_caller"
    events = list(log.replay())
    # The witnessed turn logs its partner observation and mercy choice as
    # before; the ENA route appends only the quote event, no partner turn.
    assert [(event.actor, event.provenance.get("route")) for event in events] == [
        ("partner", "direct_observation"),
        ("mercy", "witnessed_candidate_choice"),
        ("mercy", "ena_source_quote"),
    ]
    assert events[0].payload["text"] == "my cat sleeps"  # partner observation
    assert events[1].payload["text"] == "That sounds peaceful."  # witnessed reply
    assert events[2].payload["text"] == reply.text  # ENA quote


# ---------------------------------------------------------------------------
# R1: verification is bound to the enclosing event, not only the payload.


def _quote_event(tmp_path, selector="cand_1"):
    session = make_session(tmp_path)
    reply = session.respond_ena(
        episode=episode(), mode="evaluation", selector=fixture_selector(selector)
    )
    return session, reply, list(session.event_log.replay())[0]


def test_a_valid_payload_in_a_different_event_id_fails_verification(tmp_path):
    _session, _reply, event = _quote_event(tmp_path)
    verifier = make_quote_verifier(quote_renderer, Snapshot([DOCUMENT]))
    verifier(event)  # positive control: the unchanged event passes
    forged = Event(
        event_id="ena:forged-",
        kind=event.kind,
        session=event.session,
        turn=event.turn,
        actor=event.actor,
        observed_at=event.observed_at + 1,
        payload=dict(event.payload),
        provenance=dict(event.provenance),
    )
    with pytest.raises(QuoteIntegrityError, match="does not bind its receipt"):
        verifier(forged)


def test_altered_provenance_sources_fail_verification(tmp_path):
    _session, _reply, event = _quote_event(tmp_path)
    verifier = make_quote_verifier(quote_renderer, Snapshot([DOCUMENT]))
    provenance = dict(event.provenance)
    provenance["sources"] = list(provenance["sources"])[:-1] + ["ena:document:forged"]
    forged = Event(
        event_id=event.event_id,
        kind=event.kind,
        session=event.session,
        turn=event.turn,
        actor=event.actor,
        observed_at=event.observed_at + 1,
        payload=dict(event.payload),
        provenance=provenance,
    )
    with pytest.raises(QuoteIntegrityError, match="provenance"):
        verifier(forged)


def test_a_receipt_version_forgery_with_recomputed_hash_fails(tmp_path):
    _session, _reply, event = _quote_event(tmp_path)
    verifier = make_quote_verifier(quote_renderer, Snapshot([DOCUMENT]))
    payload = dict(event.payload)
    receipt = dict(payload["quote_receipt"])
    body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    body["schema_version"] = 999
    forged_receipt = dict(body)
    forged_receipt["receipt_sha256"] = quote_renderer.H(body)
    payload["quote_receipt"] = forged_receipt
    forged = Event(
        event_id=event.event_id,
        kind=event.kind,
        session=event.session,
        turn=event.turn,
        actor=event.actor,
        observed_at=event.observed_at + 1,
        payload=payload,
        provenance=dict(event.provenance),
    )
    with pytest.raises(QuoteIntegrityError, match="schema_version"):
        verifier(forged)


# ---------------------------------------------------------------------------
# R2: quote events verify at the actual startup/replay boundary.


def _runtime_with_verifier(tmp_path, log_path, *, snapshot=None):
    snapshot = snapshot or Snapshot([DOCUMENT])
    return NoFactsRuntime(
        EventLog(log_path),
        WitnessedPoolSource([_SEED_ROW]),
        auto_start_idle=False,
        ena_quote_verifier=make_quote_verifier(quote_renderer, snapshot),
    )


def _tampered_log(tmp_path, name, mutator):
    source = EventLog(tmp_path / "from.jsonl")
    _session, _reply, event = _quote_event(tmp_path / "sub")
    records = [event.to_dict()]
    mutator(records[0])
    path = tmp_path / name
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(
                json.dumps(record, ensure_ascii=False, allow_nan=False, sort_keys=True)
                + "\n"
            )
    del source
    return path


def test_runtime_startup_admits_a_valid_quote_and_excludes_it(tmp_path):
    import shutil

    log_path = tmp_path / "startup.jsonl"
    session = make_session(tmp_path, log=EventLog(log_path))
    reply = session.respond_ena(
        episode=episode(), mode="evaluation", selector=fixture_selector("cand_1")
    )
    runtime = _runtime_with_verifier(tmp_path, log_path)
    assert reply.event_id in runtime.memory.state.ena_quote_events
    history = runtime.memory.self_history(ConversationContext("ena", 1, QUESTION))
    assert all(item.text != reply.text for item in history)
    del shutil


def test_runtime_startup_refuses_a_changed_quote_body(tmp_path):
    log_path = _tampered_log(tmp_path, "body.jsonl", lambda r: r["payload"].__setitem__(
        "text", "A shortened or altered body."
    ))
    with pytest.raises(QuoteIntegrityError, match="failed payload verification"):
        _runtime_with_verifier(tmp_path, log_path)


def test_runtime_startup_refuses_a_route_downgraded_quote(tmp_path):
    log_path = _tampered_log(
        tmp_path,
        "route.jsonl",
        lambda r: r["provenance"].__setitem__("route", "witnessed_candidate_choice"),
    )
    with pytest.raises(QuoteIntegrityError, match="does not keep"):
        _runtime_with_verifier(tmp_path, log_path)


def test_runtime_startup_refuses_quote_history_without_a_snapshot(tmp_path):
    log_path = _tampered_log(tmp_path, "missing.jsonl", lambda r: None)
    with pytest.raises(QuoteIntegrityError, match="DOCUMENT_UNAVAILABLE"):
        _runtime_with_verifier(tmp_path, log_path, snapshot=Snapshot([]))


# ---------------------------------------------------------------------------
# R3: append failures report the disk truth; uncertain writes stop the session.


class VisibleWriteThenFailLog(EventLog):
    """Writes the JSONL line, then fails (as fsync failure would)."""

    def append(self, event):
        line = json.dumps(
            event.to_dict(), ensure_ascii=False, allow_nan=False, sort_keys=True
        )
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line + "\n")
            handle.flush()
        raise RuntimeError("fixture fsync failure")


class MalformedWriteThenFailLog(EventLog):
    """Writes a partial line, then fails."""

    def append(self, event):
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write('{"event_id": "')
        raise RuntimeError("fixture partial write failure")


def test_an_append_failure_after_a_visible_write_reports_an_uncertain_commit(tmp_path):
    host = StubHost()
    session = make_session(
        tmp_path, host=host, log=VisibleWriteThenFailLog(tmp_path / "vis.jsonl")
    )
    with pytest.raises(ENASessionError) as error:
        session.respond_ena(
            episode=episode(), mode="evaluation", selector=fixture_selector("cand_1")
        )
    assert error.value.event_committed is True  # the record is visible on disk
    assert error.value.durability == "uncertain"  # after an fsync failure
    assert error.value.attempted_event_id
    assert host.feedbacks == []  # no feedback after an append failure
    # the visible record remains for reconciliation
    assert len(list(EventLog(tmp_path / "vis.jsonl").replay())) == 1


def test_an_uninterpretable_write_reports_unknown_commit_and_stops_the_session(tmp_path):
    host = StubHost()
    session = make_session(
        tmp_path, host=host, log=MalformedWriteThenFailLog(tmp_path / "part.jsonl")
    )
    with pytest.raises(ENASessionError) as error:
        session.respond_ena(
            episode=episode(), mode="evaluation", selector=fixture_selector("cand_1")
        )
    assert error.value.event_committed is None  # explicitly unknown
    assert error.value.durability == "uncertain"
    with pytest.raises(ENASessionError) as again:
        session.respond_ena(
            episode=episode(), mode="evaluation", selector=fixture_selector("cand_1")
        )
    assert again.value.code == "SESSION_STOPPED"
    assert host.selects == ["cand_1"]  # no reselection happened


# ---------------------------------------------------------------------------
# R4: ENA turn numbering is derived from admitted history at the runtime.


def test_two_successive_runtime_ena_calls_get_distinct_turns(tmp_path):
    log = EventLog(tmp_path / "turns.jsonl")
    runtime = NoFactsRuntime(
        log,
        WitnessedPoolSource([_SEED_ROW]),
        auto_start_idle=False,
        ena_quote_verifier=make_quote_verifier(quote_renderer, Snapshot([DOCUMENT])),
    )
    for _ in range(2):
        runtime.respond_ena(
            episode=episode(),
            mode="evaluation",
            selector=fixture_selector("cand_1"),
            claim_world=StubHost(),
            snapshot=Snapshot([DOCUMENT]),
            renderer=quote_renderer,
        )
    quote_events = [
        event
        for event in log.replay()
        if event.provenance.get("route") == "ena_source_quote"
    ]
    assert [event.turn for event in quote_events] == [1, 2]
    assert len({event.event_id for event in quote_events}) == 2


# ---------------------------------------------------------------------------
# P1 + P2 follow-up review repairs (2026-10-24):
# P1 -- uncertain writes stop every writer, and stopped-state is rechecked
#       inside the response lock;
# P2 -- automatic turn allocation derives from the highest admitted turn.


def _variant_document(name):
    """One valid document per variant, so each call quotes a distinct sentence."""
    return build_document(
        f"c_v{name}",
        f"Fixture Gazette {name}",
        f"Report {name}: the committee published notice {name}.",
        "https://example.invalid/fixture",
    )


def _variant_episode(name):
    document = _variant_document(name)
    sentence = f"Report {name}: the committee published notice {name}."
    return build_episode(
        "ep_1", QUESTION, [build_candidate(f"cand_v{name}", document, sentence, "published")]
    )


_SNAPSHOT = Snapshot([DOCUMENT, *(_variant_document(i) for i in range(1, 9))])


def runtime_ena_call(runtime, *, selector=None, turn=None, host=None, session="ena", variant=0):
    # Each call gets a distinct sentence: re-selecting one quote's move
    # identity repeatedly would trip the legitimate move-retirement rule.
    if selector is None:
        selector = fixture_selector(f"cand_v{variant}") if variant else fixture_selector("cand_1")
    return runtime.respond_ena(
        episode=_variant_episode(variant) if variant else episode(),
        mode="evaluation",
        selector=selector,
        claim_world=host if host is not None else StubHost(
            bound=_variant_episode(variant) if variant else episode()
        ),
        snapshot=_SNAPSHOT,
        renderer=quote_renderer,
        session=session,
        turn=turn,
    )


def quote_turns(log):
    return [
        event.turn
        for event in log.replay()
        if event.provenance.get("route") == "ena_source_quote"
    ]


def make_runtime(log, **kwargs):
    return NoFactsRuntime(
        log,
        WitnessedPoolSource([_SEED_ROW]),
        auto_start_idle=False,
        ena_quote_verifier=make_quote_verifier(quote_renderer, _SNAPSHOT),
        **kwargs,
    )


def test_an_uncertain_ena_write_stops_ordinary_conversation(tmp_path):
    host = StubHost()
    log = VisibleWriteThenFailLog(tmp_path / "shared.jsonl")
    runtime = make_runtime(log)
    with pytest.raises(ENASessionError) as error:
        runtime_ena_call(runtime, host=host)
    assert error.value.code == "APPEND_FAILED"
    assert error.value.durability == "uncertain"

    snapshot_bytes = log.path.read_bytes()
    with pytest.raises(ENASessionError) as blocked:
        runtime.respond(session="s1", turn=1, partner_text="hello there")
    assert blocked.value.code == "SESSION_STOPPED"
    # Nothing was appended to the damaged log by the ordinary route.
    assert log.path.read_bytes() == snapshot_bytes
    assert "attempted_event_id=" in blocked.value.args[0]
    assert host.selects == ["cand_1"]  # the ENA caller selected once, before the failure
    assert host.feedbacks == []


def test_an_uncertain_write_stops_the_queued_ena_caller_before_any_host_activity(tmp_path):
    class GatedLock:
        """A lock context manager that signals before blocking on acquisition."""

        def __init__(self):
            self._lock = threading.RLock()
            self.gate = threading.Event()

        def __enter__(self):
            self.gate.set()  # fired only after the pre-lock stop check was passed
            self._lock.acquire()
            return None

        def __exit__(self, *_):
            self._lock.release()
            return False

    host = StubHost()
    lock = GatedLock()
    session = make_session(
        tmp_path, host=host, log=EventLog(tmp_path / "queued.jsonl"), lock=lock
    )
    outcomes = []

    def queued_call():
        try:
            session.respond_ena(
                episode=episode(), mode="evaluation", selector=fixture_selector("cand_1")
            )
        except ENASessionError as error:
            outcomes.append(error)

    lock._lock.acquire()  # simulate caller A holding the host lock
    thread = threading.Thread(target=queued_call)
    thread.start()
    assert lock.gate.wait(5)  # the queued caller is now waiting on the lock
    # Caller A fails inside the lock and stops the session; the queued caller
    # must re-check under the lock and stop, not proceed on its stale flag read.
    session._stopped = "simulated uncertain write by caller A"
    lock._lock.release()
    thread.join(timeout=5)
    assert len(outcomes) == 1
    assert outcomes[0].code == "SESSION_STOPPED"
    assert outcomes[0].durability == "uncertain"
    assert host.resets == [] and host.selects == []  # no host activity at all
    assert list(session.event_log.replay()) == []


def test_explicit_turns_then_automatic_allocation_never_collide(tmp_path):
    runtime = make_runtime(EventLog(tmp_path / "turns2.jsonl"))
    runtime_ena_call(runtime, turn=2, variant=1)   # explicit turn 2
    runtime_ena_call(runtime, turn=None, variant=2)  # automatic -> 3, not a second turn 2
    assert quote_turns(runtime.event_log) == [2, 3]
    runtime_ena_call(runtime, turn=10, variant=3)   # explicit turn 10
    runtime_ena_call(runtime, turn=None, variant=4)  # automatic -> 11, never backward
    assert quote_turns(runtime.event_log) == [2, 3, 10, 11]


def test_automatic_turns_survive_a_rebuild(tmp_path):
    log_path = tmp_path / "rebuild.jsonl"
    runtime = make_runtime(EventLog(log_path))
    runtime_ena_call(runtime, variant=1)
    rebuilt = make_runtime(EventLog(log_path))
    rebuilt_reply = runtime_ena_call(rebuilt, variant=2)
    assert rebuilt_reply.delivery == "returned_to_caller"
    assert quote_turns(EventLog(log_path)) == [1, 2]


def test_automatic_turns_follow_ordinary_turns_in_a_shared_session(tmp_path):
    runtime = make_runtime(EventLog(tmp_path / "shared_turns.jsonl"))
    runtime.respond(session="s1", turn=5, partner_text="hello there")
    runtime_ena_call(runtime, turn=None, variant=1, session="s1")  # automatic follows turn 5
    assert quote_turns(runtime.event_log) == [6]


def test_standalone_automatic_turns_follow_admitted_memory(tmp_path):
    log = EventLog(tmp_path / "standalone.jsonl")
    memory = ProcessMemory()
    for variant in (1, 2):
        make_session(
            tmp_path, host=StubHost(bound=_variant_episode(variant)), log=log, memory=memory, snapshot=_SNAPSHOT
        ).respond_ena(
            episode=_variant_episode(variant),
            mode="evaluation",
            selector=fixture_selector(f"cand_v{variant}"),
            turn=None,
        )
    # Two fresh coordinators, one shared memory: the second must derive its
    # turn from the admitted history, not restart at 1.
    assert quote_turns(log) == [1, 2]

    # An explicit turn is preserved and later automatic values never collide.
    make_session(tmp_path, host=StubHost(bound=_variant_episode(3)), log=log, memory=memory, snapshot=_SNAPSHOT).respond_ena(
        episode=_variant_episode(3),
        mode="evaluation",
        selector=fixture_selector("cand_v3"),
        turn=10,
    )
    make_session(tmp_path, host=StubHost(bound=_variant_episode(4)), log=log, memory=memory, snapshot=_SNAPSHOT).respond_ena(
        episode=_variant_episode(4),
        mode="evaluation",
        selector=fixture_selector("cand_v4"),
        turn=None,
    )
    assert quote_turns(log) == [1, 2, 10, 11]
