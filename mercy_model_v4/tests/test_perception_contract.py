"""The split's contract: ALL parsing lives in perception.py — including the
second-person forms, so a future learned parser replaces exactly one module."""

from __future__ import annotations

from mercy_v4 import BeliefStore
from mercy_v4.subject import SELF
from mercy_v4.agent import Agent
from mercy_v4 import perception


def test_self_assertion_parses_second_person():
    assert perception.self_assertion("your name is Mercy") == ("name", "Mercy".lower())
    assert perception.self_assertion("you're called Mercy") == ("name", "mercy")
    assert perception.self_assertion("your city was oslo") == ("city", "oslo")
    assert perception.self_assertion("my city is oslo") is None


def test_second_person_assertion_reaches_self_subject():
    a = Agent(BeliefStore(capacity=256))
    a.handle("your name is Mercy")
    assert a.self_belief("name") is not None
    assert a.self_belief("name").subject == SELF


def test_repudiation_negation_scopes_to_the_clause_holding_the_quote():
    """`'i said'` fires only when a negation binds IN ITS OWN CLAUSE.

    MEASURED 2026-09-20: the previous rule tested the whole utterance for a
    negation token, so an agreement and a re-assertion both retracted a held
    belief. Both carry a negation and both contain `i said`; only clause scope
    tells them from a genuine repudiation.
    """
    # agreement -- the sentence-initial `no` answers the PREVIOUS turn
    assert perception.repudiation("no, i think i said that") is False
    assert perception.repudiation("no i think i said that") is False
    assert perception.repudiation("no i said leeds") is False
    # re-assertion -- the negation sits in a different clause
    assert perception.repudiation("i said that already, nothing new") is False
    assert perception.repudiation("i said leeds and not york") is False
    # genuine repudiations still fire, including the adverb-broken forms that
    # caused the contiguous-match rule to be rejected in the first place
    assert perception.repudiation("that's not what i said") is True
    assert perception.repudiation("that's not actually what i said") is True
    assert perception.repudiation("that's not at all what i said") is True
    assert perception.repudiation("no, that's not what i said") is True
    # the non-`i said` cues are untouched
    assert perception.repudiation("i never said that") is True
    assert perception.repudiation("i didn't say that") is True
    assert perception.repudiation("you misheard me") is True
    # plain self-quotation and hypotheticals stay out
    assert perception.repudiation("i said leeds") is False
    assert perception.repudiation(
        "would i be correct if i said something was weird?") is False


def test_repudiation_agreement_does_not_retract_a_held_belief():
    """End to end: the defect cost a correct `city = leeds` when it fired."""
    a = Agent(BeliefStore(capacity=64))
    a.handle("my city is leeds")
    assert a.store.active_for("city", a.about).value == "leeds"
    a.handle("no, i think i said that")
    held = a.store.active_for("city", a.about)
    assert held is not None and held.value == "leeds"


def test_hedge_guard_runs_before_cue_leads_are_stripped():
    """`_HEDGE_LEAD` must see the RAW span.

    MEASURED 2026-09-21 (live Gemma run, fl-ask-20260921T022819Z): `probably` is in
    BOTH `_CUE_LEADS` and `_HEDGE_LEAD`, so stripping cue leads first removed the very
    marker the guard looks for. "it's probably just desynced. ..." became
    `city = just desynced` at CORRECTION strength, displacing a correct `leeds`.
    """
    assert perception.focus_assertion(
        "it's probably just desynced. what do you think we do now", "city") is None
    assert perception.focus_assertion("it's maybe leeds", "city") is None
    assert perception.focus_assertion("it's i think leeds", "city") is None
    # a real ellipsis correction still resolves
    assert perception.focus_assertion("it's leeds", "city") == ("city", "leeds", "correction")
    # and a cue lead that is NOT a hedge is still stripped from a real value
    assert perception.focus_assertion("it's definitely leeds", "city") == (
        "city", "leeds", "correction")
