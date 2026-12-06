"""E1 — do the parser's failures cluster into families worth inducing rules over?

    py -3 experiments/abstention_taxonomy/cluster.py

**This file is committed BEFORE the data it clusters, deliberately.** The method
is frozen first because the alternative — me reading utterances and sorting them
into families I find convincing — is the same circularity this project has now
been bitten by four times (c0's literal reading, c1's frequency blind spot, the
valence routing, and the value pin). A clustering choice made after seeing the
data can manufacture any answer between 0% and 100%.

METHOD, frozen: two utterances are in the same family iff their **function-word
skeletons** match exactly, where the skeleton is the utterance with content words
removed and slots collapsed. Content words are anything outside a fixed closed
class (pronouns, auxiliaries, determiners, prepositions, wh-words, punctuation).
Skeletons that occur only once fall back to a **character 4-gram Jaccard** merge
at a fixed threshold, so near-identical phrasings do not fragment on a single
different preposition.

Rationale for skeletons rather than embeddings or an LLM: this measurement exists
to decide whether *rule induction* is viable, and a rule generalises over exactly
this kind of structural regularity. Semantic clustering would answer a different
question and would need a model, which would need its own audit.

METRIC: fraction of abstained utterances landing in a cluster of size >= 3.
STOP CONDITION (preregistered): **< 30% -> induction has nothing to generalise
over**, and the induce-and-revise direction is dead on arrival.

DISCIPLINE, carried from `experiments/dialogue/converse.py`'s own docstring: the
partner's utterances are BOUNDARY DISCOVERY — they decide what to build — and
are never training data, because another model's phrasing is not the user's.
E1 only asks which families exist. Nothing here may be fed to a learner.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

REPO = Path(__file__).resolve().parents[2]

#: Closed-class words kept in the skeleton. Everything else becomes a slot.
#: Fixed here, before the data, and deliberately small — a large list would let
#: the skeleton memorise content and every utterance would become its own family.
FUNCTION_WORDS = {
    "i", "you", "me", "my", "your", "it", "its", "that", "this", "we", "they",
    "am", "is", "are", "was", "were", "be", "been", "do", "does", "did", "have",
    "has", "had", "can", "could", "will", "would", "should", "might", "must",
    "a", "an", "the", "some", "any", "no", "not", "n't",
    "of", "in", "on", "at", "to", "for", "with", "from", "by", "about", "as",
    "what", "which", "who", "how", "why", "when", "where",
    "and", "or", "but", "so", "if", "then", "than", "just", "really", "actually",
    "yeah", "oh", "well", "okay", "ok", "please", "thanks",
}
SLOT = "*"
#: Jaccard threshold for merging singleton skeletons. Fixed before the data.
NGRAM_N = 4
MERGE_THRESHOLD = 0.6
MIN_FAMILY = 3
STOP_CONDITION = 0.30


def skeleton(text: str) -> str:
    """Function-word skeleton: content words collapse to a single slot marker."""
    toks = re.findall(r"[a-z']+|\?|!", text.lower())
    out: List[str] = []
    for t in toks:
        if t in FUNCTION_WORDS or t in "?!":
            out.append(t)
        elif not out or out[-1] != SLOT:
            out.append(SLOT)
    return " ".join(out)


def _ngrams(text: str, n: int = NGRAM_N) -> set:
    t = re.sub(r"\s+", " ", text.lower().strip())
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))}


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def cluster(utterances: List[str]) -> Dict[str, List[str]]:
    """Skeleton-exact clustering, then a Jaccard merge over singleton skeletons."""
    by_skel: Dict[str, List[str]] = defaultdict(list)
    for u in utterances:
        by_skel[skeleton(u)].append(u)

    singles = [s for s, us in by_skel.items() if len(us) == 1]
    multi = [s for s, us in by_skel.items() if len(us) > 1]

    # merge each singleton into the nearest multi-skeleton family if close enough;
    # otherwise try to merge singletons with each other, deterministically by sort
    merged: Dict[str, List[str]] = {s: list(by_skel[s]) for s in multi}
    leftovers: List[str] = []
    for s in sorted(singles):
        grams = _ngrams(s)
        best, score = None, 0.0
        for m in sorted(merged):
            j = _jaccard(grams, _ngrams(m))
            if j > score:
                best, score = m, j
        if best is not None and score >= MERGE_THRESHOLD:
            merged[best].extend(by_skel[s])
        else:
            leftovers.append(s)

    for s in leftovers:                       # singletons may still pair up
        grams = _ngrams(s)
        placed = False
        for m in sorted(merged):
            if _jaccard(grams, _ngrams(m)) >= MERGE_THRESHOLD:
                merged[m].extend(by_skel[s]); placed = True; break
        if not placed:
            merged[s] = list(by_skel[s])
    return merged


def load_abstentions() -> List[Tuple[str, str]]:
    """(utterance, source) for every turn the parser could not understand."""
    out: List[Tuple[str, str]] = []
    for path in sorted((REPO / "experiments" / "dialogue").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("understood") is False and row.get("them"):
                out.append((row["them"], path.name))
    traces = sorted(REPO.glob("*.traces.jsonl")) + sorted(REPO.glob("**/*.traces.jsonl"))
    for path in traces:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("understood") is False and row.get("input"):
                out.append((row["input"], path.name))
    return out


def main() -> int:
    rows = load_abstentions()
    utts = [u for u, _ in rows]
    print(f"abstained utterances: {len(utts)}  "
          f"(sources: {dict(Counter(s for _, s in rows))})")
    if not utts:
        print("no data yet — grow it with experiments/dialogue/converse.py")
        return 0

    fams = cluster(utts)
    sized = sorted(fams.items(), key=lambda kv: -len(kv[1]))
    in_family = sum(len(v) for _, v in sized if len(v) >= MIN_FAMILY)
    share = in_family / len(utts)

    print(f"\nfamilies: {len(sized)}   "
          f"in a family of >= {MIN_FAMILY}: {in_family}/{len(utts)} = {share:.1%}")
    print(f"STOP CONDITION: < {STOP_CONDITION:.0%} -> induction has nothing to "
          f"generalise over")
    print(f"VERDICT: {'PROCEED' if share >= STOP_CONDITION else 'STOP'}\n")
    print("largest families:")
    for skel, us in sized[:10]:
        if len(us) < MIN_FAMILY:
            continue
        print(f"   n={len(us):3d}  skeleton: {skel[:60]!r}")
        for u in us[:2]:
            print(f"           e.g. {u[:66]!r}")

    dest = Path(__file__).resolve().parent / "results.json"
    dest.write_text(json.dumps({
        "n_utterances": len(utts),
        "n_families": len(sized),
        "in_family_of_min_size": in_family,
        "share_clustered": share,
        "min_family": MIN_FAMILY,
        "stop_condition": STOP_CONDITION,
        "verdict": "PROCEED" if share >= STOP_CONDITION else "STOP",
        "method": {"function_words": sorted(FUNCTION_WORDS),
                   "ngram_n": NGRAM_N, "merge_threshold": MERGE_THRESHOLD},
        "families": [{"skeleton": s, "n": len(u), "examples": u[:3]}
                     for s, u in sized],
        "sources": dict(Counter(s for _, s in rows)),
    }, indent=2, sort_keys=True), encoding="utf-8")
    print(f"\nwrote {dest.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
