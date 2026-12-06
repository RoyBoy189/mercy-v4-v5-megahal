"""RV — would the partner's later turns let a residue voice resolve a blind spot?

Prereg: PREREGISTRATION_RV.md (frozen before this run).

Per cell: replay partner turns through the current Agent (post-A2, Tier-1),
maintain the Move-B content heap, and at each day-end flag tokens that are
heap top-20, count >= 3, and NOT covered by any live user-subject belief
value (the replayed store — non-adaptive). For each flagged token, scan later
turns for a PARSEABLE mention: the current parser (assertion incl.
bare_key_value, plus tier1) returns (key, value) with the token inside the
value. RV2 control: count-matched never-flagged tokens from the same day.

Receipt: out/rv-<ts>/receipt.json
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
sys.path.insert(0, str(MERCY / "src"))

from al0_population import FUNCTION_WORDS  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402
from mercy_v4 import perception  # noqa: E402

STOP = set(FUNCTION_WORDS) | {"probably", "maybe", "perhaps", "guess",
                              "think", "really", "dunno", "sort", "kind",
                              "possibly", "might"}
TOPK, MINCOUNT = 20, 3


def toks(t):
    return [x for x in (x.strip(".,!?;:'\"") for x in t.lower().split())
            if len(x) >= 3 and x.isalpha() and x not in STOP]


def parse_value_tokens(text):
    """Tokens of the value if the CURRENT parser commits on this turn."""
    pair = perception.assertion(text) or perception.tier1_assertion(text)
    if not pair:
        return set()
    return set(toks(pair[1]))


def store_tokens(agent):
    out = set()
    for b in agent.store.by_id.values():
        if str(b.subject).startswith("user:") and b.is_live():
            out |= set(toks(b.value))
    return out


def main():
    roots = {"llama": MERCY / "runs" / "mirror-20260913T042916Z",
             "cloud": Path(sorted(glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])}
    all_rows = []
    for corpus, root in roots.items():
        cells = {}
        for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
            cell = os.path.relpath(os.path.dirname(p), str(root)).replace("\\", "/")
            cells.setdefault(cell, []).append(p)
        for cell, day_files in sorted(cells.items()):
            arm = cell.split("/")[0]
            a = Agent(BeliefStore(capacity=4096))
            heap = defaultdict(int)
            flagged = {}                       # token -> (day flagged, count)
            parseable_later = defaultdict(list)  # token -> [days parsed]
            turns = []
            for dp in sorted(day_files):
                day_no = int(re.search(r"day_(\d+)", os.path.basename(dp)).group(1))
                for line in open(dp, encoding="utf-8"):
                    try:
                        r = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if "them" not in r:
                        continue
                    turns.append((day_no, r["them"]))
                    for t in toks(r["them"]):
                        heap[t] += 1
                covered = store_tokens(a) if dp == day_files[0] else covered
                # parse AFTER scanning so day-end flagging sees day content
                for t in turns:
                    if t[0] == day_no:
                        for tok in parse_value_tokens(t[1]):
                            parseable_later[tok].append(day_no)
                covered = store_tokens(a)
                top20 = [t for t, c in sorted(heap.items(), key=lambda kv: -kv[1])[:TOPK]
                         if c >= MINCOUNT]
                for t in top20:
                    if t not in covered and t not in flagged:
                        flagged[t] = (day_no, heap[t])
            # score
            hits, misses = [], []
            for t, (d, c) in flagged.items():
                later = [dd for dd in parseable_later.get(t, []) if dd > d]
                (hits if later else misses).append((t, d, c))
            # control: never-flagged content tokens, count-matched at flag day
            ctrl_hits = ctrl_total = 0
            for t, (d, c) in flagged.items():
                cand = [x for x in heap
                        if x not in flagged and abs(heap[x] - c) <= 1
                        and x != t]
                if not cand:
                    continue
                pick = sorted(cand)[0]
                ctrl_total += 1
                if any(dd > d for dd in parseable_later.get(pick, [])):
                    ctrl_hits += 1
            all_rows.append({"corpus": corpus, "cell": cell, "arm": arm,
                             "flagged": len(flagged), "later_parseable": len(hits),
                             "control_rate": round(ctrl_hits / ctrl_total, 3)
                             if ctrl_total else None,
                             "hits": hits[:8]})

    n_flag = sum(r["flagged"] for r in all_rows)
    n_hit = sum(r["later_parseable"] for r in all_rows)
    ctrls = [r["control_rate"] for r in all_rows if r["control_rate"] is not None]
    print("=" * 78)
    print("RV — flagged residue tokens that later get a PARSEABLE mention")
    print("=" * 78)
    for r in all_rows:
        rate = (r["later_parseable"] / r["flagged"]) if r["flagged"] else 0.0
        print("  %-13s %-13s flagged %3d  later-parseable %3d (%.2f)  ctrl %s"
              % (r["corpus"], r["cell"], r["flagged"], r["later_parseable"],
                 rate, r["control_rate"]))
    rate_all = n_hit / max(n_flag, 1)
    print()
    print("RV1 pooled: %d/%d = %.3f (gate >= 0.30)" % (n_hit, n_flag, rate_all))
    print("RV2: control mean %.3f  vs treated %.3f"
          % (sum(ctrls) / max(len(ctrls), 1), rate_all))
    print("RV3 kill line 0.15: %s" % ("NOT TRIPPED" if rate_all >= 0.15 else "CLOSES THE LINE"))
    for r in all_rows[:3]:
        for t, d, c in r["hits"][:3]:
            print("    e.g. %s/%s: %r flagged day %d, later parseable"
                  % (r["corpus"], r["cell"], t, d))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("rv-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps(
        {"cells": all_rows,
         "verdicts": {"RV1": rate_all,
                      "RV2_ctrl_mean": (sum(ctrls) / max(len(ctrls), 1)),
                      "RV3_kill": rate_all < 0.15}},
        indent=2, default=str), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))


if __name__ == "__main__":
    main()
