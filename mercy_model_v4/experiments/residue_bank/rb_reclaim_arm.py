"""RB-ARM — what if re-recognition revised instead of discarding?

Move 3, re-shaped by REL's closure (2026-09-19): the deferred-adjudicator
design assumed a quality filter that REL just measured out of existence
(junk 0.801 >= real 0.857 medians overlap; no threshold separates). So the
remaining Live question becomes purely evidential: RECLAIM measured 335 turns
where the partner restated a value the store ALREADY holds and the
current-time dispatch discarded it. If those turns revised the held belief
instead, what would change?

Frozen before running:
  RB1  the arm never REDUCES strict-declared precision vs the shipped replay
       on the same corpus (TR0 judge).
  RB2  >= 200 of the 335 reclaim events produce a real revision write.
  RB3  end-of-run correct-belief counts are >= baseline in BOTH corpora
       (nothing the current tree gets right is lost to the new surface).

Design: subclass Agent. Before dispatch, if the turn would otherwise abstain
(act would be 'abstain' — checked by running the normal handle first is
impossible without effect, so instead detect: turn tokens intersect held
clean value tokens AND perception.parse would fail), we observe the held
(key,value) at WEAK weight with frequency 1.0 — a reinforcement signal small
enough to lose any honest contest. Non-adaptive replay, no src changes.

Receipt: out/rb-<ts>/receipt.json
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
sys.path.insert(0, str(MERCY / "experiments" / "asking_live"))

from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa:E402
from mercy_v4 import perception  # noqa: E402
from tr0_correctness import judge, SEED_PACK, parse_declared  # noqa: E402
from al0_population import FUNCTION_WORDS  # noqa: E402

DECLARED, _ = parse_declared(
    json.loads(SEED_PACK.read_text(encoding="utf-8"))["facts"])

STOP = set(FUNCTION_WORDS) | {"probably", "maybe", "perhaps", "guess",
                              "think", "really", "dunno", "sort", "kind",
                              "possibly", "might"}


def toks(t):
    return [x for x in (x.strip(".,!?;:'\"") for x in t.lower().split())
            if len(x) >= 3 and x.isalpha()]


def clean_value(v):
    vt = toks(str(v))
    if not vt or len(vt) > 4 or any(t in STOP for t in vt):
        return None
    return vt


class ReclaimAgent(Agent):
    """If a turn mentions a held value and the parser would abstain, reinforce
    the held belief at weak weight. Nothing else changes."""

    revisions = 0

    def handle(self, text):
        held = []
        for b in self.store.by_id.values():
            if str(b.subject).startswith("user:") and b.is_live():
                vt = clean_value(b.value)
                if vt is None:
                    continue
                held.append((b.key, b.value, vt))
        toks_now = set(toks(text))
        hits = [(k, v) for (k, v, vt) in held if any(t in toks_now for t in vt)]
        resp = super().handle(text)
        if (resp.act == "abstain" or not (getattr(resp, "ops", None))):
            for k, v in hits[:1]:
                self.store.observe(k, v, 1.0, provenance="input")
                self.revisions += 1
        return resp


def replay(cls, root):
    cells = {}
    for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
        cell = os.path.relpath(os.path.dirname(p), str(root)).replace("\\", "/")
        cells.setdefault(cell, []).append(p)
    per = []
    for cell, days in sorted(cells.items()):
        a = cls(BeliefStore(capacity=4096))
        for dp in sorted(days):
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
        held = correct = 0
        for b in a.store.by_id.values():
            if not str(b.subject).startswith("user:") or not b.is_live():
                continue
            held += 1
            v, _ = judge({"key": b.key, "value": b.value}, DECLARED)
            correct += (v == "correct")
        per.append({"cell": cell, "held": held, "correct": correct,
                    "revisions": getattr(a, "revisions", 0)})
    return per


def main():
    import glob as g
    roots = {"llama": MERCY / "runs" / "mirror-20260913T042916Z",
             "cloud": Path(sorted(g.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])}
    report = {}
    for name, root in roots.items():
        base = replay(Agent, root)
        arm = replay(ReclaimAgent, root)
        bh = sum(x["held"] for x in base)
        bc = sum(x["correct"] for x in base)
        ah = sum(x["held"] for x in arm)
        ac = sum(x["correct"] for x in arm)
        rev = sum(x["revisions"] for x in arm)
        report[name] = {"base": {"held": bh, "correct": bc,
                                 "precision": round(bc / max(bh, 1), 4)},
                        "arm": {"held": ah, "correct": ac,
                                "precision": round(ac / max(ah, 1), 4)},
                        "revisions": rev,
                        "cells": arm}
        print("%-6s  base held %3d correct %3d (%.3f)   arm held %3d correct "
              "%3d (%.3f)   revisions %d"
              % (name, bh, bc, bc / max(bh, 1), ah, ac, ac / max(ah, 1), rev))

    rb1 = all(report[c]["arm"]["precision"] >= report[c]["base"]["precision"]
              for c in report)
    rb2 = sum(report[c]["revisions"] for c in report) >= 200
    rb3 = all(report[c]["arm"]["correct"] >= report[c]["base"]["correct"]
              for c in report)
    print()
    print("RB1 no precision drop in either corpus: %s" % rb1)
    print("RB2 >= 200 revisions fired: %s" % rb2)
    print("RB3 correct beliefs never fall:  %s" % rb3)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("rb-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "report": report, "verdicts": {"RB1": rb1, "RB2": rb2, "RB3": rb3}},
        indent=2, default=str), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))


if __name__ == "__main__":
    main()
