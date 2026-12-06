"""Contested keys — rivalry the being holds but could not previously report.

`view.conflicts` reads the CONSTITUTIONAL ledger, which `store._hold_conflict`
writes only when `constitution.is_protected` passes. Ordinary rivalry on a
non-core key produces `CREATE_NEEDS_CHECK_PRESERVE_ACTIVE` and leaves no trace
there, so `self:conflicts` answered "None" while the store held two live values
for `city`. These tests pin the read, the report, and the clarification route it
opens.
"""

from __future__ import annotations

import pytest

from mercy_v4 import view
from mercy_v4.agent import Agent
from mercy_v4.beliefs import PROVISIONAL, VALIDATED
from mercy_v4.store import BeliefStore
from mercy_v4.subject import SELF, user

ROY = user("roy")


def _two_rivals() -> BeliefStore:
    """A store holding two live values for `city`, incumbent first-written."""
    s = BeliefStore(capacity=999)
    s.observe("city", "a small studio in seoul", 3.0, subject=ROY)
    s.observe("city", "seoul", 3.0, subject=ROY)
    return s


# -- view.contested --------------------------------------------------------


def test_contested_finds_a_key_with_two_live_beliefs():
    s = _two_rivals()
    rows = view.contested(s, ROY)
    assert [k for k, _ in rows] == ["city"]
    assert {b.value for b in rows[0][1]} == {"a small studio in seoul", "seoul"}


def test_contested_puts_the_incumbent_first():
    """Callers name what is currently held without a second query."""
    s = _two_rivals()
    _key, rivals = view.contested(s, ROY)[0]
    assert rivals[0].status == VALIDATED
    assert rivals[0].value == "a small studio in seoul"
    assert all(b.status == PROVISIONAL for b in rivals[1:])


def test_contested_requires_the_subject_and_does_not_default_to_self():
    """The regression this signature exists to prevent: contested keys are
    overwhelmingly the USER's, and a `SELF` default would quietly return nothing
    while looking like it had checked."""
    s = _two_rivals()
    assert view.contested(s, ROY) != []
    assert view.contested(s, SELF) == []
    with pytest.raises(TypeError):
        view.contested(s)          # type: ignore[call-arg]


def test_an_uncontested_key_is_not_reported():
    s = BeliefStore(capacity=999)
    s.observe("city", "seoul", 3.0, subject=ROY)
    assert view.contested(s, ROY) == []


def test_a_superseded_rival_is_not_live_and_drops_out():
    """Repetition resolves rivalry — the store self-corrects, and once it has,
    there is nothing left to ask about."""
    s = _two_rivals()
    s.observe("city", "seoul", 3.0, subject=ROY)      # accumulates, supersedes
    assert s.active_for("city", ROY).value == "seoul"
    assert view.contested(s, ROY) == []


def test_contested_can_be_scoped_to_one_key():
    s = _two_rivals()
    s.observe("pet", "a parrot", 3.0, subject=ROY)
    s.observe("pet", "a cat", 3.0, subject=ROY)
    assert [k for k, _ in view.contested(s, ROY, key="pet")] == ["pet"]


# -- the report ------------------------------------------------------------


def _agent_with_rivals() -> Agent:
    a = Agent(speaker="roy")
    a.store.observe("city", "a small studio in seoul", 3.0, subject=a.about)
    a.store.observe("city", "seoul", 3.0, subject=a.about)
    return a


def test_conflicts_no_longer_says_none_while_a_key_is_contested():
    """The reported gap: the store knew, the being denied it."""
    a = _agent_with_rivals()
    assert view.contested(a.store, a.about) != []
    r = a.handle("what tensions are you holding?")
    assert r.act == "self:conflicts"
    assert "None" not in r.text
    assert "city" in r.text


def test_ordinary_rivalry_is_labelled_apart_from_constitutional_conflict():
    """They mean opposite things: "I won't change this" vs "I don't know which"."""
    a = _agent_with_rivals()
    r = a.handle("what tensions are you holding?")
    assert "Unsettled" in r.text
    assert "I don't know which of these is right" in r.text
    # nothing has challenged the core, so that section must be absent
    assert "Against my core" not in r.text
    assert "I won't change these on evidence alone" not in r.text


def test_conflicts_still_reports_nothing_when_there_is_nothing():
    a = Agent(speaker="roy")
    r = a.handle("what tensions are you holding?")
    assert r.act == "self:conflicts"
    assert "None" in r.text


# -- the clarification route it opens --------------------------------------


def test_unsure_ends_by_asking_about_one_contested_key():
    a = _agent_with_rivals()
    r = a.handle("what are you unsure about?")
    assert r.act == "self:unsure"
    assert r.text.rstrip().endswith("?")
    assert a.awaiting_value_for == "city"


def test_answering_that_question_lands_on_the_right_slot():
    a = _agent_with_rivals()
    a.handle("what are you unsure about?")
    a.handle("seoul")
    assert a.store.active_for("city", a.about).value == "seoul"


def test_i_dont_know_is_not_stored_as_the_value():
    """Every DECLINE_CUES phrase passes `perception.resolvable_value`, and the
    awaiting path forces `strength="correction"` — so without the guard the being
    records, at weight 6, that the user's city is "i don't know"."""
    a = _agent_with_rivals()
    a.handle("what are you unsure about?")
    r = a.handle("i don't know")
    assert r.act == "clarify_declined"
    assert a.awaiting_value_for is None
    values = {b.value for b in view.beliefs_about(a.store, a.about)}
    assert "i don't know" not in values
    assert a.store.active_for("city", a.about).value == "a small studio in seoul"


def test_never_mind_cancels_without_writing():
    a = _agent_with_rivals()
    a.handle("what are you unsure about?")
    before = {b.bid for b in view.beliefs_about(a.store, a.about)}
    r = a.handle("never mind")
    assert r.act == "clarify_declined"
    assert a.awaiting_value_for is None
    assert {b.bid for b in view.beliefs_about(a.store, a.about)} == before


def test_an_unanswered_question_does_not_capture_a_later_utterance():
    """The staleness bug: the slot used to stay armed until some later short
    utterance happened to satisfy the bare-value guard, capturing it as a forced
    correction on a key the user had stopped talking about."""
    a = _agent_with_rivals()
    a.handle("what are you unsure about?")
    a.handle("what is my city?")            # user moves on; slot must drop
    assert a.awaiting_value_for is None
    a.handle("purple")
    assert a.store.active_for("city", a.about).value == "a small studio in seoul"


def test_a_second_question_replaces_the_first():
    a = _agent_with_rivals()
    a.handle("what are you unsure about?")
    a.handle("my pet is a parrot")
    a.handle("that's wrong")
    assert a.awaiting_value_for == "pet"


def test_decline_cues_are_inert_when_nothing_was_asked():
    """Guarded on a pending slot, so these stay ordinary input otherwise."""
    a = Agent(speaker="roy")
    assert a.handle("i don't know").act != "clarify_declined"


# -- R1: cue words inside explicit facts -----------------------------------
# Independent review (architecture_research_20260909/REVIEW.md) found the first
# version matched cues by SUBSTRING, before assertion dispatch, so an explicit
# fact containing "Never Mind" or "Skiptown" was consumed as a cancellation and
# the belief was lost. The delivered tests covered standalone controls only and
# missed the class entirely, which is why these exist.


def _pending_agent() -> Agent:
    """A fresh agent with a clarification question outstanding on `city`."""
    a = Agent(hint=False, speaker="roy")
    a.handle("My city is leeds.")
    a.handle("That's wrong")
    assert a.awaiting_value_for == "city"
    return a


@pytest.mark.parametrize("text,key,value", [
    ("My favorite song is Never Mind.", "favorite song", "mind"),
    ("My band is Never Mind and we tour.", "band", "mind and we tour"),
    ("My plan is to skip lunch.", "plan", "to skip lunch"),
])
def test_an_explicit_fact_containing_a_cue_is_stored_not_cancelled(text, key, value):
    """R1. The value asserted here is what the FROZEN parser yields — "Never"
    is a frequency cue and is stripped upstream, which is a separate,
    pre-existing extraction defect (review R3). What this pins is that the turn
    reaches assertion dispatch at all instead of being eaten as a control act."""
    a = _pending_agent()
    r = a.handle(text)
    assert r.act != "clarify_declined"
    held = a.belief(key)
    assert held is not None and held.value == value


def test_a_cue_substring_inside_a_value_does_not_cancel():
    """"Skiptown" contains "skip". The store keeps `leeds` because the two tie
    under the strict-`>` law, so the belief lands PROVISIONAL rather than
    active — the point is that the assertion was PARSED, not discarded."""
    a = _pending_agent()
    r = a.handle("My city is Skiptown.")
    assert r.act != "clarify_declined"
    assert "skiptown" in {b.value for b in view.contested(a.store, a.about)[0][1]}


@pytest.mark.parametrize("reply", [
    "i don't know", "not sure", "never mind", "skip", "never mind, sorry",
])
def test_standalone_control_acts_still_cancel(reply):
    """The other direction: the fix must not delete the feature."""
    a = _pending_agent()
    r = a.handle(reply)
    assert r.act == "clarify_declined"
    assert a.awaiting_value_for is None
    assert a.belief("city").value == "leeds"


# -- R2: preserve and remind -----------------------------------------------


def test_a_doubt_report_preserves_an_outstanding_question():
    """R2, decided as preserve-and-remind. A question already asked is not
    discarded because an uncertainty report happened to run."""
    a = Agent(hint=False, speaker="roy")
    a.store.observe("city", "a small terrace house", 3.0, subject=a.about)
    a.store.observe("city", "leeds", 3.0, subject=a.about)
    a.handle("My name is roy.")
    a.handle("That's wrong")
    assert a.awaiting_value_for == "name"

    r = a.handle("what do you doubt?")
    assert r.act == "self:unsure"
    assert "still waiting" in r.text
    assert "name" in r.text
    assert a.awaiting_value_for == "name"


def test_the_preserved_question_still_accepts_its_answer():
    a = Agent(hint=False, speaker="roy")
    a.store.observe("city", "a small terrace house", 3.0, subject=a.about)
    a.store.observe("city", "leeds", 3.0, subject=a.about)
    a.handle("My name is roy.")
    a.handle("That's wrong")
    a.handle("what do you doubt?")
    a.handle("roy")
    assert a.belief("name").value == "roy"


def test_with_nothing_pending_the_report_still_asks_about_a_rival():
    """Preserving must not disable the ask when there is nothing to preserve."""
    a = _agent_with_rivals()
    r = a.handle("what are you unsure about?")
    assert r.text.rstrip().endswith("?")
    assert a.awaiting_value_for == "city"


def test_an_assertion_still_drops_the_pending_slot():
    """The staleness fix stays in force: only introspection preserves."""
    a = _pending_agent()
    a.handle("My pet is a parrot.")
    assert a.awaiting_value_for is None
