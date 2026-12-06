"""E3 — is the belief store commutative?

NARS theory makes a prediction here, so this is a clean test of implementation against
theory. Evidence accumulation is ORDER-INVARIANT: w+ and w are sums, so revising
A-then-B and B-then-A must give identical truth values. But v4's *status* machinery has
no such guarantee — supersession lineage, who holds the active slot, `_repair_actives`,
and eviction under capacity all depend on the sequence in which evidence arrived.

For a being meant to accrete a stable disposition, this is the question of whether
THE SAME LIFE, LIVED IN A DIFFERENT ORDER, PRODUCES THE SAME PERSON.

Three levels of comparison, because they can come apart:

  L1  evidence conservation  total (w+, w) per (key, value) over ALL belief objects
  L1b live-only truth mass   the same idea computed over live beliefs only — kept
                             deliberately because it is CONFOUNDED by L2 (if the live
                             set moves with order, so does any sum over it) and reports
                             an accumulation failure that is really a labelling one
  L2  live belief set        Jaccard over (key, value) of live beliefs
  L3  status assignment      which belief holds VALIDATED on each key

PREDICTION (committed): L1 invariant; L2 near-invariant unbounded and BROKEN under
capacity; L3 broken in both. Concentrated on keys with three or more competing values.
If L1 ever fails, that is a real bug in `revise` and this experiment has already paid
for itself.

    py -3 experiments/commutativity/run_commutativity.py
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "src"))

from mercy_v4 import BeliefStore, LIVE, VALIDATED  # noqa: E402
from mercy_v4.truth import truth_to_evidence  # noqa: E402

SEED = 20260725
PERMUTATIONS = 24


def make_stream(n_keys: int, values_per_key: int, repeats: int, rng: random.Random):
    """A conversation-shaped stream: several keys, several competing values each,
    each assertion repeated so evidence genuinely accumulates."""
    stream = []
    for k in range(n_keys):
        for v in range(values_per_key):
            for _ in range(repeats):
                stream.append((f"key{k}", f"val{v}", rng.choice([1.0, 3.0, 6.0])))
    rng.shuffle(stream)
    return stream


def final_state(stream, capacity):
    store = BeliefStore(capacity=capacity)
    for key, value, weight in stream:
        store.observe(key, value, weight)
    live = [b for b in store.by_id.values() if b.status in LIVE]

    # L1 must be measured over ALL beliefs, aggregated per (key, value) — NOT over the
    # live set. Summing over live beliefs is confounded by L2: if the live set moves
    # with order, the sum moves too, and the metric reports an accumulation failure
    # that is really a labelling difference. Aggregating total evidence per (key, value)
    # asks the actual NARS question: is the evidence CONSERVED regardless of order?
    evidence: dict[tuple[str, str], float] = {}
    for b in store.by_id.values():
        w_plus, w_total = truth_to_evidence(b.truth)
        cur = evidence.get((b.key, b.value), (0.0, 0.0))
        evidence[(b.key, b.value)] = (cur[0] + w_plus, cur[1] + w_total)

    return {
        # L1: total evidence per (key, value), over every belief object
        "evidence": {k: (round(v[0], 6), round(v[1], 6)) for k, v in sorted(evidence.items())},
        # L1b: the older live-only scalar, kept to show the confound explicitly
        "live_truth_mass": round(sum(b.truth.frequency * b.truth.confidence for b in live), 9),
        # L2: which beliefs are alive
        "live_set": frozenset((b.key, b.value) for b in live),
        # L3: who holds the active slot per key
        "actives": frozenset((b.key, b.value) for b in store.by_id.values()
                             if b.status == VALIDATED),
    }


def jaccard(a: frozenset, b: frozenset) -> float:
    return len(a & b) / len(a | b) if (a | b) else 1.0


def run_case(name: str, n_keys: int, values_per_key: int, repeats: int, capacity) -> dict:
    rng = random.Random(SEED)
    base_stream = make_stream(n_keys, values_per_key, repeats, rng)
    ref = final_state(base_stream, capacity)

    l1_breaks = 0
    l1b_breaks = 0
    l2_scores, l3_scores = [], []
    for i in range(PERMUTATIONS):
        perm = list(base_stream)
        random.Random(SEED + i + 1).shuffle(perm)
        got = final_state(perm, capacity)
        if got["evidence"] != ref["evidence"]:
            l1_breaks += 1
        if got["live_truth_mass"] != ref["live_truth_mass"]:
            l1b_breaks += 1
        l2_scores.append(jaccard(ref["live_set"], got["live_set"]))
        l3_scores.append(jaccard(ref["actives"], got["actives"]))

    res = {
        "case": name, "capacity": capacity, "stream_len": len(base_stream),
        "keys": n_keys, "values_per_key": values_per_key,
        "l1_evidence_breaks": l1_breaks,
        "l1b_live_mass_breaks": l1b_breaks,
        "l2_live_jaccard_mean": sum(l2_scores) / len(l2_scores),
        "l2_live_jaccard_min": min(l2_scores),
        "l3_active_jaccard_mean": sum(l3_scores) / len(l3_scores),
        "l3_active_jaccard_min": min(l3_scores),
        "l3_identical": sum(1 for s in l3_scores if s == 1.0),
    }
    print(f"  {name:<30} L1 {l1_breaks:>2}/{PERMUTATIONS}  L1b {l1b_breaks:>2}/{PERMUTATIONS}   "
          f"L2 {res['l2_live_jaccard_mean']:.3f}   "
          f"L3 {res['l3_active_jaccard_mean']:.3f}  "
          f"(identical {res['l3_identical']}/{PERMUTATIONS})")
    return res


def main() -> int:
    print("=" * 82)
    print("E3 — the same life, lived in a different order: is it the same being?")
    print("=" * 82)
    print(f"{PERMUTATIONS} permutations per case, seed {SEED}")
    print("  L1  = evidence per (key,value) over ALL beliefs -- theory says INVARIANT")
    print("  L1b = live-only truth mass -- the CONFOUNDED metric, kept to expose the trap")
    print("  L2  = live set | L3 = active slot\n")

    cases = []
    print("unbounded (capacity=None) — no eviction:")
    cases.append(run_case("2 keys x 2 values", 2, 2, 3, None))
    cases.append(run_case("4 keys x 3 values", 4, 3, 3, None))
    cases.append(run_case("4 keys x 5 values (contested)", 4, 5, 3, None))

    print("\nbounded — eviction active, the mechanism most likely to break invariance:")
    cases.append(run_case("4 keys x 3 values, cap=12", 4, 3, 3, 12))
    cases.append(run_case("4 keys x 5 values, cap=8", 4, 5, 3, 8))
    cases.append(run_case("4 keys x 5 values, cap=4", 4, 5, 3, 4))

    (HERE / "e3-commutativity-results.json").write_text(
        json.dumps(cases, indent=2), encoding="utf-8")
    print("\nwrote e3-commutativity-results.json")
    print("\nPREDICTION was: L1 invariant; L2 near-invariant unbounded, broken under "
          "capacity; L3 broken in both.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
