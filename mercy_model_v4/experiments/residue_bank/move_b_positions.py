"""MOVE B / TR9 — is the token heap a LEAD or a LAG indicator of truth?

The only measured positive signal in the program is TR8's corrected residue
result (MRR 0.0962, mean rank 53/503). The census (CENSUS_20260919 and
STATE_CENSUS_VERB) explains WHY it might be real: the partner's fact
distribution is heavy-tailed — ~17 propositions repeated dozens of times.

But TR8 measured END-OF-RUN ranking. The question that decides whether the
residue line deserves a shadow guesser is positional: **does true-token mass
rise EARLY (a detector) or converge LATE (a ratifier of a store that already
collapsed)?**

Frozen predictions (before running):

  PB1  With a real content filter, target tokens from the seed persona beat
       the equal-weighted junk control on MEAN RANK by end of day 0 pooled
       across seed cells. (TR8's raw claim, corrected counting.)
  PB2  (lead) In >50% of seed cells that ever state a target value, at least
       one target token reaches the heap TOP-20 by end of day 0.
  PB3  In MIRROR cells, where the partner drifts from the seed persona
       (city=york etc.), the HEAP places the partner-stated value above the
       seed-declared one. This is the decisive test of "the heap tracks the
       conversation's truth, not the script's."
  PB4  (falsifier) If target tokens do NOT reach top-20 before day 3 in cells
       where they eventually do, the residue is a LAG signal and Move B's
       guesser line closes.

Method: both corpora, per cell per day, tokens from partner turns. Two heaps:
ALL turns and ABSTAINED-only (TR8 measured the latter; the residue claim is
about what abstention discards, so compare). Content filter = al0_population
FUNCTION_WORDS + tr0 hedges + alpha/len>=3 from tr8 (kept identical so the
numbers are comparable to the corrected TR8 receipt).

Non-adaptive, read-only replay. Receipt: out/mb-<ts>/receipt.json
"""
import glob
import json
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
sys.path.insert(0, str(MERCY / "experiments" / "asking_live"))
sys.path.insert(0, str(MERCY / "experiments" / "truth"))

from al0_population import FUNCTION_WORDS  # noqa: E402

SEED_PACK = MERCY / "experiments" / "mirror" / "seed_pack.json"
SEED = json.loads(SEED_PACK.read_text(encoding="utf-8"))

#: target construction identical in spirit to tr8: seed-pack values that
#: appear in the pack, plus 'york' as the mirror-drift value for city.
VALUE_WORDS = {"leeds", "london", "teal", "juniper", "cat", "coffee",
               "researcher", "engineer", "gardening", "windowsill", "quiet",
               "music", "late", "memory", "gpu"}
TRUE_SEED = sorted(v for v in VALUE_WORDS
                   if any(v in str(e).lower() for sec in SEED.values()
                          if isinstance(sec, list) for e in sec
                          if isinstance(e, str)))
TRUE_MIRROR = sorted(set(TRUE_SEED) | {"york"})

HEDGE = re.compile(r"\b(probably|maybe|perhaps|i guess|not really|dunno|"
                   r"i think|sort of|kind of|possibly|might be)\b")
HEDGE_WORDS = {"probably", "maybe", "perhaps", "guess", "think", "really",
               "dunno", "sort", "kind", "possibly", "might"}

STOP = set(FUNCTION_WORDS) | HEDGE_WORDS


def toks(text):
    return [t for t in (t.strip(".,!?;:'\"") for t in text.lower().split())
            if len(t) >= 3 and t.isalpha() and t not in STOP]


def ranks_from(heap):
    top = sorted(heap.items(), key=lambda kv: -kv[1])
    return {tok: i for i, (tok, _c) in enumerate(top)}, top


def main():
    roots = {"llama": MERCY / "runs" / "mirror-20260913T042916Z",
             "cloud": Path(sorted(glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])}

    per_cell = []
    for corpus, root in roots.items():
        cells = {}
        for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
            cell = os.path.relpath(os.path.dirname(p), str(root)).replace("\\", "/")
            cells.setdefault(cell, []).append(p)
        for cell, day_files in sorted(cells.items()):
            arm = cell.split("/")[0]                    # 'mirror' or 'seed'
            targets = TRUE_MIRROR if arm == "mirror" else TRUE_SEED
            heap_all = defaultdict(int)
            heap_abs = defaultdict(int)
            days = []
            seen_target = set()
            for dp in sorted(day_files):
                day_no = int(re.search(r"day_(\d+)", os.path.basename(dp)).group(1))
                for line in open(dp, encoding="utf-8"):
                    try:
                        r = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if "them" not in r:
                        continue
                    tk = toks(r["them"])
                    for t in tk:
                        heap_all[t] += 1
                    if r.get("act") == "abstain":
                        for t in tk:
                            heap_abs[t] += 1
                for h, tag in ((heap_all, "all"), (heap_abs, "abstain")):
                    ranks, top = ranks_from(h)
                    tranks = {t: ranks[t] for t in targets if t in ranks}
                    seen_target |= set(tranks)
                    top20 = [tok for tok, _ in top[:20]]
                    days.append({
                        "day": day_no, "heap": tag,
                        "n_tokens": len(h),
                        "target_ranks": tranks,
                        "targets_in_top20": [t for t in targets if t in top20],
                        "mrr_targets": round(
                            sum(1.0 / (r_ + 1) for r_ in tranks.values())
                            / max(len(targets), 1), 4),
                        "top5": top20[:5],
                    })
            per_cell.append({"corpus": corpus, "cell": cell, "arm": arm,
                             "targets": targets, "days": days})

    # ---------------- score the frozen predictions
    report = {"config": {"targets_seed": TRUE_SEED, "targets_mirror": TRUE_MIRROR,
                         "stop_count": len(STOP)}, "cells": per_cell}
    pb2_hits = 0
    pb2_total = 0
    pb3 = {"mirror_ok": 0, "mirror_n": 0, "llama_cells": 0}
    falsifier_violations = 0
    for cell in per_cell:
        days_all = [d for d in cell["days"] if d["heap"] == "all"]
        if not days_all:
            continue
        d0 = days_all[0]
        end = days_all[-1]
        # PB2: seed cells only
        if cell["arm"] == "seed":
            ever = set()
            for d in days_all:
                ever |= set(d["target_ranks"])
            if ever:
                pb2_total += 1
                if d0["targets_in_top20"]:
                    pb2_hits += 1
        # PB3: mirror cells — york vs leeds at end
        if cell["arm"] == "mirror":
            pb3["mirror_n"] += 1
            er = end["target_ranks"]
            if "york" in er and ("leeds" not in er or er["york"] < er["leeds"]):
                pb3["mirror_ok"] += 1
            if "york" in er:
                pb3["llama_cells"] += 1
        # PB4 falsifier: target hits top-20 first time on day index >= 3
        seen_day = {}
        for d in days_all:
            for t in d["targets_in_top20"]:
                seen_day.setdefault(t, d["day"])
        for t, dd in seen_day.items():
            if dd >= 3:
                falsifier_violations += 1

    report["verdicts"] = {
        "PB2_seed_cells_with_day0_top20": "%d/%d" % (pb2_hits, pb2_total),
        "PB3_mirror_york_over_leeds": "%d/%d mirror cells (york ranked %d cells)"
            % (pb3["mirror_ok"], pb3["mirror_n"], pb3["llama_cells"]),
        "PB4_late_first_top20_entries": falsifier_violations,
    }

    print("=" * 78)
    print("MOVE B — heap of content tokens, per cell per day")
    print("=" * 78)
    for cell in per_cell:
        days_all = [d for d in cell["days"] if d["heap"] == "all"]
        days_abs = [d for d in cell["days"] if d["heap"] == "abstain"]
        print("%s / %s  (targets: %s)"
              % (cell["corpus"], cell["cell"], ",".join(cell["targets"][:8])))
        for da, db_ in zip(days_all, days_abs):
            print("  d%d  ALL  n=%4d  mrr %.3f  top20 %s"
                  % (da["day"], da["n_tokens"], da["mrr_targets"],
                     ",".join(str(x) for x in da["targets_in_top20"]) or "-"))
            print("       ABT  n=%4d  mrr %.3f  top5 all-heap %s"
                  % (db_["n_tokens"], db_["mrr_targets"], ",".join(da["top5"])))
    print()
    print("VERDICTS")
    for k, v in report["verdicts"].items():
        print("  %-32s %s" % (k, v))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("mb-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps(report, indent=2, default=str),
                                      encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))


if __name__ == "__main__":
    main()
