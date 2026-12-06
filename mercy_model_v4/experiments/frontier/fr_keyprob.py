"""KEYPROB — a retrieval-grounded probability distribution over keys.

Roy's proposal 2026-09-19: rather than hand-writing the verb->key table blind, PREDICT the
key from retrieval and attach a probability, so the number tells you which entries a human
must actually check.

The connection to the architecture, which is why this is worth building: `STATE_NARS_FIT`
found Mercy's `w` is a category label from a 3-entry lookup rather than a quantity of
evidence, and `RESULT_FR_WEIGHT` then showed fixing the arithmetic alone is inert because
there is no real evidence to put in it. **Retrieval supplies the missing `w`.** Counting
which category words appear for a term IS an evidence count, and NARS already knows how to
turn a count into a confidence:

    c = w / (w + k)          k = K_HORIZON = 1.0, imported from truth.py

Two evidence models are measured, because the choice matters and the naive one is wrong:

  TF  term frequency     — raw count across all snippets. NOT independent evidence: one
                           page repeating a word 17x is one observation, not 17. This is
                           the suspected cause of `herbs -> music:17` in the first probe.
  DF  document frequency — how many of N results mention it. Much closer to independent,
                           and bounded by N so confidence cannot run away.

Scored two ways: top-1 accuracy, and CALIBRATION — does a key predicted at c=0.8 turn out
right ~80% of the time? Mercy has never had a calibrated signal (`CORE_PROBES` E2: decision
confidence separates right from wrong at AUROC 0.178, worse than chance), so a calibrated
one would be new.

    py -3 experiments/frontier/fr_keyprob.py

Uses TAVILY_API_KEY from the environment. Results are CACHED to out/keyprob_cache.json so
a rerun is free and reproducible. NOTHING under src/ is touched; no test uses the network.
`include_answer` is deliberately FALSE — that field is LLM-synthesised and would put a
model back in the perception path that DO_NOT_REPEAT §1 closed.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.truth import K_HORIZON, evidence_to_truth  # noqa: E402

OUT = HERE / "out"
CACHE = OUT / "keyprob_cache.json"
#: 10, not 5. At N=5 the DF confidence ceiling is 5/6 = 0.833, so the [0.90,1.01)
#: band CANNOT be populated and the top of the calibration curve is invisible.
N_RESULTS = 10

#: THE NO-GOLD ARM. Three independent framings of the same question. If they agree,
#: that is evidence about the key WITHOUT any reference answer — which is the only
#: kind of evidence available in the places gold does not exist (see the prose
#: discussion). The gold arm exists to VALIDATE this proxy: if agreement predicts
#: correctness, agreement can be used where correctness is unmeasurable.
FRAMINGS = ("what is %s", "%s definition meaning", "%s is a kind of")

#: Mercy's key vocabulary: the canonical ask list (agent.py:671) plus the slot nouns that
#: actually occur in the live stores. Deliberately small and closed.
KEYS = ["name", "city", "town", "country", "hobby", "pastime", "job", "work",
        "profession", "occupation", "pet", "animal", "drink", "beverage", "food",
        "music", "color", "colour", "language", "book", "movie", "band", "sport",
        "home", "flat", "house", "garden", "coffee", "tea"]

#: Synonym collapse — a retrieved category is not always Mercy's word for the slot.
CANON = {"town": "city", "pastime": "hobby", "profession": "job", "occupation": "job",
         "beverage": "drink", "animal": "pet", "colour": "color"}

#: The probe set: verbs from the live census (STATE_ABSTAIN_ANATOMY's distribution and
#: CENSUS_20260919's verb bucket) plus the values they take. Gold set BEFORE any scoring.
PROBES = [
    # (query term, acceptable keys)
    ("gardening", {"hobby", "garden"}),
    ("drinking coffee", {"drink", "coffee"}),
    ("reading books", {"hobby", "book"}),
    ("playing football", {"sport", "hobby"}),
    ("cooking", {"hobby", "food"}),
    ("running", {"sport", "hobby"}),
    ("knitting", {"hobby"}),
    ("photography", {"hobby"}),
    ("leeds", {"city"}),
    ("york", {"city"}),
    ("oslo", {"city"}),
    ("japan", {"country"}),
    ("norway", {"country"}),
    ("a cat", {"pet"}),
    ("a dog", {"pet"}),
    ("coffee", {"drink"}),
    ("tea", {"drink"}),
    ("jazz", {"music"}),
    ("crimson", {"color"}),
    ("spanish", {"language"}),
    ("a scientist", {"job"}),
    ("a teacher", {"job"}),
    ("a researcher", {"job"}),
]


def load_cache():
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    return {}


def tavily(term, cache, framing="what is %s"):
    """Raw result snippets. Cached; `answer` deliberately unused (LLM-synthesised)."""
    q = framing % term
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
    time.sleep(0.3)
    return out


def distribution(snippets, model):
    """{canonical_key: (w, confidence)} under TF or DF evidence."""
    ev = Counter()
    for kw in KEYS:
        pat = re.compile(r"\b%s\b" % re.escape(kw), re.I)
        if model == "TF":
            n = sum(len(pat.findall(s)) for s in snippets)
        else:  # DF — how many distinct results mention it
            n = sum(1 for s in snippets if pat.search(s))
        if n:
            ev[CANON.get(kw, kw)] += n
    return {k: (w, evidence_to_truth(w, 0.0).confidence) for k, w in ev.items()}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    cache = load_cache()
    print("=" * 94)
    print("KEYPROB — retrieval as the evidence source for a key distribution")
    print("k = %s (truth.K_HORIZON), c = w/(w+k). include_answer=False (no LLM)." % K_HORIZON)
    print("=" * 94)

    rows = []
    for term, gold in PROBES:
        sn = tavily(term, cache)
        r = {"term": term, "gold": sorted(gold), "n_snippets": len(sn)}
        # --- NO-GOLD ARM: do independent framings agree? -------------------
        picks = []
        for f in FRAMINGS:
            d2 = distribution(tavily(term, cache, f), "DF")
            t2 = sorted(d2.items(), key=lambda kv: -kv[1][0])
            picks.append(t2[0][0] if t2 else None)
        agree = max(Counter([p for p in picks if p]).values()) if any(picks) else 0
        r["nogold"] = {"picks": picks, "agreement": agree,
                       "consensus": Counter([p for p in picks if p]).most_common(1)[0][0]
                                    if any(picks) else None}
        for model in ("TF", "DF"):
            d = distribution(sn, model)
            top = sorted(d.items(), key=lambda kv: -kv[1][0])[:3]
            pick = top[0][0] if top else None
            r[model] = {"pick": pick,
                        "w": top[0][1][0] if top else 0,
                        "c": top[0][1][1] if top else 0.0,
                        "correct": pick in gold if pick else False,
                        "top3": [(k, v[0], round(v[1], 3)) for k, v in top]}
        rows.append(r)

    CACHE.write_text(json.dumps(cache), encoding="utf-8")

    for model in ("TF", "DF"):
        ok = sum(1 for r in rows if r[model]["correct"])
        print()
        print("  --- %s evidence --- top-1 correct: %d/%d (%.0f%%)"
              % (model, ok, len(rows), 100.0 * ok / len(rows)))
        print("  %-18s %-10s %5s %6s  %s" % ("term", "pick", "w", "c", "top3"))
        print("  " + "-" * 86)
        for r in rows:
            m = r[model]
            mark = "OK " if m["correct"] else "  x"
            print("  %s%-16s %-10s %5.0f %6.3f  %s"
                  % (mark, r["term"][:16], str(m["pick"])[:10], m["w"], m["c"],
                     ", ".join("%s:%d" % (k, w) for k, w, _ in m["top3"])))

    # ---- calibration: does a higher c mean more often right? ----------------
    print()
    print("=" * 94)
    print("CALIBRATION — does confidence track correctness? (E2: Mercy's never has)")
    print("=" * 94)
    bands = [(0.0, 0.5), (0.5, 0.75), (0.75, 0.9), (0.9, 1.01)]
    for model in ("TF", "DF"):
        print()
        print("  %s   %-12s %6s %8s %10s" % (model, "c band", "n", "correct", "observed"))
        print("  " + "-" * 50)
        for lo, hi in bands:
            sel = [r for r in rows if lo <= r[model]["c"] < hi]
            if not sel:
                continue
            ok = sum(1 for r in sel if r[model]["correct"])
            print("      [%.2f,%.2f) %11d %8d %9.2f" % (lo, hi, len(sel), ok, ok / len(sel)))

    # ---- THE NO-GOLD ARM, and whether it can stand in for gold -------------
    print()
    print("=" * 94)
    print("NO-GOLD ARM — 3 independent framings. Does AGREEMENT predict correctness?")
    print("(if it does, agreement is usable where no gold exists at all)")
    print("=" * 94)
    print("  %-18s %-10s %-9s %-26s %s" % ("term", "consensus", "agree", "picks", "gold-correct?"))
    print("  " + "-" * 88)
    buckets = {}
    for r in rows:
        ng = r["nogold"]
        corr = ng["consensus"] in set(r["gold"]) if ng["consensus"] else False
        buckets.setdefault(ng["agreement"], []).append(corr)
        print("  %-18s %-10s %-9s %-26s %s"
              % (r["term"][:18], str(ng["consensus"])[:10], "%d/3" % ng["agreement"],
                 ",".join(str(p)[:7] for p in ng["picks"]), "YES" if corr else "no"))
    print()
    print("  %-14s %6s %9s %10s" % ("agreement", "n", "correct", "accuracy"))
    print("  " + "-" * 44)
    for a in sorted(buckets, reverse=True):
        v = buckets[a]
        print("  %-14s %6d %9d %9.2f" % ("%d of 3" % a, len(v), sum(v), sum(v) / len(v)))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    d = OUT / ("fl-keyprob-%s" % stamp)
    d.mkdir(parents=True, exist_ok=True)
    (d / "receipt.json").write_text(json.dumps({
        "experiment": "KEYPROB_retrieval_evidence_for_keys",
        "k_horizon": K_HORIZON, "n_results": N_RESULTS,
        "keys": KEYS, "canon": CANON, "rows": rows,
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (d / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
