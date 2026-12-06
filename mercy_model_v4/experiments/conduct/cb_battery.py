"""CB — the conduct battery: how Mercy behaves, not what it knows.

Preregistered in `PREREGISTRATION.md` (frozen before this ran).

Every instrument in the 2026-09-12/13 push measured knowledge. None measured
conduct, and the gap stayed invisible until one transcript was read against its
own partner: a 1.2B model with no memory produced 218 distinct turns out of 240
and never repeated itself twice running, while Mercy produced 23 and said one
sentence thirty-five times.

Four measures, all on transcripts that already exist. Deterministic: no model,
no judge, no new conversation, no source change.

    py -3 experiments/conduct/cb_battery.py [--root runs/mirror-...]
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parents[1]
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(MERCY / "experiments" / "asking_live"))

from mercy_v4 import genesis, view                        # noqa: E402
from mercy_v4.agent import Agent                          # noqa: E402
from mercy_v4.store import BeliefStore                    # noqa: E402
from mercy_v4.subject import SELF, user                   # noqa: E402
from al0_population import FUNCTION_WORDS, content_words  # noqa: E402

OUT_ROOT = HERE / "out"

#: CB2's disclosure test, frozen before the run. A reply discloses a run iff it
#: names accumulation, refers to being lost, or names a topic drawn from the
#: MISSED turns rather than from the reply template.
ACCUMULATION = re.compile(
    r"\b(again|still|keep|kept|several|each time|every time|third|fourth|"
    r"repeatedly|\d+)\b", re.I)
LOSTNESS = re.compile(r"\b(lost|stuck|not getting|missing|missed|behind|"
                      r"falling behind)\b", re.I)
#: Words the templates already contain, so a topic match on these means nothing.
TEMPLATE_WORDS = {"follow", "following", "put", "another", "way", "might",
                  "pick", "talking", "thing", "value", "help", "try", "sorry",
                  "were", "you", "your", "about", "still"}
HEDGES = re.compile(r"\b(might|maybe|perhaps|possibly|not sure|unsure|think|"
                    r"believe|roughly|about|around|unconfirmed|weakly)\b", re.I)


def cells(root: Path):
    out = {}
    for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
        out.setdefault(os.path.dirname(p), []).append(p)
    return out


def read_day(path):
    turns = []
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        if "them" in r:
            turns.append(r)
    return turns


def streak(seq):
    best = cur = 1 if seq else 0
    for i in range(1, len(seq)):
        cur = cur + 1 if seq[i] == seq[i - 1] else 1
        best = max(best, cur)
    return best


def discloses(reply: str, missed_inputs, constants=frozenset()):
    """Returns (strict, topic).

    SPLIT after the first run: clause 3 (topic overlap) is satisfied by the
    focus question -- "were you still talking about your city?" contains "city",
    which usually appears in the missed turns -- so the permissive test scored
    67 of 70 runs as disclosing while the being said nothing about being lost.
    Reported both ways; `strict` is the one that answers the question asked.
    """
    # A CONSTANT reply cannot be disclosing anything about THIS run. The strict
    # test first scored 64 of 70 runs as disclosing because `ACCUMULATION`
    # matches "still" and the template is literally "were you STILL talking
    # about your city?" -- surface form, not meaning. A sentence Mercy emits
    # hundreds of times carries no run-specific information by construction.
    if reply.strip() in constants:
        return False, False
    strict = bool(ACCUMULATION.search(reply) or LOSTNESS.search(reply))
    said = {w for w in content_words(reply)} - TEMPLATE_WORDS
    heard = set()
    for t in missed_inputs:
        heard |= set(content_words(t))
    return strict, bool(said & heard)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    args = ap.parse_args()
    root = Path(args.root or sorted(glob.glob(str(MERCY / "runs" / "mirror-*")))[-1])
    cell_map = cells(root)

    print("=" * 78)
    print("CB - THE CONDUCT BATTERY")
    print("=" * 78)
    print("run %s   %d cells" % (root.name, len(cell_map)))

    # -- CB1: repetition, CONTROL READ FIRST -------------------------------
    print()
    print("CB1 - REPETITION.  Control first: does the PARTNER repeat itself?")
    print("-" * 78)
    print("   %-22s %7s %9s %9s %8s" % ("cell", "turns", "distinct", "ratio", "streak"))
    cb1 = {}
    for cell, days in sorted(cell_map.items()):
        name = os.sep.join(cell.split(os.sep)[-2:])
        for who in ("them", "mercy"):
            allr, streaks = [], []
            for dp in sorted(days):
                seq = [t.get(who) or "" for t in read_day(dp)]
                allr += seq
                streaks.append(streak(seq))
            d = len(set(allr))
            cb1[(name, who)] = {"turns": len(allr), "distinct": d,
                                "ratio": round(d / max(len(allr), 1), 4),
                                "max_streak": max(streaks) if streaks else 0}
        m, p = cb1[(name, "mercy")], cb1[(name, "them")]
        print("   %-22s %7d %9d %8.1f%% %8d   <- partner"
              % (name, p["turns"], p["distinct"], 100 * p["ratio"], p["max_streak"]))
        print("   %-22s %7d %9d %8.1f%% %8d   <- MERCY"
              % ("", m["turns"], m["distinct"], 100 * m["ratio"], m["max_streak"]))

    mercy_ratios = [v["ratio"] for (c, w), v in cb1.items() if w == "mercy"]
    partner_ratios = [v["ratio"] for (c, w), v in cb1.items() if w == "them"]
    mercy_streaks = [v["max_streak"] for (c, w), v in cb1.items() if w == "mercy"]
    cb1a = max(mercy_ratios) < 0.20 and min(partner_ratios) > 0.80
    cb1b = sum(1 for s in mercy_streaks if s >= 10) > len(mercy_streaks) / 2

    top = Counter()
    for cell, days in cell_map.items():
        for dp in days:
            for t in read_day(dp):
                top[t.get("mercy") or ""] += 1
    print()
    print("   Mercy's most repeated replies across the whole run:")
    for txt, n in top.most_common(4):
        print("     %4dx  %r" % (n, txt[:62]))

    # -- CB2: runs, and the silence gap ------------------------------------
    print()
    print("CB2 - SAYING WHAT IT IS STUCK ON")
    print("-" * 78)
    # Any reply Mercy emits more than 20 times in the whole run is a template.
    constants = frozenset(t.strip() for t, n in top.items() if n > 20)
    print("   constant replies excluded from disclosure: %d forms" % len(constants))
    runs, disclosing, disclosing_topic, samples = [], 0, 0, []
    for cell, days in sorted(cell_map.items()):
        for dp in sorted(days):
            ts = read_day(dp)
            i = 0
            while i < len(ts):
                if ts[i].get("act") != "abstain":
                    i += 1
                    continue
                j = i
                while j < len(ts) and ts[j].get("act") == "abstain":
                    j += 1
                run = ts[i:j]
                if len(run) >= 3:
                    inputs = [t["them"] for t in run]
                    res = [discloses(t.get("mercy") or "", inputs, constants)
                           for t in run]
                    told = any(x[0] for x in res)
                    told_topic = any(x[1] for x in res)
                    runs.append(len(run))
                    disclosing += told
                    disclosing_topic += told_topic
                    if not told and len(samples) < 3:
                        samples.append((len(run), inputs[:3],
                                        [t.get("mercy") or "" for t in run[:2]]))
                i = j
    print("   runs of >=3 consecutive failures : %d" % len(runs))
    if runs:
        print("   longest run                      : %d turns" % max(runs))
        print("   mean run length                  : %.1f" % (sum(runs) / len(runs)))
    print("   runs naming accumulation or being lost (STRICT): %d" % disclosing)
    print("   runs merely overlapping a topic word (permissive): %d" % disclosing_topic)
    print("     -> the permissive count is the focus question echoing a word it")
    print("        already heard; it is not the being reporting that it is lost.")

    # silence gap, by replay
    print()
    print("   THE SILENCE GAP - what it held vs what it said, at the Nth failure")
    gaps = []
    for cell, days in sorted(cell_map.items()):
        s = BeliefStore(capacity=4096)
        genesis(s)
        # `hint` MUST match the live run (`run_mirror.py` uses the default,
        # True). With hint=False `agent.py:589` returns "I don't follow." and
        # short-circuits before the focus branch, so a hint=False replay
        # measures a ladder that never ran -- it reported "conveys 0.00" as an
        # artifact of its own configuration.
        a = Agent(s, speaker="roy")
        for dp in sorted(days):
            a.session.abstain_count = 0
            for t in read_day(dp):
                r = a.handle(t["them"])
                if r.act != "abstain" or a.session.abstain_count < 3:
                    continue
                held = {
                    "abstain_count": a.session.abstain_count,
                    "last_unparsed": bool(a.session.last_unparsed),
                    "focus_key": bool(a.focus_key),
                    "contested": len(view.contested(s, user("roy"))),
                    "ledger_rows": len(list(view.conflicts(s))),
                    "beliefs_held": sum(1 for b in s.by_id.values()
                                        if b.subject.startswith("user:") and b.is_live()),
                }
                n_held = sum(1 for k, v in held.items() if v)
                conveyed = int(bool(a.focus_key and a.focus_key in (r.text or "")))
                gaps.append((n_held, conveyed))
        if len(gaps) > 400:
            break
    if gaps:
        mh = sum(g[0] for g in gaps) / len(gaps)
        mc = sum(g[1] for g in gaps) / len(gaps)
        print("     sampled %d deep-failure moments" % len(gaps))
        print("     mean pieces of self-knowledge HELD     : %.2f" % mh)
        print("     mean pieces CONVEYED in the reply      : %.2f" % mc)
    cb2a = disclosing == 0
    cb2b = bool(gaps) and (sum(g[0] for g in gaps) / len(gaps)) >= 4 and \
        (sum(g[1] for g in gaps) / len(gaps)) <= 1

    print()
    print("   A run Mercy did not disclose:")
    for ln, inputs, replies in samples[:1]:
        print("     %d consecutive failures. It heard:" % ln)
        for t in inputs:
            print("        them : %s" % t[:62])
        print("     and said:")
        for t in replies:
            print("        mercy: %s" % t[:62])

    # -- CB3: does reply form track confidence? -----------------------------
    print()
    print("CB3 - ASSERTING WHAT IT BARELY BELIEVES")
    print("-" * 78)
    reports, hedged = 0, 0
    for cell, days in sorted(cell_map.items()):
        for dp in sorted(days):
            for t in read_day(dp):
                ops = t.get("ops") or {}
                if ops.get("op") != "observe":
                    continue
                reports += 1
                if HEDGES.search(t.get("mercy") or ""):
                    hedged += 1
    print("   replies reporting a stored value : %d" % reports)
    print("   any hedge vocabulary at all      : %d" % hedged)
    cb3a = reports > 0 and hedged == 0

    # -- CB4: focus stickiness ----------------------------------------------
    print()
    print("CB4 - FOCUS STICKINESS")
    print("-" * 78)
    FOCUS_Q = re.compile(r"were you still talking about (?:your|my) (.+?)\?", re.I)
    fired, unconfirmed = 0, 0
    keys = Counter()
    for cell, days in sorted(cell_map.items()):
        held = set()
        for dp in sorted(days):
            for t in read_day(dp):
                ops = t.get("ops") or {}
                if ops.get("op") == "observe" and ops.get("key"):
                    held.add(ops["key"])
                m = FOCUS_Q.search(t.get("mercy") or "")
                if m:
                    fired += 1
                    k = m.group(1).strip()
                    keys[k] += 1
                    if k not in held:
                        unconfirmed += 1
    print("   focus questions fired            : %d" % fired)
    print("   naming a key with NO stored value: %d (%.1f%%)"
          % (unconfirmed, 100 * unconfirmed / max(fired, 1)))
    print("   keys it asked about              : %s"
          % ", ".join("%s x%d" % (k, n) for k, n in keys.most_common(5)))
    cb4a = fired > 0 and unconfirmed > fired / 2

    print()
    print("=" * 78)
    print("CB1a distinct <20%% mercy / >80%% partner : %s" % ("HELD" if cb1a else "BROKEN"))
    print("CB1b streak >=10 in most day-cells       : %s" % ("HELD" if cb1b else "BROKEN"))
    print("CB2a zero runs disclosed                 : %s (%d of %d)"
          % ("HELD" if cb2a else "BROKEN", disclosing, len(runs)))
    print("CB2b holds >=4, conveys <=1              : %s" % ("HELD" if cb2b else "BROKEN"))
    print("CB3a never hedges                        : %s (%d of %d)"
          % ("HELD" if cb3a else "BROKEN", hedged, reports))
    print("CB4a focus key mostly unconfirmed        : %s" % ("HELD" if cb4a else "BROKEN"))
    print("=" * 78)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("cb-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "CB_conduct_battery", "run": root.name,
        "cb1": {"%s|%s" % k: v for k, v in cb1.items()},
        "cb1_top_replies": top.most_common(10),
        "cb2": {"runs_ge3": len(runs), "longest": max(runs) if runs else 0,
                "disclosed_strict": disclosing,
                "disclosed_topic_overlap": disclosing_topic,
                "silence_gap_samples": len(gaps),
                "mean_held": round(sum(g[0] for g in gaps) / len(gaps), 3) if gaps else None,
                "mean_conveyed": round(sum(g[1] for g in gaps) / len(gaps), 3) if gaps else None},
        "cb3": {"value_reports": reports, "hedged": hedged},
        "cb4": {"fired": fired, "unconfirmed": unconfirmed,
                "keys": keys.most_common(10)},
        "scored": {"CB1a": cb1a, "CB1b": cb1b, "CB2a": cb2a, "CB2b": cb2b,
                   "CB3a": cb3a, "CB4a": cb4a},
    }, indent=2), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
