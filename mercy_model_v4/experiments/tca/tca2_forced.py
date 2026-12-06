"""TCA2 - the forced choice: reads the verdict out of the NEXT partner turn.

Runs the frozen T2 design (`PREREGISTRATION.md` TCA2 section, frozen
2026-09-16):

    py -3 experiments/tca/tca2_forced.py --root runs/mirror-cloud-20260915T221148Z

Same gate as TCA1-Amendment-2 (any correction-strength contest write, or unsane
candidate), same proposition phrasing, same one-check-per-candidate cap. The
one change is the verdict reader: instead of hoping the partner's next turn
lands as a bare value through the shipped clarify machinery (TCA1 measured 24
of 25 checks dead-ending), `CheckChoiceAgent.handle` reads the next turn
token-level: all candidate tokens and no negation -> affirmed (the candidate
then writes through the shipped `_assert`); explicit negation -> declined (no
write); `observe` on the key anyway -> resolved; anything else -> unparseable.

No source change anywhere; TR0's judge still scores the end-of-run store.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "truth"))
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))

import tr0_correctness as tr0                      # noqa: E402,E501
from mercy_v4.agent import Agent                   # noqa: E402

from tca1_replay import (CheckFirstAgent, complete_cells, snapshot,
                         transcript, run_arm as _run_arm, score_rows)
from mercy_v4 import BeliefStore, genesis          # noqa: E402

OUT_ROOT = HERE / "out"

#: Frozen with the design (see PREREGISTRATION TCA2). The negation branch
#: fires only when the candidate's own tokens are NOT all present, so
#: "leeds? no, i'm in yorkshire" declines ("no" seen, no full candidate) while
#: "leeds, yeah that's right" affirms without touching the negation list.
NEGATION = re.compile(
    r"\b(no|nope|not|wrong|else|moved|different|stopped|guess)\b", re.I)


class CheckChoiceAgent(CheckFirstAgent):
    """TCA2 arm: the proposition's verdict is read from the partner's NEXT
    turn, token-level, whatever that turn looks like. `handle` carries the
    pending check itself (the shipped awaiting slot is consumed or dropped
    inside `_handle_inner` by the shipped routes, so it cannot be relied on
    for the verdict); a posed check survives exactly one verdict turn and is
    spent either way, so no check can wait across turns."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.tca_awaiting = None          # posed check awaiting its verdict
        self.tca_fated: list = []

    def handle(self, text: str):
        prev = self.tca_awaiting
        reply = super().handle(text)
        posed = (reply.act == "clarify"
                 and (reply.ops or {}).get("proposition"))
        if prev is None:
            if posed:
                self.tca_awaiting = {"key": str(reply.ops["key"]),
                                     "value": str(reply.ops["proposition"]),
                                     "about": str(reply.ops.get(
                                         "subject", self.about))}
        elif posed:
            # a new check displaced the old one: the old candidate's verdict
            # is dead (single-turn discipline; newest question wins)
            self.tca_fated.append({**prev, "fate": "superseded"})
            self.tca_awaiting = {"key": str(reply.ops["key"]),
                                 "value": str(reply.ops["proposition"]),
                                 "about": str(reply.ops.get("subject",
                                                            self.about))}
        else:
            self.tca_fated.append({**prev,
                                   "fate": self._verdict(text, reply, prev)})
            self.tca_awaiting = None
        return reply

    def _assert(self, text: str, key: str, value: str, *a, **kw):
        reply = super()._assert(text, key, value, *a, **kw)
        if reply.act == "clarify" and (reply.ops or {}).get("proposition"):
            # keep nothing; the pose is recorded by super() and carried in
            # `handle` via the reply's own ops
            pass
        return reply

    def _verdict(self, next_text: str, reply, pending: dict) -> str:
        op_key = ((reply.ops or {}).get("key") == pending["key"]
                  if reply.ops else False)
        if reply.act == "clarify_declined" or (reply.ops or {}).get(
                "disposition") in ("declined", "cancelled"):
            return "declined"
        if (reply.ops or {}).get("op") == "observe" and op_key:
            return "resolved"
        t = tr0.toks(next_text)
        have = all(w in t for w in tr0.toks(pending["value"]))
        denied = bool(NEGATION.search(next_text))
        if have and not denied:
            self._assert(next_text, pending["key"], pending["value"],
                         forced_strength="correction",
                         subject=pending["about"])
            return "affirmed"
        if denied and not have:
            return "declined"
        return "unparseable"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    args = ap.parse_args()
    root = Path(args.root)

    pack = json.loads(tr0.SEED_PACK.read_text(encoding="utf-8"))
    declared, unkeyed = tr0.parse_declared(pack["facts"])
    cell_map = complete_cells(root)

    print("=" * 78)
    print("TCA2 - THE FORCED CHOICE, PAIRED REPLAY (frozen 2026-09-16)")
    print("=" * 78)
    print("run %s   %d complete cells" % (root.name, len(cell_map)))
    print("verdict reader: all candidate tokens in next turn, no negation")
    print("-> affirmed; negation without tokens -> declined; else unparseable.")
    print()
    print("OFF-POLICY CAVEAT (CB5/AL3): partner turns answered the shipped tree.")

    summary, all_fates = [], []
    shipped_writes = 0
    for cell, days in sorted(cell_map.items()):
        name = "/".join(cell.replace("\\", "/").split("/")[-2:])
        turns = transcript(days)
        cell_res = {"turns": len(turns), "arms": {}}
        for arm, cls in (("shipped", Agent), ("choice", CheckChoiceAgent)):
            store = BeliefStore(capacity=512)
            genesis(store)
            ag = cls(store, speaker="roy")
            replies = []
            per_day, prev_day = {}, None
            for r in turns:
                if prev_day is not None and r["day"] != prev_day:
                    ub = [b for b in snapshot(ag.store)
                          if str(b.get("subject", "")).startswith("user:")]
                    per_day[prev_day] = ub
                prev_day = r["day"]
                reply = ag.handle(r["them"])
                replies.append({"act": reply.act, "ops": reply.ops,
                                "text": r["them"]})
            ub = [b for b in snapshot(ag.store)
                  if str(b.get("subject", "")).startswith("user:")]
            per_day[prev_day] = ub

            snap = [b for b in snapshot(ag.store)
                    if str(b.get("subject", "")).startswith("user:")]
            verdicts, correct = {}, 0
            for b in snap:
                v, _ = tr0.judge(b, declared)
                verdicts[v] = verdicts.get(v, 0) + 1
                if v == "correct":
                    correct += 1
            n = len(snap)
            scorable = n - verdicts.get("unscorable", 0)
            day_prec = {}
            for d, dsnap in sorted(per_day.items()):
                c = sum(1 for b in dsnap
                        if tr0.judge(b, declared)[0] == "correct")
                day_prec[str(d)] = (round(c / len(dsnap), 4)
                                    if dsnap else None)
            cell_res["arms"][arm] = {
                "beliefs": n, "verdicts": verdicts, "correct": correct,
                "precision_strict": round(correct / max(n, 1), 4),
                "precision_loose": round(correct / max(scorable, 1), 4),
                "day_precision": day_prec,
                "final_values": [{"key": b["key"], "value": b["value"],
                                  "verdict": tr0.judge(b, declared)[0]}
                                 for b in snap],
                "propositions": getattr(ag, "tca_proposed", None),
                "fates": getattr(ag, "tca_fated", None),
            }
        summary.append((name, cell_res))
        s, c = cell_res["arms"]["shipped"], cell_res["arms"]["choice"]
        shipped_writes += s["beliefs"]
        print()
        print("  %s  (%d partner turns)" % (name, len(turns)))
        for arm in ("shipped", "choice"):
            r = cell_res["arms"][arm]
            print("   %-8s beliefs %2d  correct %2d  malformed %2d  wrong %2d  "
                  "strict %.3f  days %s"
                  % (arm, r["beliefs"], r["correct"],
                     r["verdicts"].get("malformed", 0),
                     r["verdicts"].get("wrong", 0),
                     r["precision_strict"], r["day_precision"]))
        fates = c["fates"] or []
        from collections import Counter as _C
        fc = _C(f["fate"] for f in fates)
        print("   posed %d   fates: %s" % (
            len(c["propositions"] or []),
            ", ".join("%s %d" % (k, v) for k, v in sorted(fc.items())) or "none"))
        for f in fates:
            print("   ?   %-6s = %-40r -> %s"
                  % (f["key"], str(f["value"])[:40], f["fate"]))

    # -- pooled + honest scoring -------------------------------------------
    pooled = {}
    from collections import Counter as _C
    pooled = {"shipped": _C(), "choice": _C()}
    for _, c in summary:
        for arm, r in c["arms"].items():
            for k, v in r["verdicts"].items():
                pooled[arm][k] += v
    print()
    print("POOLED")
    print("-" * 78)
    for arm in ("shipped", "choice"):
        cnt = pooled[arm]
        n = sum(cnt.values())
        pc = round(cnt.get("correct", 0) / max(n, 1), 4)
        pooled[arm]["_strict"] = pc
        print("  %-8s beliefs %3d  correct %3d  malformed %2d  wrong %2d  "
              "strict %.3f"
              % (arm, n, cnt.get("correct", 0), cnt.get("malformed", 0),
                 cnt.get("wrong", 0), pc))
    fates_all = [f for _, c in summary for f in (c["arms"]["choice"]["fates"] or [])]
    fcnt = _C(f["fate"] for f in fates_all)
    posed = sum(len(c["arms"]["choice"]["propositions"] or []) for _, c in summary)
    rd = fcnt.get("resolved", 0) + fcnt.get("affirmed", 0)
    dec = fcnt.get("declined", 0)
    rate = (rd + dec) / max(posed, 1)

    print()
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 78)
    s, ch = pooled["shipped"], pooled["choice"]
    t1 = s["_strict"]
    t2 = ch["_strict"]
    r1 = t2 >= 2.0 * t1 if t1 > 0 else None
    r2 = ch["malformed"] <= s["malformed"] / 2.0 if s["malformed"] > 0 else None
    chk_writes = sum(c["arms"]["choice"]["beliefs"] for _, c in summary)
    r3 = chk_writes / max(s["beliefs"] or 1, 1) >= 0.70
    r4 = posed > 0 and (rd + dec) / posed >= 0.60
    r5 = ch["wrong"] <= s["wrong"] if s["wrong"] > 0 else True
    print("  T2-R1 strict precision >= 2x shipped      : %-6s (%.3f vs %.3f)"
          % ("--" if r1 is None else ("HELD" if r1 else "BROKEN"), t2, t1))
    print("  T2-R2 malformed <= half shipped           : %-6s (%d vs %d)"
          % ("--" if r2 is None else ("HELD" if r2 else "BROKEN"),
             ch["malformed"], s["malformed"]))
    print("  T2-R3 writes >= 70%% of shipped            : %-6s (%d/%d)"
          % ("HELD" if r3 else "BROKEN", chk_writes, s["beliefs"]))
    print("  T2-R4 resolved-or-declined >= 60%% of posed: %-6s"
          % ("%d/%d" % (rd + dec, posed) if posed else "no poses"))
    print("        fates: %s"
          % ", ".join("%s %d" % (k, v) for k, v in sorted(fcnt.items())))
    print("  T2-R5 check wrong <= shipped wrong        : %-6s (%d vs %d)"
          % ("HELD" if r5 else "BROKEN", ch["wrong"], s["wrong"]))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("tca2r-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "TCA2_forced_choice",
        "run": root.name,
        "prereg": "experiments/tca/PREREGISTRATION.md TCA2 section "
                  "(frozen 2026-09-16)",
        "off_policy_caveat": "partner turns were generated against the "
                             "shipped tree (CB5/AL3 caveat)",
        "posed": posed,
        "fates": dict(fcnt),
        "cells": {n: c for n, c in summary},
        "pooled": {arm: {k: v for k, v in cnt.items() if not k.startswith("_")}
                   | {"strict": cnt.get("_strict")}
                   for arm, cnt in pooled.items()},
        "scored": {"T2_R1": r1, "T2_R2": r2, "T2_R3": r3, "T2_R4": r4, "T2_R5": r5},
    }, indent=2), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
