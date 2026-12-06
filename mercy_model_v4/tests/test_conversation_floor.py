"""Conversation-floor weekend fixes (2026-09-12 mirror evidence).

Live mirror day: 12/14 natural turns abstained, incl. greetings/closings and
affirmation-wrapped answers; one value-named correction ("it's not london,
it's leeds") fell through to the generic clarify. These tests pin:

- social turns get an acknowledgement (``social``), never the abstain lecture
- affirmation-wrapped bare values answer a pending clarify question
- value-directed corrections land on the key holding the wrong value
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mercy_v4.agent import Agent
from mercy_v4 import genesis


def seeded():
    a = Agent()
    genesis(a.store)
    return a


def test_greetings_and_closings_are_social_not_failures():
    a = seeded()
    for t in ("morning", "hi mercy"):
        assert a.handle(t).act == "social"
    for t in ("night", "ok that's enough for today"):
        assert a.handle(t).act == "social"


def test_social_writes_nothing():
    a = seeded()
    before = len(a.store.by_id)
    a.handle("morning")
    assert len(a.store.by_id) == before


def test_affirmation_wrapped_answers_land():
    """A2 (TR5 + `experiments/truth/out/a2-20260918T133702Z`): a bare slot
    answer is NOT a correction — it no longer inherits the incumbent's
    accumulated weight. It lands as a challenger; a canonical restatement
    makes it active."""
    a = seeded()
    a.handle("my favorite color is blue")
    a.handle("that's wrong")          # sets the pending question
    r = a.handle("teal yeah")          # affirm + value, the failure shape
    assert r.act != "abstain"
    # challenger recorded...
    assert any(b.value == "teal" and b.is_live()
               for b in a.store.by_id.values() if b.key == "favorite color")
    # ...and a canonical restatement lands it
    a.handle("my favorite color is teal")
    assert a.store.active_for("favorite color", a.about).value == "teal"


def test_value_directed_correction_finds_the_key():
    a = seeded()
    a.handle("my city is london")
    r = a.handle("actually it's not london, it's leeds")
    assert r.act == "supersede_active"
    assert a.store.active_for("city", a.about).value == "leeds"


def test_value_correction_without_record_abstains_honestly():
    a = seeded()
    r = a.handle("actually it's not berlin, it's oslo")
    assert "don't have" in r.text  # honest: nothing held under 'berlin'


def test_ambiguous_correction_still_clarifies_on_multiple_matches():
    a = seeded()
    a.handle("my city is london")
    a.handle("my favorite coffee shop is london")   # two slots hold 'london'
    r = a.handle("actually it's not london, it's leeds")
    assert r.act == "clarify"


def test_unparseable_still_abstains():
    a = seeded()
    # askable fragments (name a known key) ASK — that is the ask channel; the
    # hard requirement is they never write a belief blindly
    r = a.handle("still working late")
    assert r.act in ("abstain", "clarify")
    assert a.store.active_for("work", a.about) is None
    r = a.handle("i think i like quiet music, probably")
    assert r.act == "abstain"   # no key extractor for 'i like X' — stays honest
