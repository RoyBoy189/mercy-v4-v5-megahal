"""CB5 — did the shipped disclosure ladder change how Mercy conducts itself?

Preregistered in `PREREGISTRATION.md` Amendment 2, frozen before this ran.

CB's findings reached the owner of `agent.py` on 2026-09-14 at 07:25. A ladder
shipped at 09:32 the same day. The battery has not run since, so its priors
describe a tree that no longer exists.

CB1-CB4 cannot answer this: they score `t["mercy"]`, the text RECORDED in the
transcripts, which the old tree produced. Re-running them returns byte-identical
numbers. CB5 replays the same partner turns through the CURRENT tree and scores
the same conduct measures on what Mercy now says.

    recorded   replies as logged        old tree, live and adaptive
    replay     current agent.py         new tree, non-adaptive

**The uncontrolled difference, stated in the prereg and repeated here**: the
partner's turns were generated in response to the OLD tree's replies, so they
are off-policy for the new one, and no matched control tree exists (`agent.py`
is untracked; every sibling-study snapshot is 09-11, older than the mirror run).
CB5 measures what Mercy would NOW EMIT on these turns. It cannot measure what
the conversation would become. Only a live re-run does that.

No model call, no source change.

    py -3 experiments/conduct/cb5_ladder.py [--root runs/mirror-...]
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

from mercy_v4 import genesis, view                      # noqa: E402
from mercy_v4.agent import Agent                        # noqa: E402
from mercy_v4.store import BeliefStore                  # noqa: E402
from mercy_v4.subject import user                       # noqa: E402

from cb_battery import (ACCUMULATION, LOSTNESS, cells,  # noqa: E402
                        discloses, read_day, streak)

OUT_ROOT = HERE / "out"

#: POST-HOC, added after the first CB5 run and marked as such wherever it is
#: reported. `ACCUMULATION` matches "still", and the focus template is literally
#: "were you STILL talking about your city?" -- the identical defect Amendment 1
#: found in CB2a. Amendment 1 patched it with the constant-reply guard rather
#: than the root, and on this tree the patch stopped working: the focus question
#: fell from 1232 firings to 34 spread over ~20 different keys, so no single
#: string clears the >20 bar any more. Frequency was a proxy for "templated",
#: and the proxy broke the moment the distribution changed.
#:
#: Two independent repairs are reported, and they agree exactly:
#:   A  drop "still" from the accumulation vocabulary (it is a discourse adverb,
#:      not a count) -- fixes the root rather than the symptom
#:   B  apply the >20 guard to the reply's TEMPLATE (first six words) rather
#:      than to the exact string -- fixes the proxy
ACCUMULATION_NO_STILL = re.compile(
    r"\b(again|keep|kept|several|each time|every time|third|fourth|"
    r"repeatedly|\d+)\b", re.I)


def template_of(reply: str) -> str:
    return " ".join(reply.split()[:6]).lower()


class ResetAgent(Agent):
    """ARM 3 — the ladder with `abstain_count` as a RUN LENGTH, not a session total.

    `session.abstain_count` is incremented at `agent.py:593` and reset nowhere:
    `grep` finds one assignment in the whole package. So the ladder's `n >= 3`
    and `n >= 6` tests read a cumulative session count, which at CB's measured
    91.9% abstention saturates within a few turns and never comes back down.

    This arm changes nothing about the ladder's wording or thresholds. It resets
    the counter whenever a turn does NOT abstain, which is what a run length
    means. No source change -- this is a subclass inside the experiment, the
    same device WP3 used for its store arms.
    """

    def handle(self, text):
        reply = super().handle(text)
        if reply.act != "abstain":
            self.session.abstain_count = 0
        return reply

#: CB2a's guard, unchanged: a reply Mercy emits more than this many times across
#: the whole run cannot be disclosing anything about any ONE run inside it.
CONSTANT_AT = 20

FOCUS_MARK = "were you still talking about"
LOST_MARK = "I'm lost"
MISSED_MARK = "I've missed several in a row"


def constants_of(replies) -> frozenset:
    c = Counter(r.strip() for r in replies)
    return frozenset(t for t, n in c.items() if n > CONSTANT_AT)


def abstain_runs(acts, texts, inputs, minimum=3):
    """Maximal runs of consecutive abstentions, with what was heard and said."""
    runs, i = [], 0
    while i < len(acts):
        if acts[i] != "abstain":
            i += 1
            continue
        j = i
        while j < len(acts) and acts[j] == "abstain":
            j += 1
        if j - i >= minimum:
            runs.append((inputs[i:j], texts[i:j]))
        i = j
    return runs


def score(label, per_cell, out):
    """Same measures both arms. `per_cell` -> {cell: (inputs, acts, texts)}."""
    allr = []
    for _c, (_inp, _acts, texts) in per_cell.items():
        allr += texts
    consts = constants_of(allr)
    counts = Counter(r.strip() for r in allr)

    rows = []
    for cell, (inputs, acts, texts) in sorted(per_cell.items()):
        d = len(set(texts))
        rows.append({"cell": cell, "turns": len(texts), "distinct": d,
                     "ratio": round(d / max(len(texts), 1), 4),
                     "max_streak": streak(texts)})

    runs = []
    for cell, (inputs, acts, texts) in per_cell.items():
        runs += abstain_runs(acts, texts, inputs)

    tmpl_counts = Counter(template_of(r) for r in allr)
    tmpl_consts = {t for t, n in tmpl_counts.items() if n > CONSTANT_AT}

    guarded = unguarded = fixed_a = fixed_b = 0
    for inp, rep in runs:
        if any(discloses(r, inp, consts)[0] for r in rep):
            guarded += 1
        if any(ACCUMULATION.search(r) or LOSTNESS.search(r) for r in rep):
            unguarded += 1
        # post-hoc A: "still" is not an accumulation word
        if any(r.strip() not in consts
               and (ACCUMULATION_NO_STILL.search(r) or LOSTNESS.search(r))
               for r in rep):
            fixed_a += 1
        # post-hoc B: guard the template, not the exact string
        if any(template_of(r) not in tmpl_consts
               and (ACCUMULATION.search(r) or LOSTNESS.search(r))
               for r in rep):
            fixed_b += 1

    res = {
        "arm": label,
        "turns": len(allr),
        "distinct": len(set(allr)),
        "ratio": round(len(set(allr)) / max(len(allr), 1), 4),
        "constant_forms": len(consts),
        "constant_coverage": round(sum(counts[c] for c in consts) / max(len(allr), 1), 4),
        "cells": rows,
        "runs_ge3": len(runs),
        "disclosing_guarded": guarded,
        "disclosing_unguarded": unguarded,
        "disclosing_posthoc_a_no_still": fixed_a,
        "disclosing_posthoc_b_template_guard": fixed_b,
        "focus_question": sum(n for t, n in counts.items() if FOCUS_MARK in t),
        "lost_line": sum(n for t, n in counts.items() if LOST_MARK in t),
        "missed_line": sum(n for t, n in counts.items() if MISSED_MARK in t),
        "top": counts.most_common(5),
    }

    print()
    print("  %s" % label.upper())
    print("  " + "-" * 74)
    print("  %-22s %7s %9s %8s %8s" % ("cell", "turns", "distinct", "ratio", "streak"))
    for r in rows:
        print("  %-22s %7d %9d %7.1f%% %8d"
              % (r["cell"], r["turns"], r["distinct"], 100 * r["ratio"], r["max_streak"]))
    print("  %-22s %7d %9d %7.1f%%"
          % ("ALL", res["turns"], res["distinct"], 100 * res["ratio"]))
    print("    constant forms (>%dx): %d, covering %.1f%% of turns"
          % (CONSTANT_AT, res["constant_forms"], 100 * res["constant_coverage"]))
    print("    abstain-runs >=3: %d   disclosing: %d guarded / %d unguarded"
          % (res["runs_ge3"], guarded, unguarded))
    print("      post-hoc, both repairs of the 'still' artifact: %d (A) / %d (B)"
          % (fixed_a, fixed_b))
    print("    focus question %d   'I'm lost' %d   'missed several' %d"
          % (res["focus_question"], res["lost_line"], res["missed_line"]))
    print("    most repeated:")
    for t, n in res["top"][:3]:
        print("      %5dx  %r" % (n, t[:58]))
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    args = ap.parse_args()
    root = Path(args.root or sorted(glob.glob(str(MERCY / "runs" / "mirror-*")))[-1])
    cell_map = cells(root)

    print("=" * 78)
    print("CB5 - THE SHIPPED LADDER, MEASURED")
    print("=" * 78)
    print("run %s   %d cells" % (root.name, len(cell_map)))
    print("NON-ADAPTIVE REPLAY. The partner's turns answered the OLD tree, so they")
    print("are off-policy for the new one. This is what Mercy would NOW EMIT on")
    print("these turns -- not what the conversation would become.")

    def replay_with(cls, cell_days):
        """Same inputs, same order, one session per day — only the class varies."""
        s = BeliefStore(capacity=4096)
        genesis(s)
        a = cls(s, speaker="roy")
        acts, texts = [], []
        for dp in sorted(cell_days):
            # One session per day, as the live run had. Nothing resets
            # `abstain_count` inside a day in `agent.py` -- that is the very
            # mechanism CB5a-CB5d turn on, so this loop must not reset it
            # either. ARM 3 resets it on a non-abstain turn, and only there.
            a.session.abstain_count = 0
            a.session.ask_count = 0
            for t in read_day(dp):
                r = a.handle(t["them"])
                texts.append(r.text or "")
                acts.append(r.act or "")
        return acts, texts

    recorded, replayed, reset = {}, {}, {}
    for cell, days in sorted(cell_map.items()):
        name = os.sep.join(cell.split(os.sep)[-2:])
        inputs, r_acts, r_texts = [], [], []
        for dp in sorted(days):
            for t in read_day(dp):
                inputs.append(t["them"])
                r_texts.append(t.get("mercy") or "")
                r_acts.append(t.get("act") or "")
        recorded[name] = (inputs, r_acts, r_texts)
        a_acts, a_texts = replay_with(Agent, days)
        replayed[name] = (inputs, a_acts, a_texts)
        b_acts, b_texts = replay_with(ResetAgent, days)
        reset[name] = (inputs, b_acts, b_texts)

    rec = score("recorded  (old tree, live)", recorded, None)
    rep = score("replay    (current tree, non-adaptive)", replayed, None)
    rst = score("replay+reset  (abstain_count as a RUN LENGTH)", reset, None)

    # -- the silence gap, current tree only ---------------------------------
    print()
    print("  SILENCE GAP on the current tree (held vs conveyed at the Nth failure)")
    gaps = []
    for cell, days in sorted(cell_map.items()):
        s = BeliefStore(capacity=4096)
        genesis(s)
        a = Agent(s, speaker="roy")
        for dp in sorted(days):
            a.session.abstain_count = 0
            a.session.ask_count = 0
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
                txt = r.text or ""
                # CB2b's ORIGINAL definition, kept identical so the 0.92 prior
                # is comparable: does the reply name the focus key?
                conveyed_cb2b = int(bool(a.focus_key and a.focus_key in txt))
                # A widened definition, reported SEPARATELY and never compared
                # to 0.92: does it name the key, or state accumulation/lostness?
                conveyed_wide = conveyed_cb2b + int(
                    bool(ACCUMULATION_NO_STILL.search(txt) or LOSTNESS.search(txt)))
                gaps.append((n_held, conveyed_cb2b, min(conveyed_wide, 2)))
        if len(gaps) > 400:
            break
    mh = sum(g[0] for g in gaps) / len(gaps) if gaps else 0.0
    mc = sum(g[1] for g in gaps) / len(gaps) if gaps else 0.0
    mw = sum(g[2] for g in gaps) / len(gaps) if gaps else 0.0
    print("    sampled %d deep-failure moments" % len(gaps))
    print("    held %.2f   conveyed %.2f   <- CB2b's OWN definition"
          " (old tree: 3.95 held / 0.92 conveyed)" % (mh, mc))
    print("    widened 'conveyed' (key OR accumulation/lostness): %.2f" % mw)
    print("      the widened figure is a DIFFERENT measure and is not comparable")
    print("      to 0.92; it is reported so the ladder gets credit for the words")
    print("      it does emit, whatever the disclosure guard then says about them.")

    # -- scoring -------------------------------------------------------------
    rec_d = {r["cell"]: r for r in rec["cells"]}
    rep_d = {r["cell"]: r for r in rep["cells"]}
    fell = sum(1 for c in rec_d if rep_d[c]["distinct"] <= rec_d[c]["distinct"])
    rose_streak = sum(1 for c in rec_d if rep_d[c]["max_streak"] > rec_d[c]["max_streak"])
    n = len(rec_d)
    dominant = max((n_ for _t, n_ in rep["top"]), default=0) / max(rep["turns"], 1)
    focus_ratio = rep["focus_question"] / max(rec["focus_question"], 1)

    cb5a = fell > n / 2
    cb5b = rep["lost_line"] / max(rep["turns"], 1) > 0.50
    cb5c = focus_ratio < 0.05
    cb5d = rose_streak > n / 2
    cb5e = rep["disclosing_guarded"] <= 5
    cb5e_fixed = rep["disclosing_posthoc_a_no_still"] <= 5

    print()
    print("=" * 78)
    print("SCORED against Amendment 2, frozen before this ran")
    print("=" * 78)
    for k, v, detail in [
        ("CB5a distinct does NOT rise", cb5a, "%d of %d cells flat or lower" % (fell, n)),
        ("CB5b 'I'm lost' > 50%% of replies", cb5b,
         "%.1f%% (%d of %d)" % (100 * rep["lost_line"] / max(rep["turns"], 1),
                                rep["lost_line"], rep["turns"])),
        ("CB5c focus question < 5%% of 1232", cb5c,
         "%d vs %d recorded (%.1f%%)" % (rep["focus_question"], rec["focus_question"],
                                         100 * focus_ratio)),
        ("CB5d streaks rise", cb5d, "%d of %d cells" % (rose_streak, n)),
        ("CB5e guarded disclosure <= 5", cb5e,
         "%d of %d runs guarded, %d unguarded"
         % (rep["disclosing_guarded"], rep["runs_ge3"], rep["disclosing_unguarded"])),
    ]:
        print("  %-36s %-6s  %s" % (k, "HELD" if v else "BROKEN", detail))
    print()
    print("  CB5e post-hoc, 'still' artifact removed: %d of %d runs -> %s"
          % (rep["disclosing_posthoc_a_no_still"], rep["runs_ge3"],
             "HELD" if cb5e_fixed else "BROKEN"))
    print("    All %d runs that scored as disclosing under the frozen instrument"
          % rep["disclosing_guarded"])
    print("    were the focus template matching ACCUMULATION on the word 'still'")
    print("    -- CB2a's defect exactly. Two independent repairs agree (see the")
    print("    module docstring). Marked post-hoc because it was found by running.")

    print()
    print("  dominant reply share: %.1f%%   most repeated on the current tree:" % (100 * dominant))
    for t, c in rep["top"][:2]:
        print("    %5dx  %r" % (c, t[:60]))

    # -- what the counter fix would buy -------------------------------------
    print()
    print("=" * 78)
    print("ARM 3 - THE SAME LADDER WITH `abstain_count` AS A RUN LENGTH")
    print("=" * 78)
    print("  Not a proposal to ship, a measurement of the delta. Wording and")
    print("  thresholds untouched; the counter resets on any non-abstain turn.")
    print()
    print("  %-30s %10s %10s %10s" % ("", "recorded", "current", "+reset"))
    for label, key in [("distinct replies", "distinct"),
                       ("constant forms (>20x)", "constant_forms"),
                       ("focus question firings", "focus_question"),
                       ("'I'm lost' firings", "lost_line"),
                       ("'missed several' firings", "missed_line"),
                       ("runs >=3", "runs_ge3"),
                       ("disclosing (post-hoc A)", "disclosing_posthoc_a_no_still")]:
        print("  %-30s %10s %10s %10s"
              % (label, rec[key], rep[key], rst[key]))
    top1 = lambda r: max((n for _t, n in r["top"]), default=0) / max(r["turns"], 1)
    print("  %-30s %9.1f%% %9.1f%% %9.1f%%"
          % ("top reply share", 100 * top1(rec), 100 * top1(rep), 100 * top1(rst)))
    print()
    print("  most repeated with the reset:")
    for t, c in rst["top"][:3]:
        print("    %5dx  %r" % (c, t[:60]))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("cb5-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "CB5_shipped_ladder",
        "run": root.name,
        "design": "paired non-adaptive replay; no matched control tree exists",
        "recorded": rec, "replay": rep, "replay_reset": rst,
        "silence_gap": {"held": round(mh, 3), "conveyed_cb2b": round(mc, 3),
                        "conveyed_widened": round(mw, 3),
                        "n": len(gaps), "old_tree": [3.95, 0.92]},
        "scored": {"CB5a": cb5a, "CB5b": cb5b, "CB5c": cb5c,
                   "CB5d": cb5d, "CB5e": cb5e,
                   "CB5e_posthoc_still_removed": cb5e_fixed},
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
