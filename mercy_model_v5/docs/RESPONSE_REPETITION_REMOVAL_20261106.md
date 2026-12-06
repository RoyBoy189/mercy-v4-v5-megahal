# Removal of conversational repetition mechanisms

Roy's instruction after the response-supply pilot: remove the mechanisms that
keep Mercy repeating itself. This is a change to current v5 conversation supply
and subsequent research policy, not a claim that conversation now works.

## Removed from the current runtime

- Automatic insertion of Mercy's previous replies into the candidate pool.
- The positive self-history ranking bonus. Its compatibility field is fixed
  at zero; a nonzero configuration is rejected.
- Using Mercy's previous response as a retrieval query.
- Permission for the same session response to return under a new candidate,
  source, or move ID, changed casing/punctuation, or a small lexical edit.
- The pilot's four whole-utterance echo forms as conversational replies.
- Literal partner echoes, long almost wholly copied partner lines, and repeated
  sentences within a reply, including short floor replies.
- Silent reuse when the fixed pool exhausts. This now produces a resource error
  before a Mercy utterance is appended. The actual incoming message is retained.

The source filters while replenishing its candidate list; the chooser applies
the same policy for directly supplied candidates. The runtime checks again
before emission, so a custom chooser cannot reinstate a banned surface.
Memory is processed before selection and after emission, including with idle
disabled, so the last actual utterance cannot disappear from repeat tracking.

## Retired research supply

The November 6 quote-only continuity pilot is closed to new collection at its
CLI, live session initialization, and HTTP transport. Original code has been
preserved in `frozen_source/`. Its original manifest and raw records remain
unchanged; the separate retirement receipt makes the later source replacements
explicit. Historical report/check/verify operations still work.

Existing KEY/MIRROR and other historical transcript-copying experiments remain
evidence and apparatus archives. They are not supported conversation interfaces
and must not be resumed or copied into future supply. `AGENTS.md` records this
direction for subsequent work. Their historical files and receipts were not
rewritten to claim that these changes existed during earlier results.

## What stays, and limits

Both speakers' exact utterances, provenance, correction/history records, and
explicitly requested external evidence quotation stay available. Search pages
and cited passages are not conversation replay. Search and older standalone
v2/v3/v4/speaker applications were not modified by this v5 change.

No generator, replacement generic template bank, learner, semantic judge, or new
live study was added. The exclusions are deterministic lexical rules: six or
more tokens with a sequence similarity of at least 0.9 counts as a near duplicate;
a copied partner span of at least six tokens covering at least 80% of the reply
is rejected; any of the four quoted pilot forms is rejected regardless of length.
Exact comparison uses Unicode normalization, case folding, and word tokens.
This cannot detect every paraphrase or every repetition of an idea, and it can
exclude a genuinely different sentence with very similar wording. It also does
not provide useful new replies when the remaining pool is inadequate.

Repeat tracking is per conversation session. Reusing an independent source
reply in a different session is not treated as a repeat of the current exchange.
The audit and delivery receipt record the specific implemented scope and tests.

## 2026-11-08 addition: stop the parroting (Fable; Codex commits)

Roy, 2026-11-07: "no echos". Roy, 2026-11-08: "exactly it needs to stop parroting".
Evidence: `fable_research/parroting_20261108/RESULT_PARROTING_SOURCES.md`.

- **Thread bonus off.** `ChooserWeights.thread` now defaults to 0.0, where it was 0.10.
  - The term paid +0.10 to any line containing a word the partner kept using, which is a reward for partner-word reuse.
  - The thread reading is still computed and kept on every `ScoreBreakdown` as a receipt.
  - The chooser now reports `chooser_version = "deterministic-v3-thread-receipt"`, and the runtime writes it into each mercy_turn's provenance, so logs written before and after this change can be told apart.
  - Earlier replays that used the default chooser (for example `experiments/process_memory_replay/tool.py`) would give different numbers if rerun now.
- **Partner-scoped repeat tracking.** This adds to the per-session sentence above; it does not replace it.
  - `runtime.respond(..., partner=...)` and `mercy-v5 respond --partner` take an explicit partner identity, which is written into the turn payloads.
  - With a partner given, Mercy's own lines said to that partner in any other session are excluded with the same literal rules. The rejection reasons are `already_said_to_partner` and `near_duplicate_to_partner`.
  - With no partner, behaviour and event bytes are exactly as before.
  - A session is refused, before anything is appended, if it is reused with a different partner.
  - v5 never infers a partner from session names or text.
- **Pool pin.** `mercy_v5/pool_pin.py` pins `mercy_model_v4/experiments/ctp/pool/pool.jsonl` (sha `877cca2a…5945`, 198,740 rows, from its own `POOL_MANIFEST.json`).
  - `--pool` and `--pool-sha256` now default to the pin.
  - An explicit override still works and is reported as `pool_pinned: false`.
- **Retired echo menus.** Live collection is retired in lanes whose menus quoted the partner. The index is `experiments/RETIRED_LANES.json`.
  - `assistant_loop_20261030/partner/run_partner.py` refuses live runs and preflight. The original is in `partner/frozen_source/`.
  - Three Codex-lane folders are listed in the index and await Codex's own receipts.
- **Tests:** `tests/test_partner_scope.py`.

## 2026-11-08 (later): no echo, period (Fable)

Roy, verbatim: "I want to get rid of all parroting and echoing period". His answers to the two questions: **"Hard rule"** (echo is illegal the way an already-said line is, rather than a cost), and **"Any partner word, ever"**.

- `repetition.rejection_reason` now refuses a line containing any content word from any partner turn of the session (`partner_word_echo`), matched in any form by a crude suffix strip (`word_stem`: work/working, book/books), or any two-word phrase from any partner turn (`partner_phrase_echo`). Retrieval walks the whole pool in order, so Mercy always finds a legal line; there is no abstain.
- Every mercy_turn logs `provenance.echo_rule = ECHO_RULE_VERSION`.
- `echo_cost` and `thread` in the chooser are now always 0 for a legal line; they stay on the receipt.
- The explicitly requested ENA evidence-quote route (`ena_session.py`) is a separate operation (AGENTS.md) and is not covered.
- Replay check (`fable_research/parroting_20261108/scripts/verify_no_echo.py`, 40 bed sessions, 340 turns, pinned pool 1/10): lines sharing a partner word in any form went 116 → 0, and a 2-word phrase 51 → 0, with 0 resource errors. Receipt of the cost: MiniLM similarity of the chosen line's source context to the partner turn 0.298 → 0.280.
- Tests: `tests/test_no_echo.py`; fixtures in `test_partner_scope.py` and `test_no_repetition.py` changed to non-echo lines. 244 pass.

## 2026-11-09: pair fit receipt (Fable, PAIR-FIT-1)

Roy, verbatim: **"Receipt only for now"** and **"Not a hint"**.

- Each pool row now carries a pair-fit score, a corpus-only connectivity score of whether the stored reply fits its own stored context. It is logged on every mercy_turn (`pair_fit`, `pair_fit_best_top10`, `pair_fit_version`).
- It is not a weight. The chooser, CHOOSER_VERSION and the echo rule are unchanged, and `tests/test_pair_fit.py` asserts the said line is identical with and without it.
- Pairs whose two sides share a word earn nothing, so the score never pays for repetition.
- Whether it may ever change what Mercy says is Roy's ruling after `experiments/pair_fit_1_20261109/RESULT_PAIR_FIT_1.md`.

## 2026-11-10 addition: fatigue is a receipt (Fable; Codex commits)

Roy, 2026-11-10, on fatigue: "it sounds like parroting". For the fixed chooser he selected "Keep, but as a receipt only" from the options Fable offered. Record: `experiments/sim_pick_2_20261110/ROY_RULINGS_20261110.json`.

- **Fatigue penalty off.** `ChooserWeights.fatigue_cost` now defaults to 0.0, where it was 0.15.
  - Fatigue is computed from Mercy's own earlier lines (same line, or same family, in its last 20 turns).
  - The reading is still computed, kept on every `ScoreBreakdown`, and written into each mercy_turn's provenance as `fatigue`.
  - The chooser now reports `chooser_version = "deterministic-v4-fatigue-receipt"`.
  - Mercy's said line changes wherever fatigue used to break a near-tie. Menus logged before this change (CHAT-PICK-1/2, PAIR-FIT-1, SIM-PICK-1) were built by the v3 chooser and stay as they are.
- **Out of the learner.** Roy's selection for the learner's readings: "Retrieval stays, fatigue goes". New learner work reads six readings, without fatigue (`experiments/sim_pick_2_20261110/ref_variants.py`, `LIVE6F`). A learner offers every reading in both directions, so fatigue could have been learned as a reward for resembling Mercy's own earlier lines.
- **Tests:** `tests/test_partner_scope.py::test_fatigue_reading_is_a_receipt_not_a_penalty`. Suite: 259 passed.
