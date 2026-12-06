"""KP-LIVE — does keyprob survive on the heap's REAL candidates?

`fr_keyprob.py` (Claude's, receipt fl-keyprob-20260919T164515Z) measured 74%
top-1 and 92% on 3-of-3 consensus — on 23 hand-picked, clean persona values.
This runs the same machinery on the tokens the residue heap ACTUALLY emits
(SG1's flagged candidates across both corpora), which include discourse junk
(`looping`, `instead`), typos (`anaylzer`, `werid`, `soemthing`), and partial
fragments. The question: does agreement separate content from noise?

Frozen before run:
  K1 — on candidate tokens that ARE in SG1's oracle-covered persona values,
       top-1 key correctness >= 60% (Claude's clean-set rate, no slack)
  K2 — consensus distribution separates: persona-value tokens score 3/3
       consensus at a rate >= 2x the non-persona junk tokens
  K3 — if K1 or K2 fail: keyprob-on-live-residue is NOT ready and the Tavily
       line stays a probe, not a mechanism

Cache everything (fr_keyprob's cache is shared: out/keyprob_cache.json).
Metered: ~1 call per (term, framing) for NEW terms only.
"""
import json
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
sys.path.insert(0, str(HERE))                        # sg1 pieces
sys.path.insert(0, str(MERCY / "experiments" / "frontier"))
sys.path.insert(0, str(MERCY / "experiments" / "asking_live"))
sys.path.insert(0, str(MERCY / "src"))

import fr_keyprob as kp  # noqa: E402
from al0_population import FUNCTION_WORDS  # noqa: E402

# The oracle-covered persona values (SG1's map) — the only tokens for which a
# correctness judgement exists.
from sg1_shadow_guesser import ORACLE_KEY, TRUE_VALUE_TOKENS, toks  # noqa: E402
# The DF consensus machinery from sg1's heap has to be rebuilt cheaply: reuse
# move B's flagging logic by re-running the heaps.

STOP = set(FUNCTION_WORDS) | {"probably", "maybe", "perhaps", "guess",
                              "think", "really", "dunno", "sort", "kind",
                              "possibly", "might"}
TOPK, MINCOUNT = 20, 3


def candidates_per_corpus():
    """Re-derive SG1's flagged candidate set (value tokens only — we ask "does
    the heap surface it", not what the store held; coverage check skipped: SG1
    already priced it)."""
    import glob
    import os
    from collections import defaultdict
    roots = {"llama": MERCY / "runs" / "mirror-20260913T042916Z",
             "cloud": Path(sorted(glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])}
    out = {}
    for corpus, root in roots.items():
        heap = defaultdict(int)
        for p in glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl")):
            for line in open(p, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "them" not in r:
                    continue
                for t in toks(r["them"]):
                    heap[t] += 1
        top = sorted(heap.items(), key=lambda kv: -kv[1])[:80]
        # top-80 not top-20: the question is the candidate POOL the heap could
        # ever surface across cells, not the strict day-0 flush
        out[corpus] = [t for t, c in top if c >= MINCOUNT]
    return out


def consensus_for(term, cache):
    picks = {}
    dists = {}
    for fr in kp.FRAMINGS:
        snippets = kp.tavily(term, cache, framing=fr)
        d = kp.distribution(snippets, "DF")
        dists[fr] = d
        if d:
            picks[fr] = max(d.items(), key=lambda kv: (kv[1][0], -len(kv[0])))[0]
    return picks, dists


def main():
    cache = kp.load_cache()
    pools = candidates_per_corpus()
    all_terms = sorted(set(pools["llama"]) | set(pools["cloud"]))
    print("%d distinct candidate terms (%d llama-heap, %d cloud-heap)"
          % (len(all_terms), len(set(pools["llama"])), len(set(pools["cloud"]))))

    rows = []
    for term in all_terms:
        picks, dists = consensus_for(term, cache)
        counts = Counter(picks.values())
        top, n_agree = (counts.most_common(1)[0] if counts else (None, 0))
        rows.extend([{}])
        rows[-1] = {"term": term, "pick": top, "agree": n_agree,
                    "is_persona": term in ORACLE_KEY,
                    "oracle_key": ORACLE_KEY.get(term)}
    kp.CACHE.write_text(json.dumps(cache), encoding="utf-8")

    persona = [r for r in rows if r["is_persona"]]
    junk = [r for r in rows if not r["is_persona"]]
    p_correct = sum(1 for r in persona if r["pick"] == r["oracle_key"])
    p_agree3 = sum(1 for r in persona if r["agree"] == 3)
    j_agree3 = sum(1 for r in junk if r["agree"] == 3)

    print()
    print("persona-covered terms: n=%d" % len(persona))
    print("  K1 top-1 == oracle key:  %d/%d = %.2f" % (
        p_correct, len(persona), p_correct / max(len(persona), 1)))
    print("  K2 3/3 consensus, persona %d/%d (%.2f) vs junk %d/%d (%.2f)" % (
        p_agree3, len(persona), p_agree3 / max(len(persona), 1),
        j_agree3, len(junk), j_agree3 / max(len(junk), 1)))
    print()
    print("sample junk and what keyprob votes:")
    for r in [r for r in junk if r["agree"] >= 2][:10]:
        print("   %-14s -> %-10s agree=%d" % (r["term"], r["pick"], r["agree"]))
    print("worst persona misses:")
    for r in persona:
        if r["pick"] != r["oracle_key"]:
            print("   %-14s pick=%-8s oracle=%-8s agree=%d"
                  % (r["term"], r["pick"], r["oracle_key"], r["agree"]))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("kplive-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "terms": rows,
        "verdicts": {"K1_persona_accuracy": p_correct / max(len(persona), 1),
                     "K2_persona_agree3": p_agree3 / max(len(persona), 1),
                     "K2_junk_agree3": j_agree3 / max(len(junk), 1)}},
        indent=2, default=str), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))


if __name__ == "__main__":
    main()
