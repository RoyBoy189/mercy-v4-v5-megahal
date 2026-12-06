"""RECLAIM — Move 1, the inward-first slice: facts Mercy already owns and
fails to re-hear.

Rationale (operator-approved 2026-09-19; ordering set after the PIPE closure):
STATE_CENSUS_VERB measured 30 missed facts, of which ~9 are values the store
ALREADY holds under some key and fails to re-recognize. Kimi's census
(49/150 fact-bearing, 2 captured) points the same way from its own sheet.

Frozen predictions (before running):

  RC1  events exist at scale: >= 20 turns across both corpora where the
       partner's text contains a token equal to the VALUE of a live
       user-subject belief, and Mercy stores NOTHING on that turn.
  RC2  those events cluster early (they are the partner re-stating things
       after Mercy's abstention prompted it) — the median day is < 3.
  RC3  the opposite control: turns that DO store a value already held are
       rare (< half of RC1's count) — otherwise re-recognition is not the
       failure I am claiming.

Caveat, stated in advance: an event like this is a REINFORCEMENT opportunity
lost, not always a new fact. The 9-of-30 claim is about new-fact recovery;
this instrument measures the wedge of it first.

Non-adaptive replay, no src changes. Receipt: out/rc-<ts>/receipt.json
"""
import glob
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(MERCY / "experiments" / "asking_live"))

from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402
from al0_population import FUNCTION_WORDS  # noqa: E402

#: v1.1 amendment (2026-09-19, before any scoring change): the first pass
#: counted a match whenever ANY token of ANY live belief's value appeared in
#: the turn — which let junk values make the whole corpus "re-recognized"
#: ('the' <- 'the cat', 'like' <- a mis-stored 'like' under work). 917 events,
#: mostly that echo. Tightened: participate only values that are (a) <= 4
#: tokens, (b) free of function words and hedges, (c) alpha tokens only.
STOP = set(FUNCTION_WORDS) | {"probably", "maybe", "perhaps", "guess",
                              "think", "really", "dunno", "sort", "kind",
                              "possibly", "might"}


def toks(t):
    return [x for x in (x.strip(".,!?;:'\"") for x in t.lower().split())
            if len(x) >= 3 and x.isalpha()]


def clean_value(value):
    vt = toks(str(value))
    if not vt or len(vt) > 4:
        return None
    if any(t in STOP for t in vt):
        return None
    return vt


def main():
    roots = {"llama": MERCY / "runs" / "mirror-20260913T042916Z",
             "cloud": Path(sorted(glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])}
    out_cells = []
    all_events = []
    stored_hits = 0
    opp = 0
    for corpus, root in roots.items():
        cells = {}
        for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
            cell = os.path.relpath(os.path.dirname(p), str(root)).replace("\\", "/")
            cells.setdefault(cell, []).append(p)
        for cell, day_files in sorted(cells.items()):
            a = Agent(BeliefStore(capacity=4096))
            ev = 0
            ex = []
            days_with = set()
            for dp in sorted(day_files):
                day_no = int(re_search_day(dp))
                for line in open(dp, encoding="utf-8"):
                    try:
                        r = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if "them" not in r:
                        continue
                    held = {}
                    for b in a.store.by_id.values():
                        if (str(b.subject).startswith("user:")
                                and b.is_live()
                                and str(b.subject) != "self"):
                            vt = clean_value(b.value)
                            if vt is None:
                                continue
                            for t in vt:
                                held.setdefault(t, []).append(b.key)
                    before = {(b.key, b.value) for b in a.store.by_id.values()
                              if b.is_live()}
                    text = r["them"]
                    mentioned = sorted(set(toks(text)) & set(held))
                    try:
                        resp = a.handle(text)
                    except Exception:
                        continue
                    after = {(b.key, b.value) for b in a.store.by_id.values()
                             if b.is_live()}
                    wrote = after - before
                    opp += 1
                    if mentioned:
                        # v1.2 amendment: a NO_WRITE revise of the existing
                        # belief IS re-recognition. An event counts only when
                        # the turn carried a held value and the being neither
                        # wrote nor revised anything it could see.
                        ops = getattr(resp, "ops", None) or {}
                        act = getattr(resp, "act", None)
                        understood_op = bool(ops) or act in (
                            "answer", "query", "social", "self:unsure",
                            "teach")
                        if wrote:
                            stored_hits += 1
                        elif not understood_op:
                            ev += 1
                            days_with.add(day_no)
                            if len(ex) < 4:
                                ex.append({"day": day_no, "text": text[:60],
                                           "held_on": {t: held[t]
                                                       for t in mentioned}})
            ev_row = {"corpus": corpus, "cell": cell,
                      "events": ev, "days": sorted(days_with),
                      "examples": ex}
            out_cells.append(ev_row)
            all_events.extend([(corpus, cell, e["day"]) for e in ex])

    days = sorted(d for _c, _cl, d in all_events)
    med_day = days[len(days) // 2] if days else None
    total_events = sum(c["events"] for c in out_cells)
    print("=" * 78)
    print("RECLAIM — held values restated, never re-recognized")
    print("=" * 78)
    for c in out_cells:
        print("  %-6s %-13s events %3d  days %s"
              % (c["corpus"], c["cell"], c["events"], c["days"]))
    print()
    print("  RC1 total events: %d   (gate >= 20)" % total_events)
    print("  RC2 median day of sampled events: %s (gate: < 3)" % med_day)
    print("  RC3 restated-and-stored: %d   (control; should be << events)"
          % stored_hits)
    print()
    for c in out_cells:
        for e in c["examples"][:2]:
            print("   %-6s %-12s d%d %r" % (c["corpus"], c["cell"],
                                            e["day"], e["text"]))
            print("        held: %s" % e["held_on"])

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("rc-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "cells": out_cells,
        "verdicts": {"RC1": total_events, "RC2_median_day": med_day,
                     "RC3_stored_hits": stored_hits}},
        indent=2, default=str), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))


def re_search_day(dp):
    import re
    return int(re.search(r"day_(\d+)", os.path.basename(dp)).group(1))


if __name__ == "__main__":
    main()
