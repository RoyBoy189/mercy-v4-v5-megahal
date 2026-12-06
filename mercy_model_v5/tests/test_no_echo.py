"""2026-11-08 echo rule. Roy: "I want to get rid of all parroting and echoing period".
His answers: "Hard rule"; echo means "Any partner word, ever" (this session)."""
from __future__ import annotations

import socket

import pytest

from mercy_v5 import Candidate, ConversationContext, EventLog, NoFactsRuntime, PoolRow, WitnessedPoolSource
from mercy_v5.repetition import ECHO_RULE_VERSION, ConversationSurfaces, rejection_reason, word_stem


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("no network")
    monkeypatch.setattr(socket.socket, "connect", fail)


def cand(text):
    return Candidate("c", text, "ctx", "witnessed_pool", "c", "c", "c", ("c",))


SURF = ConversationSurfaces(("my garden is full of tomatoes", "do you like cooking"), ())


def test_content_word_from_an_earlier_partner_turn_is_echo():
    assert rejection_reason(cand("Tomatoes are great in a salad."), SURF) == "partner_word_echo"


def test_other_forms_of_a_partner_word_are_echo():
    assert word_stem("working") == word_stem("work") and word_stem("books") == word_stem("book")
    assert rejection_reason(cand("I love to cook on weekends."), SURF) == "partner_word_echo"
    assert rejection_reason(cand("A tomato salad sounds good."), SURF) == "partner_word_echo"


def test_two_word_phrase_from_any_partner_turn_is_echo():
    assert rejection_reason(cand("Do you ever travel far?"), SURF) == "partner_phrase_echo"


def test_line_with_no_partner_word_or_phrase_is_legal():
    assert rejection_reason(cand("I spent the morning painting a fence."), SURF) is None


def test_no_partner_turns_means_nothing_is_echo():
    assert rejection_reason(cand("Tomatoes are great in a salad."), ConversationSurfaces((), ())) is None


def test_runtime_never_says_an_echo_and_logs_the_rule(tmp_path):
    source = WitnessedPoolSource([
        PoolRow("t", "a", 1, "tell me about cats", "Cats are wonderful company.", "a->b"),
        PoolRow("t", "b", 1, "tell me about cats", "Tell me about yours first!", "a->b"),
        PoolRow("t", "c", 1, "tell me about cats", "Mine naps in the sun all day.", "a->b"),
    ])
    log = EventLog(tmp_path / "events.jsonl")
    with NoFactsRuntime(log, source, auto_start_idle=False) as runtime:
        reply = runtime.respond(session="s", turn=1, partner_text="tell me about cats")
    assert reply.text == "Mine naps in the sun all day."
    mercy = [e for e in log.replay() if e.kind == "mercy_turn"][0]
    assert mercy.provenance["echo_rule"] == ECHO_RULE_VERSION
