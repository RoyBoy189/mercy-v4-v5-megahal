"""LK1 — could a local lexical kernel have answered the week's queries?

The proposal (operator, 2026-09-23): before ANY Tavily spend, ask a local
lexical store first. Measure whether the store answers enough of the actual
question stream for the savings to matter.

Substrate: Princeton WordNet (offline, nltk data). Resolver: surface normalise
(the multiword head), lemma lookup, walk the hypernym chain, and the FIRST
ancestor that matches the program's 29-key category vocabulary is the answer.
No caches touched except the read-only keyprob receipt for the gold labels.

Frozen predictions (written before running):

  LK1  coverage — the kernel resolves >= 60% of the 23 keyprob probes (aney
       answer, right or wrong)
  LK2  precision — of the resolved probes, >= 60% land on an accepted key
  LK3  the interesting one — the measured share of this week's ACTUAL Tavily
       query load that a kernel with only THIS week's 23-term probe answers
       could have absorbed. (Expected: small, because the burn was breadth
       of candidate spans, not depth of known terms.)

No API calls. Receipt: out/lk1-<ts>/receipt.json
"""
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
REPO = MERCY.parent
sys.path.insert(0, str(MERCY / "experiments" / "frontier"))

import nltk  # noqa: E402  (project venv)
from nltk.corpus import wordnet as wn  # noqa: E402

import fr_keyprob as fk  # noqa: E402  (the 23 probe golds)

#: The kernel's answer vocabulary = the same 29 keys + their canonical aliases
#: the keyprob system uses. No special map is written for this experiment.
KEYS = set(fk.KEYS) | set(fk.CANON.values())

#: WordNet hypernym-of-interest matches after surface forms. 'city' is not a
#: WordNet hypernym LABEL — 'municipality', 'administrative district' are.
#: We walk with both surface and lemma forms.
_TARGETS = {re.sub(r"[_ ]+", " ", k) for k in KEYS}


_WORD_VARIANTS = lambda w: {w, w.capitalize(), w.upper(), w.lower()}


def resolve(term: str):
    """(category, depth) from WordNet hypernym walk, or None.

    v1.1 fixes: case-insensitive lemma lookup (WordNet stores proper nouns
    capitalised — 'leeds' was invisibly dead until this), all noun senses of
    the term are explored rather than only the most common one, and the
    walk is breadth-first across ALL of them.
    """
    phrase = term.lower().strip()

    def synsets_of(w):
        out = []
        for cand in _WORD_VARIANTS(w):
            out.extend(wn.synsets(cand, pos="n"))
        return out

    roots = []
    for probe in (phrase, phrase.split()[-1]):
        for s in synsets_of(probe):
            if s not in roots:
                roots.append(s)
    seen = set()
    frontier, depth = [(s, 0) for s in roots], 0
    while frontier and depth <= 6:
        nxt = []
        for s, d in frontier:
            for lemma_name in s.lemma_names():
                name = lemma_name.replace("_", " ")
                if name in _TARGETS:
                    return name, d
            for h in s.hypernyms():
                if h not in seen:
                    seen.add(h)
                    nxt.append((h, d + 1))
        frontier = nxt
        depth += 1
    return None


def main():
    rows = []
    cov = cor = 0
    n = 0
    for term, gold in fk.PROBES:
        n += 1
        got = resolve(term)
        rows.append({"term": term, "got": got[0] if got else None,
                     "gold": sorted(gold)})
        if got is not None:
            cov += 1
            if got[0] in gold or fk.CANON.get(got[0]) in gold:
                cor += 1
    for r in rows:
        print("  %-15s -> %-12s want %s" % (r["term"], r["got"], r["gold"]))

    # LK3: could the kernel have answered the week's actual queries?
    # i.e. share of cache keys whose *resolved object* (the bare value) is a
    # word the kernel covers.
    keyprob_cache = json.loads(
        (REPO / "mercy_model_v4" / "experiments" / "frontier" / "out"
         / "keyprob_cache.json").read_text(encoding="utf-8"))
    f2d = json.loads(
        (REPO / "mercy_model_v4" / "experiments" / "fragments" / "f2d_cache.json"
         ).read_text(encoding="utf-8")) if (REPO / "mercy_model_v4" / "experiments" / "fragments" / "f2d_cache.json").exists() else {}
    def targets_of(c):
        out = set()
        for q in c:
            m = re.match(r"what is (.*)$", q)
            if m:
                out.add(m.group(1).strip())
            else:
                out.add(q.strip())  # some queries are bare terms
        return out
    fk_terms = targets_of(keyprob_cache)
    f2d_terms = targets_of(f2d)
    kernel_cov = {t: resolve(t) is not None for t in fk_terms | f2d_terms}
    cover_rate = sum(kernel_cov.values()) / max(len(kernel_cov), 1)

    print()
    print("LK1 coverage on probes: %d/%d (gate 60%%)" % (cov, n))
    print("LK2 precision of covered: %d/%d (gate 60%%)" % (cor, cov))
    print("LK3 kernel answers %d/%d = %.2f of this week's unique queried terms"
          % (sum(kernel_cov.values()), len(kernel_cov), cover_rate))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("lk1-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "rows": rows, "cov": cov, "cor": cor, "n": n,
        "kernel_answerable_share_of_week_queries": cover_rate,
        "n_terms_checked": len(kernel_cov)},
        indent=2, default=str), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))


if __name__ == "__main__":
    main()
