# PREREG: Identity prior, step 1

Frozen 2026-11-01 by Fable before any code in `identity_prior_20261101/` exists. Hash in `PREREG_HASH.json`.
Plan: `PLAN_IDENTITY_PRIOR_STEP1_20261101.md`. Evidence base: `fable_research/reports/Letter level identity
prior logic.md`.

## Thesis under test (not decided by step 1)
Mercy's identity can be an owned prior over its own letter alphabet, seeded with no author from its own
executors, that (1) supplies a line for every input from day one, (2) indexes episodes by its own cues, and
(3) grows by what partners pick. Step 1 establishes the mechanics and the learning-curve numbers and makes
the personality tests runnable. It has NO go/no-go on the thesis. The thesis is read later by T2-T5.

## Alphabet
28 symbols: a-z, space, `#` catch-all. Uniform = 4.807 bits/char.

## Predictions, step 1 (probability that the stated outcome occurs)
- P1 Seed derivation yields >= 1,000 distinct offered lines and >= 40,000 normalised characters. 0.6
- P2 seed_own held-out bits/char on Mercy lines at full seed <= 2.0 (template text is highly repetitive). 0.7
- P3 world held-out bits/char on User lines at full size lies in [2.6, 3.6]. 0.7
- P4a Voice gap: own < world on >= 90% of held-out Mercy lines. 0.85
- P4b Voice gap: world < own on >= 75% of held-out User lines. 0.7
- P5a Retrieval under edits: 4-gram top-1 >= word-overlap top-1. 0.7
- P5b Retrieval under edits: 4-gram top-1 >= 0.80. 0.6
- P6 Segmentation boundary F >= 0.75 at the best reported order. 0.55
- P7 Replace vs accumulate (stand-in, mechanics): picks-only table holds < 50% of the accumulate table's
  distinct 4-grams. 0.8
- P8 Restart: bits identical on every probe-set line after save/reload. 0.95
- P9 Noise floor: two learners on the same stand-in pick sequence, different shuffle seeds, disagree on the
  top prediction for <= 15% of probe screens. 0.5

## Predictions frozen now for the later personality tests (run when real sessions exist)
- T1 Restart: identical choices on the probe set after a process restart. 0.95
- T2 Ablation: removing the prior changes the top choice on >= 20% of probe screens after 300 real picks. 0.6
- T3 Cross-partner divergence exceeds the within-partner noise floor at 300 real picks. 0.55
- T4 Ownership swap: the prior grown with partner A predicts A's held-out picks better than the prior grown
  with partner B. 0.6
- T5 Seed share of picked lines falls below 0.5 within 1,000 real picks. 0.5
Ratings, reactions, and any judgment of "feels like a character" are not outcomes. The pick is the outcome.

## VOID conditions
Step 1 is VOID (not failed) if: the seed derivation needs an edit to `loop/pick_engine.py` or
`partner/run_partner.py`; the derivation reads any store other than its own fresh one; fewer than 300
distinct offered lines result; any network call occurs; or the prior is not deterministic.

## Analysis rules
Hold-out by date blocks (5 x 7 files). No tuning of order, escape, or thresholds against the held-out
numbers; report all listed orders. Every number lands in `MEASURES_20261101.json`. Stand-in picks are
labelled STAND-IN wherever they appear and never counted as picks.
