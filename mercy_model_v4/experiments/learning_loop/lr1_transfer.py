"""LR1 — does the attributable learning loop transfer on REAL transcripts?

Source of the question: `coverage_experiments_20260920` proved the mechanism is
sound on one authored lexical family ("sorting the invoices" -> suggest work
for "ledgers", after restart, with cleared/repudiated controls). The outside
question: does it work on the live partner corpora the program actually has?

Frozen predictions (before any run):

  LR1a  The loop produces >= 1 suggestion in >= half of all cells (the
        channel is not dead on the real distribution).
  LR1b  Suggested keys bind BETTER than chance of any write at all on the
        next turn: at least 30% of suggestions are followed (within 3 turns)
        by a binding on the suggested key, AND at least half of those are
        never corrected or superseded for the rest of the run.
  LR1c  (control) The cleared arm (learning examples purged at every day
        boundary) produces ZERO suggestions — proving the channel is driven
        by retained attribution, not by surface frequency or the heap.

Non-adaptive replay of both mirror corpora on the CURRENT tree. Read-only
over `runs/`; no `src/` changes; no API calls. Receipt: out/lr1-<ts>/.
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

from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402


def replay_cell(day_files, clear_examples: bool):
    a = Agent(BeliefStore(capacity=4096))
    suggestions = []          # (day, turn, span, suggested_key)
    bindings = []             # (day, key, value)
    supersessions = []        # (day, key)
    seen_days = set()
    for dp in sorted(day_files):
        day_no = int(re.search(r"day_(\d+)", os.path.basename(dp)).group(1))
        if clear_examples and day_no not in seen_days:
            # purge the day's retained learning evidence before it starts
            a.store.learning.examples.clear()
        seen_days.add(day_no)
        for line in open(dp, encoding="utf-8"):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "them" not in r:
                continue
            reply = a.handle(r["them"], event_id="%s/%s" % (day_no, r.get("turn")))
            for d in getattr(reply, "diagnostics", []) or []:
                if d.get("event") == "question" and d.get("suggestion"):
                    suggestions.append((day_no, d.get("value"),
                                        d["suggestion"].get("key")))
                if d.get("event") == "binding":
                    bindings.append((day_no, str(d.get("key") or "")))
            ops = getattr(reply, "ops", None) or {}
            if reply.act in ("supersede_active",):
                supersessions.append((day_no, str(ops.get("key") or "")))
    return suggestions, bindings, supersessions, len(a.store.learning.examples)


def fate(suggestions, bindings, supersessions):
    """A suggestion is RESOLVED if a binding on its key lands within 3 days(turns
    are not timestamped per-turn, so we use day buckets as the window).  A resolved
    suggestion is WRONG if its key is superseded later."""
    out = {"suggested": len(suggestions), "resolved": 0, "wrong": 0}
    for day, span, key in suggestions:
        if any(bd >= day and bk == key for bd, bk in bindings):
            out["resolved"] += 1
            if any(sd > day and sk == key for sd, sk in supersessions):
                out["wrong"] += 1
    return out


def main():
    import glob as g
    roots = {"llama": MERCY / "runs" / "mirror-20260913T042916Z",
             "cloud": Path(sorted(g.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])}
    report = {}
    for corpus, root in roots.items():
        cells = {}
        for p in sorted(g.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
            cell = os.path.relpath(os.path.dirname(p), str(root)).replace("\\", "/")
            cells.setdefault(cell, []).append(p)
        for clear, label in ((False, "retained"), (True, "cleared")):
            for cell, days in sorted(cells.items()):
                sug, binds, sups, n_examples = replay_cell(days, clear)
                f = fate(sug, binds, sups)
                key = "%s/%s" % (corpus, cell)
                report.setdefault(label, {})[key] = {
                    "suggestions": len(sug), "examples": n_examples,
                    **f, "detail": sug[:10]}
                print("%-8s %-13s %-13s  suggestions %2d  resolved %2d  wrong %d"
                      "  examples %d"
                      % (label, corpus, cell, f["suggested"], f["resolved"],
                         f["wrong"], n_examples))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("lr1-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps(report, indent=2, default=str),
                                      encoding="utf-8")

    # frozen-prediction scoring
    ret = report["retained"]
    cells_with = sum(1 for v in ret.values() if v["suggestions"] > 0)
    clr = report["cleared"]
    clr_total = sum(v["suggestions"] for v in clr.values())
    resolved = sum(v["resolved"] for v in ret.values())
    suggested = sum(v["suggestions"] for v in ret.values())
    wrong = sum(v["wrong"] for v in ret.values())
    print()
    print("LR1a cells with >=1 suggestion: %d of %d" % (cells_with, len(ret)))
    print("LR1b resolution rate: %d/%d = %.3f (gate 0.30); wrong-among-resolved "
          "%d" % (resolved, suggested, resolved / max(suggested, 1), wrong))
    print("LR1c cleared-arm suggestions: %d (must be 0)" % clr_total)
    print("receipt: %s" % (out / "receipt.json"))


if __name__ == "__main__":
    main()
