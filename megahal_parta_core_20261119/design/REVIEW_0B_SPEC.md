# Step 0b review: spec

## Verdict

BUILD_SPEC.md is formula-correct and buildable from its text alone. An independent build written only from the spec reproduced all 146 comparisons I made against S21 and found 0 violations of the stated properties on 140,415 enumerated walks. I found no formula error and no unmarked change to proposal sections 3.1-3.7, 3.9 and 3.11.

What needs fixing before the stage-1 freeze is wording and gaps, 14 items:
- one false sentence (S7.4);
- two places where two conforming builders would write different bytes (which form of P feeds H; the line end of ledger.jsonl on Windows);
- one unmarked departure from proposal 3.10 rule 1 ("repeat with several seeds, report the mean" is kept only for the read-out);
- one false claim that every permuted statistic is defined (S17.10);
- the rest are undefined cases reachable only through direct calls, and minor record-keeping.

Coverage:
- All 22 open issues (R3, R4, R8b, R8d, R8g, N3-N17, E1, E2) have exactly one rule.
- All 22 triage items T1-T22 have a clause.
- All 18 drafter's choices are tagged in the text and are sound. Only D2 changes visible behaviour (computed below), and it is already flagged for the lead.
- Nothing goes beyond "core only" other than the offline driver, which the prereg already puts to Roy.

Not checked: S21.1's claims of agreement with the oracles (I was told not to open them), and the voice module beyond `equalise`, which I built from S17.6.

Guesses I had to make that the drafters already list in PREREG P12.2 (items 1, 2, 4) and that I do not repeat as defects: order and entry form of `fallbacks` and `from_heard`; reduce-or-refuse for an unreduced dial; cue lines in sessions.

Scratch code is in C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_review_spec/ (impl.py, s21.py, props.py, seed349.py, misc.py, pool_probe.py, ed_probe.py).

## Confirmed

- Source hashes: the proposal is 93,947 bytes with sha256 547e2251...7f32, as the header says. The five vendored source files hash to the S20.3 values (events bff13d9b, contracts 30498d28, letter_prior 03822730, alphabet 2288a632, segment a139b8c7). The seed file is 20,435 bytes, CRLF, sha256 0eba7138..., 349 lines by splitlines(), 0 wordless lines. pool.jsonl has sha256 877cca2a... and 198,740 rows.
- S19.4 rule 6 counts all reproduced from pool.jsonl. PersonaChat: 10,907 dialogues, all first turn_idx 0, step 1 in 140,250 neighbouring pairs, all chained. EmpatheticDialogues: 23,078 dialogues, step 2 in 24,505 pairs, 0 chained, first turn_idx 1 in 23,041, 2 in 21, 3 in 9, 4 in 6, 6 in 1. Under rule 1 no utterance index gets two texts in any of the 33,985 dialogues.
- S19.4 rules 1, 3 and 4 hold against build_pool.py and the raw ED csv. build_pool.py sets ED turn_idx to the context's 1-based utterance_idx (line 70) and PersonaChat turn_idx to the context's 0-based index (line 87), as rule 1 assumes. In every ED dialogue each worker holds one parity of u. In the 28 dialogues that start at turn_idx 2, 4 or 6, the raw csv lacks utterance 1, so parity still puts the answering side in class seed.
- S21 worked example: 146 of 146 comparisons reproduced by a build written from the spec text alone (s21.py). S21.2: V 12, n0 20, q0 12, and the five fractions 25/416, 491/2496, 1739/4992, 491/4992, 3/416, with sum 1. S21.3: all six H rows (terms, bits, bits per word). S21.4: the three G rows with T 6, 18, 12; stream key 7ef969b6...; block 0; u; below(12) = 7; index 1.
- S21.5 reproduced: 1/12 with steps 3/4, 2/3, 1, 1/6, 1, 1, 1; 0 at tau 0; seeded 1/9, 1/6, 1/9, 1/3, 1/3, 1/3; `i love my dog` 5/18, 5/12, 5/18, 5/6 and 1/3, 1/2, 1/3, 1; enumeration from START at tau 1 gives 7 replies with mass 1.
- S21.6 reproduced: both ledgers row for row, including p as [W, T] (10/15, 2/12, 2/6, 9/9), draw indexes and first_fwd; footprints 1, 0, 1, 1; depth-1 totals 2, 1, 2.
- S21.7 reproduced: all eight X rows with runs and holders; overlapping pair (four replies at 1/4, X = 1, footprint 0); mixed example (undefined over seed, 1 over seed + heard, seed-row support (voice line, 2)); guard cuts (`a b c d` open X 0 / closed 1, H 0.479267 over 4 terms, fallback [sep, 4]; `b c d e f` open 0 / closed 2, H 0.999906 over 5 terms, fallbacks [sep, 0] and [sep, 5]); `a b a` gives 9/16, 1/4, 3/16 with X 0, 1, 1 (2 closed).
- S21.8 reproduced: N = 8, w_int 2524524503, 6459963230, 3482918758, P(seed = dog) = 0.649707, the `dogs` case at 1/4 each, the `f_1 = END` case, and uniform_all_zero on `a b`.
- S21.9 reproduced: my canonical bytes for `Yes.` are 1,068 bytes, sha256 e1bb762b..., and equal the printed block character for character. S21.10 reproduced: HAL/Hal, the 1-1 tie both ways, voice over heard, `don't`, normalize gives 17 characters, and the U+0130 case on Unicode 14.0.0.
- EXPLORE_2 edge cases reproduced. 4a: `b c` has P 1/48 and X 1. 4b: `a c` has P 1/4 and X 1. 2c: `a b c e` has P 1/8, X over seed 1, X over seed + heard 0, whole_line seed false and heard true. 2d: one run held by both classes. tau 0 seeded `i love my dog` gives 1/3, 1/2, 1/3, 1. Guard-cut table D: 1/0, 2/0, 2/1.
- Stated properties on 400 random corpora with guard 3 at tau 0, 1/2, 1, both seed modes (props.py): 140,415 enumerated walks (115,249 cut, 130,890 seeded), mass exactly 1 in every enumeration, 0 violations. This covers S7.5, S8.5, S8.6, S10.10 to S10.13, S12.7 (5,305 tau-0 walks with footprint 0 and depth-1 total 1), S12.9 (884,220 rows), S12.10, S12.11, S13.9 properties 1 to 6, S13.10, S14.7 and S14.8.
- S10.15: exact_prob with its maxlen rule equals the enumerated uncut mass in 21,894 of 21,894 (seed, reply) cases at guard 3. S10.14 holds: `a b c d e f g` from START has exact_prob 0 at maxlen 7 and 1 at maxlen 8.
- X domain check and open boundaries: the left-to-right pass equals an exact test-side minimum on all 140,415 walked replies and on 40,000 arbitrary (string, boundary) cases, 22,510 of them correctly undefined. Holders equal every place a line holds the run.
- The 349-line seed through the same build with the real sha256 stream: 3,600 walks (3 dials, 2 modes, maxlen 40 and 3), 0 violations. N 349, V 1,290, canonical tables 1,571,021 bytes. The longest line has 25 words, so no line reaches maxlen 40.
- S9.3 claim holds: w_int is 0 exactly when df = N for N from 1 to 2,999 and at 1e5, 1e6, 1e7, 1e8 (w_int(1e8, 1e8 - 1) = 43). S11.5 holds: exactly W_i of T values map to index i.
- Learning schedule and D6: with an on_answer line answered after a later learn-now line, the learned order is E0, E2, E1; the heard src lists follow learning order; first-seen stays the smallest (lid, index); replay equals live at 8 of 8 prefixes.
- Coverage (a): every in-scope rule of proposal 3.1-3.7, 3.9 and 3.11 is present. Every departure I found is marked as a ruling, except the one in 3.10 rule 1 reported below.
- Coverage (b): S22 has 22 rows and each of R3, R4, R8b, R8d, R8g, N3-N17, E1, E2 has one definite clause. T1 to T22 each appear in at least one clause tag.
- Coverage (g): all 18 drafter's choices are tagged in the text and listed in S23.2; each is sound. D1: an unreduced 2/4 gives T = 36 where 1/2 gives 18, so the reduction is needed. D2 computed: seed line `a b a.` at maxlen 3 gives the cut reply text `a b a`, where a lookup would write `a b a.` because SEP[(a, END)] exists; it is visible and already flagged. D16 is stricter than the proposal and harmless.
- D1's stated reason is slightly overstated: the proposal gives a range for beta (line 534) but never one for tau. This is the already-reported 'tau above 1 is refused' point; no new finding.
- Coverage (f): nothing beyond the core list other than the offline scripted driver (already an open point for Roy in PREREG P14.1) and analysis helpers the triage asked for (exact_prob, from_canonical).
- The already-reported item on S19.4 rule 6 is right: build_pool.py does state the index rule.

## Defects

### SP0 (wrong) BUILD_SPEC.md : S7.4 (line 429)

**Problem.** S7.4 says a never-predicted symbol 'gets the same value at every context'. Under S7.1 that is false: each seen level multiplies the floor by q/(n+q), so the unknown-bucket value depends on the context. A unit test written from S7.4 fails correct code, and S7.5 only holds with the per-context value.

**Evidence.** Computed with the S7.1 recursion on the S21 corpus (exact fractions): P(zebra | empty) = 3/104, P(zebra | my) = 3/208, P(zebra | love my) = 3/416 (the figure S21.2 prints), P(zebra | START) = 1/104, P(zebra | START i) = 3/650.

**Fix.** - **S7.4** At any one context, every symbol the table has never predicted gets the same value: the floor `1/(V+1)` multiplied by `q_k(x) / (n_k(x) + q_k(x))` at each seen level. That value is the unknown bucket of that context. It is not the same at different contexts (S21 corpus: 3/104 at the empty context, 3/208 after `my`, 3/416 after `love my`).

### SP1 (unclear) BUILD_SPEC.md : S7.6 third bullet (lines 439-440); bears on S15.5 and S15.6

**Problem.** S7.2 defines two forms of P, but S7.6 does not say which one feeds `-log2 P`. `math.log2` of the exact Fraction and `math.log2` of the float-form P differ in the last bit, so two conforming builders write different `H.bits` and `H.bits_per_word` into a record that S15.6 requires byte for byte. No check sees it: C4.8 compares H at 1e-9 and C4.11 compares the package with itself.

**Evidence.** Both forms computed on the S21 corpus. `i love my name is hal`: bits 6.295530833020272 (float form) against 6.295530833020271 (exact form); bits_per_word 0.8993615475743245 against 0.8993615475743244. Over all 16,104 word strings of length 1 to 4 on the 11-word vocabulary, 30 differ.

**Fix.** Replace the third bullet of S7.6 with: "- `bits` starts at `0.0`. For each predicted symbol, left to right, `bits += -math.log2(p)`, where `p` is the float form of `P` (S7.2). The exact form is never used for H. `terms` is the number of predicted symbols. `bits_per_word = bits / terms`."

### SP2 (unclear) BUILD_SPEC.md : S15.1 (lines 831-833)

**Problem.** S15.1 gives the record's line as the json.dumps text 'plus "\n"' but not the bytes written. On the pinned platform (win32) a text-mode append turns "\n" into CRLF. PREREG C4.11 compares a recomputed record with 'the same line of ledger.jsonl byte for byte', and C6 hashes the file. The vendored log pins `newline="\n"`; the ledger has no such rule.

**Evidence.** Run on this machine with the pinned interpreter: `open(p, 'a', encoding='utf-8').write(rec + '\n')` wrote b'{"format":"parta-reply-v1"}\r\n'; a binary append wrote b'...}\n'.

**Fix.** - **S15.1** Every reply has one record: one JSON object. `append_record` opens `ledger.jsonl` in the run folder for binary append and writes `json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"`: UTF-8, one LF, never CRLF. The file is append-only. `[P §3.9]`

### SP3 (misleading) BUILD_SPEC.md : S17.6 tag, S17.9 step 2, S23.1 / S23.2

**Problem.** Proposal 3.10 rule 1 reads 'subsample the larger set to the smaller, repeat with several seeds, report the mean'. S17.6 is tagged `[P §3.10 rule 1; L T5]` but makes one subsample. S17.9 uses one equalising per statistic and S17.10 one per permutation. The mean over subsample seeds survives only in the read-out S17.11. The change is in neither S23.1 nor S23.2, and S23.3 says such a difference is an error in this file. It is the only unmarked change to an in-scope proposal rule that I found.

**Evidence.** Proposal lines 615-617. BUILD_SPEC S17.9 step 2 ('Equalise the two sets (S17.6) with the stream. Train one model on each.'). A search of design/*.md and BUILD_SPEC.md for 'several seeds', 'subsample seed' and 'repeat with' finds only the seed-against-pool read-out (planner line 418, critic line 90, S17.11, S22 row E2). T5 as restated covers only 'equalise skips and continues' and block bpc.

**Fix.** Change the S17.6 tag to `[P §3.10 rule 1, first half; L T5]`. Add after S17.9 step 2: "*One subsample per fit is a choice of this file. The proposal's rule 1 says "repeat with several seeds, report the mean". Here the subsample is drawn once for the observed statistic and once more, with its own stream, in every permutation (S17.10). The mean over several subsample seeds is taken only in the read-out of S17.11.* `[D 19]`" Add to S23.2: "| D 19 | The block statistic uses one subsample per fit; the mean over subsample seeds is kept only for the read-out | S17.9, S17.11 | The planner's C9 is written with one equalising per fit. The proposal's rule 1 asks for several seeds and the mean. |"

### SP4 (wrong) BUILD_SPEC.md : S17.10, sentence 'Shuffling within the train set ... so every `T_r` is defined whenever `T_obs` is' (lines 981-982); S17.9 last paragraph

**Problem.** The claim is false in two cases, and S17.9 then says the function 'must raise', so a permutation test can die part-way. (a) S17.9 step 3 leaves out a test block with no character, so equal group sizes do not keep both test groups non-empty. (b) `equalise` can take no line at all, leaving a training set with no character; S17.9 does not say whether that is tested before or after equalising. Neither case can occur on the registered pool data (every line there has a word), but the spec states it as a general fact and gives no rule.

**Evidence.** (a) Test blocks A (V), B (H), C (H, no normalised character): the observed statistic is defined; 1 of the 3 label assignments gives C the V label and leaves the V group empty. (b) S17.6 built from the text: A = [`ab`] (2 chars), B = [`abcdef`, `ghijkl`] gives kept B = [], info {larger: b, target: 2, taken: 0, gap: 2, not_taken_min: 6}, so the heard model is trained on 0 characters.

**Fix.** Replace the sentence with: "Shuffling within the train set and within the test set keeps both group sizes. `permutation_test` must raise `ValueError` before step 1 if any train block or any test block has no normalised character. With that check both test groups are non-empty in every permutation. One case can still be undefined: equalising takes no line when every line of the larger set has more characters than the smaller set's total. Then `block_statistic` raises (S17.9) and `permutation_test` lets the error through; it never skips a permutation." In S17.9 change "If a training set has no character" to "If a training set has no character after equalising".

### SP5 (undefined) BUILD_SPEC.md : S10.15 and S12.10

**Problem.** Neither function has a rule for a path the walk cannot take. `exact_prob` meets a step where `G` is undefined (a word in no seed line) or where the symbol is not a candidate. S10.8 says an undefined step 'must raise WalkInvariantError', which a builder may copy into `exact_prob`; the checks call it on arbitrary strings. `ledger_for_path` has no stated behaviour for the same inputs.

**Evidence.** On the S21 corpus `G(fwd, (love, zebra))` is None. My `ledger_for_path` built from S12.10 raised KeyError on `i love zebra`, and on `i love my name` at tau 0 (step weight 0). I had to choose 'return 0' for `exact_prob` to reproduce the S21.5 zeros at tau 0.

**Fix.** Add to S10.15: "- A step whose symbol is not among the candidates of `G` has probability 0. So has a step at which `G` is undefined (for example after a word that is in no seed line). The function returns 0 for such a path, or adds 0 for that seed position. It never raises `WalkInvariantError`." Add to S12.10: "If `words` holds a step the walk cannot take (the symbol is not a candidate of `G` at its context, or `G` is undefined), the function must raise `ValueError`."

### SP6 (undefined) BUILD_SPEC.md : S19.5 and S16.6 (with S3.2 `provenance`, S20.2 `intake_corpus`)

**Problem.** S3.2 says a corpus line carries provenance `{source, sha256, row}` '(S19.2)', but S19.2 covers only the 349-line seed. S19.5 gives session and turn for pool lines and no provenance, and PREREG.md has no occurrence of the word 'provenance'. The bytes of the Q corpus log depend on the builder's guess (row in the sample file, or u, or {}). S20.2 also leaves the shape of `items` in `intake_corpus(log, replayer, items)` unstated.

**Evidence.** BUILD_SPEC lines 162, 1026-1029, 1060-1062, 1136. A search of PREREG.md for 'provenance' (any case) returns nothing.

**Fix.** Append to S19.5: "Provenance is `{"source": the sample file's path relative to the folder, "sha256": that file's hash, "row": the zero-based number of the line in the sample file}`." Append to S16.6: "`items` is a list of `(text, class, session, turn, provenance)` in the order to be logged."

### SP7 (unclear) PREREG.md : C10.5 item 1 (lines 1086-1091), against BUILD_SPEC S20.3

**Problem.** Cross-file. C10.5 parses every .py under `parta/` and requires every import to be 'of a module under `parta`' or of a listed standard-library module. The vendored `letter_prior.py` is a byte copy that S20.3 forbids editing, and it imports the top-level name `alphabet`, which is neither. Read by name, C10.5 fails on a correct build; read by file location it passes. The check's builder must guess.

**Evidence.** mercy_model_v5/experiments/identity_prior_20261101/letter_prior.py (sha256 03822730..., the S20.3 value) line 23: `from alphabet import SIZE, SYMBOLS, normalize`. PREREG has no exemption for `parta/vendor/` in C10.5. The other vendored imports are all on the list (json, math, os, collections.abc, dataclasses, pathlib, types, typing, enum, and the relative `.contracts`).

**Fix.** In C10.5 item 1, after the module list, add: "The one exception is `from alphabet import …` in `parta/vendor/identity_prior/letter_prior.py`: that file is a byte copy that may not be edited (S20.3), and `alphabet` there is the vendored file beside it;"

### SP8 (wrong) BUILD_SPEC.md : S1.2 (lines 53-55) against S15.2

**Problem.** S1.2 says the three fixed settings, own-line learning off among them, 'are recorded in every reply record'. S15.2 lists 'exactly these fields' and has `beta` and `K` but no field for own-line learning. PREREG C4.9 checks records against S15.2.

**Evidence.** S15.2 field list (lines 836-860): format, reply_id, answers, status, words, text, seed_mode, seed, tau, beta, K, maxlen, rng, cut, rows, footprint, depth1_total, X, whole_line, H, surface, tables_sha256, events_before.

**Fix.** - **S1.2** Fixed settings of the core: borrowing dial `beta = 0`; own-line learning off; one walk per turn (`K = 1`). `beta` and `K` are recorded in every reply record (S15.2). Own-line learning has no switch and no record field: no package function counts a `self` line (S5.1). None of the three can be changed through any package function. `[P §3.8, §3.11]`

### SP9 (undefined) BUILD_SPEC.md : S13.2 ('The function accepts any source set') against S13.9 property 8

**Problem.** A source set may be 'any set of lines'. If one line has no word (its sequence is START, END), the pass gives X = 0 for no word with both ends closed, where property 8 says X = 1. Property 4 still holds, so the two properties disagree on that input. The tables never hold such a line (S5.6), but `SourceIndex(lines, classes)` is a public constructor.

**Evidence.** S13.5 built from the text: SourceIndex({L0: (), L1: (a,)}) with no word and both ends closed returns X = 0 (one run `START END` held by L0).

**Fix.** Add to S13.2: "A source line must have at least one word. `SourceIndex` must raise `ValueError` for a line with none."

### SP10 (undefined) BUILD_SPEC.md : S7.9 (with S20.2 `H(tab, words, cut_fwd, cut_bwd)`)

**Problem.** S7.9 covers replies only. The public `H` called with no word and both ends cut has no predicted symbol, so `bits / terms` divides by zero. No rule says what happens.

**Evidence.** My build of S7.6: H(tab, [], cut_fwd=True, cut_bwd=True) raises ZeroDivisionError.

**Fix.** Add to S7.9: "A direct call of `H` with no word and both ends cut has no predicted symbol and must raise `ValueError`."

### SP11 (unclear) BUILD_SPEC.md : S17.6 (lines 942-951)

**Problem.** Three things had to be guessed to build `equalise`, apart from the already-reported shape of `info`. (1) The order of the returned subsampled set: seeded order or given order. (2) With equal totals: whether a draw is consumed and what `taken`, `gap` and `not_taken_min` are. (3) Which of voice and heard is `a` in S17.9. PREREG C9.6 compares the returned sets and `info`.

**Evidence.** S17.6 says 'The function returns the two kept sets' and 'If the totals are equal, both sets are kept whole', nothing more. S17.9 step 2 says only 'Equalise the two sets'.

**Fix.** Add to S17.6: "The subsampled set is returned in the order its lines were taken (the seeded order); the other set in its given order. If the totals are equal no draw is consumed, `larger` is null, `taken` equals `target`, `gap` is 0 and `not_taken_min` is null. In S17.9 `items_a` is the voice set and `items_b` the heard set."

### SP12 (minor) BUILD_SPEC.md : S11.1, last sentence (lines 634-635)

**Problem.** 'so it cannot collide with a walk's' holds only under one run seed. The key string is a plain join with `|`, and the prereg builds run seeds that hold `|` (`BASE + "|W|..."`, `BASE + "|C5|" + str(j)`) and labels that hold `|`. The prereg's streams are kept apart only by letter case (`C5` against `c5`), which nothing states.

**Evidence.** Computed: Stream.for_walk('x|voice', 3, 0) and Stream.labelled('x', 'voice|3|0') have the same key. No collision exists among the labels PREREG P4.3 to C9 actually use.

**Fix.** Replace the sentence with: "Any other use (S17) takes a label that starts with a letter, so under one run seed it cannot collide with a walk's. The key string is a plain join, so two different run seeds that hold `|` can meet (`for_walk("x|voice", 3)` and `labelled("x", "voice|3|0")` have the same key). Callers must choose run seeds and labels so that `run_seed + "|" + label` is never the same string for two uses."

### SP13 (minor) BUILD_SPEC.md : S23.1 table (lines 1411-1437)

**Problem.** S23.1 is headed as the list of the lead's rulings 'not in the proposal, or different from it', but it leaves out four rules tagged `[L ...]` in the text that the proposal does not contain: the voice vocabulary (S5.14, N17), bits per normalised character (S17.2, N15), the surface and rebuild properties that replace the 6.1 Surface row (S4.4, S14.7, N14), and the class of the 349-line seed (S19.2, N7). A reader using S23.1 to see what is not the proposal's will miss them.

**Evidence.** Ids in the S23.1 Id column: N3-N12, N16, R3, R4, R8b, R8d, R8g, E1, E2, T2, T5, T7, T8, T9, T13, T16, T17. N14, N15 and N17 are absent, and N7 is listed for S19.4 only.

**Fix.** Add four rows to S23.1: "| Voice vocabulary is the words of the `seed` forward table, `END` left out | S5.14 | N17 |", "| Bits per character are per normalised character (28 symbols) | S17.2 | N15 |", "| Lossless rebuild property; a surface property at `beta = 0` in place of the 6.1 Surface row | S4.4, S14.7 | N14 |", "| Every line of the 349-line seed is class `seed` | S19.2 | N7 |"
