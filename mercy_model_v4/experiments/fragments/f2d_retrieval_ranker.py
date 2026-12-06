"""F2d — does RETRIEVAL beat the prior at picking the key, where the record did not?

F2b (2026-08-21) tested three rankers on 142 decisions and all of them lost:

    uniform            45.0%
    most-frequent-key  32.4%
    RECORD ranking     37.3%    beats_both_baselines: FALSE

Every one of those is an INTERNAL signal — something Mercy already holds. The
fragment line then closed on F2c ("FAIL — perception is settled"), and
DO_NOT_REPEAT §1.5 records the conclusion: "Mercy can generate candidates and
cannot rank them."

But F1/F3 succeeded: fragments produce a candidate on 100% of missed utterances
and the gold value is among them 80% of the time. The line died on RANKING only.

This adds a fourth ranker that was not available in August: retrieval (Tavily),
scored by document frequency over raw snippets, measured in
`experiments/frontier/STATE_EXPLORE_PROBE.md` at 74-78% top-1 with a calibrated
confidence. It is the only candidate ranker that is not drawn from the store
that already failed to rank.

DESIGN IS UNCHANGED FROM F2b and that is the point: same sessions, same 142
decisions, same two baselines, same "rank only the keys seen so far" rule. The
`Record` class and `sessions()` are IMPORTED, never re-implemented, so the
comparison cannot drift.

    py -3 experiments/fragments/f2d_retrieval_ranker.py

Uses TAVILY_API_KEY. Queries are cached to f2d_cache.json (values repeat heavily,
so the distinct-query count is far below 142). `include_answer` is FALSE — that
field is LLM-synthesised and would put a model in the loop, which
DO_NOT_REPEAT §1 closed.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(HERE))

from f2b_record_ranker import Record, sessions  # noqa: E402  — imported, not copied

CACHE = HERE / "f2d_cache.json"
N_RESULTS = 10


def load_cache():
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    return {}


def snippets(value, cache):
    q = "what is %s" % value
    if q in cache:
        return cache[q]
    key = os.environ.get("TAVILY_API_KEY", "")
    if not key:
        return []
    body = json.dumps({"query": q, "max_results": N_RESULTS,
                       "include_answer": False}).encode()
    req = urllib.request.Request(
        "https://api.tavily.com/search", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer %s" % key})
    try:
        d = json.loads(urllib.request.urlopen(req, timeout=25).read())
        out = [str(r.get("content", "")) for r in (d.get("results") or [])]
    except Exception:
        out = []
    cache[q] = out
    time.sleep(0.25)
    return out


def retrieval_rank(value, candidate_keys, cache):
    """Score each candidate key by DOCUMENT frequency in the value's snippets.

    DF, not term frequency: one page repeating a word is one observation, not
    many (measured in STATE_EXPLORE_PROBE — TF picked the query term itself,
    `tea -> tea`, where DF picked `tea -> drink`).

    A key is matched on its HEAD WORD, because record keys are phrases like
    'favorite coffee' that will not appear verbatim in a snippet.
    """
    sn = snippets(value, cache)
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


def main() -> int:
    cache = load_cache()
    n = 0
    rec_hit = mfk_hit = 0
    uni_sum = 0.0
    ret_hit = ret_top3 = ret_fired = 0
    hybrid_hit = 0
    queries_before = len(cache)

    for _, turns in sessions():
        record = Record()
        for t in turns:
            ops = t.get("ops")
            if not isinstance(ops, dict):
                continue
            key, value = ops.get("key"), ops.get("value")
            if not key or not value:
                continue
            if record.order:
                n += 1
                # --- the three F2b arms, recomputed identically -------------
                ranked = record.rank(value)
                if ranked and ranked[0][0] == key:
                    rec_hit += 1
                mfk = record.mentions.most_common(1)[0][0]
                if mfk == key:
                    mfk_hit += 1
                uni_sum += 1.0 / len(record.order)
                # --- the new arm --------------------------------------------
                rr = retrieval_rank(value, record.order, cache)
                if rr:
                    ret_fired += 1
                    if rr[0][0] == key:
                        ret_hit += 1
                    if key in [k for k, _ in rr[:3]]:
                        ret_top3 += 1
                # --- hybrid: retrieval when it fires, record otherwise ------
                pick = rr[0][0] if rr else (ranked[0][0] if ranked else None)
                if pick == key:
                    hybrid_hit += 1
            record.add(key, value)

    CACHE.write_text(json.dumps(cache), encoding="utf-8")

    print("=" * 74)
    print("F2d — retrieval as a fourth ranker, on F2b's own 142 decisions")
    print("=" * 74)
    print("  scoreable turns: %d   (F2b: 142)" % n)
    print("  distinct queries issued this run: %d   (cache now %d)"
          % (len(cache) - queries_before, len(cache)))
    print()
    print("  %-26s %8s %8s" % ("method", "top-1", "note"))
    print("  " + "-" * 50)
    print("  %-26s %7.1f%% %8s" % ("uniform (expected)", 100 * uni_sum / n, "baseline"))
    print("  %-26s %7.1f%% %8s" % ("most-frequent-key", 100 * mfk_hit / n, "baseline"))
    print("  %-26s %7.1f%% %8s" % ("RECORD ranking", 100 * rec_hit / n, "F2b, FAILED"))
    print("  %-26s %7.1f%% %8s" % ("RETRIEVAL ranking", 100 * ret_hit / n, "NEW"))
    print("  %-26s %7.1f%% %8s" % ("RETRIEVAL top-3", 100 * ret_top3 / n, ""))
    print("  %-26s %7.1f%% %8s" % ("HYBRID (retr else record)", 100 * hybrid_hit / n, ""))
    print()
    print("  retrieval produced a ranking on %d of %d (%.0f%%); the rest scored as miss"
          % (ret_fired, n, 100.0 * ret_fired / n))

    uni, mfk_r = uni_sum / n, mfk_hit / n
    ret = ret_hit / n
    beats = ret > max(uni, mfk_r)
    print()
    print("  F2b's bar — must beat BOTH baselines: %s" % ("PASS" if beats else "FAIL"))
    if not beats:
        print("  Retrieval joins the record. The fragment line stays closed, and")
        print("  DO_NOT_REPEAT §1.5 ('can generate candidates, cannot rank them')")
        print("  survives a fourth independent attempt — which makes it a much")
        print("  stronger claim than it was this morning.")

    dest = HERE / "f2d_results.json"
    dest.write_text(json.dumps({
        "n": n, "uniform": uni, "most_frequent_key": mfk_r,
        "record_top1": rec_hit / n, "retrieval_top1": ret,
        "retrieval_top3": ret_top3 / n, "retrieval_fired": ret_fired,
        "hybrid_top1": hybrid_hit / n,
        "beats_both_baselines": beats,
    }, indent=2, sort_keys=True), encoding="utf-8")
    print("\nwrote %s" % dest.relative_to(REPO))
    return 0


if __name__ == "__main__":
    sys.exit(main())
