"""Tier-1 intake: inverted and interposed assertion forms.

Gated before shipping: `experiments/frontier/fr_tier1_gate.py`, receipt
`experiments/frontier/out/fl-tier1-20260918T142717Z` — 0 regressions, 768
toward gold, 0 other flips across 63,562 corpus rows. These pin the
motivating shapes from `experiments/frontier/STATE_INTAKE.md` and the two
negative guards the gate validated.
"""
from mercy_v4 import perception


def _agent():
    from mercy_v4.agent import Agent
    from mercy_v4.store import BeliefStore
    return Agent(BeliefStore(capacity=512))


def test_inverted_is_my():
    assert perception.tier1_assertion("austin is my city") == ("city", "austin")
    assert perception.tier1_assertion("arabic is actually my language") == (
        "language", "arabic")


def test_inverted_modal():
    assert perception.tier1_assertion("i think cusco might be my city") == (
        "city", "cusco")


def test_apposition():
    assert perception.tier1_assertion("probably a scientist, my job") == (
        "job", "a scientist")


def test_interposed():
    assert perception.tier1_assertion("my pet is, like, often a cat") == (
        "pet", "a cat")
    assert perception.tier1_assertion("i think my language might be french") == (
        "language", "french")


def test_guards():
    # value is a clause, not a noun phrase
    assert perception.tier1_assertion("i love my dog") is None
    # bare x is y with no possessive tail stays out (would swallow half of English)
    assert perception.tier1_assertion("the roaster's name is juniper") is None
    # canonical still owns its rows first
    assert perception.assertion("my favorite color is teal") == (
        "favorite color", "teal")


def test_tier1_writes_through_the_agent():
    a = _agent()
    r = a.handle("austin is my city")
    assert r.act != "abstain"
    b = a.store.active_for("city", a.about)
    assert b is not None and b.value == "austin"


def test_tier1_conflicting_hearsay_is_displaceable():
    """An inverted claim on a held key competes like any assertion."""
    a = _agent()
    a.handle("my city is leeds")       # canonical incumbent
    a.handle("austin is my city")      # tier-1 challenger
    a.handle("austin is my city")      # repeated: challenger displaces
    a.handle("austin is my city")
    b = a.store.active_for("city", a.about)
    assert b.value == "austin"
