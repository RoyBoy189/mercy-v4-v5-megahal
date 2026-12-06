# REPORT: Identity prior, step 1 (offline mechanics + learning curves)

2026-11-01. Written by the Opus builder and returned as text (its harness refused the file write with
"subagents should return findings as text"). Saved to disk by Fable after verifying on disk: prereg hash
still ac2190b9…; 12 tests pass (`tests/PYTEST_OUTPUT.txt`); `seed/SEED_COUNTS.json`, `seed/VOID_CHECK.json`,
`MEASURES_20261101.json`, `PROBE_REPLAY_T1.json`, `NOISE_FLOOR.json`, and `PROBE_SET_HASH.json` (recomputed
sha256 matches) all agree with the numbers below. Fable's reading of the result is in the final section.

---

| | |
|---|---|
| Plan | `PLAN_IDENTITY_PRIOR_STEP1_20261101.md` |
| Prereg | `PREREG_IDENTITY_PRIOR_STEP1_20261101.md`, sha256 ac2190b9…; it still matches `PREREG_HASH.json`, and was not edited or appended |
| Roy's go | "lets give it a shot" (offline step only) |

Run conditions:
- No live model call, no network, no git.
- No edit outside this folder; pick and vn output untouched.
- `ROY_GO.json` absent; run_001 and its prereg untouched.

Every number below is read from a file in this folder.

## Bottom line

- **Mechanics all work and are deterministic.** The letter prior, the derived seed, the episode index, the segmentation, the probe set and read-only replay all run. T1 restart and the noise floor were run. T2–T5 are runnable.
- **The derivation is not VOID.**
- **The decisive finding about the seed.** On the transcripts' natural partner lines, the pick engine's generator offers almost nothing but its search-miss receipt: 421 of 427 offered lines, against 6 record lines and 0 recalls. That receipt quotes the partner line verbatim, so **the "seed with no author" is about 97% partner text wrapped in one template**, plus the 60 historic Mercy templates. P4 comes out true, but it rests mostly on those templates (see M2).
- **Predictions:** P2, P4a, P4b, P5a, P5b, P7 and P8 are true. P1, P3, P6 and P9 are false.

## Seed counts (`seed/SEED_COUNTS.json`)

| | |
|---|---|
| files | 35 |
| turns / User lines | 421 |
| offered lines | 427, all distinct: search 421 (all `search_empty`), record 6 |
| historic Mercy lines | 60 distinct |
| seed lines | 487 (485 distinct after normalisation), 107,024 normalised characters |
| offered characters | 104,302 |
| world characters | 87,738 |
| seed_own sha256 | b8c24358… |
| world sha256 | 2f1dd415… (`seed/SEED_HASH.json`) |

**The STAND-IN picker** (`seed/standin_trace.jsonl`, never picks):
- 386 stand-in picks, all of the search line, plus 35 opening turns with no menu.
- So the store never advanced: there were 0 record writes, and recall was never offered.
- Why: the stand-in picks by content-word overlap with the partner's own earlier words, and the search-miss line quotes the partner, so it always wins. The plan's aim, "advance the store so recall lines exist later", did not happen with this picker on this corpus. The picker was not changed; that would have been tuning.

## VOID check (`seed/VOID_CHECK.json`): not VOID

| condition | result |
|---|---|
| edit to `pick_engine.py`, `engine.py` or `run_partner.py` | none: sha256 identical before and after (159bd645…, dc2cc031…, 36391980…) |
| any store other than its own fresh one | none: `engine.load` was replaced by a raiser during the derivation, and 0 loads were attempted; the store is a new in-memory LoopEngine under `user:casey` |
| distinct offered lines | 427, not fewer than 300 |
| network | 0 attempts: `socket.socket.connect` raised during the derivation; search is replay-only over mercy_search's sim2 cache, with no stand-in cards |
| determinism | a second, independent derivation gives byte-identical seed_own.json and world.json (test), and the prior's JSON is identical under any update order (test) |

## Predictions against measured values

| id | prediction (p) | measured | result |
|---|---|---|---|
| P1 | ≥1,000 distinct offered lines and ≥40,000 normalised chars (0.6) | 427 distinct; 104,302 chars | **false** (lines) |
| P2 | seed_own held-out bpc on Mercy lines ≤2.0 (0.7) | 1.7826 | true |
| P3 | world held-out bpc on User lines in [2.6, 3.6] (0.7) | 1.8700 | **false** (below the range) |
| P4a | own < world on ≥90% of held-out Mercy lines (0.85) | 0.9169 of 421 | true |
| P4b | world < own on ≥75% of held-out User lines (0.7) | 0.9454 of 421 | true |
| P5a | 4-gram top-1 ≥ word top-1 (0.7) | 1.0 vs 1.0 | true (both at ceiling) |
| P5b | 4-gram top-1 ≥0.80 (0.6) | 1.0 | true |
| P6 | boundary F ≥0.75 at the best order (0.55) | 0.6491 (order 6, rule "or") | **false** |
| P7 | picks-only table < 50% of the accumulate table's distinct 4-grams (0.8; STAND-IN) | 0.0731 | true |
| P8 | bits identical on every probe line after save/reload (0.95) | 0 mismatches over 906 line scores | true |
| P9 | noise-floor disagreement ≤15% (0.5) | 0.2031 over 64 screens | **false** |

**True, or nearly true, by construction:**
- **P7.** Table B contains table A's lines plus the 107k-character seed, so A/B is at most 1. With 70 stand-in picks against the seed, < 0.5 was close to certain.
- **P8.** Counts are integers and scoring is a deterministic float computation from them, so after an exact JSON round-trip the bits must be identical.
- **P9's training-order part is 0 by construction.** mercy_search's `TTB.update` sums pairwise counts, so two learners trained on the same picks in different orders are identical. The whole measured 0.2031 comes from the seeded tie-break.

**P5 is at ceiling.** With 421 episodes of long partner lines (about 210 characters), one edit per 8 characters leaves both cue types at 1.0. The test cannot separate them at this size. There are 0 duplicate partner lines.

## Measures

### M1: held-out bits/char, leave-one-block-out (5 × 7 files), pooled

| train chars | seed_own on Mercy | order-0 | world on User | order-0 | uniform |
|---|---|---|---|---|---|
| 1e3 | 3.5339 | 4.1704 | 3.5581 | 4.1999 | 4.8074 |
| 3e3 | 3.3207 | 4.1662 | 3.0760 | 4.1923 | 4.8074 |
| 1e4 | 3.0996 | 4.1690 | 2.6167 | 4.1876 | 4.8074 |
| 3e4 | 1.7793 | 4.1608 | 2.2366 | 4.1857 | 4.8074 |
| full | 1.7826 | 4.1604 | 1.8700 | 4.1849 | 4.8074 |

- World's curve (3.56 → 2.62 at 10^4 → 1.87) sits below the literature's 3.0 at 10^4 and 2.4 at 10^5.
- The partner here is one persona (Casey) whose lines repeat across days, which is why P3 failed low.

### M2: voice gap

- Own beats world on 91.7% of Mercy lines; world beats own on 94.5% of User lines.
- Post-hoc diagnostic, labelled and not a prediction: own trained without the search-miss lines (templates only) gives 0.827 and 1.000.
- So the Mercy-line gap is carried by the 60 templates, which repeat across days and therefore appear in every training fold. The search-miss lines make own look like world on partner text.

### M3: retrieval under edits

1.0 for both cue types, 421 queries. Rows are in `M3_ROWS.jsonl`.

### M4: segmentation, rule "or" (primary); "and" beside it

| order | P | R | F | token F | F ("and") |
|---|---|---|---|---|---|
| 3 | 0.313 | 0.958 | 0.472 | 0.099 | 0.613 |
| 4 | 0.374 | 0.954 | 0.537 | 0.147 | 0.656 |
| 5 | 0.467 | 0.920 | 0.619 | 0.230 | 0.627 |
| 6 | 0.536 | 0.823 | 0.649 | 0.279 | 0.509 |

The "or" rule over-cuts: recall is high and precision low, as the literature reports for entropy-only cuts. No MDL pass was run.

### M5: replace vs accumulate (STAND-IN picks, mechanics only)

- **Picks:** 70 picked lines, 56 distinct, from dry_006 (pick mode) and dry_007 (vn mode); repeat, resume and parity copies kept once each.
- **Distinct 4-grams:** 689 for A (picks only) against 9,422 for B (seed + picks).
- **Held-out Mercy bpc:** A 5.460, worse than uniform (the persona-sheet picks mismatch the transcript lines and the prior is confidently wrong on them); B 1.780.

### Probe set and replay

- **Probe set:** `PROBE_SET.json`, **111 screens** (64 with two or more options), from 22 dry runs. sha256 0753a85cce5cf153ea6cb670d72f72904b71df62b7c002a68dc19c67fb566f99 (`PROBE_SET_HASH.json`). Deduped by (input, option texts); every source listed.
- **T1 restart (run):** identical tables, identical bits, and identical ranker and prior choices on all 111 screens. The replayed state (`dry_006/state/dana.menu.json`) was hash-checked as unchanged.
- **Example replay:** `PREDICTIONS_dry006_dana.json`.

## What was built (file:line)

| file | lines | what |
|---|---|---|
| `alphabet.py` | :21 | `normalize`: NFKC, lower case, whitespace collapsed and trimmed, non a-z → `#` |
| `letter_prior.py` | :30–116 | `LetterPrior`: `update` :40; `prob` :55 (blended PPM-C, order −1 floor); `bits` :68; `distribution` :75; `to_json`/`from_json` :81–99; `merged` :101 (own = seed_own + life_own) |
| `derive_seed.py` | :53, :86 | `parse_transcript`; `derive` with network and store-load guards; refuses a second write |
| `episode_index.py` | :21, :32, :40 | `grams4` (pg_trgm-style padding), `words` (copied regex), `EpisodeIndex` with seeded ties |
| `segment.py` | :45, :57, :74 | entropy tables, `boundaries` ("or"/"and"), `score` |
| `measure.py` | :102, :124, :190, :208, :235, :245, :277 | folds, M1/M2, `edit`, M3, M4, the STAND-IN pick pool, M5 |
| `probe_set.py` | :23 | `screens_from_units` |
| `probe_replay.py` | :61, :85, :114, :151–175 | `predict` (read-only, five rankers from logged readings, prior bits beside them); `t1_restart`; `noise_floor`; T2–T5 |
| `tests/test_identity_prior.py` | | 12 tests, all pass |

Model details: escape method C, interpolated; no symbol exclusion, no update exclusion; each line learned and scored from an empty context.

Commands, in order: `python -B derive_seed.py`; `python -B measure.py`; `python -B probe_set.py`; `python -B probe_replay.py`.

## Left out, or different from the plan

- The MDL segmentation threshold (not cheap to do correctly). Orders 3..6 reported under the zero-margin rule.
- The stand-in picker did not advance the store, so no recall line exists in the seed.
- Stdlib only in the new modules; the loop engine imported read-only uses numpy internally.
- Search option: replay-only, without stand-in cards (labelled plumbing in the engine). A cache miss gives the ladder's `search_empty` line, which is all 421.
- Episode cue built from the partner line only.
- Smoke runs have no `units/`, so no smoke screens are in the probe set.
- life_own is empty, as specified.

## HANDOFF (2026-11-01, builder)

- Step 1 is built and measured; not VOID; 12 tests pass. `seed/` is written once (refuses a second write). `PROBE_SET.json` is frozen (refuses overwrite).
- On natural partner lines the existing generator's offered set is the search-miss receipt quoting the partner, so a seed derived from it is not an own voice in any strong sense. Any step-2 cue from this prior would mostly score "how much does this look like the partner's text plus a template".
- Whether to strip the quoted span before it enters seed_own, or derive the seed differently, is a design question for Fable and Roy. Not done here. Step-2 and step-3 preregs and go decisions are Roy's.

---

## Fable's reading (2026-11-01, after verification)

1. **My recommendation did not deliver what I said it would.** I told Roy a derived seed would give "a few thousand lines in a voice that is genuinely its own". It gave 427, and 421 of them are the partner's sentence inside one receipt template. P1 was false for exactly that reason. The generator's own vocabulary, on natural lines with no search hits, is six record lines and the search-miss receipt.
2. **What is real in the result.** The letter prior works, is deterministic, and survives restart (P8, T1). The voice gap holds on the templates alone (0.83 / 1.00 in the post-hoc diagnostic), which is the honest measure of Mercy's day-one voice: the five deflection templates plus the slot questions. The learning curve on partner text matches the literature's shape and sits below it because one persona repeats across days (P3 false low).
3. **What is not informative.** P5 (retrieval) is at ceiling and says nothing yet. P7 is true by construction. P9's 20% floor is entirely the seeded tie-break, which means T3 has to clear 0.20, not 0.15, on 64 screens.
4. **P6 (segmentation) failed at 0.65.** The "or" rule I specified over-cuts; the literature's 0.83–0.88 needs the MDL-chosen threshold, which was left out. Not a verdict on earned segmentation, a verdict on the rule I wrote.
5. **Decision for Roy, not made here.** The protected seed can be (a) templates only: strip the quoted spans so seed_own holds the skeletons Mercy actually owns, thin and honest, or (b) a generated pool picked by Roy, the option I argued against, or (c) left as is, which I do not recommend since it is 97% partner text labelled own. Any of these is a new seed under a new hash and a new prereg; `seed/` as written stays as the record of step 1.

## Erratum and review response (Fable, 2026-11-01, after Codex's independent review)

Codex reviewed this folder read-only (`C:/Users/roypo/Documents/Codex/2026-10-23/files-pasted-by-the-user-i/outputs/identity_prior_review_20261101/REVIEW_IDENTITY_PRIOR_20261101.md`). It re-ran the 12 tests (12 pass), re-derived the seed and reproduced the seed and world hashes, and checked probability normalisation (max error 4.4e-16).

Erratum to "Fable's reading" above. "97 percent partner text" conflated two numbers. Recounted from `seed/seed_lines.jsonl` (487 lines, 107,024 normalised chars): the 421 search-receipt strings including their wrapper are 103,315 chars (96.5%); the partner text quoted inside them is 87,738 chars (82.0%). The provenance concern stands; the figure for partner-authored characters is 82%, not 97%.

Three measurement defects in `probe_replay.py`, each verified by Fable against the code and accepted:
1. `t4_ownership` (:166) compares bits of A's picked strings under the two priors and never scores the competing options; a prior can compress the picked line better and still choose the rival. Not the preregistered test. Correction: a behavioural v2 that scores every option on A's held-out menus under both priors (top = argmin bpc, ties by index; metric = agreement with the picked index). The bpc comparison stays as a descriptive number only.
2. `t3_divergence` (:160) counts over all 111 intersecting screens while `noise_floor` (:127) uses the 64 screens with two or more options. Correction: both over the same k>=2 set, same tie handling, mismatch raises. The 0.203 floor is one pair of tie seeds on this probe set, not a constant.
3. `t1_restart` (:85) is a same-process serialise/reload. That supports P8, not the preregistered "process restart". Correction: a fresh-subprocess prediction from saved tables compared byte-for-byte; the existing check is relabelled as serialisation identity.
Builder dispatched for the bounded fix (probe_replay.py + tests only; seed, prereg, probe set, measures untouched). Results will be appended below when verified.

Codex's reading of the results, which Fable accepts: the letter prior models familiarity (a valid next-character model and compression score), not relevance, truth, or authorship; the voice gap is template recognition across dates, not a developed voice; M3 retrieval never touches the learned prior (fixed 4-gram overlap), so ceiling says nothing about the prior aiding retrieval; the segmentation score is transductive (statistics fit on the scored strings); P7 reflects the seed's size on one side. On the seed decision Codex pushes back on option (a): a templates-only seed repairs provenance but leaves the missing-action and candidate-supply problems intact, and should not be sold as a conversational step. Fable agrees; the seed form is still Roy's call, but the lever is the first real session, not the seed.

### Harness correction v2, verified on disk by Fable 2026-11-01

Builder changed only `probe_replay.py` and `tests/test_identity_prior.py` (folder hash diff from `FOLDER_HASHES_BEFORE_v2.json` / `_AFTER_v2.json`: two changed, nothing removed; added `NOISE_FLOOR_v2.json`, `PROBE_REPLAY_P8_RELOAD_v2.json`, `PROBE_REPLAY_T1_PROCESS.json`, `out/t1_process/*`, `tests/PYTEST_OUTPUT_v2.txt`). Prereg hash and probe-set hash recomputed by Fable: unchanged. Tests: 15 passed.

- T4: `t4_ownership` (:197) now emits only `descriptive_bpc_of_picked_lines`. `t4_ownership_v2` (:209) scores every option of each held-out menu under both priors, top = argmin bits/char with ties to the lowest index, metric = agreement with the picked index plus mean rank of the pick; single-option menus excluded and counted; `T4_true` = agreement_A > agreement_B. Codex's counterexample gives False under v2 (agreement 0.0 vs 1.0) and True under the old reading (tests:199).
- T3: `t2_ablation` counts k>=2 screens only and returns its screen ids; `t3_divergence` (:180) raises if the screen set differs from the floor's and compares against the floor value with the same tie handling (`common` vs `different`). `NOISE_FLOOR_v2.json`: 64 screen ids listed; common tie seed 0.0 (order-invariant learner); different tie seeds 0.203125. P9 stays false.
- T1: `t1_restart` relabelled `P8_serialization_reload_identical` (true, 0 bit mismatches). `t1_process_restart` (:237) writes the tables to disk and predicts in two fresh subprocesses via `--predict-from-disk`; both subprocess outputs and the in-process output share sha256 a224893f…e38350 over 111 screens; state file unchanged. `T1_identical_choices_after_process_restart`: true.

Reading: T1 now holds as preregistered. P8 and P9 readings unchanged. T2–T5 are runnable as preregistered and wait for real picks; T3's bar is the different-tie-seed floor 0.203 on these 64 screens when predictions use different tie seeds, or the 0.0 floor when a common tie seed is forced (the cleaner test of partner history). No measurement in M1–M5 was rerun.
