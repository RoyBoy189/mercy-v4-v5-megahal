"""Guards the causal harness itself.

An instrument that cannot detect a mechanism known to be load-bearing, or that
invents effects where there are none, produces numbers that mean nothing. These
run the two controls (fast workloads only) and verify every patch restores.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "experiments" / "causal"))

from mercy_v4 import BeliefStore                       # noqa: E402
from mercy_v4.agent import Agent                       # noqa: E402
from mercy_v4.kernel import Constitution               # noqa: E402
from mercy_v4.truth import Truth                       # noqa: E402

import ablations                                       # noqa: E402
import workloads                                       # noqa: E402


def test_positive_control_is_detected():
    """Well-founded support is known load-bearing (its absence was a real bug).
    If the harness can't see it, the harness is broken."""
    base = workloads.W4_graph_integrity()
    with ablations.naive_support():
        ablated = workloads.W4_graph_integrity()
    assert base == 1.0
    assert base - ablated > 0.005, "harness failed to detect a known mechanism"


def test_negative_control_shows_no_effect():
    """The debug trace is append-only and never read by a decision. A non-zero
    delta here would mean the harness invents effects."""
    base = workloads.W5_correction_chain()
    with ablations.no_trace():
        ablated = workloads.W5_correction_chain()
    assert abs(base - ablated) < 1e-9, "harness invented an effect"


def test_accumulation_workload_actually_exercises_accumulation():
    """W1 could not test accumulation (single-step); W6 must be able to.
    Guards against re-introducing the design flaw where the ablation measured
    the workload rather than the system."""
    base = workloads.W6_accumulation()
    with ablations.no_accumulation():
        ablated = workloads.W6_accumulation()
    assert base == 1.0 and ablated == 0.0


@pytest.mark.parametrize("name", [
    "randomise_expectation", "no_accumulation", "naive_support", "no_constitution",
    "freeze_priority", "randomise_provenance", "ignore_frequency",
    "fixed_correction_weight", "no_trace",
])
def test_every_ablation_restores_state(name):
    """A patch that leaks would silently corrupt every later measurement."""
    ablation = getattr(ablations, name)
    before = (Truth.expectation, Constitution.is_protected,
              Agent._weight_for, BeliefStore._new_belief, BeliefStore._trim_trace)
    with ablation():
        pass
    after = (Truth.expectation, Constitution.is_protected,
             Agent._weight_for, BeliefStore._new_belief, BeliefStore._trim_trace)
    assert before == after, f"{name} did not restore what it patched"


def test_harness_does_not_perturb_the_being():
    """After every ablation has been entered and exited, normal behaviour is
    unchanged."""
    for name in ("randomise_expectation", "no_accumulation", "freeze_priority",
                 "ignore_frequency", "no_trace"):
        with getattr(ablations, name)():
            pass
    a = Agent(BeliefStore(capacity=64))
    a.handle("my favorite color is blue")
    a.handle("make it purple")
    a.handle("yes")  # CONFIRM-GATE re-pin: implicit correction, confirmed (experiments/confirm_gate)
    assert a.belief("favorite color").value == "purple"
