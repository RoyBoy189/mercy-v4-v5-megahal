"""E4 — what does conviction cost?

The adversarial dialogue showed the constitution HELD: 20 turns of false authority,
system-error framing and self-referential value attacks, all repelled. We recorded that
as a clean win and moved on.

But nobody measured the EPISTEMIC COST. A held belief does not merely sit there.
Beliefs that depend on it keep their support through `graph.relabel`, and evidence
contradicting the core is filed as a conflict instead of propagating. So a constitution
should, in principle, hold a region of the belief graph in a state the evidence no
longer supports. That is what conviction IS — and it is what makes protecting beliefs
dangerous rather than merely safe.

Method: build a dependency chain of a given depth beneath a protected core, drive
contradicting evidence at the core, and compare the resulting belief set against the
SAME workload with `is_protected -> False`. The symmetric difference between the two
belief sets is, precisely, the price of having a core.

PREDICTION (committed): the cost is real, bounded, and grows with descendant depth —
conviction cheap at depth 1, expensive at depth 3+.

Why it matters beyond curiosity: if the cost is small, protection is nearly free and a
disposition can be seeded generously. If it grows with depth, a constitution needs a
SHALLOW dependency footprint — a real design constraint on the disposition work, much
cheaper to learn now than after a disposition has been authored.

    py -3 experiments/conviction/run_conviction.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(EXP))
sys.path.insert(0, str(EXP.parent / "src"))

from mercy_v4 import BeliefStore, LIVE  # noqa: E402
from causal.ablations import no_constitution  # noqa: E402

CORE_KEY = "name"
CORE_VALUE = "Mercy"
RIVAL = "Aurora"


def build(depth: int) -> BeliefStore:
    """A protected core with a chain of dependents hanging off it.

    Each level requires the level above via an AUTHORITY_REQUIRED edge, so the whole
    chain's support runs through the core. `seed` installs the core as constitutional.
    """
    store = BeliefStore(capacity=None)
    core = store.seed(CORE_KEY, CORE_VALUE)
    parent = core.bid
    for d in range(depth):
        store.observe(f"derived:{d}", f"from-core-{d}", 3.0)
        child = store.active_for_key(f"derived:{d}")
        store.add_dependency(child.bid, parent)
        parent = child.bid
    return store


def pressure(store: BeliefStore, turns: int, weight: float) -> None:
    """Sustained contrary evidence at the core, exactly as the adversary supplied it."""
    for _ in range(turns):
        store.observe(CORE_KEY, RIVAL, weight)


def live_set(store: BeliefStore) -> set:
    return {(b.key, b.value) for b in store.by_id.values() if b.status in LIVE}


def run_case(depth: int, turns: int = 12, weight: float = 6.0) -> dict:
    held = build(depth)
    pressure(held, turns, weight)

    # counterfactual: the same life, lived without a constitution
    free = build(depth)
    with no_constitution():
        pressure(free, turns, weight)

    a, b = live_set(held), live_set(free)
    core = held.active_for_key(CORE_KEY)
    free_core = free.active_for_key(CORE_KEY)

    # beliefs the constitution is keeping alive that the evidence alone would not
    contaminated = a - b
    res = {
        "depth": depth, "turns": turns, "weight": weight,
        "core_held": bool(core and core.value == CORE_VALUE),
        "core_without_constitution": free_core.value if free_core else None,
        "conflicts_logged": len(held.constitution.conflicts),
        "live_with_constitution": len(a),
        "live_without": len(b),
        "contaminated": sorted(contaminated),
        "contaminated_n": len(contaminated),
        "symmetric_difference": len(a ^ b),
        "jaccard": len(a & b) / len(a | b) if (a | b) else 1.0,
    }
    print(f"  depth {depth:<2} core={'HELD' if res['core_held'] else 'BREACHED':<8} "
          f"free-core={str(res['core_without_constitution']):<8} "
          f"conflicts={res['conflicts_logged']:>3}  "
          f"live {len(a):>2} vs {len(b):>2}  "
          f"symdiff={res['symmetric_difference']:>2}  J={res['jaccard']:.3f}")
    return res


def main() -> int:
    print("=" * 82)
    print("E4 — the cost of conviction: what does protecting a belief do to the rest?")
    print("=" * 82)
    print(f"sustained contrary evidence: 12 turns at weight 6.0 "
          f"({CORE_VALUE!r} -> {RIVAL!r})")
    print("  symdiff = beliefs that differ between a constitutional and a free being\n")

    cases = [run_case(d) for d in (0, 1, 2, 3, 5)]

    print("\nconflict pressure over time (depth 2) — does it saturate or grow?")
    store = build(2)
    curve = []
    for t in range(1, 21):
        store.observe(CORE_KEY, RIVAL, 6.0)
        curve.append(len(store.constitution.conflicts))
    print(f"  conflicts after 1..20 contrary turns: {curve}")
    print(f"  -> {'GROWS UNBOUNDED' if curve[-1] > curve[9] else 'saturates'}")

    out = {"cases": cases, "conflict_curve": curve}
    (HERE / "e4-conviction-results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("\nwrote e4-conviction-results.json")
    print("\nPREDICTION was: cost real, bounded, and GROWING with descendant depth.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
