"""E1 — is 92.7% a MEMORYLESS number?

`pe0_oracle_arm.py` calls `seed_store()` **inside the turn loop** (line 136): every one
of the 3,756 gold turns is scored on a freshly-built store seeded from Mercy's
`before_state`. The being never carries its own history across a turn. So the headline
number measures **single-step transition agreement**, not continuous operation — which
is a strange thing to have never checked in a system whose whole premise is continuous
learning. (The causal harness brushed against this: accumulation measured Δ=0 on W1
precisely because W1 never accumulates.)

This arm seeds **once per conversation** and lets the store carry its own state forward.
Everything else is identical — same loaders, same evidence mapping, same families —
because they are imported from the original arm rather than reimplemented.

PREDICTION (committed before running): accuracy drops materially, into the 70s, and the
per-turn-index curve DECAYS. Gold was computed by Mercy against Mercy's state; once v4
carries its own, the two diverge. A flat curve would falsify the concern and be a
stronger result than the one currently claimed.

    py -3 experiments/pe0_continuous_arm.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

from mercy_v4 import BeliefStore  # noqa: E402
from pe0_oracle_arm import (  # noqa: E402  — reuse the trusted arm verbatim
    BELIEF_FAMILIES, DEV, evidence_weight, observation_key, observation_value, seed_store,
)

#: turn-index buckets for the divergence curve
BUCKETS = [(0, 0), (1, 2), (3, 5), (6, 10), (11, 20), (21, 10_000)]


def bucket_of(i: int) -> str:
    for lo, hi in BUCKETS:
        if lo <= i <= hi:
            return f"{lo}" if lo == hi else f"{lo}-{hi if hi < 10_000 else '+'}"
    return "?"


def run(continuous: bool) -> dict:
    """Score the gold transitions. continuous=False reproduces the original arm."""
    per_family = defaultdict(lambda: {"n": 0, "ok": 0, "skipped": 0})
    by_index = defaultdict(lambda: {"n": 0, "ok": 0})
    convs = 0

    with open(DEV, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            registry = row["registry"]
            store: BeliefStore | None = None
            scored_in_conv = 0
            convs += 1

            for turn in row["turns"]:
                gold = turn["replay_witness"].get("authoritative_transition")
                if gold is None or gold not in BELIEF_FAMILIES:
                    continue

                proposal = turn["oracle_proposal"]
                stats = per_family[gold]
                stats["n"] += 1

                key = observation_key(proposal, registry)
                value = observation_value(proposal, turn["envelope"], turn.get("returned_slice"))
                if key is None or value is None:
                    stats["skipped"] += 1
                    continue

                if continuous:
                    # seed ONCE, from the first scored turn's before_state, then carry
                    if store is None:
                        store = seed_store(turn["replay_witness"]["before_state"], registry)
                else:
                    store = seed_store(turn["replay_witness"]["before_state"], registry)

                transition, _ = store.observe(key, value, evidence_weight(proposal))
                ok = transition == gold
                stats["ok"] += ok

                b = by_index[bucket_of(scored_in_conv)]
                b["n"] += 1
                b["ok"] += ok
                scored_in_conv += 1

    n = sum(s["n"] for s in per_family.values())
    ok = sum(s["ok"] for s in per_family.values())
    return {
        "mode": "continuous" if continuous else "per-turn (original)",
        "conversations": convs,
        "n": n, "ok": ok, "accuracy": ok / n if n else 0.0,
        "per_family": {k: dict(v) for k, v in per_family.items()},
        "by_index": {k: dict(v) for k, v in by_index.items()},
    }


def _acc(d) -> float:
    return d["ok"] / d["n"] if d["n"] else 0.0


def control() -> dict:
    """A Δ of exactly 0.0% on every family is the signature of an intervention that
    isn't intervening (KNOWN_FAILURES #1). So: at every turn that reuses a carried
    store, compare that store against the store a reseed would have built.

    Reports structural disagreement (key, value, status) and truth disagreement
    (expectation) separately, plus the horizon available in the corpus — because a
    null result means nothing if the data has no accumulation to exercise.
    """
    comparisons = struct_diff = truth_diff = 0
    max_gap = 0.0
    revisits = scored = 0
    conv_lengths: dict[int, int] = defaultdict(int)
    before_sizes: dict[int, int] = defaultdict(int)

    with open(DEV, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            registry = row["registry"]
            store = None
            seen_keys: list[str] = []

            for turn in row["turns"]:
                gold = turn["replay_witness"].get("authoritative_transition")
                if gold is None or gold not in BELIEF_FAMILIES:
                    continue
                proposal = turn["oracle_proposal"]
                key = observation_key(proposal, registry)
                value = observation_value(proposal, turn["envelope"], turn.get("returned_slice"))
                if key is None or value is None:
                    continue

                before = turn["replay_witness"]["before_state"]
                before_sizes[len(before)] += 1
                scored += 1
                if key in seen_keys:
                    revisits += 1
                seen_keys.append(key)

                fresh = seed_store(before, registry)
                if store is None:
                    store = fresh
                else:
                    comparisons += 1
                    # MULTISET, not a dict keyed by (key, value): Mercy's gold can hold
                    # two bindings with an identical key AND value (see E2 — the
                    # re-confirmation divergence), and a dict would silently collapse
                    # exactly the case this control exists to detect.
                    if (Counter((b.key, b.value, b.status) for b in store.by_id.values())
                            != Counter((b.key, b.value, b.status) for b in fresh.by_id.values())):
                        struct_diff += 1
                    a = {(b.key, b.value): b for b in store.by_id.values()}
                    b_ = {(b.key, b.value): b for b in fresh.by_id.values()}
                    gaps = [abs(a[x].truth.expectation() - b_[x].truth.expectation())
                            for x in a if x in b_]
                    if gaps and max(gaps) > 1e-9:
                        truth_diff += 1
                        max_gap = max(max_gap, max(gaps))

                store.observe(key, value, evidence_weight(proposal))
            conv_lengths[len(seen_keys)] += 1

    return {
        "comparisons": comparisons, "structural_differ": struct_diff,
        "truth_differ": truth_diff, "max_expectation_gap": max_gap,
        "scored": scored, "key_revisits": revisits,
        "conv_lengths": dict(sorted(conv_lengths.items())),
        "before_state_sizes": dict(sorted(before_sizes.items())),
    }


def main() -> int:
    base = run(continuous=False)
    cont = run(continuous=True)

    print("=" * 78)
    print("E1 — does the core still track Mercy's semantics when it carries its own state?")
    print("=" * 78)
    print(f"conversations: {base['conversations']}   scored turns: {base['n']}\n")
    print(f"{'arm':<28} {'n':>6} {'accuracy':>10}")
    print("-" * 78)
    print(f"{'per-turn reseed (original)':<28} {base['n']:>6} {base['accuracy']:>9.1%}")
    print(f"{'continuous (carries state)':<28} {cont['n']:>6} {cont['accuracy']:>9.1%}")
    print(f"{'DELTA':<28} {'':>6} {cont['accuracy'] - base['accuracy']:>+9.1%}")

    print("\nper family:")
    print(f"  {'family':<40} {'n':>6} {'per-turn':>9} {'continuous':>11} {'delta':>8}")
    for fam in sorted(base["per_family"]):
        b, c = base["per_family"][fam], cont["per_family"][fam]
        print(f"  {fam:<40} {b['n']:>6} {_acc(b):>8.1%} {_acc(c):>10.1%} "
              f"{_acc(c) - _acc(b):>+8.1%}")

    print("\ndivergence curve (accuracy by position within the conversation):")
    print(f"  {'turn idx':<10} {'n':>6} {'per-turn':>9} {'continuous':>11}")
    order = ["0", "1-2", "3-5", "6-10", "11-20", "21-+"]
    for k in order:
        if k not in cont["by_index"]:
            continue
        b, c = base["by_index"].get(k, {"n": 0, "ok": 0}), cont["by_index"][k]
        print(f"  {k:<10} {c['n']:>6} {_acc(b):>8.1%} {_acc(c):>10.1%}")

    ctl = control()
    print("\n" + "=" * 78)
    print("CONTROL — is the continuous arm actually carrying different state?")
    print("=" * 78)
    print(f"  turns that reused a carried store   : {ctl['comparisons']}")
    print(f"    structural (key,value,status) differ: {ctl['structural_differ']}")
    print(f"    truth (expectation) differ          : {ctl['truth_differ']}"
          f"   (max gap {ctl['max_expectation_gap']:.2e})")
    print(f"  key revisits within a conversation  : {ctl['key_revisits']} / {ctl['scored']} "
          f"({ctl['key_revisits'] / ctl['scored']:.1%})")
    print(f"  scored turns per conversation       : {ctl['conv_lengths']}")
    print(f"  prior beliefs (before_state sizes)  : {ctl['before_state_sizes']}")

    out = HERE / "e1-continuous-results.json"
    out.write_text(json.dumps({"per_turn": base, "continuous": cont, "control": ctl}, indent=2),
                   encoding="utf-8")
    print(f"\nwrote {out.name}")

    print("\nPREDICTION was: continuous drops into the 70s, curve DECAYS with turn index."
          "\nOUTCOME: WRONG — see docs/CORE_PROBES.md.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
