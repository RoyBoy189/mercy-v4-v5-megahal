"""Dream: the deterministic session-end resolver.

Frozen decision procedure per (subject, key) slot (registry §Resolution
semantics; prereg Amendment 2 pins the mass formula and B-pt switching):

    candidates = values with surviving mass
    none            -> empty (nothing recorded)
    exactly one     -> commit via the store's public observe()
    top1 == top2    -> commit the more recent one (exact-tie rule)
    top1/top2 >= RATIO_MIN -> commit top1
    else            -> hold record; commit nothing (answers None)

Commits carry the winner's accumulated mass as weight, entering through
BeliefStore.observe() so constitution, JTMS cascade and forgetting all apply
unchanged. Dream never mutates status fields directly.
"""
from __future__ import annotations

from staging import RATIO_MIN


def decide(masses: dict[str, float], recency: dict[str, int],
           ratio_min: float = RATIO_MIN) -> tuple[str, str | None]:
    """Pure decision over {value: mass}. Returns ("commit", value) |
    ("empty", None) | ("hold", reason)."""
    live = {v: m for v, m in masses.items() if m > 0.0}
    if not live:
        return ("empty", None)
    if len(live) == 1:
        return ("commit", next(iter(live)))
    ordered = sorted(live.items(), key=lambda kv: (-kv[1], -recency.get(kv[0], 0)))
    (v1, m1), (v2, m2) = ordered[0], ordered[1]
    if m1 == m2:
        # exact tie: most recent ref wins (registry rule)
        recent = max((v1, v2), key=lambda v: recency.get(v, 0))
        return ("commit", recent)
    if m1 / m2 >= ratio_min:
        return ("commit", v1)
    return ("hold", "AMBIGUOUS_MASS")


def resolve_all(state, store=None):
    """Resolve every touched slot once. With a store, commits go through
    observe(); holds land in state.holds. Returns the decisions."""
    decisions = []
    for (subject, key) in sorted(state.slots.keys()):
        slot = state.slots[(subject, key)]
        masses = {vc: c.mass() for vc, c in slot.items()}
        recency = {vc: c.last_order() for vc, c in slot.items()}
        kind, value = decide(masses, recency)
        if kind == "commit" and store is not None:
            # commit carries the accumulated evidence mass as its weight;
            # one value per slot, so no store-side ranking occurs afterward
            store.observe(key, value, masses[value], subject=subject)
        elif kind == "hold":
            state.record_hold(subject, key, value)  # value == hold reason
        decisions.append({"subject": subject, "key": key, "kind": kind,
                          "value": value})
    return decisions
