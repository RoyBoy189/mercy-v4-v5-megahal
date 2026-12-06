"""F2e — does ranking accuracy survive a bigger candidate set? record vs retrieval.

FROZEN PREDICTIONS, written before this file was run (see F2D_RESULT_20260919.md §6
for the numbers they are stated against):

  P1  retrieval beats the RECORD on the DEFERRED candidate set (record = 33.8%)
  P2  retrieval beats the corrected DEFERRED uniform (22.0%)
  P3  the record's CONDITIONAL accuracy (given the gold key is in the set) falls as
      the set grows -- already visible in aggregate, 57.6% at mean size 3.7 down to
      40.0% at mean size 5.5 -- and RETRIEVAL's falls less steeply.

  P3 is the one with a mechanism behind it and the one worth being wrong about:
  the record scores by RECENCY and MENTION-COUNT, which get noisier as keys are
  added; retrieval scores each candidate against INDEPENDENT external evidence, so
  an extra candidate does not corrupt the evidence for the others. If retrieval
  degrades just as fast, the ceiling is not about the signal and the line closes
  properly this time -- instead of on the miscomputed baseline F2b/F2c used.

WHY CONDITIONAL ACCURACY: raw accuracy is not comparable across conditions, because
the candidate sets differ in size (3.7 vs 5.5) AND in whether the answer is present
at all (64.8% vs 84.5%). Conditioning on "the gold key is in the set" removes the
second confound and isolates the discrimination task. This is the metric F2b/F2c
lacked, and its absence is why a miscomputed `uniform` went unnoticed.

    py -3 experiments/fragments/f2e_degradation_curve.py

READ-ONLY, and **zero new API calls** -- every snippet is already in f2d_cache.json.
`Record`, `sessions` and `build_record` are IMPORTED from f2b/f2c, never copied.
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
sys.path.insert(0, str(HERE))

from f2b_record_ranker import Record, sessions            # noqa: E402
from f2c_deferred_ranking import keyed_turns, build_record  # noqa: E402

CACHE = HERE / "f2d_cache.json"


def load_cache():
    return json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def retrieval_rank(value, candidate_keys, cache):
    """Identical to f2d's ranker: document frequency of each candidate key's HEAD
    WORD across the value's cached snippets. No network; a cache miss returns []."""
    sn = cache.get("what is %s" % value) or []
    if not sn:
        return []
    scored = []
    for k in candidate_keys:
        head = k.split()[-1].lower()
        if len(head) < 3:
            continue
        pat = re.compile(r"\b%s\b" % re.escape(head), re.I)
        df = sum(1 for s in sn if pat.search(s))
        if df:
            scored.append((k, df))
    return sorted(scored, key=lambda kv: -kv[1])


def bucket(n):
    if n <= 2:
        return "1-2"
    if n <= 4:
        return "3-4"
    if n <= 6:
        return "5-6"
    return "7+"


ORDER = ["1-2", "3-4", "5-6", "7+"]


def main() -> int:
    cache = load_cache()
    if not cache:
        print("f2d_cache.json missing — run f2d_retrieval_ranker.py first.")
        return 1

    # cond[(condition, ranker)][bucket] = [hits, n_with_gold_present]
    cond = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    overall = defaultdict(lambda: [0, 0])          # (condition, ranker) -> hits, n
    present = defaultdict(lambda: [0, 0])          # condition -> gold present, n
    sizes = defaultdict(list)
    fired = Counter()

    for _, turns in sessions():
        pairs = keyed_turns(turns)
        for i, (key, value) in enumerate(pairs):
            if i == 0:
                continue
            t_rec = Record()
            for k, v in pairs[:i]:
                t_rec.add(k, v)
            d_rec = build_record(pairs, skip_index=i)

            for cname, rec in (("turn-time", t_rec), ("deferred", d_rec)):
                cands = rec.order
                if not cands:
                    continue
                sizes[cname].append(len(cands))
                gold_in = key in cands
                present[cname][0] += gold_in
                present[cname][1] += 1
                b = bucket(len(cands))

                rr = rec.rank(str(value))
                xr = retrieval_rank(str(value), cands, cache)
                if xr:
                    fired[cname] += 1

                for rname, ranked in (("record", rr), ("retrieval", xr)):
                    hit = bool(ranked) and ranked[0][0] == key
                    overall[(cname, rname)][0] += hit
                    overall[(cname, rname)][1] += 1
                    if gold_in:                      # CONDITIONAL: answer is available
                        cond[(cname, rname)][b][0] += hit
                        cond[(cname, rname)][b][1] += 1

    print("=" * 84)
    print("F2e — conditional accuracy vs candidate-set size (zero new API calls)")
    print("=" * 84)
    for c in ("turn-time", "deferred"):
        p, n = present[c]
        print("  %-10s  mean set %.1f   gold present %.1f%%   retrieval fired %d/%d"
              % (c, sum(sizes[c]) / len(sizes[c]), 100.0 * p / n, fired[c], n))
    print()
    print("  CONDITIONAL accuracy — scored ONLY where the gold key is in the set")
    print("  %-10s %-10s %s" % ("condition", "ranker",
                                "  ".join("%-12s" % ("size " + b) for b in ORDER)))
    print("  " + "-" * 74)
    curves = {}
    for c in ("turn-time", "deferred"):
        for r in ("record", "retrieval"):
            cells, pts = [], []
            for b in ORDER:
                h, nn = cond[(c, r)][b]
                if nn:
                    cells.append("%5.1f%% (%2d)" % (100.0 * h / nn, nn))
                    pts.append((b, 100.0 * h / nn, nn))
                else:
                    cells.append("     -      ")
            curves[(c, r)] = pts
            print("  %-10s %-10s %s" % (c, r, "  ".join(cells)))

    print()
    print("  OVERALL (all decisions, not conditional)")
    for c in ("turn-time", "deferred"):
        for r in ("record", "retrieval"):
            h, nn = overall[(c, r)]
            print("     %-10s %-10s %5.1f%%" % (c, r, 100.0 * h / nn))

    # ---- scored against the frozen predictions ----------------------------
    d_rec = 100.0 * overall[("deferred", "record")][0] / overall[("deferred", "record")][1]
    d_ret = 100.0 * overall[("deferred", "retrieval")][0] / overall[("deferred", "retrieval")][1]
    p1 = d_ret > d_rec
    p2 = d_ret > 22.0

    def slope(pts):
        pts = [p for p in pts if p[2] >= 5]          # ignore cells with n < 5
        if len(pts) < 2:
            return None
        return pts[-1][1] - pts[0][1]

    s_rec = slope(curves[("deferred", "record")])
    s_ret = slope(curves[("deferred", "retrieval")])
    p3 = (s_rec is not None and s_ret is not None and s_ret > s_rec)

    print()
    print("=" * 84)
    print("SCORED against the predictions frozen in this file's docstring")
    print("=" * 84)
    print("  P1  retrieval > record on DEFERRED      %-6s  %.1f%% vs %.1f%%"
          % ("HELD" if p1 else "BROKEN", d_ret, d_rec))
    print("  P2  retrieval > corrected deferred uniform (22.0%%)  %-6s  %.1f%%"
          % ("HELD" if p2 else "BROKEN", d_ret))
    print("  P3  retrieval degrades LESS than record %-6s  slope record %s, retrieval %s"
          % ("HELD" if p3 else "BROKEN",
             ("%+.1f" % s_rec) if s_rec is not None else "n/a",
             ("%+.1f" % s_ret) if s_ret is not None else "n/a"))
    print()
    print("  Cells with n < 5 are excluded from the slope and shown with their n —")
    print("  several buckets here are small and must not be read as point estimates.")

    (HERE / "f2e_results.json").write_text(json.dumps({
        "conditional": {"%s/%s" % k: {b: cond[k][b] for b in ORDER} for k in cond},
        "overall": {"%s/%s" % k: v for k, v in overall.items()},
        "gold_present": dict(present),
        "slopes": {"record": s_rec, "retrieval": s_ret},
        "scored": {"P1": p1, "P2": p2, "P3": p3},
    }, indent=2, default=str), encoding="utf-8")
    print("\nwrote experiments/fragments/f2e_results.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
