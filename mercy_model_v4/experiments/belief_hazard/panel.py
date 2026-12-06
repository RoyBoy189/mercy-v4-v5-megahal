"""Build a survival-style panel of incumbent spells from scripted v4 worlds.

One spell per incumbent activation: a belief that takes the VALIDATED active slot on a
key and holds it until it is (a) reversed by a competing value (SUPERSEDE), or (b) still
holds at horizon / never reversed given enough exposure (survivor). Birth features are
read from the store immediately after activation — **no future information** enters the
predictors. The label is read from the future: reversed within ``K`` subsequent
slot-observations.

Censoring: an incumbent that sees fewer than ``K`` subsequent observations on its slot
(this includes the tail of the simulation) cannot be labelled ``0`` and is dropped; the
dropped count is reported. A reversed incumbent is an event regardless of distance.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from mercy_v4 import BeliefStore
from mercy_v4.beliefs import PROVISIONAL
from mercy_v4.view import pressure

from .scenarios import FAMILIES

N_SLOTS_DEFAULT = 4
T_DEFAULT = 200
K_DEFAULT = 3
CORE_SLOTS = (0,)


@dataclass
class Spell:
    family: str
    seed: int
    slot: int
    value: str
    born: int  # slot-step index at which this incumbent took the active slot
    features: Dict[str, float]
    event: Optional[int]  # 1 reversed within K slot-obs, 0 survivor, None censored
    event_any: Optional[int]  # 1 reversed at any point before horizon, 0 else, None censored


def _active_value(store: BeliefStore, key: str, subject: str) -> Optional[str]:
    a = store.active_for(key, subject)
    return a.value if a is not None else None


def extract_features(store: BeliefStore, key: str, subject: str, slot: int,
                     prior_activations: int) -> Dict[str, float]:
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


K_HORIZON_LOCAL = 1.0


def simulate_world(family_name: str, seed: int,
                   n_slots: int = N_SLOTS_DEFAULT, t: int = T_DEFAULT,
                   k: int = K_DEFAULT) -> Tuple[List[Spell], int]:
    """Run one seeded world; return (labelled/dropped spells, count dropped)."""
    wc = FAMILIES[family_name]
    world = wc(seed, n_slots, t)
    store = BeliefStore()
    subject = "self"

    # protect core slots (constitution never reverses under input)
    for slot in CORE_SLOTS:
        store.seed(f"k{slot}", "alpha", provenance="constitution", subject=subject)

    # active history per slot: the VALIDATED active value at each slot-step
    active_ring: Dict[int, List[str]] = {s: [] for s in range(n_slots)}
    spells: List[Spell] = []
    open_spell: Dict[int, Spell] = {}
    prior_activations: Dict[int, int] = {s: 0 for s in range(n_slots)}

    def open(slot: int, value: str, features: Dict[str, float]):
        sp = Spell(family_name, seed, slot, value,
                   born=len(active_ring[slot]), features=features, event=None, event_any=None)
        open_spell[slot] = sp
        spells.append(sp)

    # treat the seeded core incumbents as open spells from the start
    for slot in CORE_SLOTS:
        feats = extract_features(store, f"k{slot}", subject, slot, prior_activations[slot])
        open(slot, "alpha", feats)
        prior_activations[slot] += 1
        active_ring[slot].append("alpha")

    for _step in range(t):
        obs = world.step(store, _step)
        key = f"k{obs.slot}"
        store.observe(key, obs.value, obs.weight, provenance=obs.provenance,
                      subject=subject, frequency=obs.frequency)
        new_active = _active_value(store, key, subject)
        last = active_ring[obs.slot][-1] if active_ring[obs.slot] else None
        if new_active != last:
            # first incumbent on the slot, or a takeover: the new incumbent is born here.
            feats = extract_features(store, key, subject, obs.slot, prior_activations[obs.slot])
            open(obs.slot, new_active, feats)
            prior_activations[obs.slot] += 1
            active_ring[obs.slot].append(new_active)
        else:
            active_ring[obs.slot].append(last)

    # label spells from the future (two targets)
    dropped = 0
    for sp in spells:
        ring = active_ring[sp.slot]
        birth = sp.born
        reversal_at = None
        for j in range(birth + 1, len(ring)):
            if ring[j] != sp.value:
                reversal_at = j
                break
        exposure = len(ring) - 1 - birth
        # target 1: reversed within K slot-observations (short horizon)
        if reversal_at is not None:
            sp.event = 1 if (reversal_at - birth) <= k else 0
        elif exposure >= k:
            sp.event = 0
        else:
            sp.event = None
        # target 2: reversed at any point before horizon (right-censored at horizon)
        if reversal_at is not None:
            sp.event_any = 1
        elif exposure >= 1:
            sp.event_any = 0
        else:
            sp.event_any = None
            dropped += 1
    return spells, dropped


def build_panel(seeds: Sequence[int] = range(240), n_slots: int = N_SLOTS_DEFAULT,
                t: int = T_DEFAULT, k: int = K_DEFAULT) -> Tuple[List[Spell], Dict[str, int]]:
    spelled = []
    summary = {}
    for fam in FAMILIES:
        ev = dr = 0
        dropped_total = 0
        for seed in seeds:
            slist, dropped = simulate_world(fam, seed, n_slots, t, k)
            dropped_total += dropped
            for s in slist:
                if s.event is not None:
                    spelled.append(s)
                    if s.event == 1:
                        ev += 1
                    else:
                        dr += 1
        summary[fam] = {"events": ev, "survivors": dr, "dropped": dropped_total}
    return spelled, summary