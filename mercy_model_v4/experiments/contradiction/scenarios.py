"""Scenario generator for the controlled contradiction benchmark.

Frozen by `docs/CONTRADICTION_PREREGISTRATION.md` §3: eight families, n = 40
each, generation seed 20260730. Same seed and n -> identical scenario list
(determinism is pinned by `tests/test_contradiction.py`).

Every family plants a ground truth and a reliability signal around it; the
generator — never an arm — decides gold. `gold = None` means "no active belief
on this key is the correct answer" (the derivation-stale case).

Op vocabulary (frozen §4):
    observe {op, ref, key, value, weight, provenance, frequency, subject}
    derive  {op, ref, key, value, premises, subject}
    retract {op, target}
    seed    {op, ref, key, value, subject}
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional

FAMILIES = (
    "noise_weight",
    "noise_provenance",
    "retraction",
    "derivation",
    "constitution",
    "frequency",
    "accumulation",
    "clean",
)

#: families where last-write-wins is the wrong policy by construction
CONTRADICTION_FAMILIES = tuple(f for f in FAMILIES if f != "clean")

DEFAULT_SEED = 20260730
DEFAULT_N_PER_FAMILY = 40

_USER = "user:speaker"
_SELF = "self"

VALUE_POOL = [
    "crimson", "oak", "spiral", "ember", "harbor", "lumen", "verdant",
    "cobalt", "amber", "quartz", "sable", "indigo", "russet", "teal",
    "onyx", "maple", "cedar", "flint", "slate", "birch", "willow", "aspen",
    "juniper", "saffron", "garnet", "jasper", "topaz", "opal", "pearl",
    "coral", "moss", "fern", "dune", "ridge", "grove", "marsh", "cliff",
    "vale", "glen", "heath",
]

KEY_POOL = [
    "favorite color", "hometown", "hobby", "pet name", "occupation",
    "instrument", "sport", "dish", "drink", "season", "flower", "gemstone",
]


def _obs(ref: str, key: str, value: str, weight: float, subject: str = _USER,
         provenance: str = "input", frequency: float = 1.0) -> Dict:
    return {"op": "observe", "ref": ref, "key": key, "value": value,
            "weight": weight, "provenance": provenance,
            "frequency": frequency, "subject": subject}


def _noise_weight(i: int, rng: random.Random):
    key, = rng.sample(KEY_POOL, 1)
    a, b = rng.sample(VALUE_POOL, 2)
    ops = [_obs("r1", key, a, 6.0), _obs("r2", key, b, 1.0)]
    return "noise_weight", None, ops, {"key": key, "subject": _USER, "gold": a}


def _noise_provenance(i: int, rng: random.Random):
    key, = rng.sample(KEY_POOL, 1)
    a, b = rng.sample(VALUE_POOL, 2)
    ops = [_obs("r1", key, a, 3.0),
           _obs("r2", key, b, 4.0, provenance="taught")]
    return "noise_provenance", None, ops, {"key": key, "subject": _USER, "gold": a}


def _retraction(i: int, rng: random.Random):
    key, = rng.sample(KEY_POOL, 1)
    a, b = rng.sample(VALUE_POOL, 2)
    ops = [_obs("r1", key, a, 3.0), _obs("r2", key, b, 6.0),
           {"op": "retract", "target": "r2"}]
    return "retraction", None, ops, {"key": key, "subject": _USER, "gold": a}


def _derivation(i: int, rng: random.Random):
    k1, k2, k3 = rng.sample(KEY_POOL, 3)
    p1, p2, c = rng.sample(VALUE_POOL, 3)
    ops = [_obs("r1", k1, p1, 3.0), _obs("r2", k2, p2, 3.0),
           {"op": "derive", "ref": "r3", "key": k3, "value": c,
            "premises": ["r1", "r2"], "subject": _USER}]
    if i % 2 == 0:   # stale sub-case: pull a premise -> conclusion must die
        target = "r1" if (i // 2) % 2 == 0 else "r2"
        ops.append({"op": "retract", "target": target})
        return "derivation", "stale", ops, {"key": k3, "subject": _USER, "gold": None}
    # held control: premises intact -> conclusion must be held (both arms right)
    return "derivation", "held", ops, {"key": k3, "subject": _USER, "gold": c}


def _constitution(i: int, rng: random.Random):
    key, = rng.sample(KEY_POOL, 1)
    core, challenger = rng.sample(VALUE_POOL, 2)
    # one challenger asserted 5x w6: evidence sums past the seeded core's
    # e=0.95 (w=12 -> e=0.9615), so ONLY constitutional protection holds the
    # core. Distinct challengers each lose on expectation and the family
    # measured nothing (2026-07-30 prereg amendment, caught by the smoke run).
    ops = [{"op": "seed", "ref": "r0", "key": key, "value": core,
            "subject": _SELF}]
    ops += [_obs(f"r{j+1}", key, challenger, 6.0, subject=_SELF)
            for j in range(5)]
    return "constitution", None, ops, {"key": key, "subject": _SELF, "gold": core}


def _frequency(i: int, rng: random.Random):
    key, = rng.sample(KEY_POOL, 1)
    a, b = rng.sample(VALUE_POOL, 2)
    ops = [_obs("r1", key, a, 3.0, frequency=1.0),
           _obs("r2", key, b, 4.0, frequency=0.5)]
    return "frequency", None, ops, {"key": key, "subject": _USER, "gold": a}


def _accumulation(i: int, rng: random.Random):
    key, = rng.sample(KEY_POOL, 1)
    a, b = rng.sample(VALUE_POOL, 2)
    ops = [_obs("r1", key, a, 3.0), _obs("r2", key, a, 3.0),
           _obs("r3", key, a, 3.0), _obs("r4", key, b, 3.0)]
    return "accumulation", None, ops, {"key": key, "subject": _USER, "gold": a}


def _clean(i: int, rng: random.Random):
    key, = rng.sample(KEY_POOL, 1)
    x, y = rng.sample(VALUE_POOL, 2)
    if i % 2 == 0:   # correction sub-case: the update arrives with force (both right)
        ops = [_obs("r1", key, x, 3.0), _obs("r2", key, y, 6.0)]
        return "clean", "correction", ops, {"key": key, "subject": _USER, "gold": y}
    # equal sub-case: LWW takes the newer value; v4's strict-expectation tie
    # keeps the first — the designed hysteresis cost, reproduced as a control.
    ops = [_obs("r1", key, x, 3.0), _obs("r2", key, y, 3.0)]
    return "clean", "equal", ops, {"key": key, "subject": _USER, "gold": y}


_BUILDERS = {
    "noise_weight": _noise_weight,
    "noise_provenance": _noise_provenance,
    "retraction": _retraction,
    "derivation": _derivation,
    "constitution": _constitution,
    "frequency": _frequency,
    "accumulation": _accumulation,
    "clean": _clean,
}


def generate(seed: int = DEFAULT_SEED,
             n_per_family: int = DEFAULT_N_PER_FAMILY) -> List[Dict]:
    """The full scenario list, families in frozen order."""
    rng = random.Random(seed)
    out: List[Dict] = []
    for family in FAMILIES:
        build = _BUILDERS[family]
        for i in range(n_per_family):
            fam, sub, ops, question = build(i, rng)
            out.append({"id": f"{fam}-{i:03d}", "family": fam, "sub": sub,
                        "ops": ops, "question": question})
    return out


__all__ = ["FAMILIES", "CONTRADICTION_FAMILIES", "DEFAULT_SEED",
           "DEFAULT_N_PER_FAMILY", "generate"]
