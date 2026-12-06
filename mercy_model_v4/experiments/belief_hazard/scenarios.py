"""Deterministic world families that drive the v4 BeliefStore.

Each family is a class holding a per-seed RNG and internal ground truth. Its ``step``
method returns the next ``Observation`` (slot, value, weight, provenance, frequency).
The caller owns the loop and spell bookkeeping; this module decides only ground truth
and observed evidence.

Reversal in v4 requires the incoming evidence to overcome the incumbent's accumulated
weight (the stubbornness/hysteresis design). So drift is a *permanent* switch — the new
truth keeps being observed and accumulates — and corrections are heavy, so a held belief
yields. World constants are tuned in "what each family must produce".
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
    """Truth stays constant until a random early step, then permanently changes on one slot.

    The new value is then observed repeatedly (and first noted as a strong correction), so
    it accumulates and supersedes the stale incumbent — a real SUPERSEDE event.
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
                w = 3.0 * (w_pos + w_neg) + 5.0  # decisively above the incumbent (a real drift)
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
    """Truth stable, but some claims arrive secondhand at half weight.

    A weak secondhand claim that wins the slot is easily reversed by a later direct,
    full-weight input — so ``secondhand`` carries reversal hazard.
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
            return Observation(slot, wrong, 0.5, prov)
        return Observation(slot, self.truth[slot], 1.0, "input")


FAMILIES = {
    stable_world.name: stable_world,
    drift_world.name: drift_world,
    noise_world.name: noise_world,
    provenance_world.name: provenance_world,
}