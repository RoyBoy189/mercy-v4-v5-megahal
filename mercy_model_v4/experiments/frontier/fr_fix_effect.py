"""What did the three perception fixes actually buy? A controlled A/B, not a before/after.

The first attempt at this number was NOT controlled: it compared a fresh script against
baselines recorded by `rt_arms.py`, which selects cells with `complete_cells` (dropping
cells with no `day_end` - the A6 cloud run has 2 of 6 incomplete). The fresh script
globbed every day file. Different denominators, so the difference was uninterpretable.

This runs BOTH arms in ONE process over ONE cell list, with the ONLY difference being
which fixes are active. Each fix is disabled surgically:

  FIX-1 off : perception.repudiation  -> the old raw-cue predicate (bare 'i said')
  FIX-2 off : perception.bare_key_value -> always None (assertion falls through as before)
  FIX-3 off : the hedge lead/tail regexes -> match nothing

That is exactly one behaviour per switch, and every other code path is the live one.

    py -3 experiments/frontier/fr_fix_effect.py

Scored with tr6.classify, the same scorer every measure-lane instrument uses.
Cells selected with tca1_replay.complete_cells, matching rt_arms.py.
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "truth"))
sys.path.insert(0, str(REPO / "experiments" / "tca"))

from mercy_v4 import genesis, perception  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

import tr0_correctness as tr0  # noqa: E402
from tr6_open_keys import classify, pack_lines  # noqa: E402
from tca1_replay import complete_cells, transcript  # noqa: E402

OUT_ROOT = HERE / "out"
TRUE_CLASSES = ("declared-correct", "open-key-true-strict", "open-key-true-loose")
NEVER = re.compile(r"(?!x)x")          # matches nothing

LIVE = {
    "repudiation": perception.repudiation,
    "bare_key_value": perception.bare_key_value,
    "_HEDGE_LEAD": perception._HEDGE_LEAD,
    "_HEDGE_TAIL": perception._HEDGE_TAIL,
}


def old_repudiation(text):
    """The predicate as it stood before FIX-1: raw substring over every cue,
    including the bare 'i said'."""
    low = (text or "").strip().lower()
    return any(c in low for c in perception.REPUDIATION_CUES)


def set_fixes(fix1: bool, fix2: bool, fix3: bool):
    perception.repudiation = LIVE["repudiation"] if fix1 else old_repudiation
    perception.bare_key_value = (LIVE["bare_key_value"] if fix2 else (lambda _t: None))
    perception._HEDGE_LEAD = LIVE["_HEDGE_LEAD"] if fix3 else NEVER
    perception._HEDGE_TAIL = LIVE["_HEDGE_TAIL"] if fix3 else NEVER


def restore():
    for k, v in LIVE.items():
        setattr(perception, k, v)


def run(turns, declared, lines):
    store = BeliefStore(capacity=512)
    genesis(store)
    a = Agent(store, speaker="roy")
    acts = Counter()
    for r in turns:
        acts[a.handle(str(r.get("them") or "")).act] += 1
    live = [b for b in store.by_id.values()
            if b.subject.startswith("user:") and b.status in ("VALIDATED", "PROVISIONAL")]
    rows = [(b.key, b.value, classify(b.key, b.value, declared, lines)) for b in live]
    return {"held": len(rows), "true": sum(1 for _, _, c in rows if c in TRUE_CLASSES),
            "retracts": acts["retract"], "abstains": acts["abstain"],
            "turns": sum(acts.values()), "rows": rows}


ARMS = [
    ("OLD  (no fixes)",        (False, False, False)),
    ("FIX-1 only  (retract)",  (True,  False, False)),
    ("FIX-2 only  (key=value)", (False, True,  False)),
    ("FIX-3 only  (hedge)",    (False, False, True)),
    ("NEW  (all three)",       (True,  True,  True)),
]


def main() -> int:
    pack = json.loads(tr0.SEED_PACK.read_text(encoding="utf-8"))
    declared, _ = tr0.parse_declared(pack["facts"])
    lines = pack_lines(pack)

    report = {}
    try:
        for root in sorted(REPO.glob("runs/mirror*")):
            cells = complete_cells(root)
            if not cells:
                continue
            per_arm = {}
            for label, flags in ARMS:
                set_fixes(*flags)
                tot = Counter()
                allrows = []
                for cell, days in sorted(cells.items()):
                    res = run(transcript(days), declared, lines)
                    for k in ("held", "true", "retracts", "abstains", "turns"):
                        tot[k] += res[k]
                    allrows.extend(res["rows"])
                per_arm[label] = {**dict(tot), "rows": allrows}
            report[root.name] = {"cells": len(cells), "arms": per_arm}

            base = per_arm["OLD  (no fixes)"]
            print("=" * 88)
            print("  %s   (%d complete cells, %d turns)"
                  % (root.name, len(cells), base["turns"]))
            print("=" * 88)
            print("  %-24s %7s %7s %10s %9s %9s" %
                  ("arm", "held", "TRUE", "d(TRUE)", "retracts", "abstain%"))
            print("  " + "-" * 74)
            for label, _ in ARMS:
                a = per_arm[label]
                print("  %-24s %7d %7d %10s %9d %8.2f%%"
                      % (label, a["held"], a["true"],
                         "%+d" % (a["true"] - base["true"]) if label != ARMS[0][0] else "—",
                         a["retracts"], 100.0 * a["abstains"] / a["turns"]))
            # what NEW holds that OLD does not, and vice versa
            o = {(k, v) for k, v, _ in base["rows"]}
            n = {(k, v) for k, v, _ in per_arm["NEW  (all three)"]["rows"]}
            cls = {(k, v): c for k, v, c in per_arm["NEW  (all three)"]["rows"]}
            cls.update({(k, v): c for k, v, c in base["rows"]})
            gained = sorted(n - o)
            lost = sorted(o - n)
            print()
            print("  gained by NEW (%d):" % len(gained))
            for k, v in gained[:12]:
                c = cls.get((k, v), "?")
                print("     %-5s %-16s = %-34s [%s]"
                      % ("TRUE" if c in TRUE_CLASSES else "junk", k[:16], str(v)[:34], c))
            print("  lost by NEW (%d):" % len(lost))
            for k, v in lost[:12]:
                c = cls.get((k, v), "?")
                print("     %-5s %-16s = %-34s [%s]"
                      % ("TRUE" if c in TRUE_CLASSES else "junk", k[:16], str(v)[:34], c))
            print()
    finally:
        restore()

    # pooled
    print("=" * 88)
    print("POOLED across both corpora (they are NOT comparable to each other; arm-to-arm only)")
    print("=" * 88)
    print("  %-24s %7s %7s %10s" % ("arm", "held", "TRUE", "d(TRUE)"))
    print("  " + "-" * 52)
    base_true = sum(r["arms"]["OLD  (no fixes)"]["true"] for r in report.values())
    for label, _ in ARMS:
        h = sum(r["arms"][label]["held"] for r in report.values())
        t = sum(r["arms"][label]["true"] for r in report.values())
        print("  %-24s %7d %7d %10s"
              % (label, h, t, "%+d" % (t - base_true) if label != ARMS[0][0] else "—"))
    print()
    print("  Controlled: one process, one cell list (complete_cells, matching rt_arms.py),")
    print("  one scorer. The ONLY difference between arms is which fix is active.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-fixeffect-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "FR_fix_effect_controlled_ablation",
        "arms": [a for a, _ in ARMS], "roots": report,
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
