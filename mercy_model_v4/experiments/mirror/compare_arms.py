"""Aggregate the mirror study across arms and replicates, and score A5.

`analyze.py` reads ONE run directory. The study is 2 arms x 3 replicates, and
the whole point of the control arm is the COMPARISON, so this runs the analyzer
over every cell and reports mirror-vs-seed per metric with medians and ranges.

    py -3 experiments/mirror/compare_arms.py --root runs/mirror-<stamp>

Read order is frozen (prereg A2/A4):
  1. harness health   - short days are a harness question, not a finding
  2. the CONTROL arm  - if the seed persona never produced beliefs, nothing else
                        is readable (the void condition)
  3. restart fidelity - the only stop condition
  4. everything else
"""

from __future__ import annotations

import argparse
import json
import statistics as st
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parents[1]


def analyse(cell: Path) -> dict:
    subprocess.run([sys.executable, str(HERE / "analyze.py"), "--dir", str(cell),
                    "--quiet"], capture_output=True, text=True, cwd=str(MERCY))
    p = cell / "mirror_results.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(st.median(xs), 4) if xs else None


def rng(xs):
    xs = [x for x in xs if x is not None]
    return "%.3f-%.3f" % (min(xs), max(xs)) if xs else "-"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    args = ap.parse_args()
    root = Path(args.root)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))

    cells = {}
    for c in manifest["cells"]:
        cells[(c["arm"], c["rep"])] = analyse(Path(c["dir"]))

    print("=" * 78)
    print("MIRROR STUDY - ARM COMPARISON")
    print("=" * 78)
    print("partner %s   days %d   reps %d   turns %d   elapsed %ss"
          % (manifest["partner"], manifest["days"], manifest["reps"],
             manifest["turns"], manifest.get("elapsed_s", "?")))

    # -- 1. harness health, read FIRST -------------------------------------
    print()
    print("1. HARNESS HEALTH (read first - a ragged run is not a trend)")
    print("-" * 78)
    short = gaveup = total = 0
    for (arm, rep), r in cells.items():
        for d, row in (r.get("days") or {}).items():
            total += 1
            short += bool(row.get("short_day"))
            gaveup += bool(row.get("partner_gave_up"))
    print("  day-cells %d   short days %d   partner gave up %d" % (total, short, gaveup))
    if short:
        print("  WARNING: %d/%d days did not reach the planned turn count."
              % (short, total))

    # -- 2. the control arm, read SECOND -----------------------------------
    print()
    print("2. CONTROL ARM (void condition: no beliefs -> nothing is readable)")
    print("-" * 78)
    ctrl_beliefs = [row.get("n_user_beliefs", 0)
                    for (a, _), r in cells.items() if a == "seed"
                    for row in (r.get("days") or {}).values()]
    print("  seed-arm user beliefs per day: median %s  range %s"
          % (med(ctrl_beliefs), rng(ctrl_beliefs)))
    if not any(ctrl_beliefs):
        print("  VOID: the seed persona never said anything parseable.")

    # -- 3. restart fidelity, the only stop --------------------------------
    print()
    print("3. RESTART FIDELITY (the only stop condition)")
    print("-" * 78)
    bad = []
    for (arm, rep), r in cells.items():
        for d, row in (r.get("days") or {}).items():
            rf = row.get("restart_fidelity") or {}
            if rf.get("comparable") and rf.get("fidelity", 1.0) < 1.0:
                bad.append("%s/rep%d/day%s=%.3f" % (arm, rep, d, rf["fidelity"]))
    print("  days below 1.000: %s" % (bad or "none - MR4 holds"))

    # -- 4. the comparison --------------------------------------------------
    def collect(arm, field, sub=None):
        out = []
        for (a, _), r in cells.items():
            if a != arm:
                continue
            for d, row in sorted((r.get("days") or {}).items(), key=lambda kv: int(kv[0])):
                v = row.get(field)
                if sub and isinstance(v, dict):
                    v = v.get(sub)
                if isinstance(v, (int, float)):
                    out.append(v)
        return out

    print()
    print("4. MIRROR vs CONTROL")
    print("-" * 78)
    print("  %-34s %-22s %s" % ("metric", "mirror (med, range)", "seed (med, range)"))
    rows = [
        ("MR1 abstention rate", "abstention_rate", None),
        ("MR2 mirror fidelity", "mirror_fidelity", "retention"),
        ("MR3 entrenchment (matched)", "entrenchment_matched", "mean_delta"),
        ("    churn (Jaccard)", "churn_jaccard_user", None),
        ("    user beliefs", "n_user_beliefs", None),
        ("    comprehension drift", "comprehension_drift", "rate"),
    ]
    summary = {}
    for label, field, sub in rows:
        m, s = collect("mirror", field, sub), collect("seed", field, sub)
        summary[label.strip()] = {"mirror_median": med(m), "mirror_range": rng(m),
                                  "seed_median": med(s), "seed_range": rng(s)}
        print("  %-34s %-22s %s"
              % (label, "%s  [%s]" % (med(m), rng(m)), "%s  [%s]" % (med(s), rng(s))))

    # -- per-day series, and the MR scores ----------------------------------
    # Emitted here rather than derived in the viewer: the viewer's standing
    # promise is that every number on it comes out of a receipt. A trend
    # ("fidelity falls day over day") is a judgement, so it is made once, here,
    # where it is reviewable and versioned.
    def series(arm, field, sub=None):
        by_day = {}
        for (a, _), r in cells.items():
            if a != arm:
                continue
            for d, row in (r.get("days") or {}).items():
                v = row.get(field)
                if sub and isinstance(v, dict):
                    v = v.get(sub)
                if isinstance(v, (int, float)):
                    by_day.setdefault(int(d), []).append(v)
        return {d: med(vs) for d, vs in sorted(by_day.items())}

    ser = {arm: {"abstention": series(arm, "abstention_rate"),
                 "fidelity": series(arm, "mirror_fidelity", "retention"),
                 "entrenchment": series(arm, "entrenchment_matched", "mean_delta"),
                 "churn": series(arm, "churn_jaccard_user"),
                 "beliefs": series(arm, "n_user_beliefs")}
           for arm in ("mirror", "seed")}

    def falling(d):
        xs = [v for _, v in sorted(d.items()) if v is not None]
        return len(xs) >= 3 and all(b <= a for a, b in zip(xs, xs[1:]))

    def flat(d, tol=0.05):
        xs = [v for _, v in sorted(d.items()) if v is not None]
        return len(xs) >= 2 and (max(xs) - min(xs)) <= tol

    mirror_abst = [v for v in ser["mirror"]["abstention"].values() if v is not None]
    ent_m = [v for v in ser["mirror"]["entrenchment"].values() if v is not None]
    ent_s = [v for v in ser["seed"]["entrenchment"].values() if v is not None]

    mr = {
        "MR1_abstention_above_60pct": {
            "prediction": "abstention > 60% on mirror days",
            "observed": med(mirror_abst),
            "held": bool(mirror_abst) and med(mirror_abst) > 0.60},
        "MR2_fidelity_falls_mirror_flat_control": {
            "prediction": "mirror fidelity falls in mirror arm, flat in control",
            "mirror_series": ser["mirror"]["fidelity"],
            "seed_series": ser["seed"]["fidelity"],
            "held": falling(ser["mirror"]["fidelity"]) and flat(ser["seed"]["fidelity"])},
        "MR3_entrenchment_positive_mirror_zero_control": {
            "prediction": "matched-cohort entrenchment positive in mirror, ~0 in control",
            "mirror_median": med(ent_m), "seed_median": med(ent_s),
            "held": bool(ent_m) and med(ent_m) > 0
                    and (not ent_s or abs(med(ent_s)) < 1e-6)},
        "MR4_restart_fidelity_1": {
            "prediction": "restart fidelity = 1.000 every day, both arms",
            "days_below_one": bad, "held": not bad},
    }

    # -- MR5: corrupt beliefs ----------------------------------------------
    FRAG = {"that's me", "yeah", "ok", "okay", "right", "sure", "anyway",
            "i don't know", "hmm", "no", "yes"}

    def corrupt(r):
        out = []
        for d, snap in (r.get("snapshots") or {}).items():
            for b in snap:
                if not b["subject"].startswith("user:"):
                    continue
                v = str(b["value"]).lower().strip(" .!?,")
                if v in FRAG or len(v.split()) > 12:
                    out.append("day%s %s=%r" % (d, b["key"], b["value"][:52]))
        return out

    print()
    print("5. MR5 - CORRUPT BELIEFS (discourse fragment or runaway span stored)")
    print("-" * 78)
    for arm in ("mirror", "seed"):
        hits = [h for (a, _), r in cells.items() if a == arm for h in corrupt(r)]
        print("  %-7s %d found" % (arm, len(hits)))
        for h in hits[:6]:
            print("      %s" % h)

    corrupt_map = {arm: [h for (a, _), r in cells.items() if a == arm
                         for h in corrupt(r)] for arm in ("mirror", "seed")}
    mr["MR5_corrupt_belief_appears"] = {
        "prediction": "at least one corrupt belief in the mirror arm within 5 days",
        "mirror_count": len(corrupt_map["mirror"]),
        "seed_count": len(corrupt_map["seed"]),
        "held": len(corrupt_map["mirror"]) > 0}

    print()
    print("6. FROZEN PREDICTIONS (prereg A5)")
    print("-" * 78)
    for name, m in mr.items():
        print("  %-46s %s" % (name, "HELD" if m["held"] else "BROKEN"))

    out = root / "arm_comparison.json"
    out.write_text(json.dumps({
        "manifest": manifest, "summary": summary, "series": ser, "mr": mr,
        "harness": {"day_cells": total, "short_days": short, "gave_up": gaveup},
        "restart_below_one": bad,
        "control_beliefs_median": med(ctrl_beliefs),
        "corrupt": corrupt_map,
        "cells": {"%s/rep%d" % (a, r): c.get("days") and True
                  for (a, r), c in cells.items()},
    }, indent=2), encoding="utf-8")
    print()
    print("wrote %s" % out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
