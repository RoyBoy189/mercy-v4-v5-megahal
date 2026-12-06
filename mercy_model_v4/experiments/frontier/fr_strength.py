"""STRENGTH — can Mercy produce the label its store already uses correctly?

Design frozen in PREREGISTRATION_STRENGTH.md before this file existed and before
`scoped_strength` had been run on a single row of this corpus.

    py -3 experiments/frontier/fr_strength.py

ZERO metered calls; this module must never import urllib.request. NO `src/` change.

WHY. STATE_TIEBREAK.md closed the arbitration line: the store resolves 28 of 34
knowledge-update slots correctly GIVEN the strength label. What Mercy cannot do is
PRODUCE the label -- a claim that rested on two aggregate rates and nothing else.
The source utterance behind every extracted op is recoverable via `turn_id`, so the
comparison is direct.

AGREEMENT IS NOT CORRECTNESS. The extractor is a model. Where it and Mercy disagree
neither is known to be right, so disagreement is reported in BOTH directions and a
hand-adjudicated sample (P5) is the only thing here that touches ground truth. The
labels are a measuring stick over a frozen corpus, never a runtime component -- §1
forbids a model in the parse path and nothing here proposes one.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import perception  # noqa: E402

OPS = REPO / "experiments" / "benchmark" / "data" / "extractions_ops.jsonl"
ORACLE = REPO / "experiments" / "benchmark" / "data" / "longmemeval_oracle.json"

LABELS = ("weak", "confirmed", "correction")

#: FROZEN in the prereg. P3 asks what fraction of the correction MISSES carry one.
TEMPORAL = ("now", "these days", "since", "no longer", "anymore", "used to",
            "switched", "moved", "upgraded", "up to", "currently")

#: P5 sample size, frozen.
ADJUDICATE_N = 20

_W = re.compile(r"[a-z0-9']+")


def load_rows():
    """Join ops to their source turn. `turn_id` is `<qid>:<session_id>:<turn_index>`."""
    oracle = json.loads(ORACLE.read_text(encoding="utf-8"))
    by_q = {r["question_id"]: r for r in oracle}
    rows, missing = [], 0
    for line in OPS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        qid = rec["question_id"]
        q = by_q.get(qid)
        if q is None:
            continue
        idx = {}
        for sid, sess in zip(q["haystack_session_ids"], q["haystack_sessions"]):
            for i, t in enumerate(sess):
                idx["%s:%s:%d" % (qid, sid, i)] = t
        for o in (rec.get("history_ops") or []):
            if o.get("op") != "observe" or not o.get("key"):
                continue
            turn = idx.get(o.get("turn_id", ""))
            if turn is None:
                missing += 1
                continue
            rows.append({"qid": qid, "key": str(o["key"]), "value": str(o.get("value", "")),
                         "gold": o.get("strength", "confirmed"),
                         "text": str(turn.get("content", "")),
                         "role": turn.get("role", "")})
    return rows, missing


def fell_back(text: str, value: str) -> bool:
    """Did `scoped_strength` fail to locate the value and score the WHOLE text?

    Mirrors perception.py:375-378 exactly. Printed before any matrix: if this fires
    on most rows the instrument measures the fallback, not the scoping, and P1-P3 are
    VOID. `fr_gap.py` manufactured a finding this way earlier today.
    """
    first = (value.split() or [""])[0].lower()
    return not first or text.lower().find(first) < 0


def scoped_span(text: str, value: str) -> str:
    """The span `scoped_strength` actually scores, recovered for display."""
    low = text.lower()
    first = (value.split() or [""])[0].lower()
    i = low.find(first) if first else -1
    if i < 0:
        return low
    end = len(low)
    for j in range(i, len(low)):
        if low[j] in ".!?":
            end = j + 1
            break
    return low[:end]


def temporal_hits(s: str):
    """Token-level, not substring.

    MEASURED 2026-09-20: the first version of this function used `t in s`, and `now`
    is inside `know` -- it claimed 25 of 56 misses (45%) where the true count is 22
    (39%), which is the difference between P3 holding and P3 breaking. `perception.py:425`
    carries the same warning verbatim ("substring `no` matches *know*, *now*, *north*,
    so this is tested on tokens -- this repo has paid for substring matching five
    times"). It has now paid a sixth time, in an instrument written to audit exactly
    this class of defect.
    """
    toks = _W.findall(s.lower())
    joined = " ".join(toks)
    out = []
    for t in TEMPORAL:
        if (t in joined) if " " in t else (t in toks):
            out.append(t)
    return out


def has_temporal(s: str) -> bool:
    return bool(temporal_hits(s))


def prf(matrix, label):
    """Precision and recall for one label, always returned as a pair."""
    tp = matrix[(label, label)]
    predicted = sum(v for (g, p), v in matrix.items() if p == label)
    actual = sum(v for (g, p), v in matrix.items() if g == label)
    return (tp / predicted if predicted else float("nan"),
            tp / actual if actual else float("nan"), tp, predicted, actual)


def main() -> int:
    if not OPS.exists() or not ORACLE.exists():
        print("missing corpus")
        return 1
    rows, missing = load_rows()

    print("=" * 78)
    print("STRENGTH — PREREGISTRATION_STRENGTH.md, frozen before this instrument and")
    print("before scoped_strength was run on a single row of this corpus.")
    print("SUT: perception.scoped_strength (perception.py:364) -> strength (:353)")
    print("=" * 78)
    print()
    print("  observe ops joined to source text : %d" % len(rows))
    print("  ops whose turn_id did not resolve : %d" % missing)

    # -- THE VOID CHECK, printed before any matrix
    fb = [r for r in rows if fell_back(r["text"], r["value"])]
    rate = len(fb) / float(len(rows) or 1)
    print()
    print("  FALLBACK CHECK — scoped_strength scores the WHOLE text when it cannot")
    print("  locate the value (perception.py:377-378).")
    print("     rows falling back : %d of %d  (%.0f%%)" % (len(fb), len(rows), 100 * rate))
    if rate > 0.5:
        print()
        print("  VOID — the join is too lossy to measure SCOPING. Everything below would")
        print("  describe strength() on whole utterances. Reported, not interpreted.")

    for r in rows:
        r["mercy"] = perception.scoped_strength(r["text"], r["value"])

    matrix = Counter((r["gold"], r["mercy"]) for r in rows)
    print()
    print("  CONFUSION — rows are the EXTRACTOR's label, columns Mercy's")
    print("     %-14s %s" % ("gold \\ mercy", "".join("%-13s" % c for c in LABELS)))
    for g in LABELS:
        print("     %-14s %s   (n=%d)"
              % (g, "".join("%-13d" % matrix[(g, p)] for p in LABELS),
                 sum(matrix[(g, p)] for p in LABELS)))
    agree = sum(matrix[(l, l)] for l in LABELS)
    print()
    print("     agreement %d/%d (%.0f%%)  — AGREEMENT IS NOT CORRECTNESS"
          % (agree, len(rows), 100.0 * agree / (len(rows) or 1)))

    p, rec, tp, pred, act = prf(matrix, "correction")
    print()
    print("  CORRECTION, precision and recall as a pair (never merged):")
    print("     precision %.3f  (%d of %d Mercy called correction)" % (p, tp, pred))
    print("     recall    %.3f  (%d of %d the extractor called correction)" % (rec, tp, act))

    # -- P3: what do the MISSES look like?
    misses = [r for r in rows if r["gold"] == "correction" and r["mercy"] != "correction"]
    temporal = [r for r in misses if has_temporal(scoped_span(r["text"], r["value"]))]
    tr = len(temporal) / float(len(misses) or 1)
    print()
    print("  MISSES — extractor says correction, Mercy does not: %d" % len(misses))
    print("     carrying a frozen temporal marker: %d  (%.0f%%)" % (len(temporal), 100 * tr))
    for r in temporal[:10]:
        span = scoped_span(r["text"], r["value"])
        hit = (temporal_hits(span) or [""])[0]
        print("        [%s] %-22s %r" % (hit, r["key"][:22], span[-90:]))

    # -- the other direction, equally
    over = [r for r in rows if r["mercy"] == "correction" and r["gold"] != "correction"]
    print()
    print("  OVER-FIRES — Mercy says correction, extractor does not: %d" % len(over))
    cue_hits = Counter()
    for r in over:
        span = scoped_span(r["text"], r["value"])
        for c in perception.CORRECTION_CUES:
            if c in span:
                cue_hits[c] += 1
    print("     which cue fired: %s"
          % ", ".join("%r×%d" % (c, n) for c, n in cue_hits.most_common(8)))
    for r in over[:8]:
        print("        %-22s %r" % (r["key"][:22], scoped_span(r["text"], r["value"])[-90:]))

    # -- P5: the adjudication sample, printed for hand-marking
    corr = [r for r in rows if r["gold"] == "correction"]
    step = max(1, len(corr) // ADJUDICATE_N)
    sample = corr[::step][:ADJUDICATE_N]
    print()
    print("  P5 ADJUDICATION SAMPLE — %d extractor `correction` ops, every %dth, for"
          % (len(sample), step))
    print("  hand-marking. If >25%% are ordinary restatements the 19%% baseline is inflated.")
    for i, r in enumerate(sample, 1):
        print("     %2d. %-20s = %-18s | %s"
              % (i, r["key"][:20], r["value"][:18],
                 scoped_span(r["text"], r["value"])[-84:]))

    print()
    print("=" * 78)
    print("  P1  correction recall < 0.50        %s   (%.3f)"
          % ("HELD  " if rec < 0.50 else "BROKEN", rec))
    print("  P2  correction precision < 0.70     %s   (%.3f)"
          % ("HELD  " if p < 0.70 else "BROKEN", p))
    print("  P3  >=40%% of misses are temporal    %s   (%.0f%%, %d of %d)"
          % ("HELD  " if tr >= 0.40 else "BROKEN", 100 * tr, len(temporal), len(misses)))
    print()
    print("  P4 was PREDICTED TO FAIL: that adding the temporal words to CORRECTION_CUES")
    print("     is the repair. strength() substring-matches over a whole scoped sentence,")
    print("     so `now` in \"what should we do now\" would fire — the same shape as a")
    print("     negation anywhere making \"no, i think i said that\" retract. A repair must")
    print("     bind the marker to the VALUE (see _negated_clause, perception.py:439).")
    print()
    print("  P5 is NOT scored here — the sample above is for hand-adjudication and its")
    print("     verdict belongs in STATE_STRENGTH.md, marked by a person.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
