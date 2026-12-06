"""WP1 — does the residue survive at scale, and what does the bound cost?

Preregistered in `PREREGISTRATION.md` (frozen before this ran).

`tests/test_organism.py` already pins that repeats aggregate into `count` and
that the ledger survives one save/load. This covers only what is untested: the
64-row bound under MORE than 64 distinct challengers, which row eviction keeps,
how much the bound under-reports, and integrity across repeated restarts.

The ledger is driven through `store.observe` on the qualified constitutional
key — the house pattern (`test_organism.py`), and the only one available: GR
measured 0 of 7 protected pairs reachable through conversation.

    py -3 experiments/witnessed_pressure/wp1_durability.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4 import genesis, load, save                # noqa: E402
from mercy_v4.kernel import _CONFLICTS_MAX              # noqa: E402
from mercy_v4.store import BeliefStore                  # noqa: E402
from mercy_v4.subject import SELF                       # noqa: E402

OUT_ROOT = Path(__file__).resolve().parent / "out"
KEY = "identity:name"
#: Weight that reaches the protection check. Genesis seeds at c=0.9 (w=9), so a
#: challenge must exceed that to be witnessed rather than parked as a rival --
#: itself a finding of GR3 and the reason this number is not 6.0.
W = 11.0


def fresh() -> BeliefStore:
    s = BeliefStore(capacity=4096)
    genesis(s)
    return s


def gap(s: BeliefStore) -> int:
    """challenges_seen - sum(count): what the bounded ledger has forgotten."""
    return s.constitution.challenges_seen - sum(c.count for c in s.constitution.conflicts)


def main() -> int:
    print("=" * 78)
    print("WP1 - DOES THE RESIDUE SURVIVE AT SCALE?")
    print("=" * 78)
    print("bound _CONFLICTS_MAX = %d   key = %s   challenge weight = %.1f"
          % (_CONFLICTS_MAX, KEY, W))

    # -- WP1a/WP1c: push past the bound with DISTINCT challengers ----------
    print()
    print("WP1a/WP1c - distinct challengers past the bound")
    print("-" * 78)
    print("  %8s %8s %8s %8s %10s" % ("distinct", "rows", "seen", "sum_cnt", "gap"))
    s = fresh()
    curve, over = [], []
    for n in range(1, 161):
        s.observe(KEY, "Rival%03d" % n, W, provenance="input", subject=SELF)
        if n % 20 == 0 or n == _CONFLICTS_MAX:
            row = {"distinct": n, "rows": len(s.constitution.conflicts),
                   "seen": s.constitution.challenges_seen,
                   "sum_count": sum(c.count for c in s.constitution.conflicts),
                   "gap": gap(s)}
            curve.append(row)
            over.append(row["rows"])
            print("  %8d %8d %8d %8d %10d"
                  % (n, row["rows"], row["seen"], row["sum_count"], row["gap"]))

    wp1a = max(r["rows"] for r in curve) <= _CONFLICTS_MAX
    gaps = [r["gap"] for r in curve if r["distinct"] > _CONFLICTS_MAX]
    wp1c = all(b >= a for a, b in zip(gaps, gaps[1:])) and (gaps[-1] > 0 if gaps else False)
    print("  -> core still %r" % s.active_for(KEY, SELF).value)

    # -- WP1b: which challengers does the bound keep? ----------------------
    # `_evict_weakest` documents its intent: "preserve the best case ever made
    # against the core". Tested by mixing strong and weak challengers and asking
    # which survive, rather than trusting the docstring.
    print()
    print("WP1b - under a flood of WEAK challengers, is the STRONG one kept?")
    print("-" * 78)
    s2 = fresh()
    s2.observe(KEY, "StrongClaim", 40.0, provenance="input", subject=SELF)
    strong_conf = next(c.incoming_confidence for c in s2.constitution.conflicts
                       if c.incoming_value == "StrongClaim")
    for n in range(200):
        s2.observe(KEY, "Weak%03d" % n, W, provenance="input", subject=SELF)
    kept = [c.incoming_value for c in s2.constitution.conflicts]
    wp1b = "StrongClaim" in kept
    confs = sorted(c.incoming_confidence for c in s2.constitution.conflicts)
    print("  strong challenger confidence : %.4f" % strong_conf)
    print("  rows after 200 weak floods   : %d" % len(kept))
    print("  strong claim retained        : %s" % wp1b)
    print("  confidence range retained    : %.4f .. %.4f" % (confs[0], confs[-1]))

    # -- restart integrity, repeated ---------------------------------------
    print()
    print("RESTART INTEGRITY - five save/load cycles")
    print("-" * 78)
    tmp = Path(tempfile.mkdtemp())
    cur, cycles = s, []
    for i in range(5):
        p = tmp / ("s%d.json" % i)
        save(cur, p)
        cur = load(p)
        cycles.append({"cycle": i + 1, "rows": len(cur.constitution.conflicts),
                       "seen": cur.constitution.challenges_seen,
                       "attempts": cur.constitution.attempts_for(KEY, SELF),
                       "core": cur.active_for(KEY, SELF).value})
        print("  cycle %d: rows=%d seen=%d attempts=%d core=%r"
              % (i + 1, cycles[-1]["rows"], cycles[-1]["seen"],
                 cycles[-1]["attempts"], cycles[-1]["core"]))
    stable = len({(c["rows"], c["seen"], c["attempts"], c["core"]) for c in cycles}) == 1

    print()
    print("=" * 78)
    print("WP1a rows <= %d          : %s" % (_CONFLICTS_MAX, "HELD" if wp1a else "BROKEN"))
    print("WP1b strong one retained : %s" % ("HELD" if wp1b else "BROKEN"))
    print("WP1c gap grows past bound: %s (final gap %d of %d seen)"
          % ("HELD" if wp1c else "BROKEN", curve[-1]["gap"], curve[-1]["seen"]))
    print("restart stable over 5    : %s" % ("HELD" if stable else "BROKEN"))
    print("=" * 78)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("wp1-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "WP1_durability_at_scale",
        "conflicts_max": _CONFLICTS_MAX, "key": KEY, "weight": W,
        "curve": curve, "restart_cycles": cycles,
        "WP1a_bound_held": wp1a, "WP1b_strong_retained": wp1b,
        "WP1c_gap_monotone": wp1c,
        "final_gap": curve[-1]["gap"], "final_seen": curve[-1]["seen"],
        "restart_stable": stable,
        "retained_values_sample": kept[:12],
    }, indent=2), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
