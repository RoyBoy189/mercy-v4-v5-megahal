"""F2c — does DEFERRED ranking beat turn-time ranking, or is perception settled?

Stop conditions were committed in `docs/FRAGMENT_RESEARCH_PREREG.md` (4f1ef53)
BEFORE this file existed. Both must hold:

    1. deferred_accuracy > deferred_uniform + 0.10
    2. deferred_accuracy > 0.473            (turn-time 37.3% + 10)

If either fails, perception is settled and the pivot executes.

THE DIFFERENCE FROM F2b, and it is the only one: the record is built from every
OTHER turn in the session — before *and* after — instead of only prior turns.
Scoring, data handling and the candidate set are imported from f2b so the two
conditions cannot drift apart in anything except what the record contains.

The signal deferral unlocks is CROSS-TURN VALUE GROUNDING: a later
"my hobby is bouldering" resolves an earlier "I'm really into bouldering".
Turn-time ranking structurally cannot see it. `regret.classify_correction`'s
MISGROUNDING mode is the same lookup, applied to corrections.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from f2b_record_ranker import Record, sessions  # noqa: E402
from mercy_v4 import perception as P  # noqa: E402


def keyed_turns(turns):
    """(key, value) for every turn carrying a keyed op, in order."""
    out = []
    for t in turns:
        ops = t.get("ops")
        if isinstance(ops, dict) and ops.get("key") and ops.get("value"):
            out.append((ops["key"], ops["value"]))
    return out


def build_record(pairs, skip_index: int) -> Record:
    """A record from every pair EXCEPT the one being scored (leave-one-out)."""
    r = Record()
    for i, (k, v) in enumerate(pairs):
        if i == skip_index:
            continue                      # never let a turn into its own record
        r.add(k, v)
    return r


def main() -> int:
    # Same decision set as F2b: a turn is scoreable iff it had a non-empty
    # record at TURN time (i.e. it was not the first keyed turn of its session).
    n = 0
    d_hit = d_top3 = 0
    d_uni = 0.0
    t_hit = 0
    t_uni = 0.0

    leak_checked = 0  # counts decisions whose leave-one-out was verified
    for _, turns in sessions():
        pairs = keyed_turns(turns)
        for i, (key, value) in enumerate(pairs):
            if i == 0:
                continue                  # no prior record at turn time -> F2b skipped it
            n += 1

            # --- turn-time condition (F2b), recomputed here for one table ----
            t_rec = Record()
            for k, v in pairs[:i]:
                t_rec.add(k, v)
            t_ranked = t_rec.rank(value)
            if t_ranked and t_ranked[0][0] == key:
                t_hit += 1
            t_uni += 1.0 / len(t_rec.order)

            # --- deferred condition (F2c): the whole session, minus this turn -
            d_rec = build_record(pairs, skip_index=i)
            # Leakage guard, checked on EVERY decision, not once in a test:
            # the held-out pair must be absent unless some OTHER turn
            # independently asserted the same (key, value).
            others = [p for j, p in enumerate(pairs) if j != i]
            if (key, value) not in others:
                assert P.canonical_key(value) not in d_rec.values.get(key, set()), (
                    f"leak: held-out {key}={value!r} reached its own record")
            leak_checked += 1
            d_ranked = d_rec.rank(value)
            if d_ranked and d_ranked[0][0] == key:
                d_hit += 1
            if key in [k for k, _ in d_ranked[:3]]:
                d_top3 += 1
            d_uni += 1.0 / max(1, len(d_rec.order))

    d_acc, d_base = d_hit / n, d_uni / n
    t_acc, t_base = t_hit / n, t_uni / n

    print("F2c — deferred (whole session, leave-one-out) vs turn-time\n")
    print(f"  same {n} decisions in both conditions\n")
    print(f"  {'condition':14s} {'uniform':>9s} {'accuracy':>9s} {'lift':>8s}")
    print(f"  {'turn-time':14s} {t_base:9.1%} {t_acc:9.1%} {t_acc-t_base:+8.1%}")
    print(f"  {'DEFERRED':14s} {d_base:9.1%} {d_acc:9.1%} {d_acc-d_base:+8.1%}")
    print(f"  {'deferred top-3':14s} {'':9s} {d_top3/n:9.1%}")

    c1 = d_acc > d_base + 0.10
    c2 = d_acc > 0.473
    print(f"\n  STOP 1  deferred > its uniform + 0.10   "
          f"({d_acc:.3f} > {d_base + 0.10:.3f})  {'PASS' if c1 else 'FAIL'}")
    print(f"  STOP 2  deferred > 0.473 (turn-time+10)  "
          f"({d_acc:.3f} > 0.473)  {'PASS' if c2 else 'FAIL'}")
    verdict = "PASS" if (c1 and c2) else "FAIL — perception is settled"
    print(f"\n  VERDICT: {verdict}")

    dest = Path(__file__).resolve().parent / "f2c_results.json"
    dest.write_text(json.dumps({
        "n": n,
        "turn_time": {"uniform": t_base, "accuracy": t_acc, "lift": t_acc - t_base},
        "deferred": {"uniform": d_base, "accuracy": d_acc, "lift": d_acc - d_base,
                     "top3": d_top3 / n},
        "stop_1_beats_own_uniform_by_10": c1,
        "stop_2_beats_turn_time_by_10": c2,
        "verdict": verdict,
    }, indent=2, sort_keys=True), encoding="utf-8")
    print(f"  wrote {dest.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
