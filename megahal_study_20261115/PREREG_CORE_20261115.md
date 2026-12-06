# Prereg — MegaHAL core port and instrument layers 0–3

2026-11-15. Scope: **the port and four validation layers only.** No experiment from the
three-experiment plan is run under this prereg. No corpus is selected, no hypothesis about
identity is tested, and no result here speaks to whether MegaHAL has a voice.

Authority: Roy, 2026-11-15 — "ok lets do this first: Port + layers 0–3. If layer 2 fails,
stop — there is no instrument."

## 1 · Purpose

Establish that a faithful MegaHAL core exists and that four properties hold, before any
measurement is attempted. The layers are ordered so that the cheapest failure comes first.

If **layer 2 fails**, the build stops. Attested adjacency is the property on which every
later provenance claim depends; without it there is no instrument, only a text generator.

## 2 · Inputs

| input | source | sha256 |
|---|---|---|
| `fixtures/raw/keyword.rb` | Hutchens' Ruby rewrite, `kranzky/megahal` master, `lib/megahal/keyword.rb` | `BA56C1E6B9ABA05C3B09972F4E1C25D72E37F51EE6A95136816B5328FE59F8E1` |
| `fixtures/raw/default_personality.rb` | same repo, `lib/megahal/personalities/default.rb` (the 1998 Loebner personality) | `BD3C7D9D1853EAB9E16BC351526CB1E3ED95BF252607B42490965418F4B27A6E` |
| `fixtures/raw/megahal.rb` | same repo, `lib/megahal/megahal.rb` (reference for scoring and generation) | `5764B447508661D2FDB92544F8B3F585F95FDA1CC94068903624052C710F236A` |

The Debian archive of MegaHAL 9.1.1a was attempted and is behind a proof-of-work gate; no
file was retrieved. The C `megahal.ban` (384 entries) is therefore **not** the list used
here. The Ruby lists are Hutchens' own and are the authoritative substitute; the counts
actually parsed are recorded in `fixtures/keywords.json` and reported beside every result.
This difference from the C build is declared, not hidden.

## 3 · Declared deviations from the C original

Each is a behavioural difference. None is a correction; all are choices.

- **D1 — case is preserved in word symbols.** C uppercases input. The Ruby rewrite keeps a
  separate `@case` predictor, so case is a channel in the lineage. Exp 1 needs a case
  ablation (`words` vs `bare`), which is impossible if case is destroyed at segmentation.
  Consequence: `Hello` and `hello` are different symbols.
- **D2 — a fixed candidate count `K = 50` replaces the one-second wall clock.** The original
  generates for `TIMEOUT 1` second and keeps the highest-surprisal candidate; that is
  non-deterministic. Determinism is the instrument. The Ruby rewrite already generates a
  fixed 10, so a fixed count has precedent. `K` is a parameter and is recorded with every run.
- **D3 — one boundary sentinel, `END`, symbol id 0, never emitted.** C uses a dictionary
  entry for the empty string. Functionally identical; simpler to audit.
- **D4 — a line shorter than the order is not learned.** Replicates C's
  `if (words->size <= model->order) return`. Consequence: short lines train nothing. This
  is tested explicitly so that a thin corpus produces "no learning" rather than a silent
  partial model.
- **D5 — the scoring estimator is: back off to the longest context in which the symbol was
  observed, then unigram add-1 with an unknown bucket.** C's `evaluate_reply` uses a mean
  over available orders, which is a *ranking* score, not a normalised probability. A
  normalised estimator is required for bits/char. Exact definition in §5.
- **D6 — an empty model returns no text plus a status flag.** No fallback sentence. The C
  original emits "I don't know enough to answer you yet!", a hardcoded string; porting it
  would create exactly the generic fallback bank the project rules forbid.
- **D7 — keyword extraction follows the Ruby `extract` (digit-prefixed words dropped, banned
  words dropped, swap map applied, de-duplicated) with the auxiliary rule (auxiliary words
  are usable only if a non-auxiliary keyword already exists). List lookups are
  case-insensitive; symbols remain case-sensitive.**

Nothing else differs from the paper's description: alternating word/non-word symbols, two
models (forward and backward), order from the paper, keyword seeding, forward-then-backward
growth, max-surprisal selection over candidates, and similarity rejection against the input.

The order is **4** (two words plus two separators), as in Hutchens & Alder 1998. That the C
binary's default was 5 is disputed in the repo's own note and is not resolvable here; the
paper's value is the one recorded.

## 4 · Layer definitions and acceptance criteria

All tests are automated and reproducible with one command. Raw counts are written to
`results/LAYERS_0_3.json`; a pass/fail table goes to `REPORT_LAYERS_0_3.md`.

### Layer 0 — segmentation is lossless

- For 12 hand cases (empty string; single character; punctuation only; digits; mixed
  alphanumeric; leading/trailing spaces; double and tab whitespace; embedded newline;
  accented Latin; CJK; emoji; a 300-character paragraph):
  - concatenating the pieces reproduces the input **exactly**, character for character;
  - the kinds alternate strictly, with no empty piece.
- The 351-line personality, segmented line by line, reproduces every line exactly.

**Pass:** 12/12 and 351/351. Any mismatch fails the layer.

### Layer 1 — conditional probabilities are exact

Fixture: `a b. a b. a c.`

- `P(b | (a, " ")) = 2/3`, `P(c | (a, " ")) = 1/3`.
- `P(" " | (a,)) = 1`.
- An unseen symbol backs off to the unigram floor, `1 / (total + V + 1)`, with the hand
  computed value `1/22` (see amendment 1).
- A context longer than the available history falls back to the longest available one.
- A line with `len(symbols) <= order` is not learned (D4), verified by the model remaining
  empty.

**Pass:** every numeric assertion exact to 1e-12. No tolerances beyond floating point.

### Layer 2 — every output adjacency is attested

Trained on the 351-line personality, `K = 50`.

- 200 generations, each from a different input line.
- For every generated reply, every adjacent symbol pair must appear as an adjacent pair in
  the training data. **Required: 100.0%**, zero unattested pairs.
- No `END` sentinel appears in any output.
- Every symbol in every output exists in the vocabulary.

Two rates are reported as **diagnostics, not pass/fail**: the share of generated trigrams and
4-grams that are attested in training. They are expected to be below 1.0 — that gap is
recombination, and it is the quantity the later ledger exists to measure. A 4-gram
attestation rate of 1.0 would mean the generator is only replaying, and would invalidate the
premise of the whole study.

**Pass:** pair attestation 100.00%, sentinel leakage 0, out-of-vocabulary symbols 0.
**Fail:** anything else. On failure the build stops.

### Layer 3 — coverage

1,000 inputs: 950 drawn with replacement from the personality lines, 50 out-of-vocabulary
inputs (words absent from the model).

- non-empty output: **100%**
- output identical to the input token sequence: **0%**
- `END` reached naturally (not truncated at the 500-symbol guard): **≥ 99%**
- truncated at the guard: **≤ 1%**, exact count reported
- every output's first and last symbols are character-bearing (no leading/trailing sentinel)

A same-seed rerun must be byte-identical (10 pairs). This is a reproducibility check inside
layer 3, not the cross-process determinism test (layer 6, out of scope here).

**Pass:** all five conditions. Any failure stops the build.

## 5 · The estimator, stated exactly

For symbol `s` and preceding context `c`:

```
for k = min(len(c), order) down to 1:
    if count(c[-k:], s) > 0:
        return log( count(c[-k:], s) / total(c[-k:]) )
return log( (unigram(s) + 1) / (unigram_total + V + 1) )
```

Bits per character for a text: score every character-bearing symbol in sequence, with the
`END` sentinel in context but never scored, sum `-log2 P`, divide by the number of characters.
The same estimator is used for every model and every arm. It is not tuned.

## 6 · Failure protocol

- Layer 2 fails → **stop.** Report the unattested pairs, do not proceed to any experiment,
  do not adjust the generator to make it pass.
- Layer 0, 1, or 3 fails → fix the defect and re-run the whole suite from the top. A fix
  after the freeze is recorded as an amendment beside this file with its own date; the
  failing run is kept.
- Any pass obtained by changing an acceptance criterion after seeing the result is void.

## 7 · What this does not establish

Nothing about identity, voice, speakers, erosion, or convergence. Layers 0–3 establish that
the machine segments, counts, generates, and covers as specified. The claim that its output
is *attributable* is not tested here beyond the pair-attestation invariant.

A pass here means "the instrument is fit to be tested." It does not mean "the instrument
works" in the sense the experiments need.

## 8 · Amendments

### Amendment 1 — 2026-11-15, before any run

The hand-computed unknown bucket in §4 (layer 1) was written as `1/20`. Recomputing the
fixture by hand before the first run gives 14 symbols and 7 types, so the floor is
`1/(14+7+1) = 1/22`. The formula in §5 is unchanged and no acceptance criterion changed;
only the stated constant was wrong. Recorded here because the file was frozen and a silent
correction would be indistinguishable from a post-hoc change.

### Amendment 2 — 2026-11-15, after run 1 failed, before run 2

Run 1 (`results/LAYERS_0_3.json`, retained) failed layer 1 on a harness bug: the test
interned the unknown symbol before reading the vocabulary size, so the floor it compared
against was the post-intern value. The model was correct; the test read `V` one step too
late. The test was fixed, no criterion changed.

Two additions, both diagnostic only, no acceptance criterion touched:

1. A **5-gram** attestation rate. With `order = 4`, a transition sampled from a full-length
   context reproduces an attested 5-gram, so 5 is the level at which recombination is
   visible. The prereg named 3 and 4; 3 turns out to be uninformative for a structural
   reason recorded in the report.
2. That reason, stated in the report rather than patched into §4: sampling from any context
   of length >= 2 necessarily reproduces an attested trigram. The prereg's expectation that
   trigram attestation would fall below 1.0 was wrong about the mechanism. The prediction is
   left standing and the miss is reported.


