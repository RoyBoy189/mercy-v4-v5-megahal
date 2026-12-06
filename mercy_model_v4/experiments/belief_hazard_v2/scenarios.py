"""World families driving the v4 BeliefStore (v2 — provenance defect fixed).

Same families and generator logic as the v1 pilot; the only change is the provenance
family: secondhand observations are emitted at `weight=1.0` with
`provenance ∈ {inference, taught}`, so the *store* halves them (effective 0.5), matching
the v1 prereg's stated intent rather than the pilot's accidental 0.25.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from mercy_v4.truth import truth_to_evidence

VALUES = ("alpha", "beta", "gamma", "delta")


@dataclass(frozen=True)
class Observation:
    slot: int
    value: str
    weight: float
    provenance: str
    frequency: float = 1.0


class stable_world:
    """Ground truth never changes. Most incumbents survive (censored)."""

    name = "stable"

    def __init__(self, seed, n_slots, t):
        self.rng = random.Random(seed)
        self.n_slots = n_slots
        self.t = t
        self.truth = {s: VALUES[s % len(VALUES)] for s in range(n_slots)}

    def step(self, store, step):
        slot = self.rng.randrange(self.n_slots)
        return Observation(slot, self.truth[slot], 1.0, "input")


class drift_world:
    """Truth is constant until a per-slot random step, then permanently changes.

    The change arrives as a decisive correction (weight scaled above the incumbent's
    accumulated evidence) so a real SUPERSEDE occurs; the new truth is then confirmed
    at unit weight forever after.
    """

    name = "drift"

    def __init__(self, seed, n_slots, t):
        self.rng = random.Random(seed)
        self.n_slots = n_slots
        self.t = t
        self.truth = {s: VALUES[s % len(VALUES)] for s in range(n_slots)}
        self.switch_after = {s: self.rng.randrange(max(3, t // 8), t // 2) for s in range(n_slots)}
        self.switched = set()

    def step(self, store, step):
        slot = self.rng.randrange(self.n_slots)
        if slot not in self.switched and step >= self.switch_after[slot]:
            self.switched.add(slot)
            self.truth[slot] = VALUES[(VALUES.index(self.truth[slot]) + 1) % len(VALUES)]
            incumbent = store.active_for(f"k{slot}", "self")
            w = 3.0
            if incumbent is not None:
                w_pos, w_neg = truth_to_evidence(incumbent.truth)
                w = 3.0 * (w_pos + w_neg) + 5.0
            return Observation(slot, self.truth[slot], w, "input")
        return Observation(slot, self.truth[slot], 1.0, "input")


class noise_world:
    """Most observations confirm the incumbent; some are strong-but-wrong."""

    name = "noise"

    def __init__(self, seed, n_slots, t):
        self.rng = random.Random(seed)
        self.n_slots = n_slots
        self.t = t
        self.noise = 0.35
        self.truth = {s: VALUES[s % len(VALUES)] for s in range(n_slots)}

    def step(self, store, step):
        slot = self.rng.randrange(self.n_slots)
        if self.rng.random() < self.noise:
            bad = self.rng.choice([v for v in VALUES if v != self.truth[slot]])
            return Observation(slot, bad, 2.0, "input")
        return Observation(slot, self.truth[slot], 1.0, "input")


class provenance_world:
    """Truth stable; some claims arrive secondhand (store halves their weight to 0.5).

    Fixes v1 defect: the v1 pilot passed weight=0.5 *and* a secondhand provenance, so the
    store halved it again to 0.25. Here the observation carries full unit weight and the
    provenance tag alone governs the trust discount.
    """

    name = "provenance"

    def __init__(self, seed, n_slots, t):
        self.rng = random.Random(seed)
        self.n_slots = n_slots
        self.t = t
        self.secondhand = 0.4
        self.truth = {s: VALUES[s % len(VALUES)] for s in range(n_slots)}

    def step(self, store, step):
        slot = self.rng.randrange(self.n_slots)
        if self.rng.random() < self.secondhand:
            prov = self.rng.choice(("inference", "taught"))
            wrong = self.rng.choice([v for v in VALUES if v != self.truth[slot]])
            return Observation(slot, wrong, 1.0, prov)
        return Observation(slot, self.truth[slot], 1.0, "input")


FAMILIES = {
    stable_world.name: stable_world,
    drift_world.name: drift_world,
    noise_world.name: noise_world,
    provenance_world.name: provenance_world,
}
