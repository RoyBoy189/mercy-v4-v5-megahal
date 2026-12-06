from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from mercy_v5 import (
    Candidate, CandidateResourceError, ChoiceReceipt, ChooserWeights,
    ConversationContext, DeterministicChooser, Event, EventLog, NoFactsRuntime,
    PoolRow, PreparedCandidate, ProcessMemory, WitnessedPoolSource,
)
from mercy_v5.repetition import ConversationSurfaces, rejection_reason


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("no network is allowed in repetition regression tests")
    monkeypatch.setattr(socket.socket, "connect", fail)


def candidate(text, identity="new", kind="witnessed_pool", score=1.0):
    return Candidate(identity, text, "source context", kind, identity, identity,
                     "family", (identity,), retrieval_score=score)


def prior_memory(text, *, session="s"):
    memory = ProcessMemory()
    memory.rebuild([Event("old", "mercy_turn", session, 1, "mercy", 1.0,
                          {"text": text, "move_identity": "old-id"}, {"route": "test"})])
    return memory


def test_own_history_never_becomes_a_candidate_or_a_bonus():
    memory = prior_memory("The shelf needs another coat of oil.")
    context = ConversationContext("s", 2, "What about the shelf?")
    assert memory.state.mercy_turns["s"]  # The actual record still exists.
    assert memory.self_history(context) == []
    with pytest.raises(ValueError, match="removed"):
        ChooserWeights(self_history=0.1)
    with pytest.raises(ValueError, match="removed"):
        memory.prepare(PreparedCandidate(candidate("Another reply", kind="self_history"), ("old",)))
    receipt = DeterministicChooser().choose(context, memory.state, [
        candidate("Replay me", "replay", "self_history", 100), candidate("Try sanding the edges first.")])
    assert receipt.selected.candidate_id == "new"
    assert receipt.exclusions["replay"] == "self_reply_replay_removed"


@pytest.mark.parametrize("text", ["GO ON!", "Go on.", "go   on…"])
def test_different_ids_and_punctuation_do_not_reset_repetition(text):
    memory = prior_memory("Go on.")
    context = ConversationContext("s", 2, "And then?")
    receipt = DeterministicChooser().choose(context, memory.state,
        [candidate(text, "different-source", score=100), candidate("What changed after that?", "fresh")])
    assert receipt.selected.candidate_id == "fresh"
    assert receipt.exclusions["different-source"] == "already_said_surface"


@pytest.mark.parametrize("template", [
    'You mentioned “{}”.', 'What happened with “{}”?',
    'How do you feel about “{}”?', 'What would you like to do about “{}”?',
])
def test_all_four_pilot_echo_forms_are_excluded(template):
    quote = "Can you please say hello instead of quoting me?"
    surfaces = ConversationSurfaces((quote,), ())
    assert rejection_reason(candidate(template.format(quote)), surfaces) == "retired_quote_echo_form"


def test_literal_partner_echo_and_other_long_copy_wrappers_are_excluded():
    text = "Please stop repeating all my earlier messages back to me"
    surfaces = ConversationSurfaces((text,), ())
    assert rejection_reason(candidate(text.upper()), surfaces) == "partner_surface_echo"
    assert rejection_reason(candidate("Well, " + text + "."), surfaces) == "wrapped_partner_echo"


def test_small_lexical_edits_and_internal_duplicate_sentences_are_excluded():
    surfaces = ConversationSurfaces((), ("I really enjoy watching the rain through the window.",))
    assert rejection_reason(candidate("I really enjoy watching the gentle rain through the window."),
                            surfaces) == "near_duplicate_prior_reply"
    assert rejection_reason(candidate("The shelf needs another coat. The shelf needs another coat."),
                            ConversationSurfaces((), ())) == "repeated_sentence_within_reply"


@pytest.mark.parametrize("text", ["Go on. Go on.", "Yes! YES!", "You mentioned 'hello'."])
def test_short_repeat_and_ascii_quote_wrappers_are_also_excluded(text):
    assert rejection_reason(candidate(text), ConversationSurfaces((), ())) is not None


def test_unicode_repeat_detection_and_distinct_response_on_same_topic():
    memory = prior_memory("CAFÉ près de la fenêtre.")
    surfaces = ConversationSurfaces.from_state(ConversationContext("s", 2, "Tell me more"), memory.state)
    assert rejection_reason(candidate("cafe\u0301 près de la fenêtre!"), surfaces) == "already_said_surface"
    assert rejection_reason(candidate("The café opens at seven tomorrow."), surfaces) is None


def test_retrieval_replenishes_past_duplicate_source_ids_before_applying_limit():
    memory = prior_memory("That sounds peaceful.")
    pool = [PoolRow("test", str(i), 1, "tell me about cats", "That sounds peaceful.", "a->b")
            for i in range(60)]
    pool.append(PoolRow("test", "fresh", 1, "another context", "Mine often naps on a sunny windowsill.", "a->b"))
    context = ConversationContext("s", 2, "tell me about cats")
    replies = WitnessedPoolSource(pool).retrieve(context, memory.state, limit=1)
    assert [c.text for c in replies] == ["Mine often naps on a sunny windowsill."]


def test_own_previous_words_no_longer_drive_the_retrieval_query():
    source = WitnessedPoolSource([
        PoolRow("test", "first", 1, "wooden shelf", "Sand the edges before applying oil.", "a->b"),
        PoolRow("test", "second", 1, "sunny cat window", "A warm spot suits most cats.", "a->b"),
    ])
    left = source.retrieve(ConversationContext("s", 1, "zxqv", previous_mercy="sunny cat window"))
    right = source.retrieve(ConversationContext("s", 1, "zxqv", previous_mercy="wooden shelf"))
    assert [c.candidate_id for c in left] == [c.candidate_id for c in right]


def test_runtime_and_restart_never_replay_and_pool_exhaustion_emits_nothing(tmp_path):
    source = WitnessedPoolSource([
        PoolRow("test", "a", 1, "tell me about cats", "That sounds peaceful.", "a->b"),
        PoolRow("test", "b", 1, "tell me about cats", "THAT sounds peaceful!", "a->b"),
        PoolRow("test", "c", 1, "tell me about cats", "Try a sunny windowsill.", "a->b"),
    ])
    log = EventLog(tmp_path / "events.jsonl")
    with NoFactsRuntime(log, source, auto_start_idle=False) as runtime:
        first = runtime.respond(session="s", turn=1, partner_text="tell me about cats")
    with NoFactsRuntime(log, source, auto_start_idle=False) as restarted:
        second = restarted.respond(session="s", turn=2, partner_text="tell me about cats")
        assert first.text.casefold().rstrip(".!?") != second.text.casefold().rstrip(".!?")
        assert len(restarted.memory.state.mercy_turns["s"]) == 2
        with pytest.raises(CandidateResourceError, match="without echo or repetition"):
            restarted.respond(session="s", turn=3, partner_text="tell me about cats")
    assert [e.kind for e in log.replay()] == ["partner_turn", "mercy_turn", "partner_turn", "mercy_turn", "partner_turn"]


def test_custom_chooser_cannot_bypass_emission_policy(tmp_path):
    class UnsafeChooser:
        def choose(self, context, state, candidates):
            return ChoiceReceipt(candidate(context.current_partner), (), {}, 0.0, ())
    log = EventLog(tmp_path / "events.jsonl")
    source = WitnessedPoolSource([PoolRow("test", "a", 1, "hello", "A fresh reply.", "a->b")])
    runtime = NoFactsRuntime(log, source, chooser=UnsafeChooser(), auto_start_idle=False)
    with pytest.raises(CandidateResourceError, match="partner_surface_echo"):
        runtime.respond(session="s", turn=1, partner_text="hello")
    assert [e.kind for e in log.replay()] == ["partner_turn"]


def test_pilot_retirement_prevents_new_collection_before_creating_records(tmp_path):
    experiment = Path(__file__).resolve().parents[1] / "experiments/continuity_pick_learning_20261106"
    for command in ("run", "prepare", "dry-run"):
        destination = tmp_path / command
        result = subprocess.run([sys.executable, "-B", str(experiment / "run.py"), command,
                                 "--live", "--out", str(destination)],
                                capture_output=True, text=True, encoding="utf-8", timeout=20)
        assert result.returncode == 2
        assert "RETIRED" in result.stderr
        assert not destination.exists()
    script = (
        "import urllib.request; "
        "urllib.request.urlopen=lambda *a, **k: (_ for _ in ()).throw(AssertionError('network')); "
        "from provider import HTTPTransport; HTTPTransport()({})"
    )
    result = subprocess.run([sys.executable, "-B", "-c", script], cwd=experiment,
                            env=dict(os.environ), capture_output=True, text=True, timeout=20)
    assert result.returncode != 0 and "RetiredSupplyError" in result.stderr
    assert "AssertionError: network" not in result.stderr


def test_retired_pilot_read_only_verification_preserves_the_failed_result():
    experiment = Path(__file__).resolve().parents[1] / "experiments/continuity_pick_learning_20261106"
    result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(experiment / "run.py"),
                             "verify", "--out", str(experiment / "runs/gemma_pilot_001")],
                            capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["decision"] == "FEASIBILITY_SCREEN_NOT_MET"
    assert report["requests"]["attempts"] == 104
