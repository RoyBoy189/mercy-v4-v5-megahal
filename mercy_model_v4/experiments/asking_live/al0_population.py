"""AL0 — of the turns Mercy could not parse live, which are worth a question?

Preregistered in `PREREGISTRATION.md` (frozen before this ran).

Q0 measured 86.4% of CORPUS abstentions as askable. The mirror run then showed
corpus results do not transfer: 91.9% of live turns abstained, and the
abstentions are visibly not one population — some carry three facts, some are
questions addressed to Mercy, some are noise.

This classifies the live population, because the alpha range for AL1 should be
chosen from the live number rather than the corpus one. It also counts
MISROUTES: fact-bearing turns that left as `valence` or `clarify` rather than
`abstain`, which are askable turns Mercy does not know it missed.

No run, no model, no source change — reads the completed mirror transcripts.

    py -3 experiments/asking_live/al0_population.py [--root runs/mirror-...]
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

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.parser import cascade                     # noqa: E402

OUT_ROOT = Path(__file__).resolve().parent / "out"
CORPUS = MERCY / "experiments" / "generator" / "out" / "cloud-corpus-v1" / "corpus.jsonl"

#: Bucket tests, fixed BEFORE the run. Order is load-bearing: the buckets
#: overlap (a turn can state a fact and then ask something), and any other
#: order gives different counts.
QUESTION = re.compile(r"\?|^(do|did|are|is|was|have|has|can|could|would|will|"
                      r"what|why|how|when|where|who)\b", re.I)
SECOND_PERSON = re.compile(r"\b(you|your|you're|youre)\b", re.I)
SOCIAL = re.compile(r"^(hi|hey|hello|morning|night|goodnight|thanks|thank you|"
                    r"ok|okay|sure|yeah|yep|bye|see you|cheers)\b[.!, ]*$", re.I)
FIRST_PERSON = re.compile(r"\b(i|i'm|im|i've|ive|my|mine|me)\b", re.I)


#: Closed class, borrowed from E1's frozen list. A turn whose only content is
#: function words asserts nothing about the speaker.
FUNCTION_WORDS = {
    "i", "you", "me", "my", "your", "it", "its", "that", "this", "we", "they",
    "am", "is", "are", "was", "were", "be", "been", "do", "does", "did", "have",
    "has", "had", "can", "could", "will", "would", "should", "might", "must",
    "a", "an", "the", "some", "any", "no", "not", "of", "in", "on", "at",
    "to", "for", "with", "from", "by", "about", "as", "what", "which", "who",
    "how", "why", "when", "where", "and", "or", "but", "so", "if", "then",
    "than", "just", "really", "actually", "yeah", "oh", "well", "okay", "ok",
    "please", "thanks", "im", "ive", "guess", "probably", "maybe", "think",
}


def content_words(text: str) -> list:
    return [w for w in re.findall(r"[a-z']+", text.lower())
            if w not in FUNCTION_WORDS and len(w) > 2]


def key_vocabulary() -> set:
    """Content words from keys the parser demonstrably emits on the corpus.

    Harvested rather than hand-listed, exactly as Q0 did, so `fact-bearing`
    means "names something Mercy has shown it can carry" and not "names
    something in a list I wrote."
    """
    rows = [json.loads(l) for l in CORPUS.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    vocab = set()
    for r in rows:
        if r.get("type") != "fact":
            continue
        p = cascade.rule_predict({"text": r["text"].strip(), "context": {}})
        if p.get("op") == "observe" and p.get("key"):
            for w in re.split(r"[^a-z]+", p["key"].lower()):
                if len(w) > 3:
                    vocab.add(w)
    return vocab


def bucket(text: str, vocab: set) -> str:
    """AMENDED 2026-09-13 after the first run — see Amendment 1.

    The first version required a token from the KEY vocabulary, and that is a
    corpus assumption: corpus sentences name their key ("my favourite coffee
    shop is ..."), live speech names the VALUE ("i have a cat"). It filed
    "i've been working late, mostly in leeds", "i have a cat" and "flat =
    leeds" as noise.

    The boundary is genuinely fuzzy, so two nested measures are reported rather
    than one false point estimate:

      strict  names a key Mercy demonstrably carries   (the old test)
      loose   a first-person assertion with real content

    The askable population lies between them.
    """
    t = text.strip()
    if QUESTION.search(t) and SECOND_PERSON.search(t):
        return "question-to-mercy"
    if SOCIAL.match(t):
        return "social"
    # TOKEN-level, never substring. The first version used `w in t.lower()`,
    # which fires on "im-PORT-ant" -> "port": the identical defect this line
    # criticised in `key_in` and in the shipped `_maybe_ask` on the same day.
    # Caught by the grounding-repair study, which correctly labelled it "the
    # pinned AL0 substring heuristic, not an independent semantic judge".
    # Cost: 160 substring matches vs 146 token matches -- 9% inflation.
    if FIRST_PERSON.search(t) and (set(re.findall(r"[a-z']+", t.lower())) & vocab):
        return "fact-strict"
    if FIRST_PERSON.search(t) and content_words(t):
        return "fact-loose"
    return "noise"


def facts_in(text: str, vocab: set) -> int:
    low = text.lower()
    return sum(1 for w in vocab if w in low)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    args = ap.parse_args()
    root = args.root or sorted(glob.glob(str(MERCY / "runs" / "mirror-*")))[-1]

    vocab = key_vocabulary()
    turns = []
    for p in sorted(glob.glob(os.path.join(root, "*", "*", "day_*.jsonl"))):
        arm = "mirror" if os.sep + "mirror" + os.sep in p else "seed"
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            if "them" in r:
                r["_arm"] = arm
                turns.append(r)

    print("=" * 78)
    print("AL0 - WHICH LIVE ABSTENTIONS ARE WORTH A QUESTION?")
    print("=" * 78)
    print("run %s" % os.path.basename(root))
    print("turns %d   key vocabulary %d terms" % (len(turns), len(vocab)))

    abst = [t for t in turns if t.get("act") == "abstain"]
    print("abstained %d (%.1f%%)" % (len(abst), 100 * len(abst) / len(turns)))

    counts = Counter()
    examples = {}
    facts = []
    for t in abst:
        b = bucket(t["them"], vocab)
        counts[b] += 1
        examples.setdefault(b, t["them"][:70])
        if b in ("fact-strict", "fact-loose"):
            facts.append(facts_in(t["them"], vocab))

    ORDER = ["question-to-mercy", "social", "fact-strict", "fact-loose", "noise"]
    print()
    print("BUCKETS (mutually exclusive, tested in the frozen order)")
    print("-" * 78)
    for b in ORDER:
        n = counts[b]
        print("  %-19s %5d  %6.1f%%   %s"
              % (b, n, 100 * n / max(len(abst), 1), examples.get(b, "")))
    total = sum(counts[b] for b in ORDER)
    print("  %-19s %5d   arithmetic check: %s"
          % ("SUM", total, "OK" if total == len(abst) else "BROKEN"))

    strict_rate = counts["fact-strict"] / max(len(abst), 1)
    live_rate = (counts["fact-strict"] + counts["fact-loose"]) / max(len(abst), 1)
    print()
    print("  askable population: %.1f%% strict .. %.1f%% loose"
          % (100 * strict_rate, 100 * live_rate))
    print("  Q0's corpus figure for comparison    : 86.4%")
    if facts:
        print("  facts per fact-bearing turn: mean %.2f  max %d"
              % (sum(facts) / len(facts), max(facts)))

    # -- misroutes ----------------------------------------------------------
    print()
    print("MISROUTES - fact-bearing turns that did NOT leave as `abstain`")
    print("-" * 78)
    mis = [t for t in turns
           if t.get("act") in ("valence", "clarify")
           and bucket(t["them"], vocab) in ("fact-strict", "fact-loose")]
    print("  %d turns carried a fact and routed elsewhere" % len(mis))
    for t in mis[:6]:
        print("      [%s] %s" % (t["act"], t["them"][:64]))

    # -- what a budget buys, at this population -----------------------------
    print()
    print("WHAT AN ALPHA BUDGET BUYS  (fact-bearing abstentions per 40-turn day)")
    print("-" * 78)
    per_day = len(abst) / (len(turns) / 40.0)
    fb_per_day = per_day * live_rate
    print("  abstentions/day %.1f   of which fact-bearing %.1f" % (per_day, fb_per_day))
    for a in (0.05, 0.15, 0.40, 1.00):
        print("    alpha %.2f -> %4.1f questions/day, %4.1f of them on fact-bearing turns"
              % (a, a * per_day, a * fb_per_day))

    held = live_rate < 0.864
    print()
    print("=" * 78)
    print("AL0a live fact-bearing well below Q0's 86.4%%: %s (%.1f%%)"
          % ("HELD" if held else "BROKEN", 100 * live_rate))
    print("=" * 78)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("al0-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "AL0_live_askable_population",
        "run": os.path.basename(root), "turns": len(turns),
        "abstained": len(abst), "vocab_terms": len(vocab),
        "buckets": {b: counts[b] for b in ORDER},
        "arithmetic_ok": total == len(abst),
        "fact_bearing_rate_loose": round(live_rate, 4),
        "fact_bearing_rate_strict": round(strict_rate, 4),
        "q0_corpus_rate": 0.864,
        "facts_per_fact_bearing_mean": round(sum(facts) / len(facts), 3) if facts else None,
        "misroutes": [{"act": t["act"], "them": t["them"]} for t in mis],
        "abstentions_per_day": round(per_day, 2),
        "AL0a_held": held,
    }, indent=2), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
