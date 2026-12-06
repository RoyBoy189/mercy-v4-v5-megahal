"""Quantified language wires the frequency axis.

The causal harness measured the frequency dimension INERT (delta 0.000 on W1) —
but W1 never exercises f (every observation is f=1.0). W7 re-measured with
f != 1.0 in play: delta +0.667, load-bearing. These tests pin the wiring itself:
quantifier cues set f on the observation, the quantifier is not part of the
stored value, and unquantified assertions are unchanged (f=1.0).
"""

from __future__ import annotations

import pytest

from mercy_v4 import BeliefStore
from mercy_v4.agent import Agent
from mercy_v4.truth import Truth, revise


@pytest.fixture
def agent() -> Agent:
    return Agent(BeliefStore(capacity=256))


def test_unquantified_assertion_stays_purely_positive(agent):
    agent.handle("my sky is grey")
    b = agent.belief("sky")
    assert b.truth.frequency == 1.0


def test_sometimes_is_half_positive(agent):
    agent.handle("my sky is sometimes grey")
    b = agent.belief("sky")
    assert b.value == "grey"                      # quantifier is not the value
    assert b.truth.frequency == pytest.approx(0.5)


def test_rarely_is_mostly_negative(agent):
    agent.handle("my sky is rarely grey")
    b = agent.belief("sky")
    assert b.truth.frequency == pytest.approx(0.2)


def test_usually_is_mostly_positive(agent):
    agent.handle("my sky is usually grey")
    b = agent.belief("sky")
    assert b.truth.frequency == pytest.approx(0.85)


def test_frequency_steers_a_strong_challenger():
    """Same weight, different f: a strong challenger that is mostly
    counter-evidence must NOT displace the incumbent (W7 check b)."""
    s = BeliefStore()
    s.observe("k", "A", 3.0)
    t, _ = s.observe("k", "B", 6.0, frequency=1.0)
    assert t == "supersede_active"
    s = BeliefStore()
    s.observe("k", "A", 3.0)
    t, _ = s.observe("k", "B", 6.0, frequency=0.4)
    assert t == "create_needs_check_preserve_active"


def test_counter_evidence_erodes_the_incumbent():
    """NAL revision across mixed-f evidence: (w+=3, w-=0) revised with
    (w+=0, w-=3) lands at f=0.5, and a weak challenger then wins (W7 check c)."""
    s = BeliefStore()
    s.observe("k", "A", 3.0)
    s.observe("k", "A", 3.0, frequency=0.0)
    a = s.active_for_key("k")
    assert a.truth.frequency == pytest.approx(0.5)
    assert a.truth.expectation() == pytest.approx(0.5)
    t, _ = s.observe("k", "B", 1.0)
    assert t == "supersede_active"
    assert s.active_for_key("k").value == "B"


def test_revision_math_matches_nal():
    """The store-level result above is exactly NAL revision of the two truths."""
    merged = revise(Truth(1.0, 0.75), Truth(0.0, 0.75))
    assert merged.frequency == pytest.approx(0.5)
    assert merged.confidence == pytest.approx(6.0 / 7.0)


def test_ellipsis_strips_quantifier_from_value(agent):
    """"it's usually blue" must store value "blue" with f=0.85 — the quantifier
    is evidence-shape, not part of the value (was: value polluted on the
    ellipsis path while assertion() stripped correctly)."""
    agent.handle("my sky is grey")
    agent.handle("it's usually blue")
    blue = [b for b in agent.store.by_id.values() if b.key == "sky" and b.value == "blue"]
    assert blue, f"quantifier polluted the value: {[b.value for b in agent.store.by_id.values()]}"
    assert blue[0].truth.frequency == pytest.approx(0.85)


def test_learned_pattern_strips_quantifier_from_value(agent):
    agent.handle('teach: "i love X" -> preference')
    agent.handle("i love usually jazz")
    b = agent.belief("preference")
    assert b.value == "jazz"
    assert b.truth.frequency == pytest.approx(0.85)
