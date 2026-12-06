"""Regression pins for E4/E5 (pilot R1/R3).

E4: a conversational prefix ("Thank you. ") must not suppress a query in a
later sentence, and valence-only input still routes to valence.
E5: hedge cues bind to the sentence containing the asserted value, not the
whole utterance.

Both defects were measured before the fix (experiments/parser_probes/RESULT.md).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mercy_v4.agent import Agent
from mercy_v4 import perception


def test_prefixed_query_is_answered():
    a = Agent()
    a.handle("my favorite coffee is juniper")
    r = a.handle("Thank you. What is my favorite coffee?")
    assert r.act == "answer"
    assert "juniper" in r.text


def test_valence_alone_still_routes_to_valence():
    r = Agent().handle("thank you")
    assert r.act == "valence"


def test_hedge_in_later_sentence_does_not_weaken_assertion():
    a = Agent()
    a.handle("And my hobby is gardening. That probably explains the color choice.")
    b = a.store.active_for("hobby", subject=a.about)
    assert b is not None
    assert abs(b.truth.confidence - 0.75) < 1e-9  # confirmed, not weak


def test_hedge_inside_assertion_still_weak():
    a = Agent()
    a.handle("my hobby is probably gardening")
    b = a.store.active_for("hobby", subject=a.about)
    assert b is not None
    assert abs(b.truth.confidence - 0.50) < 1e-9


def test_scoped_strength_fallback_and_controls():
    assert perception.strength("actually my city is paris") == "correction"
    assert perception.scoped_strength("my city is paris. I guess that's new.",
                                      "paris") == "confirmed"
    # unresolvable value surface -> whole-text fallback
    assert perception.scoped_strength("maybe my city is paris", "xyz") == "weak"
