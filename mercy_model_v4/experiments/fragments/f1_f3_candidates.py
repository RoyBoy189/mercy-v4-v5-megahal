"""F1 (coverage) + F3 (precision) for the fragment proposal.

F1: on utterances the rules MISS, does a fragment extractor yield >=1 candidate?
    STOP (preregistered): < 40% -> fragments do not cover the gap.
F3: when a candidate is produced, is its VALUE right? Bar is "better than
    silence", not 1.0 -- a weak candidate enters at low weight and is
    supersedable.

The extractor is deliberately minimal and dumb: content spans that survive a
closed-class stoplist and the NON_VALUES guard. No model, no training. If a
dumb extractor already covers the gap, the sophisticated version is optional.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import perception as P            # noqa: E402
from mercy_v4.parser import cascade             # noqa: E402

STOP = {"i", "you", "me", "my", "your", "it", "its", "this", "that", "we",
        "they", "am", "is", "are", "was", "were", "be", "been", "do", "does",
        "did", "have", "has", "had", "can", "could", "will", "would", "should",
        "a", "an", "the", "of", "in", "on", "at", "to", "for", "with", "from",
        "by", "about", "as", "and", "or", "but", "so", "if", "just", "really",
        "actually", "yeah", "oh", "well", "ok", "okay", "what", "who", "how",
        "why", "when", "where", "not", "no", "very", "quite", "pretty", "lot",
        "much", "more", "most", "get", "got", "go", "going", "think", "guess",
        "like", "love", "into", "prefer", "enjoy", "hate", "one", "thing"}


def candidates(text: str, max_words: int = 3):
    """Content spans that could be a value. Dumb on purpose."""
    toks = re.findall(r"[a-z0-9']+", text.lower())
    out = []
    for n in range(max_words, 0, -1):
        for i in range(len(toks) - n + 1):
            span = toks[i:i + n]
            if span[0] in STOP or span[-1] in STOP:
                continue
            s = " ".join(span)
            if P.resolvable_value(s):
                out.append(s)
    seen, uniq = set(), []
    for c in out:
        if c not in seen:
            seen.add(c); uniq.append(c)
    return uniq


def main() -> int:
    # ---- F1: coverage on utterances the rules currently MISS ----------------
    sys.path.insert(0, str(REPO / "experiments" / "abstention_taxonomy"))
    from cluster import load_abstentions
    missed = [u for u, _ in load_abstentions()]
    with_cand = sum(1 for u in missed if candidates(u))
    f1 = with_cand / len(missed)
    print("F1 — coverage on utterances the rules MISS")
    print(f"   n={len(missed)}   at least one candidate: {with_cand} = {f1:.1%}")
    print(f"   STOP < 40%   VERDICT: {'PROCEED' if f1 >= 0.40 else 'STOP'}\n")

    # ---- F3: precision on LABELLED natural utterances ------------------------
    rows = [json.loads(l) for l in
            (REPO / "mercy_model_v4" / "experiments" / "normalisation" /
             "unpinned.jsonl").read_text(encoding="utf-8").splitlines()
            if l.strip()] if False else [
        json.loads(l) for l in
        (Path(__file__).resolve().parents[1] / "normalisation" / "unpinned.jsonl")
        .read_text(encoding="utf-8").splitlines() if l.strip()]

    rules_miss = [r for r in rows
                  if cascade.rule_predict({"text": r["text"], "context": None})
                  .get("op") == "abstain"]
    hit = any_cand = 0
    for r in rules_miss:
        cands = candidates(r["text"])
        if not cands:
            continue
        any_cand += 1
        gold = P.canonical_key(r["value"])
        if any(P.canonical_key(c) == gold for c in cands):
            hit += 1
    print("F3 — on LABELLED natural utterances the rules miss (E2 unpinned set)")
    print(f"   rules miss {len(rules_miss)} of {len(rows)}")
    print(f"   produced a candidate : {any_cand} = {any_cand/max(1,len(rules_miss)):.1%}")
    print(f"   gold value AMONG candidates: {hit} = {hit/max(1,any_cand):.1%} of those")
    print("   (recall vs silence, not precision of a single guess -- ranking is F2b)")

    dest = Path(__file__).resolve().parent / "f1_f3_results.json"
    dest.write_text(json.dumps({
        "f1_missed_n": len(missed), "f1_with_candidate": with_cand, "f1_share": f1,
        "f1_stop": 0.40, "f1_verdict": "PROCEED" if f1 >= 0.40 else "STOP",
        "f3_rules_miss": len(rules_miss), "f3_with_candidate": any_cand,
        "f3_gold_among_candidates": hit,
    }, indent=2, sort_keys=True), encoding="utf-8")
    print(f"\nwrote {dest.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
