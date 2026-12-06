"""Mechanism-necessity harness.

For each claimed mechanism: run a fixed workload, then run it again with that ONE
mechanism frozen or randomised, and report the change.

    delta ~ 0   -> INERT: documented but not operative (a "clock register")
    delta large -> LOAD-BEARING, quantified

**The harness is only trustworthy if both controls land**: the positive control
(#3, a mechanism known load-bearing because its absence was a real bug) must show
a large delta, and the negative control (C−, the append-only debug trace) must show
exactly 0. Those are reported first; if either fails, every other number is void.

    py -3 experiments/causal/run_causal.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ablations import ABLATIONS  # noqa: E402
from workloads import WORKLOADS  # noqa: E402

INERT_EPS = 0.005


def main() -> int:
    print("=" * 78)
    print("MECHANISM-NECESSITY HARNESS - is the documented mechanism the operative one?")
    print("=" * 78)

    # baselines first, with nothing patched
    baselines = {}
    for wid, (desc, fn) in WORKLOADS.items():
        baselines[wid] = fn()
        print(f"  baseline {wid}  {desc:<38} = {baselines[wid]:.4f}")
    print()

    rows = []
    for label, wid, ablation, predicted in ABLATIONS:
        _, fn = WORKLOADS[wid]
        with ablation():
            ablated = fn()
        base = baselines[wid]
        delta = base - ablated
        verdict = "INERT" if abs(delta) < INERT_EPS else "load-bearing"
        rows.append({"mechanism": label.strip(), "workload": wid, "baseline": base,
                     "ablated": ablated, "delta": delta, "verdict": verdict,
                     "predicted": predicted})

    # --- controls first: the harness validates itself before reporting anything
    pos = next(r for r in rows if "[+ctrl]" in r["mechanism"])
    negs = [r for r in rows if "[-ctrl" in r["mechanism"]]
    print("CONTROLS (the harness is void if these fail)")
    print(f"  positive  {pos['mechanism']:<36} delta = {pos['delta']:+.4f}  "
          f"{'PASS' if pos['delta'] > INERT_EPS else 'FAIL - harness cannot detect a known mechanism'}")
    for n in negs:
        print(f"  negative  {n['mechanism']:<36} delta = {n['delta']:+.4f}  "
              f"{'PASS' if abs(n['delta']) < INERT_EPS else 'FAIL - invents effects'}")
    controls_ok = (pos["delta"] > INERT_EPS
                   and all(abs(n["delta"]) < INERT_EPS for n in negs))
    print(f"  => harness {'TRUSTED' if controls_ok else 'NOT TRUSTED'}")
    print()

    print(f"{'mechanism':<36} {'wl':<4} {'base':>7} {'ablated':>8} {'delta':>8}  {'verdict':<12} predicted")
    print("-" * 92)
    for r in rows:
        print(f"{r['mechanism']:<36} {r['workload']:<4} {r['baseline']:>7.4f} "
              f"{r['ablated']:>8.4f} {r['delta']:>+8.4f}  {r['verdict']:<12} {r['predicted']}")
    print()

    inert = [r for r in rows if r["verdict"] == "INERT" and "ctrl" not in r["mechanism"]]
    if inert:
        print("INERT mechanisms (documented but not operative - claims must be corrected):")
        for r in inert:
            print(f"  * {r['mechanism']}")
    else:
        print("No inert mechanisms found.")

    out = Path(__file__).resolve().parent / "results.json"
    out.write_text(json.dumps(
        {"controls_ok": controls_ok, "inert_epsilon": INERT_EPS, "results": rows},
        indent=2), encoding="utf-8")
    print(f"\nwrote {out}")
    return 0 if controls_ok else 1


if __name__ == "__main__":
    sys.exit(main())
