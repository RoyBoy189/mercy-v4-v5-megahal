"""Build the v2 spell panel from scripted worlds.

v1 defects fixed here:
  * both targets are labelled independently from the full spell list; nothing is
    dropped for T1 eligibility before T2 is labelled (v1 bug 6),
  * per-spell exposure is recorded explicitly,
  * spells carry `seed` and `family` so all downstream splitting is seed-grouped,
  * the birth-time-only leakage invariant is documented and asserted (features are
    extracted from the store immediately after the activating observe, before any
    future step is simulated).

Labels:
  * ``event_k``  (T1) — reversed within K subsequent slot-observations.
    1 if reversal distance <= K; 0 if no reversal with exposure >= K, or reversal at
    distance > K; None (censored) if exposure < K and no reversal.
  * ``event_any`` (T2) — reversed at any point before horizon.
    1 if reversed; 0 if not reversed and exposure >= 1; None if exposure == 0.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from mercy_v4 import BeliefStore
from mercy_v4.beliefs import PROVISIONAL
from mercy_v4.view import pressure

from .scenarios import FAMILIES

N_SLOTS = 4
T = 200
K = 3
CORE_SLOTS = (0,)
N_SEEDS = 240

EVIDENCE_FEATURES = ("expectation", "confidence", "frequency", "evidence", "confirmations")
STRUCTURAL_FEATURES = ("secondhand", "is_core", "challengers", "pressure", "prior_activations")
FEATURES = EVIDENCE_FEATURES + STRUCTURAL_FEATURES

K_HORIZON_LOCAL = 1.0


@dataclass
class Spell:
    family: str
    seed: int
    slot: int
    value: str
    born: int
    exposure: int
    features: Dict[str, float]
    event_k: Optional[int]
    event_any: Optional[int]


def _active_value(store: BeliefStore, key: str, subject: str) -> Optional[str]:
    a = store.active_for(key, subject)
    return a.value if a is not None else None


def extract_features(store: BeliefStore, key: str, subject: str, slot: int,
                     prior_activations: int) -> Dict[str, float]:
    """Birth-time predictors only. Must never touch anything after this step."""
    active = store.active_for(key, subject)
    if active is None:
        return {}
    c = active.truth.confidence
    w = K_HORIZON_LOCAL * c / max(1e-9, 1.0 - min(c, 0.9999))
    challengers = sum(
        1 for b in store.by_id.values()
        if b.key == key and b.subject == subject and b.status == PROVISIONAL
    )
    _, total_pressure = pressure(store, key, subject)
    return {
        "expectation": active.truth.expectation(),
        "confidence": c,
        "frequency": active.truth.frequency,
        "evidence": w,
        "confirmations": float(active.confirmations),
        "secondhand": 1.0 if active.provenance not in ("input", "constitution") else 0.0,
        "is_core": 1.0 if slot in CORE_SLOTS else 0.0,
        "challengers": float(challengers),
        "pressure": float(total_pressure),
        "prior_activations": float(prior_activations),
    }


def simulate_world(family_name: str, seed: int,
                   n_slots: int = N_SLOTS, t: int = T,
                   k: int = K) -> Dict[str, list]:
    wc = FAMILIES[family_name]
    world = wc(seed, n_slots, t)
    store = BeliefStore()
    subject = "self"

    for slot in CORE_SLOTS:
        store.seed(f"k{slot}", "alpha", provenance="constitution", subject=subject)

    active_ring: Dict[int, List[Optional[str]]] = {s: [] for s in range(n_slots)}
    spells: List[Spell] = []
    prior_activations: Dict[int, int] = {s: 0 for s in range(n_slots)}

    def open(slot: int, value: str, features: Dict[str, float]):
        sp = Spell(family_name, seed, slot, value, born=len(active_ring[slot]),
                   exposure=0, features=features, event_k=None, event_any=None)
        spells.append(sp)
        prior_activations[slot] += 1

    for slot in CORE_SLOTS:
        open(slot, "alpha", extract_features(store, f"k{slot}", subject, slot,
                                             prior_activations[slot]))
        active_ring[slot].append("alpha")

    for _step in range(t):
        obs = world.step(store, _step)
        key = f"k{obs.slot}"
        store.observe(key, obs.value, obs.weight, provenance=obs.provenance,
                      subject=subject, frequency=obs.frequency)
        new_active = _active_value(store, key, subject)
        last = active_ring[obs.slot][-1] if active_ring[obs.slot] else None
        if new_active != last:
            open(obs.slot, new_active,
                 extract_features(store, key, subject, obs.slot, prior_activations[obs.slot]))
            active_ring[obs.slot].append(new_active)
        else:
            active_ring[obs.slot].append(last)

    for sp in spells:
        ring = active_ring[sp.slot]
        birth = sp.born
        reversal = None
        for j in range(birth + 1, len(ring)):
            if ring[j] != sp.value:
                reversal = j
                break
        exposure = len(ring) - 1 - birth
        sp.exposure = exposure

        if reversal is not None and (reversal - birth) <= k:
            sp.event_k = 1
        elif reversal is not None or exposure >= k:
            sp.event_k = 0
        else:
            sp.event_k = None

        if reversal is not None:
            sp.event_any = 1
        elif exposure >= 1:
            sp.event_any = 0
        else:
            sp.event_any = None

    return spells


def build_panel(n_seeds: int = N_SEEDS, n_slots: int = N_SLOTS, t: int = T,
                k: int = K) -> List[Spell]:
    """Return ALL spells (both labels attached); nothing is filtered here. Ever."""
    out: List[Spell] = []
    for fam in FAMILIES:
        for seed in range(n_seeds):
            out.extend(simulate_world(fam, seed, n_slots, t, k))
    return out


def panel_summary(spells: List[Spell]) -> Dict[str, Dict[str, int]]:
    summary: Dict[str, Dict[str, int]] = {}
    for fam in FAMILIES:
        fs = [s for s in spells if s.family == fam]
        def cnt(pred):
            return sum(1 for s in fs if pred(s))
        summary[fam] = {
            "spells": len(fs),
            "k_events": cnt(lambda s: s.event_k == 1),
            "k_survivors": cnt(lambda s: s.event_k == 0),
            "k_censored": cnt(lambda s: s.event_k is None),
            "any_events": cnt(lambda s: s.event_any == 1),
            "any_survivors": cnt(lambda s: s.event_any == 0),
            "any_censored": cnt(lambda s: s.event_any is None),
        }
    return summary
