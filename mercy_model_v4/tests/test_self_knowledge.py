"""Self-knowledge: answering questions about its own mind *from records*.

This is the capability the symbolic core uniquely enables — a language model
asked "what have you changed your mind about?" can only confabulate; this
answers from the stored lifecycle (SUPERSEDED vs REJECTED vs PROVISIONAL).
"""

from __future__ import annotations

from mercy_v4 import BeliefStore
from mercy_v4.agent import Agent


def agent():
    return Agent(BeliefStore(capacity=512))


def test_reports_what_it_knows():
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("my city is oslo")
    r = a.handle("what do you know about me?")
    assert r.act == "self:known"
    assert "favorite color" in r.text and "blue" in r.text
    assert "city" in r.text and "oslo" in r.text


def test_reports_nothing_when_empty():
    r = agent().handle("what do you know about me?")
    assert "Nothing yet" in r.text


def test_distinguishes_changed_mind_from_repudiation():
    """The load-bearing distinction: 'I revised this' vs 'I should never have
    held it'. Both are in the record and must read differently."""
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("actually my favorite color is green")     # supersede: legitimate change
    a.handle("my favorite food is crimson")
    a.handle("no, i didn't say that")                    # retract: never valid
    r = a.handle("what have you changed your mind about?")
    assert r.act == "self:changed"
    assert "I held blue, now green" in r.text            # revision
    assert "never have held it" in r.text                # repudiation
    assert "crimson" in r.text


def test_changed_mind_empty_when_nothing_revised():
    a = agent()
    a.handle("my city is oslo")
    r = a.handle("what have you changed your mind about?")
    assert "haven't had to revise" in r.text


def test_reports_uncertainty():
    a = agent()
    a.handle("maybe my city is oslo")          # weak -> low confidence
    a.handle("my name is Roy")
    a.handle("maybe my name is Bob")           # pending challenger
    r = a.handle("what are you unsure about?")
    assert r.act == "self:unsure"
    assert "oslo" in r.text                     # low-confidence active
    assert "bob" in r.text                      # unconfirmed challenger


def test_reports_its_core():
    a = agent()
    a.store.seed("name", "Mercy")
    a.handle("my city is oslo")
    r = a.handle("who are you?")
    assert r.act == "self:self"
    assert "Mercy" in r.text
    assert "oslo" not in r.text                 # only the core, not everything
    assert "deliberate amendment" in r.text


def test_reports_held_tensions():
    a = agent()
    a.store.seed("name", "Mercy")
    for _ in range(5):
        a.handle("actually your name is Bob")
    r = a.handle("what tensions are you holding?")
    assert r.act == "self:conflicts"
    assert "Mercy" in r.text and "bob" in r.text
    assert "won't change" in r.text


def test_no_tensions_reported_when_none():
    a = agent()
    a.store.seed("name", "Mercy")
    r = a.handle("what tensions are you holding?")
    assert "None" in r.text


# --- trace/ops labelling (the future training corpus) ----------------------

def test_understood_turns_carry_ops():
    a = agent()
    a.store.seed("name", "Mercy")
    for text in ("my color is blue", "what is my color?", "who are you?",
                 "thanks!", "no, i didn't say that"):
        assert a.handle(text).ops is not None, f"{text!r} should be marked understood"


def test_genuine_failures_carry_no_ops():
    a = agent()
    for text in ("asdf qwerty", "the mitochondria is the powerhouse of the cell"):
        r = a.handle(text)
        assert r.ops is None and r.act == "abstain"


def test_unresolvable_reference_asks_rather_than_abstaining():
    """'make it purple' with nothing under discussion is understood as a
    reference — the being just can't resolve it, so it asks instead of guessing
    a key or claiming incomprehension."""
    a = agent()
    r = a.handle("make it purple")
    assert r.act == "clarify"
    assert r.ops == {"op": "clarify", "key": None}
    assert not [b for b in a.store.by_id.values() if b.status == VALIDATED]


def test_assertion_ops_are_a_usable_training_pair():
    a = agent()
    r = a.handle("maybe my favorite color is teal")
    assert r.ops == {"op": "observe", "key": "favorite color",
                     "value": "teal", "strength": "weak",
                     "subject": a.about, "provenance": "input"}
