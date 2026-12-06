# PLAN: Identity prior, step 1 (offline mechanics + learning curves)

2026-11-01. Written by Fable for the Opus builder, then Roy. Status: BUILD, offline only. No live model
call, no network, no git. `assistant_loop_20261030/partner/ROY_GO.json` stays absent. This plan does not
touch ASSISTANT-LOOP-1 run_001 or its prereg.

## Roy's words (verbatim, 2026-11-01)

- "problem is the idneity has to supply soemthing that always seem to be an unlimited initally, even if
  its wrong. it allows retrival like episodic memory, and finally enable its own self teaching."
- "lets do an experiment on the alphabet itself. it's 26 letters right"
- "we need to think of the logic here first rather than get stright to it"
- on the seed: "I'm not gonna write, so who would?"  -> Fable's recommendation (not a Roy ruling): derive the
  seed from Mercy's own executors over partner lines already on disk; no authored text, no creative model.
- "lets give it a shot"

Research behind this plan: `fable_research/reports/Letter level identity prior logic.md` (read the BLUF and
the final table before building). Memory of the line: Fable's `project_letter_prior_identity.md`.

## What step 1 builds

Folder: `mercy_model_v5/experiments/identity_prior_20261101/` (builder owns it). Pure Python, stdlib only,
interpreter `C:/Users/roypo/miniconda3/envs/mercy311new/python.exe`, run with `-B`.

### 1. `alphabet.py`
Normalise text: NFKC, lowercase, keep `a`-`z`, collapse any whitespace run to one space, map every other
character (digits, punctuation, non-Latin) to one catch-all symbol `#`. 28 symbols; uniform = log2(28) =
4.807 bits. Deterministic. Tests: idempotent; known strings.

### 2. `letter_prior.py`
An adaptive PPM-C style predictor: orders 0..5 blended by escape (method C: escape mass = number of distinct
successors seen in the context), with an order -1 uniform floor so no symbol ever has zero probability.
Integer counts. `update(text)`, `bits(text)` (total and per char), `to_json()/from_json()` round-trip exact.
Deterministic: same updates in the same order -> byte-identical JSON. Document the exact escape and whether
update-exclusion is used (choose the simplest correct variant; do not tune).
Three tables, same class:
- `seed_own`  : written ONCE by `derive_seed.py`; its JSON is hashed to `SEED_HASH.json`; never updated after.
- `life_own`  : Mercy lines that a PARTNER picked; EMPTY in step 1 (stand-in picks are not picks).
- `world`     : partner lines; accumulate only, never replaced, never decayed.
"Own voice" score = mixture of seed_own + life_own (sum of counts); report seed_own alone as well.

### 3. `derive_seed.py` (the seed with no author)
Source: `personal_mercy_daily/transcripts/*.md` (35 files, `User:` / `Mercy:` pairs under `### Turn N`;
421 turns). Read-only. For each file in date order, with ONE fresh isolated store for the whole corpus
(never Roy's existing stores), feed each `User:` line as the partner line to the pick engine's candidate
generator in pick mode, offline (`--dry-run` semantics: live search refused; search from the replay-only
cache or the guess ladder). Record EVERY offered line each turn with {text, move, file, turn, source=offered}.
Advance the store with the deterministic stand-in picker so recall lines exist later; those picks are
labelled `standin` and go NOWHERE except the trace. Also take the 60 distinct historic `Mercy:` lines from
the transcripts, labelled source=historic. seed_own <- all offered + historic lines (normalised). world <-
all `User:` lines. Write `seed_lines.jsonl`, `seed_own.json`, `world.json`, `SEED_HASH.json`, and
`SEED_COUNTS.json` (lines, distinct lines, chars, per move, per source).
If the generator cannot be driven from a transcript without editing `loop/pick_engine.py` or
`partner/run_partner.py`, STOP and report; do not edit them. A new driver script in this folder that imports
the engine read-only is the expected route.

### 4. `episode_index.py`
Episode = one transcript turn: {partner line, offered lines, standin pick or none, file, turn}. Cue = character
4-grams over the normalised text with pg_trgm-style padding (two spaces before, one after). Retrieval =
4-gram overlap count, ties by seeded hash. Baseline = word overlap with the word-key tokenizer regex
`[a-z0-9]+(?:'[a-z]+)?` (copy the regex; do not import from Codex's folder).

### 5. `segment.py`
Bidirectional branching entropy over the letter alphabet (Zhikov-style: a boundary where forward or backward
entropy rises); orders 3..6 each reported, plus an MDL-chosen threshold if cheap. Boundary F against the
whitespace boundaries of the partner lines with whitespace removed from the input. Whitespace stays the
yardstick; nothing in the system uses the earned segmentation in step 1.

### 6. `measure.py` -> `MEASURES_20261101.json` (+ a .md table)
Hold-out = by file in date order, 5 blocks of 7 files, leave-one-block-out.
- M1 learning curves: held-out bits/char for seed_own on Mercy lines and world on User lines at cumulative
  training sizes 1e3, 3e3, 1e4, 3e4, full (chars after normalisation). Also uniform and order-0 baselines.
- M2 voice gap: per held-out Mercy line, bits under own vs world; fraction own < world. Same for User lines
  reversed.
- M3 retrieval: for each held-out partner line, query = that line with seeded random single-character edits,
  one per 8 characters; top-1 hit rate of its own episode under 4-gram cues vs word overlap.
- M4 segmentation boundary F per order.
- M5 replace vs accumulate (MECHANICS ONLY, stand-in picks): pool the stand-in picks in
  `assistant_loop_20261030/partner/out/dry_006..dry_009*` (dry_006 has 35); grow table A from picked lines
  only and table B from seed_own + picked lines; report distinct-4-gram mass of A relative to B and held-out
  Mercy-line bpc of each. Label STAND-IN everywhere it appears.

### 7. `probe_set.py` + `probe_replay.py`
Freeze `PROBE_SET.json` from every existing dry/smoke unit (`partner/out/*/units/*.json`): one screen per
resolved menu = {partner input, menu options in shown order, persona, session, turn, source run}, deduped by
(input, options). Hash it. `probe_replay.py` takes a ranker state (the existing learner/fixed/random/
movestats/freq rankers as saved by the loop) plus prior tables and writes the top prediction per screen,
READ-ONLY (no learning during replay). Step 1 runs: (a) T1 restart: save tables, reload, bits identical on
every screen's lines; (b) the noise floor: two learners trained on the same stand-in pick sequence with
different shuffle seeds, disagreement rate of top prediction over the probe set. T2-T5 (ablation, cross-partner
divergence, ownership swap, seed share) are DEFINED in the prereg and run later when real sessions exist; step
1 only has to make them runnable.

### 8. Tests, report, handoff
`tests/` (alphabet, prior determinism and round-trip, never-zero, derivation counts, index padding, probe
dedupe, restart identity). `REPORT_IDENTITY_PRIOR_STEP1_20261101.md`: what was built (file:line), every
measure against its prereg prediction, the seed counts, what was left out, dated HANDOFF.

## Not in step 1 (do not build)
Any cue from the prior into any ranker (step 2, shadow-logged first). The own-past-lines source on the VN
screen (step 3). Any Gemma-generated pool or authored seed. Any change to pick or vn mode output.

## Scope limits (one editor per file)
Edit only inside `identity_prior_20261101/`. Read-only: `assistant_loop_20261030/loop/*`,
`assistant_loop_20261030/partner/*`, `personal_mercy_daily/transcripts/*`, `mercy_search/*`,
`word_key_candidate_probe_20261101/*`, `personal_recall_pilot_20261101/*`. Never read Roy's existing stores.
No network. No live model. No git. No new data beyond what is named above. Save every computed number as a
file. Do not append to any hash-pinned file; the prereg is pinned by `PREREG_HASH.json`.

## Waits on Roy
Nothing for step 1. Step 2 (shadow cues) and step 3 (own-lines source) each need their own prereg and his go.
