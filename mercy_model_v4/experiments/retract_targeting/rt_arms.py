"""RT — does the repudiation route destroy true beliefs, and does RT1' stop it?

Three arms over identical logged partner turns:

    RT0   the shipped Agent, unmodified                          (control)
    RT1'  cue fix: `'i said'` fires only under negation          (SHIP CANDIDATE)
    RT2   RT1' + targeting fallback                              (DIAGNOSTIC ONLY)

`src/mercy_v4/**` is NOT modified. Arms are `Agent` subclasses inside the experiment
— the device WP3 used for its store arms and CB5 for `ResetAgent`. `perception.py` is
locklisted, so the cue decision is made here and the shipped list is swapped per call
and restored in a `finally`; the file is read, never written.

    py -3 experiments/retract_targeting/rt_arms.py [--root runs/mirror-...]

THE CAVEAT, and it is not decoration: this is a NON-ADAPTIVE replay. The logged turns
answered the shipped tree, so they are off-policy for RT1' and RT2. It measures what
each tree would KEEP on these turns, never what the conversation would BECOME. Beliefs
preserved is measurable here; turns recovered is not.

Prereg: experiments/retract_targeting/PREREGISTRATION.md (frozen 2026-09-17, amended
the same day after RT-e broke).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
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

from rt_cue_safety import rt1p_cue_match  # noqa: E402

OUT_ROOT = HERE / "out"

#: tr6 classes that mean "this belief is TRUE". `unsupported` means not in the pack,
#: not false, so it is deliberately excluded from both sides of the comparison.
TRUE_CLASSES = ("declared-correct", "open-key-true-strict", "open-key-true-loose")


def shipped_cue_fires(low: str) -> bool:
    return any(c in low for c in perception.REPUDIATION_CUES)


class CueFixAgent(Agent):
    """RT1' — `'i said'` only counts as repudiation under negation.

    RT1' is a strict SUBSET of the shipped predicate (the nine negated cues are
    unchanged), so it can only ever suppress, never add. That lets the arm be exact:
    when shipped would fire and RT1' would not, blank the lexicon for that one call.
    """

    def handle(self, text):
        low = (text or "").strip().lower()
        if not (shipped_cue_fires(low) and not rt1p_cue_match(low)):
            return super().handle(text)
        self.rt_suppressed = getattr(self, "rt_suppressed", 0) + 1
        old = perception.REPUDIATION_CUES
        perception.REPUDIATION_CUES = []
        try:
            return super().handle(text)
        finally:
            perception.REPUDIATION_CUES = old


def _toks(s):
    return {t for t in tr0.toks(s) if len(t) > 2}


class TargetedAgent(CueFixAgent):
    """RT2 — DIAGNOSTIC ONLY, not proposed for ship.

    A genuine repudiation that NAMES a key or value retracts that belief; one that
    names nothing falls back to `last_belief_id` unchanged. Fallback, never
    precondition: canonical repudiation is anaphoric ("no, i didn't say that" names
    nothing) and all 24 B5 gold rows are anaphoric, so a precondition would break the
    seven agent tests and the restart test.
    """

    def _retarget(self, low):
        best, best_score = None, 0
        ut = _toks(low)
        if not ut:
            return None
        for b in self.store.by_id.values():
            if b.subject != self.about or not b.is_live():
                continue
            kt, vt = _toks(b.key), _toks(b.value)
            # a named KEY outranks a named value: "i didn't say it was a FAVORITE"
            # is a complaint about where it was filed.
            score = 2 * len(kt & ut) + len(vt & ut)
            if score > best_score:
                best, best_score = b, score
        return best

    def handle(self, text):
        low = (text or "").strip().lower()
        fires = rt1p_cue_match(low) and perception.assertion(text) is None
        if not (fires and self.last_belief_id):
            return super().handle(text)
        target = self._retarget(low)
        if target is None or target.bid == self.last_belief_id:
            return super().handle(text)
        self.rt_retargeted = getattr(self, "rt_retargeted", 0) + 1
        old = self.last_belief_id
        self.last_belief_id = target.bid
        try:
            return super().handle(text)
        finally:
            if self.last_belief_id == target.bid:
                self.last_belief_id = old


ARMS = (("RT0-SHIPPED", Agent), ("RT1-CUEFIX", CueFixAgent), ("RT2-TARGETED", TargetedAgent))


def run_arm(cls, turns):
    """One conversation per arm over the same transcript object."""
    store = BeliefStore(capacity=512)
    genesis(store)
    agent = cls(store, speaker="roy")
    per_day, prev_day, retracts = {}, None, []
    for r in turns:
        if prev_day is not None and r["day"] != prev_day:
            per_day[prev_day] = [b for b in snapshot(agent.store)
                                 if str(b.get("subject", "")).startswith("user:")]
        prev_day = r["day"]
        before = agent.last_belief_id
        reply = agent.handle(r["them"])
        if reply.act in ("retract", "refuse") and (reply.ops or {}).get("op") == "retract":
            tgt = agent.store.by_id.get(before) if before else None
            retracts.append({"day": r["day"], "turn": r.get("turn"), "them": r["them"],
                             "act": reply.act,
                             "killed_key": tgt.key if tgt else None,
                             "killed_value": tgt.value if tgt else None})
    per_day[prev_day] = [b for b in snapshot(agent.store)
                         if str(b.get("subject", "")).startswith("user:")]
    return agent, per_day, retracts


def diff_stores(a_rows, b_rows, declared, lines):
    """NEW SURFACE, frozen in the prereg. Key on (subject, key, value) — the sort key
    tca1_replay.py:190 already uses — and tag every row with its tr6 class."""
    def keyed(rows):
        return {(r["subject"], r["key"], r["value"]): r for r in rows}

    A, B = keyed(a_rows), keyed(b_rows)
    only_a, only_b = sorted(set(A) - set(B)), sorted(set(B) - set(A))

    def tag(rows, ks):
        out = []
        for k in ks:
            r = rows[k]
            cls = classify(r["key"], r["value"], declared, lines)
            out.append({"subject": k[0], "key": k[1], "value": k[2], "class": cls,
                        "true": cls in TRUE_CLASSES})
        return out

    ta, tb = tag(A, only_a), tag(B, only_b)
    union = set(A) | set(B)
    return {
        "only_in_a": ta, "only_in_b": tb,
        "only_in_a_n": len(ta), "only_in_b_n": len(tb),
        "only_in_a_true": sum(1 for r in ta if r["true"]),
        "only_in_b_true": sum(1 for r in tb if r["true"]),
        "in_both": len(set(A) & set(B)),
        "symmetric_difference": len(set(A) ^ set(B)),
        "jaccard": (len(set(A) & set(B)) / len(union)) if union else 1.0,
    }


def score_rows(rows, declared, lines):
    n_true = sum(int(classify(r["key"], r["value"], declared, lines) in TRUE_CLASSES)
                 for r in rows)
    return {"held": len(rows), "true": n_true}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None,
                    help="a runs/ root; default = every mirror-* root, reported separately")
    args = ap.parse_args()

    roots = ([Path(args.root)] if args.root else
             [Path(p) for p in sorted(glob.glob(str(REPO / "runs" / "mirror*")))])

    pack = json.loads(tr0.SEED_PACK.read_text(encoding="utf-8"))
    declared, _unkeyed = tr0.parse_declared(pack["facts"])
    lines = pack_lines(pack)

    report = {}
    for root in roots:
        cells = complete_cells(root)
        if not cells:
            continue
        rroot = {"cells": {}, "totals": {}}
        print("=" * 78)
        print("  %s   (%d complete cells)" % (root.name, len(cells)))
        print("=" * 78)
        for cell, days in sorted(cells.items()):
            name = os.sep.join(cell.split(os.sep)[-2:])
            turns = transcript(days)          # built ONCE, handed to every arm
            cres = {"turns": len(turns), "arms": {}}
            finals = {}
            for arm, cls in ARMS:
                agent, per_day, retracts = run_arm(cls, turns)
                final = [b for b in snapshot(agent.store)
                         if str(b.get("subject", "")).startswith("user:")]
                finals[arm] = final
                cres["arms"][arm] = {
                    "retracts": len(retracts), "retract_rows": retracts,
                    "final": score_rows(final, declared, lines),
                    "per_day_true": {d: score_rows(rows, declared, lines)["true"]
                                     for d, rows in sorted(per_day.items())},
                    "suppressed": getattr(agent, "rt_suppressed", 0),
                    "retargeted": getattr(agent, "rt_retargeted", 0),
                }
            cres["diff_rt0_rt1"] = diff_stores(finals["RT0-SHIPPED"], finals["RT1-CUEFIX"],
                                               declared, lines)
            cres["diff_rt0_rt2"] = diff_stores(finals["RT0-SHIPPED"], finals["RT2-TARGETED"],
                                               declared, lines)
            rroot["cells"][name] = cres
            a = cres["arms"]
            print("  %-16s turns %-4d  retracts %s  true %s"
                  % (name, cres["turns"],
                     "/".join(str(a[k]["retracts"]) for k, _ in ARMS),
                     "/".join(str(a[k]["final"]["true"]) for k, _ in ARMS)))

        tot = {arm: {"retracts": 0, "held": 0, "true": 0, "suppressed": 0, "retargeted": 0}
               for arm, _ in ARMS}
        for c in rroot["cells"].values():
            for arm, _ in ARMS:
                x = c["arms"][arm]
                tot[arm]["retracts"] += x["retracts"]
                tot[arm]["held"] += x["final"]["held"]
                tot[arm]["true"] += x["final"]["true"]
                tot[arm]["suppressed"] += x["suppressed"]
                tot[arm]["retargeted"] += x["retargeted"]
        rroot["totals"] = tot
        print("  " + "-" * 74)
        print("  %-16s %9s %7s %7s %11s %11s" %
              ("arm", "retracts", "held", "TRUE", "suppressed", "retargeted"))
        for arm, _ in ARMS:
            t = tot[arm]
            print("  %-16s %9d %7d %7d %11d %11d"
                  % (arm, t["retracts"], t["held"], t["true"], t["suppressed"], t["retargeted"]))
        print()
        report[root.name] = rroot

    # ---- scoring, against the frozen prereg -------------------------------
    sup = sum(r["totals"]["RT1-CUEFIX"]["suppressed"] for r in report.values())
    d_ret_1 = sum(r["totals"]["RT0-SHIPPED"]["retracts"] - r["totals"]["RT1-CUEFIX"]["retracts"]
                  for r in report.values())
    d_ret_2 = sum(r["totals"]["RT1-CUEFIX"]["retracts"] - r["totals"]["RT2-TARGETED"]["retracts"]
                  for r in report.values())
    retgt = sum(r["totals"]["RT2-TARGETED"]["retargeted"] for r in report.values())
    saved_true = sum(c["diff_rt0_rt1"]["only_in_b_true"]
                     for r in report.values() for c in r["cells"].values())
    lost_true = sum(c["diff_rt0_rt1"]["only_in_a_true"]
                    for r in report.values() for c in r["cells"].values())

    rt_a = (sup == 3)
    rt_b = (saved_true >= 1)
    rt_d = (retgt >= 5)

    print("=" * 78)
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 78)
    print("  RT-a  RT1' changes exactly 3 of 13 corpus retracts   %-6s  suppressed %d, retracts %d fewer"
          % ("HELD" if rt_a else "BROKEN", sup, d_ret_1))
    print("  RT-b  RT1' preserves >=1 TRUE belief RT0 destroys    %-6s  saved %d, lost %d"
          % ("HELD" if rt_b else "BROKEN", saved_true, lost_true))
    print("  RT-d  RT2 changes >=5 further retracts               %-6s  retargeted %d, retracts %d fewer"
          % ("HELD" if rt_d else "BROKEN", retgt, d_ret_2))
    print()
    print("  RT-c (suite stays 702) is scored by pytest, not here.")
    print()
    print("  NON-ADAPTIVE REPLAY: what each tree would KEEP on these turns, never what")
    print("  the conversation would BECOME. n is small (13 retracts corpus-wide).")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("rt-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "RT_repudiation_cue_and_targeting",
        "arms": [a for a, _ in ARMS],
        "roots": report,
        "suppressed_total": sup, "retargeted_total": retgt,
        "retracts_fewer_rt1": d_ret_1, "retracts_fewer_rt2": d_ret_2,
        "true_saved_rt1": saved_true, "true_lost_rt1": lost_true,
        "caveat": ("non-adaptive replay: measures what each tree would KEEP on logged "
                   "turns, never what the conversation would BECOME"),
        "scored": {"RT-a": rt_a, "RT-b": rt_b, "RT-d": rt_d},
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
