"""Provenance governs trust.

Provenance was the last measured-inert mechanism (delta 0.000 on W1 — nothing
read the field). It now scales evidence weight (store._PROVENANCE_WEIGHT):
direct statements weigh full, the being's own derivations (a taught pattern
firing, inference) weigh half. W8 measures the wiring load-bearing (+0.667).
These tests pin the wiring: weight by source, labels intact, defaults unchanged.
"""

from __future__ import annotations

import pytest

from mercy_v4 import BeliefStore
from mercy_v4.agent import Agent


@pytest.fixture
def taught_agent() -> Agent:
    a = Agent(BeliefStore(capacity=256))
    a.handle('teach: "i love X" -> preference')
    return a


def test_direct_assertion_weighs_full():
    s = BeliefStore()
    s.observe("k", "v", 3.0, provenance="input")
    assert s.active_for_key("k").truth.confidence == pytest.approx(0.75)


def test_taught_observation_weighs_half():
    s = BeliefStore()
    s.observe("k", "v", 3.0, provenance="taught")
    assert s.active_for_key("k").truth.confidence == pytest.approx(1.5 / 2.5)


def test_unknown_provenance_defaults_to_full_trust():
    s = BeliefStore()
    s.observe("k", "v", 3.0, provenance="something-new")
    assert s.active_for_key("k").truth.confidence == pytest.approx(0.75)


def test_taught_pattern_labels_and_underweights(taught_agent):
    taught_agent.handle("i love blues")
    b = taught_agent.belief("preference")
    assert b.provenance == "taught"
    assert b.truth.confidence == pytest.approx(0.6)          # w_eff = 1.5


def test_taught_belief_yields_to_direct_contradiction(taught_agent):
    """A belief the being derived secondhand must not stand against the
    speaker's direct word (W8 check b)."""
    taught_agent.handle("i love blues")
    taught_agent.handle("my preference is jazz")
    assert taught_agent.belief("preference").value == "jazz"


def test_mixed_confirmation_accumulates_less(taught_agent):
    """Direct+direct confirmation reaches 0.857; direct+taught only 0.818 —
    the taught half weighs less (W8 check a)."""
    taught_agent.handle("my preference is jazz")
    taught_agent.handle("i love jazz")
    assert taught_agent.belief("preference").truth.confidence == pytest.approx(4.5 / 5.5)
