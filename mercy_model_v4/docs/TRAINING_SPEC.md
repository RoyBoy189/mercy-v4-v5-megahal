# TRAINING_SPEC — how the parser model consumes the corpus

Status: **frozen 2026-07-31, before any training code.** Companion to
`docs/MODEL_CONSTRUCTION.md` (architecture/optimizer authority),
`docs/DATA_CURATION_RESEARCH.md` (why the data pipeline looks like this), and
`docs/PARSER_PREREGISTRATION.md` §6 (the frozen harness). Changes land as
dated amendments to this file.

This spec pins the four things MODEL_CONSTRUCTION deliberately left out:
example serialization, the loss mask, context rendering, and packing. It also
names the data pipeline (coverage-guided generation, recombination,
round-trip critic, stratified op-balance) whose mechanics live in
`corpus_build.py` / `paraphrase.py` / `coverage.py`.

## 1. Example serialization

One training example is a byte sequence (ByteVocab, 257 ids, no BOS):

```
ctx focus=<key|-> awaiting=<key|->
pattern <surface> -> <key>          (zero or more, longest surface first)
> <utterance>
<op-line>                           (canonical, see ops_grammar.encode_op)
EOS
```

- The utterance line is prefixed `> ` — the unambiguous marker that input
  ends and the op decision begins. Inference feeds everything through the
  `> …\n` newline and lets the constrained decoder emit from there.
- `<op-line>` includes the grammar's terminating newline (it is part of the
  canonical surface; the FSM requires it), then EOS immediately after.
- Context lines are omitted entirely when empty EXCEPT `ctx focus=- awaiting=-`,
  which is always present — one canonical shape, no optional brackets to learn.
- `pattern` lines only appear when the row's context carries taught rules
  (the `learned.use` family and its paraphrases). Order: longest surface
  first, matching `Agent.learned_patterns`.
- All text is lowercased by the corpus pipeline already; the serializer
  asserts ASCII (input side tolerates any byte, but our corpus is ASCII).

## 2. Loss mask

Loss is computed on **the target span only**: the op-line bytes (including
its newline) and the final EOS. Context + utterance bytes are conditioning,
masked out (`ignore_index`). The model is an op-decision model: it learns
`P(op | context, utterance)`, not `P(everything)`.

## 3. Packing

Examples are concatenated into 1,024-token sequences with no padding:
examples are ~60–250 bytes, so naive padding would waste ~80% of the T4
hours. Cross-example attention is accepted (standard practice at this scale;
each example is newline-delimited and EOS-terminated, so boundaries are
visible to the model). The loss mask is respected across packing boundaries —
a sequence boundary never splits an example (pack greedily, spill the
remainder to the next sequence).

## 4. Sampling

Batch sampler uses `parser_corpus/v1/sampling_weights.json` (inverse
op-frequency, abstain-family capped — see corpus_build). Without this the
model learns "when in doubt, abstain": passes G2, fails G1 (research doc,
decision list item 6's motivation).

## 5. What is measured when

- **During training** (diagnostic): target-span loss curve; every N steps a
  constrained greedy decode of B1 (control) + a frozen B2 slice. The gates
  decide success; the loss curve is diagnostic only (prereg §6, verbatim).
- **After training** (the verdict): `eval_parser --backend neural` on the
  frozen B1–B4 batteries → prereg §7 scorecard.

## 6. Data pipeline (owned by corpus_build / paraphrase / coverage)

- **Coverage-guided generation**: every row maps to a cell
  (op × subject × strength × frequency × key-route × cue-pattern); the
  coverage report goes in stats_report.md; sparse cells direct new generation.
- **Recombination pass**: slot swaps across verified rows within a
  family-frame, gold by construction, rule parse-back required — unique-data
  growth at zero LLM cost (research Finding 5, Jia & Liang lineage).
- **Round-trip critic**: an independent structured re-read of each
  paraphrase must recover the gold key/value (Findings 3–4).
- **Invariance**: B1/B2/B3/B4 hashes never change when the pipeline runs
  (frozen values in the scorecard); train-side artifacts carry sha256s.

## 7. Deliberately unspecified (owned elsewhere)

Architecture, optimizer, precision, schedule: MODEL_CONSTRUCTION §2–§7 +
its amendments. Battery semantics, gates, decision rule: PARSER_PREREGISTRATION.
What the model is FOR: PHASE5_MODEL_CONTRACT.
