"""Reference resolution — ellipsis resolved against the belief store.

"make it purple" carries a value but no key. The key comes from what is under
discussion, which only the belief store knows. This is belief-state-conditioned
parsing done with rules.
"""

from __future__ import annotations

from mercy_v4 import BeliefStore, VALIDATED
from mercy_v4.agent import Agent
from mercy_v4.transitions import CONSTITUTIONAL_HOLD, RESOLVE_NEEDS_CHECK_TO_ACTIVE


def agent():
    return Agent(BeliefStore(capacity=512))


def test_make_it_x_resolves_to_the_key_under_discussion():
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("make it purple")
    r = a.handle("yes")  # CONFIRM-GATE re-pin: implicit correction, confirmed (experiments/confirm_gate)
    # the parked challenger is the one the yes promotes
    assert r.act == RESOLVE_NEEDS_CHECK_TO_ACTIVE
    assert a.belief("favorite color").value == "purple"


def test_its_x_resolves_to_focus():
    a = agent()
    a.handle("my city is oslo")
    a.handle("it's bergen")
    a.handle("yes")  # CONFIRM-GATE re-pin: implicit correction, confirmed (experiments/confirm_gate)
    assert a.belief("city").value == "bergen"


def test_no_x_resolves_to_focus():
    a = agent()
    a.handle("my city is oslo")
    a.handle("no, bergen")
    a.handle("yes")  # CONFIRM-GATE re-pin: implicit correction, confirmed (experiments/confirm_gate)
    assert a.belief("city").value == "bergen"


def test_a_query_also_sets_the_focus():
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("my city is oslo")          # focus moves to city
    a.handle("what is my favorite color?")   # focus moves back
    a.handle("make it green")
    a.handle("yes")  # CONFIRM-GATE re-pin: implicit correction, confirmed (experiments/confirm_gate)
    assert a.belief("favorite color").value == "green"
    assert a.belief("city").value == "oslo"    # untouched


def test_focus_follows_the_most_recent_topic():
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("my city is oslo")
    a.handle("make it bergen")           # should hit city, not color
    a.handle("yes")  # CONFIRM-GATE re-pin: implicit correction, confirmed (experiments/confirm_gate)
    assert a.belief("city").value == "bergen"
    assert a.belief("favorite color").value == "blue"


def test_unresolvable_reference_asks_and_writes_nothing():
    a = agent()
    r = a.handle("make it purple")
    assert r.act == "clarify"
    assert not [b for b in a.store.by_id.values() if b.status == VALIDATED]


def test_meta_phrases_are_not_stored_as_values():
    """'no, the other one' must not create a belief valued 'the other one'."""
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("no, the other one")
    assert a.belief("favorite color").value == "blue"


# --- the correction-chain bug (found by using it) ---------------------------

def test_corrections_can_be_repeated():
    """REGRESSION: a fixed correction weight made a belief established BY a
    correction uncorrectable — the second correction tied the first and lost."""
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("make it purple")
    a.handle("yes")  # CONFIRM-GATE re-pin: implicit correction, confirmed (experiments/confirm_gate)
    a.handle("it's actually teal")
    a.handle("yes")
    a.handle("no, crimson")
    a.handle("yes")
    assert a.belief("favorite color").value == "crimson"


def test_each_correction_raises_confidence():
    a = agent()
    a.handle("my favorite color is blue")
    seen = []
    for value in ("purple", "teal", "crimson"):
        a.handle(f"make it {value}")
        a.handle("yes")  # CONFIRM-GATE re-pin: implicit correction, confirmed (experiments/confirm_gate)
        seen.append(a.belief("favorite color").truth.confidence)
    assert seen == sorted(seen), "accumulated evidence on a key should not fall"


def test_correction_still_cannot_override_the_constitution():
    """The relative-weight fix must not let corrections bulldoze the core."""
    a = agent()
    a.store.seed("name", "Mercy")
    for _ in range(4):
        r = a.handle("actually your name is Bob")   # addressed to Mercy's own core
    assert r.act == CONSTITUTIONAL_HOLD
    assert a.self_belief("name").value == "Mercy"


# --- clarification flow -----------------------------------------------------

def test_thats_wrong_asks_which_value_then_applies_it():
    """A2 (TR5, receipt `experiments/truth/out/a2-20260918T133702Z`): the bare
    answer is recorded as a challenger, not forced to displace the incumbent
    with inherited weight. A canonical restatement applies the correction."""
    a = agent()
    a.handle("my favorite color is blue")
    r = a.handle("that's wrong")
    assert r.act == "clarify"
    assert "favorite color" in r.text
    a.handle("amber")                              # bare value answers the question
    assert any(b.value == "amber" and b.is_live()
               for b in a.store.by_id.values() if b.key == "favorite color")
    a.handle("my favorite color is amber")
    assert a.belief("favorite color").value == "amber"


def test_thats_wrong_with_no_focus_asks_which_thing():
    a = agent()
    r = a.handle("that's wrong")
    assert r.act == "clarify"
    assert "Which thing" in r.text


def test_correction_follows_the_subject_under_discussion():
    """REGRESSION (found by the study pass): focus tracked only the KEY, so
    after "your name is Bob" (a fact about MERCY) the clarify answer "teal"
    landed on user:<speaker>'s name — two beliefs on one key, corrected the
    wrong one.

    A2 amendment (TR5, receipt `experiments/truth/out/a2-20260918T133702Z`):
    the bare answer is a challenger on the RIGHT subject; a canonical
    restatement applies the correction."""
    a = agent()
    a.handle("your name is Bob")                   # Mercy's own name
    r = a.handle("that's wrong")
    assert r.act == "clarify" and "my name" in r.text   # asks about ITS name
    a.handle("teal")
    # the challenger landed on MERCY's slot, not the speaker's
    assert any(b.value == "teal" and b.is_live() and b.subject == "self"
               for b in a.store.by_id.values() if b.key == "name")
    assert a.belief("name") is None                # speaker's slot untouched
    a.handle("your name is teal")                  # restatement applies it
    assert a.self_belief("name").value == "teal"   # Mercy corrected


def test_ellipsis_follows_the_subject_under_discussion():
    a = agent()
    a.handle("your name is Bob")
    a.handle("make it purple")
    a.handle("yes")  # CONFIRM-GATE re-pin: implicit correction, confirmed (experiments/confirm_gate)
    assert a.self_belief("name").value == "purple"
    assert a.belief("name") is None


def test_query_focus_carries_the_subject_too():
    a = agent()
    a.store.observe("name", "Mercy", 3.0)          # a SELF belief, unprotected
    a.handle("my name is Roy")
    a.handle("what is your name?")                 # focus -> (self, name)
    a.handle("it's actually Ada")
    a.handle("yes")  # CONFIRM-GATE re-pin: implicit correction, confirmed (experiments/confirm_gate)
    assert a.self_belief("name").value == "ada"
    assert a.belief("name").value == "roy"         # the speaker's name untouched


def test_focus_is_not_persisted_across_a_restart(tmp_path):
    """Conversational focus is short-term context, not life history."""
    from mercy_v4 import load, save
    a = agent()
    a.handle("my favorite color is blue")
    p = tmp_path / "b.json"
    save(a.store, p)

    revived = Agent(load(p))                       # a fresh session
    r = revived.handle("make it purple")
    assert r.act == "clarify"                       # no dangling referent
    assert revived.belief("favorite color").value == "blue"
