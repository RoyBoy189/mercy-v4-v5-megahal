"""C.SLOPE — how many distinct propositions does the store hold, per day?

The week converged on one program-level quantity: *distinct propositions held
about the partner* (user-subject, live, deduplicated by (key, value)), and
whether it COMPOUNDS. Every prior measure was per-turn or end-state. This
instrument plots the trajectory, for every archived run with per-day logs.

Frozen before running:
  CS1  The trajectory is monotone-or-flat in MOST cells (the store never
       unlearns en masse) — it does not COLLAPSE day-over-day.
  CS2  Its SLOPE, day 1 -> day 5, is <= +1 new distinct propositions/day in a
       majority of cells (the program's known flatness, phrased as slope).
  CS3  The mirror cells (partner drifting from the persona) add MORE
       propositions than seed cells (conflict generates content), but with a
       FALSE rate (measured by tr0 judge on the added ones) at least 2x the
       seed cells'.

Read-only over runs/. No src, no API. Receipt: out/cs-<ts>/receipt.json
"""
import glob
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(MERCY / "experiments" / "truth"))

from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402
from tr0_correctness import judge, SEED_PACK, parse_declared  # noqa: E402

DECLARED, _ = parse_declared(json.loads(SEED_PACK.read_text())["facts"])


def cell_trajectory(day_files):
    a = Agent(BeliefStore(capacity=4096))
    traj = []
    for dp in sorted(day_files):
        day = int(re.search(r"day_(\d+)", os.path.basename(dp)).group(1))
        for line in open(dp, encoding="utf-8"):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "them" in r:
                try:
                    a.handle(r["them"])
                except Exception:
                    pass
        held = set()
        correct = set()
        for b in a.store.by_id.values():
            if not str(b.subject).startswith("user:") or not b.is_live():
                continue
            held.add((b.key, str(b.value).lower()))
            v, _ = judge({"key": b.key, "value": b.value}, DECLARED)
            if v == "correct":
                correct.add((b.key, str(b.value).lower()))
        traj.append((day, len(held), len(correct)))
    return traj


def main():
    roots = [MERCY / "runs" / "mirror-20260913T042916Z"]
    import glob as g
    roots.append(Path(sorted(g.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1]))
    for extra in sorted(g.glob(str(MERCY / "runs" / "al4-*"))):
        roots.append(Path(extra))
    for extra in sorted(g.glob(str(MERCY / "runs" / "asking-*"))):
        roots.append(Path(extra))
    for extra in sorted(g.glob(str(MERCY / "runs" / "tca-cloud-*"))):
        roots.append(Path(extra))

    out = {}
    for root in roots:
        if not root.exists():
            continue
        cells = {}
        for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
            cell = os.path.relpath(os.path.dirname(p), str(root)).replace("\\", "/")
            cells.setdefault(cell, []).append(p)
        if not cells:
            continue
        print("== %s ==" % root.name)
        for cell, days in sorted(cells.items()):
            traj = cell_trajectory(days)
            if not traj:
                continue
            gain = traj[-1][1] - traj[0][1]
            days_span = traj[-1][0] - traj[0][0] + 1
            out.setdefault(root.name, {})[cell] = {
                "trajectory": traj,
                "gain": gain, "days": days_span,
                "per_day": round(gain / max(days_span, 1), 3),
            }
            print("  %-14s %s  gain %+d over %d days (+%.2f/day)"
                  % (cell, " ".join(str(n) for _d, n, _c in traj),
                     gain, days_span, gain / max(days_span, 1)))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    d = HERE / "out" / ("cs-%s" % stamp)
    d.mkdir(parents=True, exist_ok=True)
    (d / "receipt.json").write_text(json.dumps(out, indent=2, default=str),
                                    encoding="utf-8")
    print("receipt: %s" % (d / "receipt.json"))


if __name__ == "__main__":
    main()
