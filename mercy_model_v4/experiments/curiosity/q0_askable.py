"""Q0 — of the turns Mercy cannot parse, how many could it ASK about?

Preregistered in `PREREGISTRATION.md` (frozen 2026-09-12, before this ran).

The induction line is gated on `q`, the fraction of a rule's errors anyone
bothers to correct, and treats it as a property of the human. Asking is the
mechanism that would make it a property of the agent. Before any of that is
built, this measures the ceiling: how many abstentions carry a signal a
question could act on, and — the part that matters — how much LEARNING
PROGRESS each one is worth.

The distinction is Oudeyer & Kaplan's. A curiosity that chases novelty spends
its whole budget on the noisy TV; this corpus has a literal one, in the
singleton abstentions that induction can never generalise over. So the output
here is not "how many failures are there" but "which failures are worth a
question", ranked.

Clustering is E1's frozen method, IMPORTED rather than copied
(`experiments/abstention_taxonomy/cluster.py`). A similarity heuristic chosen
after seeing the data is the circularity this project has been bitten by four
times; E1 fixed its skeletons and its Jaccard threshold before its own data,
and reusing it is the only way this measurement inherits that discipline.

    py -3 experiments/curiosity/q0_askable.py
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.parser import cascade                      # noqa: E402

CORPUS = MERCY / "experiments" / "generator" / "out" / "cloud-corpus-v1" / "corpus.jsonl"
OUT_ROOT = Path(__file__).resolve().parent / "out"

#: I1's measured held-out family-repair rate. Used as the EVPI weight, not
#: re-derived here — this experiment must not silently re-estimate a number a
#: previous preregistered run already measured.
I1_REPAIR_RATE = 0.867

#: E1's frozen minimum family size, and its slot marker.
MIN_FAMILY = 3
SLOT_MARK = "*"


def _load_e1_cluster():
    """Import E1's clustering by path, so there is no chance of shadowing."""
    path = MERCY / "experiments" / "abstention_taxonomy" / "cluster.py"
    spec = importlib.util.spec_from_file_location("e1_cluster", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# -- bucket tests, fixed before the run -------------------------------------
# Order is load-bearing: the buckets overlap, and any other order yields
# different counts. Fixed in the prereg; do not reorder to improve a number.

CORRECTION = re.compile(
    r"\b(actually|i meant|i said|correction|that'?s wrong|not\s+\w+[, ]+(it'?s|but))\b|"
    r"^no[,. ]", re.I)
CONTINUITY = re.compile(
    r"\b(still|again|as i (said|mentioned)|like i (said|told)|remember|"
    r"you know|that'?s right|same as|like before)\b", re.I)


def parser_keys(facts) -> dict:
    """Keys the parser actually emits on THIS corpus, with their counts.

    Harvested rather than hardcoded: `slot-named` must mean "names something
    Mercy demonstrably knows how to carry here", not "names something in a list
    I wrote."
    """
    keys = Counter()
    for text in facts:
        p = cascade.rule_predict({"text": text, "context": {}})
        if p.get("op") == "observe" and p.get("key"):
            keys[p["key"]] += 1
    return keys


def key_vocabulary(keys) -> set:
    """Content words from those keys, long enough not to match by accident."""
    vocab = set()
    for k in keys:
        for w in re.split(r"[^a-z]+", k.lower()):
            if len(w) > 3:
                vocab.add(w)
    return vocab


def bucket_of(text: str, vocab: set, in_family: bool) -> str:
    if CORRECTION.search(text):
        return "correction"
    if CONTINUITY.search(text):
        return "continuity"
    low = text.lower()
    if any(w in low for w in vocab):
        return "slot-named"
    if in_family:
        return "family-member"
    return "singleton"


def main() -> int:
    rows = [json.loads(l) for l in CORPUS.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    facts = [r["text"].strip() for r in rows if r.get("type") == "fact"]

    abstained = [t for t in facts
                 if cascade.rule_predict({"text": t, "context": {}}).get("op") == "abstain"]

    print("=" * 78)
    print("Q0 - WHICH FAILURES ARE WORTH A QUESTION?")
    print("=" * 78)
    print(f"fact turns {len(facts)}   abstained {len(abstained)} "
          f"({len(abstained)/len(facts):.1%})")

    keys = parser_keys(facts)
    vocab = key_vocabulary(keys)
    print(f"keys the parser emits on this corpus: {len(keys)}   "
          f"vocabulary terms: {len(vocab)}")

    # -- E1's frozen clustering, over the abstention set --------------------
    e1 = _load_e1_cluster()
    families = e1.cluster(abstained)
    big = {s: us for s, us in families.items() if len(us) >= MIN_FAMILY}
    in_family = set()
    for us in big.values():
        in_family.update(us)
    print(f"E1 clusters: {len(families)}   of size >= {MIN_FAMILY}: {len(big)} "
          f"covering {len(in_family)} utterances")

    # -- buckets, in the frozen order --------------------------------------
    buckets = defaultdict(list)
    for t in abstained:
        buckets[bucket_of(t, vocab, t in in_family)].append(t)

    ORDER = ["correction", "continuity", "slot-named", "family-member", "singleton"]
    total = sum(len(buckets[b]) for b in ORDER)
    print()
    print("BUCKETS (mutually exclusive, tested in the frozen order)")
    print("-" * 78)
    for b in ORDER:
        n = len(buckets[b])
        print(f"  {b:<16} {n:>5}  {n/len(abstained):>6.1%}   "
              f"e.g. {buckets[b][0][:46]!r}" if n else
              f"  {b:<16} {n:>5}  {0:>6.1%}")
    print(f"  {'SUM':<16} {total:>5}   arithmetic check: "
          f"{'OK' if total == len(abstained) else 'BROKEN'}")

    askable = len(abstained) - len(buckets["singleton"])
    rate = askable / len(abstained)
    print(f"\n  askable (any non-singleton bucket): {askable}/{len(abstained)} = {rate:.1%}")

    # -- learning progress, ranked ------------------------------------------
    # Computed over ALL abstentions' family membership, independent of which
    # bucket an utterance fell into: the bucket says what question to ask, the
    # family says how much answering it is worth.
    scored = sorted(((len(us) * I1_REPAIR_RATE, s, len(us))
                     for s, us in big.items()), reverse=True)
    lp_total = sum(x[0] for x in scored)
    print()
    print("LEARNING PROGRESS PER FAMILY  (|family| x I1's 0.867 repair rate)")
    print("-" * 78)
    for lp, skel, n in scored[:8]:
        print(f"  {lp:>7.1f}  n={n:<4} {skel[:56]!r}")
    if len(scored) > 8:
        print(f"  ... and {len(scored)-8} more")

    top10 = max(1, len(scored) // 10)
    head = sum(x[0] for x in scored[:top10])
    share = head / lp_total if lp_total else 0.0
    print(f"\n  top 10% of families ({top10} of {len(scored)}) carry "
          f"{head:.1f} of {lp_total:.1f} = {share:.1%} of recoverable value")

    # what a small daily budget buys
    print()
    print("WHAT A QUESTION BUDGET BUYS  (best-first, one question per family)")
    print("-" * 78)
    run = 0.0
    for b in (1, 3, 5, 10, 25):
        run = sum(x[0] for x in scored[:b])
        print(f"  {b:>3} questions -> {run:>6.1f} abstentions repaired "
              f"({run/len(abstained):>5.1%} of all failures)")

    # -- POST-HOC diagnostic, added after the run and labelled as such -------
    # The ranked list above is topped by skeletons like 'i *' and '*'. Those
    # are not families; they are everything-that-starts-with-I. E1's Jaccard
    # merge is permissive by design — it was built to answer "do failures
    # cluster at all", where absorbing near-misses is correct — but that makes
    # family size an INVALID EVPI weight at the head of the distribution.
    # I1's 0.867 was measured on 3-word-opening families with distinct short
    # tails, a far tighter structure; no single rule repairs 'i *'.
    # This is reported, not corrected: the frozen predictions above stand as
    # they were written and scored.
    def anchors(skel: str) -> int:
        return sum(1 for t in skel.split() if t != SLOT_MARK)

    degen = [(lp, s, n) for lp, s, n in scored if anchors(s) <= 2]
    solid = [(lp, s, n) for lp, s, n in scored if anchors(s) > 2]
    print()
    print("POST-HOC DIAGNOSTIC (added after the run, not a preregistered metric)")
    print("-" * 78)
    print(f"  degenerate families (<=2 function-word anchors): {len(degen)}/{len(scored)}"
          f"  covering {sum(n for _,_,n in degen)} utterances")
    print(f"  contentful families  (>2 anchors)              : {len(solid)}/{len(scored)}"
          f"  covering {sum(n for _,_,n in solid)} utterances")
    solid_total = sum(x[0] for x in solid)
    if solid:
        s_top = max(1, len(solid) // 10)
        s_share = sum(x[0] for x in solid[:s_top]) / solid_total
        print(f"  restricted to contentful families, top 10% carry {s_share:.1%}")
    print("  -> E1's clustering answers 'do failures cluster'. It is NOT a valid")
    print("     EVPI weight: 42% of its families are too generic for one rule to")
    print("     repair. Q2's allocator needs a tighter family notion (I1's opening")
    print("     view, or an anchor-count floor). Recorded as Amendment 1.")

    sing = len(buckets["singleton"]) / len(abstained)
    print()
    print("=" * 78)
    print(f"Q0a askable >= 55%      : {'HELD' if rate >= 0.55 else 'BROKEN'}  ({rate:.1%})")
    print(f"Q0b top 10% >= 40% value: {'HELD' if share >= 0.40 else 'BROKEN'}  ({share:.1%})")
    print(f"Q0c singletons >= 25%   : {'HELD' if sing >= 0.25 else 'BROKEN'}  ({sing:.1%})")
    print(f"stop condition (<30%)   : "
          f"{'TRIGGERED - nothing worth asking about' if rate < 0.30 else 'not triggered'}")
    print("=" * 78)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / f"q0-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "Q0_askable_population",
        "corpus": str(CORPUS.relative_to(MERCY)),
        "fact_turns": len(facts), "abstained": len(abstained),
        "parser_keys": len(keys),
        "buckets": {b: len(buckets[b]) for b in ORDER},
        "arithmetic_ok": total == len(abstained),
        "askable_rate": round(rate, 4),
        "singleton_rate": round(sing, 4),
        "families_ge_min": len(big),
        "top10pct_share": round(share, 4),
        "i1_repair_rate": I1_REPAIR_RATE,
        "budget_curve": {str(b): round(sum(x[0] for x in scored[:b]), 2)
                         for b in (1, 3, 5, 10, 25)},
        "top_families": [{"lp": round(lp, 2), "n": n, "skeleton": s}
                         for lp, s, n in scored[:25]],
        "posthoc_degenerate_families": len(degen),
        "posthoc_contentful_families": len(solid),
        "posthoc_degenerate_coverage": sum(n for _, _, n in degen),
    }, indent=2), encoding="utf-8")
    print(f"receipt: {out / 'receipt.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
