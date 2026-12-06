"""Aggregate the live regret signal out of conversation traces.

Reads the JSONL turn logs `run.py` writes (`<state>.traces.jsonl`), collects
every correction turn's `failure_mode` (written by `agent._assert` via
`mercy_v4.regret.classify_correction`), and reports the split the offline
PE-0 measurement could not produce (docs/REGRET_RESEARCH.md §1/§1a).

The verdict on regret candidates is made HERE, from the recorded evidence,
never at classification time (Artifact 2's lesson): a parked rival that a
correction vindicates was only mis-ranked if it had lost while holding
equal-or-stronger evidence than the incumbent. A rival that lost on weaker
evidence was ranked correctly on what the store had — the correction itself
is the new, stronger evidence, and that is the design working.

    py -3 experiments/regret/report.py being_state.traces.jsonl [...]
"""

from __future__ import annotations

import glob
import json
import sys
from collections import Counter
from pathlib import Path

MODES = ["regret_candidate", "misgrounding", "ignorance", "first_contact", "reinforce"]

#: printed with EVERY aggregate, verbatim from docs/REGRET_RESEARCH.md §5 —
#: stated up front, not discovered in the numbers later.
CAVEAT = """\
CAVEAT (survivorship bias in the signal itself): feedback arrives on a biased
subset — the errors people care enough to fix. A being that optimises on
corrected errors will systematically under-weight silent ones. Same shape as
the vet-circularity finding; do not read these counts as the full error rate."""


def main() -> int:
    paths: list[str] = []
    for arg in sys.argv[1:]:
        paths.extend(glob.glob(arg))
    if not paths:
        print("usage: py -3 experiments/regret/report.py <traces.jsonl> [...]")
        return 2

    modes: Counter[str] = Counter()
    mis_ranked = 0          # lost on equal-or-stronger evidence: true regret
    vindicated = 0          # lost on weaker evidence, new evidence arrived: correct updating
    unjudgeable = 0         # incumbent/candidate context missing — happens LEGITIMATELY
                            # when every belief on the key is non-live (2026-09-17
                            # dossier §5.1: the corpus's single regret candidate is
                            # exactly this). Not an instrument error; report openly.
    decisions = 0
    turns = 0
    per_day: dict[int, Counter] = {}
    import re as _re
    for path in paths:
        m = _re.search(r"day_(\d+)\.jsonl$", str(path))
        day_no = int(m.group(1)) if m else None
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            if "them" not in rec and "input" not in rec:
                continue                    # skip day_open/day_end and any
            turns += 1                      # bookkeeping records — they are
                                            # not turns (over-count, found 2026-09-17)
            ops = rec.get("ops") or {}
            if "decision" in ops:
                decisions += 1
            mode = ops.get("failure_mode")
            if mode is None:
                continue
            modes[mode] += 1
            if day_no is not None:
                per_day.setdefault(day_no, Counter())[mode] += 1
            if mode == "regret_candidate":
                ctx = ops.get("failure_context") or {}
                cand, inc = ctx.get("candidate"), ctx.get("incumbent")
                if not cand or not inc:
                    unjudgeable += 1
                elif cand["weight"] >= inc["weight"]:
                    mis_ranked += 1
                else:
                    vindicated += 1

    corrections = sum(modes.values())
    print(f"turns: {turns}   ranking decisions logged: {decisions}   "
          f"corrections classified: {corrections}\n")
    if corrections == 0:
        print("no correction turns in these traces — nothing to classify yet.")
        print("\n" + CAVEAT)
        return 0

    print("where was the corrected-to value beforehand?")
    for mode in MODES:
        n = modes[mode]
        print(f"  {mode:<18} {n:>5}  ({n / corrections:6.1%})")
    for mode in modes:            # future-proof: surface anything unexpected
        if mode not in MODES:
            print(f"  {mode:<18} {modes[mode]:>5}  (unrecognised mode)")

    n_cand = modes["regret_candidate"]
    if n_cand:
        print(f"\nregret candidates, judged on the recorded evidence ({n_cand}):")
        print(f"  mis-ranked   (lost on equal-or-stronger evidence) {mis_ranked:>5}"
              f"  <- true regret: the ranking, not the evidence, kept it out")
        print(f"  vindicated   (lost on weaker evidence)            {vindicated:>5}"
              f"  <- correct ranking; the correction IS the new evidence")
        if unjudgeable:
            print(f"  unjudgeable  (incumbent context gone — {unjudgeable:>5}"
                  f"  every belief on the key non-live; legitimate, not a fault")

    if per_day:
        print("\nper-day failure modes (the MEASURE_SLOPES view — trajectories,"
              " not endpoints):")
        print("  Shares are marked (n<5) below five events per day — a"
              " trajectory built on 1–2 event days is not a slope.")
        head = ["day"] + MODES + ["n", "ignorance share"]
        print("  " + "  ".join(f"{h:>14}" for h in head))
        for d in sorted(per_day):
            c = per_day[d]
            tot = sum(c.values())
            if tot < 5:
                share_s = f"{c['ignorance'] / tot:>10.0%}" + " (n<5)" if tot else "-"
            else:
                share_s = f"{c['ignorance'] / tot:>12.0%}"
            row = [f"{d:>14}"] + [f"{c[m]:>14}" for m in MODES] \
                + [f"{tot:>14}", share_s]
            print("  " + "  ".join(row))

    print("\n" + CAVEAT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
