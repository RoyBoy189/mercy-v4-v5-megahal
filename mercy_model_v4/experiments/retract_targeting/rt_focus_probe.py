"""Does requiring the copula in the `^no ...` focus pattern buy true beliefs?

`perception.py:117` is  `^no,?\\s+(?:it'?s |it is |make it )?(.+)$`  -> "correction".
The group is OPTIONAL, so it reduces to `^no\\s+(.+)$`: any turn starting with "no"
writes its whole remainder as a value on the current focus key, at correction strength.
Line 118 does the same for "actually" with the group REQUIRED.

Two arms, same transcripts, same device as rt_arms.py (swap a perception constant per
call, restore in a finally; `src/mercy_v4/**` is read, never written):

    F0  shipped
    F1  the `no` group made REQUIRED, matching line 118's discipline

Scored on end-of-run TRUE beliefs (tr6.classify) — the only metric this programme says
counts. Also reports what each arm wrote that the other did not.

    py -3 experiments/retract_targeting/rt_focus_probe.py

NON-ADAPTIVE REPLAY: what each tree would KEEP on these turns, never what the
conversation would BECOME.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
import time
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
from tca1_replay import complete_cells, snapshot, transcript  # noqa: E402

OUT_ROOT = HERE / "out"
TRUE_CLASSES = ("declared-correct", "open-key-true-strict", "open-key-true-loose")

SHIPPED = list(perception.FOCUS_PATTERNS)
#: identical, except the `no` alternative requires the copula, like line 118 already does
REQUIRED = [((r"^no,?\s+(?:it'?s |it is |make it )(.+)$", f)
             if p.startswith(r"^no,?") else (p, f))
            for p, f in SHIPPED]


class CopulaAgent(Agent):
    def handle(self, text):
        old = perception.FOCUS_PATTERNS
        perception.FOCUS_PATTERNS = REQUIRED
        try:
            return super().handle(text)
        finally:
            perception.FOCUS_PATTERNS = old


ARMS = (("F0-SHIPPED", Agent), ("F1-COPULA", CopulaAgent))


def run(cls, turns):
    store = BeliefStore(capacity=512)
    genesis(store)
    a = cls(store, speaker="roy")
    for r in turns:
        a.handle(r["them"])
    return [b for b in snapshot(a.store)
            if str(b.get("subject", "")).startswith("user:")]


def tag(rows, declared, lines):
    out = []
    for r in rows:
        c = classify(r["key"], r["value"], declared, lines)
        out.append({"key": r["key"], "value": r["value"], "class": c,
                    "true": c in TRUE_CLASSES,
                    "toks": len(tr0.toks(r["value"]))})
    return out


def main() -> int:
    pack = json.loads(tr0.SEED_PACK.read_text(encoding="utf-8"))
    declared, _ = tr0.parse_declared(pack["facts"])
    lines = pack_lines(pack)

    report, totals = {}, {a: {"held": 0, "true": 0, "long": 0} for a, _ in ARMS}
    gained, lost = [], []

    for root in [Path(p) for p in sorted(glob.glob(str(REPO / "runs" / "mirror*")))]:
        cells = complete_cells(root)
        if not cells:
            continue
        print("=" * 78)
        print("  %s" % root.name)
        print("=" * 78)
        rr = {}
        for cell, days in sorted(cells.items()):
            name = os.sep.join(cell.split(os.sep)[-2:])
            turns = transcript(days)
            tagged = {}
            for arm, cls in ARMS:
                rows = tag(run(cls, turns), declared, lines)
                tagged[arm] = rows
                totals[arm]["held"] += len(rows)
                totals[arm]["true"] += sum(r["true"] for r in rows)
                totals[arm]["long"] += sum(1 for r in rows if r["toks"] > 4)
            k0 = {(r["key"], r["value"]) for r in tagged["F0-SHIPPED"]}
            k1 = {(r["key"], r["value"]) for r in tagged["F1-COPULA"]}
            for r in tagged["F1-COPULA"]:
                if (r["key"], r["value"]) not in k0:
                    gained.append({"cell": name, **r})
            for r in tagged["F0-SHIPPED"]:
                if (r["key"], r["value"]) not in k1:
                    lost.append({"cell": name, **r})
            rr[name] = {a: {"held": len(tagged[a]),
                            "true": sum(x["true"] for x in tagged[a]),
                            "long": sum(1 for x in tagged[a] if x["toks"] > 4)}
                        for a, _ in ARMS}
            print("  %-16s held %2d/%2d   true %2d/%2d   >4tok %2d/%2d"
                  % (name,
                     rr[name]["F0-SHIPPED"]["held"], rr[name]["F1-COPULA"]["held"],
                     rr[name]["F0-SHIPPED"]["true"], rr[name]["F1-COPULA"]["true"],
                     rr[name]["F0-SHIPPED"]["long"], rr[name]["F1-COPULA"]["long"]))
        report[root.name] = rr
        print()

    print("=" * 78)
    print("POOLED (both corpora; they are NOT comparable to each other, only arm-to-arm)")
    print("=" * 78)
    print("  %-12s %7s %7s %9s %11s" % ("arm", "held", "TRUE", ">4 tok", "precision"))
    for arm, _ in ARMS:
        t = totals[arm]
        print("  %-12s %7d %7d %9d %10.3f"
              % (arm, t["held"], t["true"], t["long"],
                 (t["true"] / t["held"]) if t["held"] else 0.0))

    print()
    print("  beliefs the shipped tree holds that the copula arm does NOT (%d):" % len(lost))
    for r in lost[:20]:
        print("    %-5s %-13s = %-42s [%s]"
              % ("TRUE" if r["true"] else "junk", r["key"][:13], r["value"][:42], r["class"]))
    print()
    print("  beliefs the copula arm holds that the shipped tree does NOT (%d):" % len(gained))
    for r in gained[:20]:
        print("    %-5s %-13s = %-42s [%s]"
              % ("TRUE" if r["true"] else "junk", r["key"][:13], r["value"][:42], r["class"]))

    lost_true = sum(r["true"] for r in lost)
    gained_true = sum(r["true"] for r in gained)
    print()
    print("  true beliefs LOST by requiring the copula:   %d" % lost_true)
    print("  true beliefs GAINED:                         %d" % gained_true)
    print()
    print("  NON-ADAPTIVE REPLAY: what each tree would KEEP, never what the")
    print("  conversation would BECOME.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("rt-focus-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "RT_focus_no_pattern_copula",
        "shipped_pattern": [p for p, _ in SHIPPED if p.startswith("^no")],
        "required_pattern": [p for p, _ in REQUIRED if p.startswith("^no")],
        "totals": totals, "by_cell": report,
        "lost": lost, "gained": gained,
        "lost_true": lost_true, "gained_true": gained_true,
        "caveat": "non-adaptive replay",
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
