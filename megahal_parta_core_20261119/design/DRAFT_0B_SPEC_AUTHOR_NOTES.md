BUILD_SPEC.md is written as a DRAFT at c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/BUILD_SPEC.md (1,465 lines, 96,616 bytes, sha256 dddf7cf459311cefc0a952f83bb78899a0e33137fc35af2791957df6c237a8e7). Nothing else in the project folder was written or edited; no git was run.

Proposal sha256 computed and stated in the header: 547e2251c85eb575ee957bfb582c8614edeab542fc937b78d2a15f28d24e7f32 (93,947 bytes), matching the planner's value.

Every number in the worked example was recomputed with the pinned interpreter by a scratch script written from the spec text. In the same run it matched ref2.py (stdout equal to ref2_output.txt; P and bits per word exactly equal) and the checker's ClassTables, G and exact_prob (differences at most 6e-17). The scratch files are not part of the record:
- C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_buildspec/spec_check.py
- C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_buildspec/spec_check_output.txt
- extra_check.py, pool_probe.py and refcheck.py in the same folder (hashes, fold facts, pool probe, clause-reference check)

A script check found all 218 clause ids resolve, numbering is continuous, T1 to T22 are each cited, and S22 has a row for every required id.

## Sections and clauses

Source tags on every clause: `[P §x]` restates the proposal, `[L id]` is the lead's ruling (plan row or triage item), `[D n]` is my own gap-filling choice.

| Section | Clauses | Content |
|---|---|---|
| Header | none | Date, DRAFT status, proposal sha256, scope paragraph, precedence line. |
| S0 | S0.1–S0.6 | How to read: clause numbering, the three source tags, "must" against "property", checks live in PREREG.md, stage-1 status. |
| S1 | S1.1–S1.5 | Scope; fixed settings (beta 0, own-line learning off, K 1); no LLM, network or `random`; map of the 6.1 rows; out-of-scope table with reasons (T7, T12). |
| S2 | table | Terms and symbols. |
| S3 | S3.1–S3.15 | The log: ten event fields, five payload keys, line id as file position, the `learn` field, allowed combinations, `answers` rule, learning schedule, replay, refusal on open. |
| S4 | S4.1–S4.11 | Intake: pieces, fold, the three tuples, lossless rebuild, wordless lines, U+0130, CASE and SEP entries with first-seen, true-by-construction asserts. |
| S5 | S5.1–S5.15 | Count tables: forward and backward rules, positions convention, n/q/V, lines, N, df, learned, said, learning steps in order, one-word line cells, data shapes, voice vocabulary. |
| S6 | S6.1–S6.8 | Canonical bytes: json.dumps settings, ten keys with exact row layouts and sort keys, attribute coverage table, hash, round trip, coverage test (T17). |
| S7 | S7.1–S7.9 | Scoring estimator P (exact and float forms), normalisation property, bits per word H, cut-reply rule, scope. |
| S8 | S8.1–S8.7 | G in exact integers: tau = a/b in lowest terms, W and T formulas, sorted candidates, support properties. |
| S9 | S9.1–S9.9 | Seed candidates, `w_int` rounding at 2^-32, uniform rule, no-seed cases, the two seed modes, order of reasons. |
| S10 | S10.1–S10.15 | The walk: empty voice, forward and backward loops, length guard, cut flags, scored sequence z, attestation and dial properties, `exact_prob` with maxlen (T2). |
| S11 | S11.1–S11.10 | Stream key, blocks, `below` by rejection, sampler, injected chooser, draw order, shuffle. |
| S12 | S12.1–S12.11 | Ledger rows (ten fields), depth, support, seed row, corrected first-step rule, footprint, whole-line flags, `ledger_for_path`. |
| S13 | S13.1–S13.11 | X: definition, source set, domain check with three reasons, the pass, open boundaries, recorded runs with holders, eight properties. |
| S14 | S14.1–S14.10 | Surface restoration: slots, lookup order, choice and tie, fallback, cut boundaries, beta = 0 property, round trip, U+0130. |
| S15 | S15.1–S15.7 | Per-reply record: exact 23-field list, `tables_sha256` and `events_before`, the no_voice record, recomputability. |
| S16 | S16.1–S16.9 | Scripted driver: offline only, six-step scripted turn, corpus intake, corpus logs built once, `exclude` as test helper only. |
| S17 | S17.1–S17.12 | Voice: normalised characters, block bpc, D, `equalise`, what may be scored, block statistic, permutation test, no p-value for seed against pool (T9). |
| S18 | S18.1–S18.16 | Degenerate cases table. |
| S19 | S19.1–S19.8 | Seed file loader; pool sample ranks; pool class convention by utterance index (T8); cue lines. |
| S20 | S20.1–S20.11 | Module table, names and signatures, vendored files with hashes, oracle feeding rules (T18), harness rules (T1, T2, T3, T4, T20, T21, T22, T11). |
| S21 | S21.1–S21.10 | Worked example: estimator numbers, bits per word (three cut illustrations), G weights with a sampler check, walk probabilities, both ledgers with footprints, X runs, overlap, mixed and guard-cut fixtures, seed rule with `w_int`, a full canonical-bytes instance, surface cases. |
| S22 | table | Open issues resolved: R3, R4, R8b, R8d, R8g, N3–N17, E1, E2 (as amended by T9), each with rule and clause. |
| S23 | S23.1–S23.3 | S23.1 lists 25 lead's rulings with clauses; S23.2 lists my 18 choices (D 1–D 18) with reasons. |

The lead's rulings you named are marked in the clause text and in S23.1: exact-integer sampling (S8.2, S8.3, S11), seed-weight rounding (S9.3), bits per word for cut replies (S7.7), the `learn` field (S3.6), line id as file position (S3.5), pool class convention (S19.4), whole-line flags on cut replies (S12.8).

## Could not resolve

1. **Surface at a cut boundary (S14.6, D 2).** The proposal can be read as "look up the boundary pair anyway" or "do not look it up". I chose no lookup: empty separator, listed as a fallback. That keeps heard surface out of every beta = 0 reply and makes "fallbacks = exactly the cut boundaries" a checkable rule. It needs your ruling.
2. **EmpatheticDialogues utterance index (S19.4).** A read-only probe of the pool gave:
   - PersonaChat: 10,907 dialogues, all starting at turn_idx 0, step 1, chained in 140,250 of 140,250 neighbouring rows.
   - EmpatheticDialogues: 23,078 dialogues, step 2, never chained; first turn_idx 1 in 23,041, 2 in 21, 3 in 9, 4 in 6, 6 in 1.
   - The rule "context = turn_idx − 1, response = turn_idx" for EmpatheticDialogues is inferred from those facts and the row texts. No pool document states it.
   - The sample file layout (S19.6) must be matched with the build_pool_sample.py draft.
3. **Checks are not in this file.** C0–C10, their inputs and pass rules belong to PREREG.md. The `checks` module and the runner scripts cannot be built from BUILD_SPEC.md alone; S20 carries only the harness rules that bind code.
4. **Parallel drafts need reconciling.** FIXTURES.json and PREREG.md were drafted without my clause numbers and field shapes. The places most likely to differ are the X result (`reason`, holders as `[lid, start_pos, class]`), the seed row `p: null`, `H` keys, `surface.from_heard`, and the `equalise` info object.
5. **`actor` for class self.** I kept the planner's `"system"`; the v5 enum also has `"mercy"`. Not ruled.
6. **tau above 1.** The spec refuses it (S8.2, D 1) because the proposal defines the dial only between 0 and 1. The formula itself works for any tau ≥ 0.
7. **Ledger size on Q is unmeasured.** Support lists are stored whole (S12.4). Depth-1 rows and seed rows for common words can hold over a thousand entries each.
8. **No package function gives the probability of a cut outcome.** `exact_prob` covers complete walks only (T2); cut probabilities come only from test-side enumeration.

## Departures from the planner's design

Forced by the triage or the approved plan:
- **Driver:** module `driver` with a scripted step, not `turn.py`/`take_turn`; no `exclude` argument (T16).
- **Canonical form:** one object with ten named, sorted row lists and a format version, not count rows only (T17).
- **Row index `i`:** runs over the scored sequence, not over START…END (T13).
- **`exact_prob`:** takes maxlen (T2).
- **`equalise`:** skips and continues; block bpc is defined per line (T5).
- **E2:** no line-as-block permutation; D only for seed against pool (T9).
- **Pool class:** from the utterance index, not position parity (T8).

My own choices, each tagged `[D n]` and listed in S23.2 for confirmation:
- **D 1:** tau must be in lowest terms, because 2/4 and 1/2 give different totals T and so different draws.
- **D 2, D 3:** cut boundary not looked up; `restore` also returns `from_heard`.
- **D 4:** seed row `p` is null and `ledger_for_path` takes tau, so rows can be rebuilt from the path alone.
- **D 5:** X result has a `reason`; each holder carries its line's class, replacing the planner's undefined `classes` list.
- **D 6:** first-seen is the smallest (lid, index), not the first learned, because an `on_answer` line can be learned after a later line.
- **D 7:** one `Replayer` applies the schedule for both live and replay; `pending` sits outside the tables; `said` comes from the logged reply text.
- **D 8:** `H` holds `bits` and `terms` (a count) and takes cut flags, not has_start/has_end.
- **D 9:** the permutation shuffles labels within train blocks and within test blocks, so every permuted statistic is defined.
- **D 10:** `learned` leaves out wordless lines, so N == len(learned).
- **D 11:** stream labels for non-walk uses; Fisher–Yates shuffle on the stream.
- **D 12:** every self line must answer a partner line, and each partner line is answered once.
- **D 13:** pool lines are built by utterance index (with an error on conflicting text), not "emit context unless it equals the previous response".
- **D 14:** the stream's turn is the partner event's ordinal; the reply shares the partner line's session and turn.
- **D 15:** seed reason `no_voice` added, with a fixed order of reasons.
- **D 16:** voice models remember training ids; overlap with either model raises.
- **D 17:** `events_before` is the reply's ordinal, so `tables_sha256` can be checked by replaying a prefix.
- **D 18:** text that is not valid UTF-8 is refused at append.
