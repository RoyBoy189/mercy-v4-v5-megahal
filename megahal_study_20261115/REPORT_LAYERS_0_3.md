# Report — MegaHAL core port and instrument layers 0–3

> **Errata, November 19, 2026.** See the [dated corrections](PORT_ERRATA_20261119.md) for the Layer 0 count discrepancy, D5 normalization, and the scope of generation and echo measurements.

2026-11-15. Prereg: `PREREG_CORE_20261115.md`, sha256 `86cda572…` (final, with the two
amendments below). Code hashes are in `results/LAYERS_0_3.json`; the runner reproduces the
whole result in about 20 seconds.

| layer | verdict | key numbers |
|---|---|---|
| 0 segmentation | **PASS** | 12/12 hand cases; 349/349 personality lines round-trip byte-identically |
| 1 probabilities | **PASS** | `P(b \| a,␠) = 2/3`, `P(c \| a,␠) = 1/3`, floor `1/22` exact to 1e-12 |
| 2 attestation | **PASS** | 200/200 replies; **0 unattested pairs**; 0 sentinel leaks; 0 OOV symbols |
| 3 coverage | **PASS** | 1000/1000 non-empty, 0 identical to input, 0 truncated, 0 nondeterministic |

**Verdict: the port is fit to be tested. It is not yet shown to measure identity.**

## 1 · What exists

```
megahal/segment.py    alternating word/non-word, lossless
megahal/model.py      forward + backward context models, order 4, provenance-ready
megahal/keywords.py   Ruby `extract` + auxiliary rule (384 banned, 28 aux, 53 swaps)
megahal/generate.py   keyword seed, forward-then-backward walk, max-surprisal over K=50
megahal/score.py      bits/char, estimator exactly as prereg §5
megahal/layers.py     the four acceptance layers
scripts/run_layers.py runner -> results/LAYERS_0_3*.json
tests/                nine pytest cases; same acceptance criteria
```

Fixtures were built from Hutchens' Ruby rewrite, not reconstructed: `fixtures/keywords.json`
(sha256 `71eb0c19…`) parses to exactly **384 banned / 28 auxiliary / 53 swap entries**. The
384 matches the C count independently recorded in
`fable_research/.../prior_plus_episodic_memory.md`, which is useful corroboration that the
list is the real one. The personality is **349 non-blank lines / 19,737 characters**.

That corpus trains to 1,377 symbols, 8,154 unigram tokens, and 5,447 distinct 4-symbol
contexts. Zero lines were skipped as short.

## 2 · The number that matters

| n-gram | attested in training |
|---|---|
| 2 (pair) | **100.000%** |
| 3 | 100.000% |
| 4 | 99.500% |
| 5 | **98.288%** |

Pair attestation is 100% **by construction** — every sampled successor came from an observed
context. Layer 2 therefore proves the implementation has no join bug between the backward
part, the seed, and the forward part. It does not prove the algorithm is remarkable.

The informative number is the 5-gram: **1.71% of generated 5-grams are new arrangements of
attested material.** That is the recombination the later ledger is meant to measure, and it
exists at a measurable rate rather than at zero. Had it been 0.000%, the generator would
only be replaying stored sequences and the whole study would have no object.

## 3 · Three findings from running it

**3.1 The prereg had an arithmetic error, corrected before the run.** §4 stated the unknown
bucket as `1/20`; the fixture has 14 symbols and 7 types, so it is `1/22`. Amendment 1,
written before the first execution, records it. No criterion changed.

**3.2 The prereg's prediction about trigram attestation was wrong, and is left standing.**
§4 predicted trigrams below 1.0. They are exactly 1.000, and the reason is structural:
sampling from any context of length ≥ 2 necessarily reproduces an attested trigram, so only
single-symbol contexts could ever fail it. The miss is reported rather than the prediction
rewritten. Amendment 2 adds the 5-gram rate, which is the level at which `order = 4`
operates, as a diagnostic only.

**3.3 A skipped short line still grows the vocabulary.** D4 replicates C's early return for
lines shorter than the order. The symbols are interned *before* that check — as in C, where
the dictionary is built at read time — so the model's trees stay empty but its vocabulary
does not. This is faithful, and it matters: a symbol seen only in skipped lines is a legal
keyword seed with no successors. On this corpus the case never arises (0 lines skipped), but
on a thin conversational corpus it will.

## 4 · Process defect, recorded

`run_layers.py` originally wrote a single output file, so **runs 1 and 2 were overwritten**
before the numbered artifact was added. Their failures, from the console:

- run 1: layer 1, `floor = 1/22` read after the test had interned a symbol → compared
  `0.043478` against `0.045455`. Test-harness bug; the model was correct.
- run 2: layer 1 asserted `vocab_size == 1` for the skipped-line model. Wrong assumption (see
  3.3), corrected to test the trees.

Neither was a model defect, and neither criterion changed. The runner now writes a
timestamped file as well as the canonical one. This is the kind of thing the prereg's
"failing runs are kept" rule exists to prevent, and it was not prevented.

## 5 · What this establishes

- The segmenter is lossless and alternating, including on Unicode, whitespace, and a
  19,737-character corpus.
- The conditional model returns hand-computed probabilities exactly, backs off correctly, and
  applies the documented short-line rule.
- Generation produces only attested transitions, never leaks the sentinel, and never emits an
  out-of-vocabulary symbol.
- Coverage holds at 1000/1000 with no empty replies, no echoes of the input, no truncation,
  and byte-identical reruns under a fixed seed.

## 6 · What it does not establish

- **Nothing about speakers.** The corpus is one author. Layers 0–3 cannot show that an
  own/other split recovers anything, because there is no other.
- **Nothing about the estimator's sensitivity.** Layer 1 checks exactness on a three-line
  fixture. It does not check that bits/char can *detect* a real difference between two
  corpora — that is layer 4, still unbuilt.
- **Nothing about the ledger.** Attribution, totality, and tie-breaking are layers 5 and 6,
  unbuilt. The 1.71% recombination figure is a property of the generator, not yet of a
  ledger that can attribute it.
- **Nothing about the permutation null.** Layer 7, unbuilt. The null is what decides every
  later result, and it has not been exercised once.

## 7 · Next, in order

1. **Layer 4** — planted-difference sensitivity, then a same-corpus split that must return
   zero. If the estimator cannot see a difference that is stipulated, no experiment is
   possible and this stops.
2. **Layers 5–7** — ledger totality, determinism across processes, null calibration.
3. **Layer 8** — degenerate inputs (empty corpus, one line, corpus shorter than the order).
4. **Power analysis on the real corpus, with no experiment run.** This is the real go/no-go:
   it computes the smallest effect the design can detect and compares it to the effect size
   the corpus could plausibly support.

Only after 1–4 does Experiment 1 become a measurement rather than a hope.

The corpus question from the plan is still open and still decides whether step 4 can pass.
Nothing in this report selects one.
