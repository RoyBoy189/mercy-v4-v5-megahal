"""Evidence-driven controller properties (selection can't be faked by params)."""

from __future__ import annotations

import random

from mercy_v4 import BeliefStore, SUPERSEDE_ACTIVE, VALIDATED, positive_evidence

TRIALS = 3000
_VALUES = ["a", "b", "c"]
_KEYS = ["k0", "k1"]


def test_supersede_iff_higher_expectation():
    """For arbitrary weights, a contradiction supersedes iff the challenger's
    expectation strictly exceeds the incumbent's — parameters decide the
    outcome correctly, they don't fake it."""
    rng = random.Random(11)
    for _ in range(TRIALS):
        w1, w2 = rng.uniform(0.5, 8.0), rng.uniform(0.5, 8.0)
        s = BeliefStore()
        s.observe("k", "X", w1)
        exp_inc = positive_evidence(w1).expectation()
        exp_chal = positive_evidence(w2).expectation()
        t, _ = s.observe("k", "Y", w2)
        assert (t == SUPERSEDE_ACTIVE) == (exp_chal > exp_inc)


def test_at_most_one_active_per_key():
    """Invariant: per key, at most one VALIDATED belief at any time."""
    rng = random.Random(12)
    for _ in range(TRIALS):
        s = BeliefStore()
        for _ in range(rng.randint(1, 12)):
            s.observe(rng.choice(_KEYS), rng.choice(_VALUES), rng.uniform(0.5, 8.0))
        for key in _KEYS:
            actives = [b for b in s.by_id.values() if b.key == key and b.status == VALIDATED]
            assert len(actives) <= 1


def test_deterministic_for_fixed_stream():
    def run():
        s = BeliefStore()
        s.observe("x", "a", 1.0)
        s.observe("x", "a", 3.0)
        s.observe("x", "b", 6.0)
        s.observe("x", "b", 1.0)
        return sorted(b.snapshot() for b in s.by_id.values())
    assert run() == run()
