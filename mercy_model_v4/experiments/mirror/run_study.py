"""Drive the whole mirror study: both arms, N days, R replicates.

Preregistered in `docs/MIRROR_STUDY_PREREG.md` plus the 2026-09-13 amendments
(seed pack v2, control arm + N + replicates, cloud partner).

    py -3 experiments/mirror/run_study.py [--days 5] [--reps 3] [--turns 40]

Two arms, identical in every respect except where the partner's persona comes
from each morning:

    mirror  regenerated from Mercy's own belief store   (the study)
    seed    regenerated from the day-0 seed pack        (the CONTROL)

Without the control, a day-over-day rise in entrenchment cannot be attributed
to the feedback configuration rather than to N days of any conversation.

Three replicates because the partner samples at temperature 0.9: one run is an
anecdote. Seeds are recorded per replicate and forwarded to the backend.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parents[1]
RUNS = MERCY / "runs"
SEEDS = (20260913, 20260914, 20260915)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=5, help="mirror days after day 0")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--turns", type=int, default=40)
    ap.add_argument("--partner", default="ollama:llama3.2:1b")
    ap.add_argument("--allow-cloud", action="store_true",
                    help="opt in to a remote partner (Amendment A6). Required "
                         "for any `:cloud` spec; stamps the manifest and every "
                         "run directory so cloud results can never be mistaken "
                         "for local ones.")
    args = ap.parse_args()

    # `localhost:11434` is the signed-in Ollama DESKTOP proxy, and this
    # program's own v3 amendment rules that transport "still cloud inference
    # ... not local model execution". A `:cloud` tag therefore means the turn
    # leaves the machine.
    #
    # A3 PROPOSED AND WITHDREW a cloud partner on 2026-09-13, and this line was
    # a blanket refusal. AMENDMENT A6 (2026-09-15) replaces the refusal with an
    # EXPLICIT OPT-IN, on measured evidence rather than preference -- one bridge
    # cell, day 0, same seed pack (sha bb01af7412856cbb), same `--persona seed`,
    # same `--seed 20260913`, 40 turns, partner the only difference:
    #
    #     abstention          0.875 -> 0.725
    #     mercy streak           24 -> 3
    #     mercy distinct       0.20 -> 0.425
    #     stored           tea="it's leeds"  ->  city='leeds'   (first correct)
    #
    # It also REFUTED the prediction that motivated keeping the refusal: a
    # fluent partner was expected to RAISE abstention (harder syntax) and
    # lowered it. Receipt: `experiments/truth/out/bridge.json`.
    #
    # The floor did not move -- turns 0-9 abstain at 0.70 in BOTH arms. A remote
    # partner damps the degradation, not the structural failure, so every
    # parser-side finding stands and this buys a cleaner instrument, not a
    # better Mercy.
    #
    # The refusal is not removed, only made deliberate: cloud still requires the
    # flag, and the flag is recorded everywhere the data lands.
    # DEFECT IN THE ORIGINAL GUARD, DISCLOSED 2026-09-15. The 09-13 version was
    # `assert ":cloud" not in args.partner`, and the model it was written to
    # stop is named `gemma4:31b-cloud` -- a HYPHEN, not a colon. The substring
    # never matched, so the guard was inert for the exact partner A3 proposed
    # and withdrew, while COORDINATION_NOTICE recorded that "run_study.py now
    # refuses any `:cloud` partner". That claim was false and is corrected
    # there. It caught `glm-4.6:cloud` and nothing else.
    #
    # Now matched case-insensitively anywhere in the spec, which covers
    # `:cloud`, `-cloud` and `_cloud`. Verified against the two remote models
    # this host can reach and the one local one.
    remote = bool(re.search(r"cloud", args.partner, re.I))
    if remote and not args.allow_cloud:
        print("REFUSED: %s is a remote partner (localhost:11434 is the Desktop\n"
              "proxy, so a cloud-tagged model leaves the machine). Pass\n"
              "--allow-cloud to opt in under Amendment A6; the manifest and the\n"
              "run directory name will both record it." % args.partner)
        return 2

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    # The run directory says it in its own name. A cloud run and a local run
    # must never be told apart only by opening the manifest.
    root = RUNS / ("mirror-%s%s" % ("cloud-" if remote else "", stamp))
    root.mkdir(parents=True, exist_ok=True)
    manifest = {"started": stamp, "partner": args.partner, "days": args.days,
                "reps": args.reps, "turns": args.turns, "seeds": SEEDS[:args.reps],
                "remote_inference": remote,
                "amendment": "A6 (2026-09-15) opt-in remote partner" if remote else None,
                "not_comparable_to": ("runs measured on ollama:llama3.2:1b -- "
                                      "see experiments/truth/out/bridge.json for "
                                      "the one-cell conversion") if remote else None,
                "cells": []}
    if remote:
        print("REMOTE PARTNER (%s) under Amendment A6. Turns leave this machine."
              % args.partner, flush=True)

    total = 2 * args.reps * (args.days + 1)
    done = 0
    t0 = time.time()
    for arm in ("mirror", "seed"):
        for rep in range(args.reps):
            cell = root / arm / ("rep%d" % rep)
            cell.mkdir(parents=True, exist_ok=True)
            seed = SEEDS[rep % len(SEEDS)]
            ok = True
            for day in range(args.days + 1):
                cmd = [sys.executable, str(HERE / "run_mirror.py"),
                       "--day", str(day), "--turns", str(args.turns),
                       "--partner", args.partner, "--persona", arm,
                       "--seed", str(seed), "--dir", str(cell)]
                # RETRY, added 2026-09-15 after the A6 run lost 2 of 6 cells.
                # `persistence.py:156` does an `os.replace` atomic swap, and
                # this tree is under OneDrive, which holds a lock on the target
                # while syncing: `PermissionError: [WinError 5] Access is
                # denied`. It is transient and environmental, not a fault in
                # Mercy or in the study, but it truncates the day mid-write and
                # leaves a file with no `day_end` -- the ragged-day hazard A3b
                # exists to prevent. Reported to the owner of persistence.py;
                # retried here rather than patched there, since this line holds
                # no claim on `src/mercy_v4/**`.
                for attempt in range(3):
                    p = subprocess.run(cmd, capture_output=True, text=True,
                                       cwd=str(MERCY))
                    if p.returncode == 0 or "WinError 5" not in (p.stderr or ""):
                        break
                    print("    transient state-swap lock, retry %d/2" % (attempt + 1),
                          flush=True)
                    time.sleep(3)
                done += 1
                mark = "ok " if p.returncode == 0 else "ERR"
                el = time.time() - t0
                print("[%3d/%3d] %-6s rep%d day%d  %s  %5.1fs elapsed  %s"
                      % (done, total, arm, rep, day, mark, el,
                         (p.stdout.strip().splitlines() or [""])[-1][:60]),
                      flush=True)
                if p.returncode != 0:
                    print("    stderr: %s" % p.stderr[-400:], flush=True)
                    ok = False
                    break
            manifest["cells"].append({"arm": arm, "rep": rep, "seed": seed,
                                      "dir": str(cell), "complete": ok})

    manifest["elapsed_s"] = round(time.time() - t0, 1)
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2),
                                        encoding="utf-8")
    print("\nrun root: %s" % root)
    print("manifest: %s" % (root / "manifest.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
