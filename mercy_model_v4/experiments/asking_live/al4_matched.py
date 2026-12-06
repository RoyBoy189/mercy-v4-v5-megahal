"""AL1 — does asking pay off when someone can actually answer?

Preregistered in `PREREGISTRATION.md` + Amendment 1 (frozen before this ran).

The independent language-learning study built the asking mechanism and measured
it against a NON-ADAPTIVE replay: 12 questions, 11 unresolved, zero learned
rules -- because nobody answered. This supplies the missing answerer.

Four arms, all on the mirror persona, against the completed baseline:

    a05       alpha 0.05, random    ~2 questions/day
    a15       alpha 0.15, random    ~5 questions/day
    a40       alpha 0.40, random    ~15 questions/day
    targeted  alpha 1.00, budget 5, fact-strict turns only

`targeted` is BUDGET-MATCHED to `a15`: both spend ~5 questions a day, and they
differ only in which abstentions they spend them on. Without the match, a
targeted arm that wins has merely asked more, and one that loses cannot be told
from one that asked too few.

AL0 is why the match matters: only 12.1% of live abstentions name a key Mercy
carries (strict) and at most 61.8% assert anything at all (loose), so a random
budget spends most of itself on turns with no fact in them.

    py -3 experiments/asking_live/al1_sweep.py [--reps 3] [--days 5]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MIRROR = HERE.parent / "mirror"
MERCY = HERE.parents[1]
RUNS = MERCY / "runs"
SEEDS = (20260913, 20260914, 20260915)

#: (name, alpha, policy, per-day budget). `targeted` is matched to a15's spend.
#: AL4: both arms capped at the SAME number of actual questions per day. AL0's
#: measured ceiling for `targeted` is ~11.0% of ~36.8 abstentions/day ~= 4.
#: Matching allocation does not match spend -- that is what broke the
#: grounding-repair study's gate -- so the cap bounds over-spend and the primary
#: metric is payoff PER QUESTION ACTUALLY ASKED.
ARMS = [
    ("targeted", 1.00, "targeted", 4),
    ("random", 1.00, "random", 4),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--turns", type=int, default=40)
    ap.add_argument("--partner", default="ollama:llama3.2:1b")
    args = ap.parse_args()
    assert ":cloud" not in args.partner, "refusing a cloud partner (see run_study.py)"

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    root = RUNS / ("al4-%s" % stamp)
    root.mkdir(parents=True, exist_ok=True)
    manifest = {"started": stamp, "partner": args.partner, "days": args.days,
                "reps": args.reps, "turns": args.turns,
                "seeds": SEEDS[:args.reps],
                "arms": [{"name": n, "alpha": a, "policy": p, "budget": b}
                         for n, a, p, b in ARMS],
                "cells": []}

    total = len(ARMS) * args.reps * (args.days + 1)
    done, t0 = 0, time.time()
    for name, alpha, policy, budget in ARMS:
        for rep in range(args.reps):
            cell = root / name / ("rep%d" % rep)
            cell.mkdir(parents=True, exist_ok=True)
            seed = SEEDS[rep % len(SEEDS)]
            ok = True
            for day in range(args.days + 1):
                cmd = [sys.executable, str(MIRROR / "run_mirror.py"),
                       "--day", str(day), "--turns", str(args.turns),
                       "--partner", args.partner, "--persona", "mirror",
                       "--seed", str(seed), "--dir", str(cell),
                       "--ask-alpha", str(alpha), "--ask-policy", policy,
                       "--ask-budget", str(budget),
                       # the shipped `_maybe_ask` fires on the same abstention
                       # path; running both would measure neither
                       "--shipped-ask-budget", "0"]
                p = subprocess.run(cmd, capture_output=True, text=True,
                                   cwd=str(MERCY))
                done += 1
                print("[%3d/%3d] %-9s rep%d day%d  %s  %6.1fs  %s"
                      % (done, total, name, rep, day,
                         "ok " if p.returncode == 0 else "ERR",
                         time.time() - t0,
                         (p.stdout.strip().splitlines() or [""])[-1][:52]),
                      flush=True)
                if p.returncode != 0:
                    print("    stderr: %s" % p.stderr[-400:], flush=True)
                    ok = False
                    break
            manifest["cells"].append({"arm": name, "rep": rep, "seed": seed,
                                      "alpha": alpha, "policy": policy,
                                      "budget": budget, "dir": str(cell),
                                      "complete": ok})

    manifest["elapsed_s"] = round(time.time() - t0, 1)
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2),
                                        encoding="utf-8")
    print("\nrun root: %s" % root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
