"""Ignorance metric: what Mercy was offered vs. what it knows.

The label is deliberate: not "comprehension rate" (a parsing count) but the
trajectory of MEANINGFUL GAP. Each day of a mirror run, count partner facts
by their truth-token hits, ask which of them Mercy holds as beliefs by
day-end, and report the curve. A system that learns shows the gap close;
a system that merely runs shows it flat or widening.

Frozen measure:

    offered(d)  = count of turns on day d whose text contains a token from
                  the seed pack's fact values (the declared truths)
    held(d)     = count of those values that appear as an ACTIVE user belief
                  at day's end snapshot (belief.value contains the token)
    ignorance(d) = (offered_cumulative − held_cumulative) / offered_cumulative

  py -3 experiments/ignorance/ignorance_curve.py [run_dir]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

TOKEN = re.compile(r"[a-z][a-z'-]{2,}")
STOP = set("""the a an and or but if then than that this these those there here
of to in on at for from with without about into over under by as have has
had do does did done is are was were be been am i you he she it we they me
him her us them my your his its our their no not nor never yet so too very
more most less least much many few what which who whom whose when where why
how can could should would will shall may might must""".split())

def seed_values() -> set:
    pack = json.loads((REPO / "experiments/mirror/seed_pack.json")
                      .read_text(encoding="utf-8"))
    vals = set()
    TEXT = json.dumps(pack, ensure_ascii=False).lower()
    for w in TOKEN.findall(TEXT):
        if w in STOP or len(w) < 3:
            continue
        vals.add(w)
    return vals


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", nargs="?",
                    default=str(REPO / "runs/mirror-20260913T042916Z"))
    args = ap.parse_args()
    run = Path(args.run_dir)

    days = sorted(run.rglob("day_*.jsonl"))
    vals = seed_values()
    print(f"seed value tokens: {len(vals)}; days found: {len(days)}")

    cum_offered = set()
    out = []
    for dayfile in days:
        turns, snap = [], None
        for line in dayfile.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if "them" in r:
                turns.append(r["them"])
            if r.get("kind") == "day_end" and r.get("belief_snapshot"):
                snap = r["belief_snapshot"]
        offered = {v for t in turns
                   for v in vals
                   if v in TOKEN.findall(t.lower())}
        cum_offered |= offered
        held = set()
        if snap:
            heldvals = " ".join(b["value"].lower() for b in snap)
            held = {v for v in cum_offered if v in heldvals}
        out.append((dayfile.name, len(offered), len(cum_offered), len(held)))

    print(f"{'day':<14} {'offered':>7} {'cum':>5} {'held':>5} {'ignorance':>9}")
    for name, o, c, h in out:
        ig = (c - h) / c if c else 0.0
        print(f"{name:<14} {o:>7} {c:>5} {h:>5} {ig:>9.3f}")


if __name__ == "__main__":
    main()
