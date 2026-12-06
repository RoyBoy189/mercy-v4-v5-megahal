# 2026-11-20: Roy's decisions, the go, the findings X0 to X9 and the pre-freeze check (Y0 to Y8)

This file is a record. The rulings of the lead on each round are in the workflow scripts under `raw/` (`part-a-prereg-*.js`) and are restated in `PREREG.md` (header list of changes, P12, P14).

## 1. The edit that recorded Roy's decisions on the nine points: the editor's report

EDIT DONE. Only PREREG.md changed. The go is still pending and nothing in the file says otherwise.

## Files

| File | sha256 | Bytes | Changed |
|---|---|---|---|
| `c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/PREREG.md` | `bcfc0efcc42474af9785e3f293218e73b9a0f461900b6b6295d7cf34d008563c` | 161,509 (2,211 lines, LF only, no BOM) | yes (was `657214f3…70a2e`, 140,749 bytes, 1,925 lines) |
| BUILD_SPEC.md | `0036800165ee60dc829ef585b9e150f535239529ce1d92c4eca86b696c256f65` | 115,255 | no |
| FIXTURES.json | `c112f9c31c537c680730cbd8c4b3e2ad24b00da29c3b95efee074feed66227c4` | 603,967 | no |
| freeze.py, pytest.ini, scripts/* | unchanged hashes | | no |

BUILD_SPEC.md needed no edit: it never names C9.3, C9.4 or C9.5 as a pass rule and never states the statistical-FAIL rule. Its only mentions are "check 9f" (S17.7, still a check) and `[L approved plan §5 C9]` (S17.9). So `S21_COPIED_FROM` is untouched and FIXTURES.json was not rebuilt. FIXTURES.json, freeze.py, pytest.ini and the four scripts hold no string about the statistical parts.

## How the old ids are kept

One way throughout: a part that stopped being a pass rule moved to P6 under a new id, and the old id stays under C9 as a one-line pointer. No clause was renumbered.

- **C9.4** is now a pointer to **P6.12**; **C9.5** is a pointer to **P6.13**.
- **C9.3** keeps its id as a check for f = 1 only. Its weaker cases and the ordering are **P6.11**.
- **P6.7** (f = 1/10) keeps its id and is now a calibration read-out with `NO_RANGE`.
- New ids: P6.11, P6.12, P6.13, P6.14, P9.6, P14.1 to P14.3, P11.2 item 11, DP 15.

## Changes, clause by clause

- **Header, "Changes between this draft and the freeze".** "None yet." is replaced by an entry dated 2026-11-20 with nine numbered items. Item 9 records the departure from `design/APPROVED_PLAN_20261119.md` and from the planner's 9c; those files are not edited. Lines 1 to 16 are byte-identical to the draft.
- **P0.2.** Two tags defined: `[R 20261120 D-x]` (Roy's decision as the lead reads it; D-A, D-C, D-D) and `[L D-B]` (the lead's amendment, "the lead's, not Roy's"). The DP sentence now says DP 1 to DP 14 were confirmed on 11-19 and DP 15 was made on 11-20.
- **P0.4.** Defines "calibration read-out" and the three words; says they are not check verdicts.
- **P4.9.2.** The result file also records the calibration read-outs with their words.
- **P5 opening.** A pointer id (C9.4, C9.5) is not a part.
- **C9.**
  - New paragraph "What is a pass rule here and what is not": the parts are C9.1, C9.2, C9.3, C9.6, C9.7.
  - C9.1 and C9.2 are unchanged.
  - C9.3 is f = 1/1 only: blocks `ORD[0:240]`, B = 199, label `"voice|C9c|1/1"`, `T_obs > 0` and `p <= 0.01`.
  - C9.6 has the same 7,800 fits, re-cited as 200 + 200 + 400 + 1,000 + 6,000.
  - C9.7 is rewritten as four exact parts (see below).
  - The "A-priori false-fail rates" block is replaced by "The one statistical part": no rate was computed for C9.3, and a FAIL with no located defect stands.
  - "What a pass of each part shows" is rewritten.
  - New paragraph "The port's layers": of layer 4 only the strongest planted case has a pass rule; the same-corpus split and layer 7 have none.
  - The note that the same-corpus split passes for almost any statistic moved to P6.12.
- **P6.** The opening names the calibration read-outs.
  - P6.7: same inputs, `NO_RANGE`.
  - P6.11: f = 1/2 and 1/4, labels `"voice|C9c|1/2"` and `"voice|C9c|1/4"`, B = 199. Expected: `T_obs > 0` and `p <= 0.01` for each, and the ordering holds. Three words. No a-priori probability was computed, and it says so.
  - P6.12: `ORD[240:480]`, B = 999, `"voice|C9d"`. Expected `p > 0.01`, about 99.0%.
  - P6.13: 60 sets, B = 99, `"voice|C9e|"+str(d)`. Expected #(p ≤ 0.10) ≤ 12 and 18 ≤ #(p ≤ 0.50) ≤ 42. Two words, about 99.3% together.
  - P6.14: how the words are worked out and reported. An `OUTSIDE_RANGE` goes in the report's summary beside the overall verdict and comes to Roy.
- **P7.5.** The first paragraph now covers C9.3 only: FAIL stands, no rate computed, no re-run, goes to Roy. A second paragraph says a read-out outside its range is not a failure.
- **P9.1** lists the parts of C9. **P9.2** covers C9.3 only. **P9.6** (new) says the words do not enter P9.1 or P9.3.
- **P11.2.** Item 7 gains the scope of the `input_word` approval; decision 6 stays open. Item 11 (new) says a PASS does not establish null calibration or detection of weaker planted differences.
- **P11.4.** The scratch results are re-cited under the new ids, and a bullet names this edit's scratch folder.
- **P11.5.** The estimate is unchanged, plus about 2 minutes for the fits added to C9.7.
- **P12.1.** New intro sentence, DP 9 row extended, DP 15 row added. **P12.3 was not changed**: no G row states the statistical-FAIL rule.
- **P14.** Rewritten as a record.
  - Opening: settled 2026-11-20 before the go; "It is not the go".
  - P14.1: both messages verbatim, each as one blockquote line.
  - P14.2: the lead's reading D-A to D-D, the sentence that a wrong reading is corrected before the stage-1 freeze, and "Neither message is the go".
  - P14.3: the nine points in order, each with an Outcome line. Points 1, 2, 4, 5, 6, 7, 8 are settled as drafted; 3 is changed as stated in D-A and D-B; 9 is settled as drafted with the scope of D-C.
- **The registered-seed rules** (P4.3, P7.6) are untouched.

## The exact check on the permutation p-value

No part did it fully. The draft's C9.7 repeated the 199 permutations at f = 1/4 and compared `T_obs` and `count_ge`. It did not recompute `p`, and nothing checked group sizes. I added to C9.7:

1. **Part 1, whole test repeated.** Check code builds every permuted labelling with `shuffle` and S17.10's streams, calls `block_statistic`, counts `|T_r| >= |T_obs|` itself, and requires `T_obs` within 1e-9, the same `count_ge`, and `p == (1 + count) / (1 + B)` exactly. Inputs:
   - the planted case f = 1/4 (`ORD[0:240]`, B = 199, `"voice|C9c|1/4"`), which the draft named;
   - the null data sets d = 0 to 4 (`ORD[60d : 60d+60]`, B = 99, `"voice|C9e|0"` to `"voice|C9e|4"`). This is new, as DP 15.
2. **Part 2, the formula.** On all 65 permutation tests: returned `B` equals given `B`, `count_ge` is an integer in 0..B, and `p == (1 + count_ge) / (1 + B)` exactly.
3. **Part 3, group sizes.** On all 7,735 permuted labellings (4 × 199 + 999 + 60 × 99): train and test ids unchanged, one label per block, and V/H counts equal to the given ones (80, 80, 40, 40 or 20, 20, 10, 10).
4. **Part 4** is the draft's second sentence, on the same 64 tests.

## Checks made

1. **Citations** (`cite_check.py`, `cite_check2.py`): none dangle.
   - P ids: 141 cited in PREREG.md, 141 found. The P ids cited by BUILD_SPEC.md (2), freeze.py (9), pytest.ini (1) and build_pool_sample.py (2) are all found.
   - C ids: 112 cited, 111 found. The one "missing" is `C3b`, which P4.4.1 itself says is a generator name and not a clause id.
   - S ids: 146 cited, 146 found in BUILD_SPEC.md.
   - FX 17/17, DP 15/15, G 10/10, F rules 8/8.
   - Fixture items: 35/35 written `group.item`, 25/25 C8 row items, 11/11 surface cases, 14/14 groups, 3/3 meta keys.
   - Grep of all stage-1 files for C9.4, C9.5, 9d, 9e, same-corpus, null calibration, statistical, false-fail: every remaining hit is a pointer, a read-out, or a record of what the draft said (header item 1, P14.2, P14.3 point 3, Roy's message).
2. **Probabilities** (`probs.py`, exact fractions on the pinned interpreter).
   - Same-corpus split: with B = 999, p takes 1/1000 … 1; exactly 10 of the 1,000 values fail `p > 0.01`, so 1.0% outside and 99.0% within.
   - Null calibration: 10 of 100 values are ≤ 0.10 and 50 are ≤ 0.50. Binomial(60, 0.1) gives P(≥ 13) = 0.005681; Binomial(60, 0.5) gives P(≤ 17 or ≥ 43) = 0.001066. The union bound is 0.006747; the exact joint (trinomial 0.10 / 0.40 / 0.50, 60 independent p-values) is 0.006704 outside, so 99.33% within.
   - The float comparisons agree with whole-number conditions for every possible count: `count_ge <= 1`, `>= 10`, `<= 9`, `<= 49`. P6.14 states these.
3. **`freeze.py check`**: "stage 1: not frozen", "stage 2: not frozen", `PREREG.md holds the placeholder "GO: PENDING" on line(s) 15`, exit 3. It wrote no file.
4. **GO line**: line 15 is byte-exact and is the only line containing "GO: PENDING".
5. **Roy's messages**: message 1 (369 bytes, 5 curly apostrophes) and message 2 (37 bytes) each appear exactly once, byte for byte, each as a whole `> ` line. The file had no curly apostrophe before; it now has exactly the 5 of message 1.

## Not settled; for the lead

1. **DP 15 is my choice, not confirmed.** I added the five null data sets to C9.7 part 1 because the scratch run had `count_ge` = 0 on every planted case, so recomputing p there only ever tests 1/200. It costs 500 more fits, about 2 minutes by the scratch timing (an estimate). P12.1 says it was not among the choices confirmed on 11-19. If it is not wanted, remove the second bullet of C9.7 part 1, the DP 15 row, the P11.5 paragraph, and the mentions in header item 5, P0.2 and the end of P14.
2. **D-B and message 2.** P14.2 says "Message 2 does not mention it" and carries the amendment as the lead's. Whether Roy accepts it is not shown by his words.
3. **`p ==` is exact float equality**, on the ground that `/` on two ints is correctly rounded. A package computing p another way, such as `(1+c) * (1/(1+B))`, would fail it. Loosen to 1e-12 if that is too strict.
4. **Part 3 tests the labellings check code builds.** `permutation_test` returns no labellings (S17.10's result has four keys), so its own are tied to them only where part 1 repeats a whole test (six tests). Closing that gap needs a BUILD_SPEC change, which I did not make. C9's "What a pass shows" says this plainly.
5. **P7.5, second paragraph, has a path I derived.** A code defect found behind an `OUTSIDE_RANGE` needs an amendment (P10.5, P7.2 steps 1 and 4) and a same-seed re-run, and ranges are not changed after a result without Roy's go (P7.3). It follows from existing rules but the wording is new.
6. **P6.13 now also reports the 60 per-set values** (`T_obs`, `count_ge`, `p`), not only the two counts. Nothing is lost; slightly more is reported.
7. **The design files still say the old thing.** `design/APPROVED_PLAN_20261119.md` (C9 row; "A chance failure stands") and `design/DESIGN_PLANNER.md` (9c to 9e) were not edited, as instructed. Header item 9 records the departure.
8. **The header "Date" row still says 2026-11-19.** I left it.

Scratch files are in `C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_roy_decisions_editor/`:
- `PREREG_before.md`
- `PREREG_after.md` — one small edit older than the final file (the P11.4 scratch bullet); the hash above is of the file in the folder.
- `p14_new.md`
- `splice_p14.py`
- `probs.py`
- `cite_check.py`
- `cite_check2.py`
- `cite_check_out.txt`
- `verbatim_check.py`

## 2. The verifier's verdict on that edit, and its findings X0 to X9

PASS WITH MINOR DEFECTS. None blocks the edit; ten should be fixed or ruled on before the stage-1 freeze. Only PREREG.md changed, the go is still pending, and Roy's decisions are carried out as the lead reads them.

What I checked, in the order asked:

1. **Roy's words.** Both messages are in PREREG.md byte for byte (message 1 is 369 bytes with 5 curly apostrophes, message 2 is 37 bytes). Each appears once, as a whole "> " line (lines 2101 and 2108) under "P14.1 Roy's words (2026-11-20, verbatim)". These are the only blockquote lines in the file. The only other phrase given as Roy's is the question "do you agree with this:", which the brief supplies. P14.2 is labelled as the lead's reading, D-B as the lead's amendment ("Message 2 does not mention it"), and the sentence about correcting a wrong reading before the stage-1 freeze is there in bold.

2. **The go.** Line 15 is byte-exact and is the only line holding "GO: PENDING". Nothing says the go was given; the header, P14 opening, P14.2 and point 6 each say it has not been. `freeze.py check` printed "stage 1: not frozen", "stage 2: not frozen" and the placeholder on line 15, exit 3, and wrote nothing.

3. **Read-outs everywhere.** C9.4 and C9.5 are one-line pointers to P6.12 and P6.13. C9.3 is a pass rule for f = 1/1 only; f = 1/2, 1/4 and the ordering are P6.11; f = 1/10 is P6.7 with NO_RANGE.
   - No stale false-fail-rate sentence and no dependence of the verdict on a read-out remains in PREREG.md (P5 opening, P7.5, P9.1, P9.2, P9.6, P11.2 item 11 agree). One stale pointer is defect 8.
   - BUILD_SPEC.md, FIXTURES.json, freeze.py, pytest.ini and the four scripts contain nothing about these parts beyond "check 9f" and a plan tag.
   - Inputs, sizes, B, labels and statistics match the draft, checked against the diff of the pre-edit copy.
   - Probabilities recomputed with exact fractions: same-corpus split 10 of 1,000 values outside, so 99.0% within; null calibration 0.005681 and 0.001066, union 0.006747, exact joint 0.006704, so 99.33% within. The whole-number forms in P6.14 hold for every possible count.

4. **Exact parts.** C9.1, C9.2, C9.6 and C9.7 stay pass rules. C9.7 parts 1 and 2 recompute p = (1 + count) / (1 + B) with exact inputs. The counts are right: 65 tests, 7,735 labellings, 7,800 fits, 64 tests in part 4.
   - Part 2 can fail with wrong code (wrong formula, wrong B, count out of range).
   - Part 1 can fail with wrong code (wrong count rule, labelling or streams) through the count on the five null sets; on the planted case the count is expected to be 0 and shows little.
   - Part 3 cannot fail from a defect in `permutation_test`: it tests labellings that check code builds with the package's `shuffle`. This is defect 1.

5. **C9.3 at f = 1.** It remains a check (T_obs > 0 and p <= 0.01, B = 199, label "voice|C9c|1/1"). The statement that no a-priori rate was computed, and the rule that an unexplained FAIL stands and comes to Roy, are in C9, P7.5, P9.2 and D-B.

6. **Citations.** My own script found 141 of 141 P ids, 146 of 146 S ids, and all C ids except "C3b", which P4.4.1 says is a generator name. All ranges expand to defined ids, all sub-items (steps, parts, items, notes) exist, 35 of 35 fixture items exist, and C9.3, C9.4 and C9.5 resolve. P ids cited by the other stage-1 files all exist.

7. **P14 and the changes paragraph.** P14 has nine numbered points, each with an Outcome line. The "Changes between this draft and the freeze" paragraph has a 2026-11-20 entry with nine items; its clause list matches the diff hunk for hunk.

8. **BUILD_SPEC.md and the fixtures rebuild.** BUILD_SPEC.md is unchanged and equals the pin in fixtures_build.py. The rebuild to my scratch folder is byte-equal to FIXTURES.json: 4016 cross-checks passed, 0 failed, S21 comparison all agree.

9. **Nothing from step 0c or later.** The folder holds only BUILD_SPEC.md, FIXTURES.json, PREREG.md, freeze.py, pytest.ini, scripts/ (four files), design/ and oracles/. Every file under design/ and oracles/ matches its manifest and none is unlisted.

10. **Plain sense.** P14 reads clearly cold. The C9 section is clear on what is a pass rule, but does not say in place what a value outside its range means (defect 10).

Other findings:
- The other eight stage-1 files are byte-identical to the lead's scratch copy of 2026-11-19 20:52. The editor's "before" copy differs from that copy in one line only, the P3.5 corpus manifest row, and it matches the manifest the lead built there.
- The exact float equality in C9.7 part 2 is sound. It is what makes P6.14's whole-number forms hold.

For the lead to rule on (not counted as defects): the new procedure in P7.5's second paragraph for a code defect found behind an OUTSIDE_RANGE is derived from P10.5, P7.2 and P7.3 but is new wording and carries Roy's tag.

Scratch folder: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_roy_decisions_verifier/

### X0 (misleading) PREREG.md : C9.7 part 3 (lines 1486-1491); header item 5 (lines 38-41); P12.1 DP 15 row, last sentence; 'True by construction' under C9 (line 1531)

**Problem.** Part 3 is titled 'Every permuted labelling keeps the group sizes', and the header says 'every permuted labelling must keep the group sizes'. But the labellings tested are the ones check code builds itself with the package's `shuffle`. `permutation_test` returns no labellings (S17.10), so part 3 cannot fail from a defect in `permutation_test`. It can fail only if `shuffle` is not a permutation or check code is wrong. The package's own labellings are tied only through the count in part 1, on five null sets. The paragraph 'What a pass of each part shows' admits this, but the title, the header and the DP 15 row do not.

**Evidence.** S17.10 result is {"T_obs", "B", "count_ge", "p"}. Scratch run tie_sim.py (stand-alone copy of S17.6 to S17.10 with the vendored letter model from the lead's scratch copy, development seed): the tiny case below gives T_obs = 14.0509, every T_r equal to T_obs or -T_obs exactly, count_ge = 99 of 99, p = 1.0. A count with `>` gives 0, a count without the absolute value gives 51, and a joint shuffle over all four blocks breaks a group in 35 of 99 permutations (block_statistic must then raise).

**Fix.** The lead chooses one.

Option A (adds an exact check on the package's own labellings; no BUILD_SPEC change; a new drafter's choice the lead must confirm). In C9.7 change "All four parts are exact." to "All five parts are exact." and add after part 4:

  5. **A case where every permutation ties.** `[DP 16]` The call
     `permutation_test(blocks, labels, train_ids, test_ids, 99, BASE, "voice|C9g|tie")` with
     `blocks = {"t0": [("t0:0", "aaaa")], "t1": [("t1:0", "bbbb")], "t2": [("t2:0", "aaaa")], "t3": [("t3:0", "bbbb")]}`,
     `labels = {"t0": "V", "t1": "H", "t2": "V", "t3": "H"}`, `train_ids = {"t0", "t1"}` and
     `test_ids = {"t2", "t3"}` must return `T_obs != 0`, `count_ge == 99` and `p == 1.0`.
     Both training sets have 4 characters, so equalising keeps both whole and draws
     nothing (S17.6). A labelling that keeps the group sizes keeps or swaps the two models
     and keeps or swaps the two test blocks, so every `T_r` is `T_obs` or `-T_obs` exactly.
     This part tests the labellings `permutation_test` itself makes. A labelling that puts
     both train blocks or both test blocks under one label makes `block_statistic` raise
     (S17.9). A count made with `>` gives 0. A count without the absolute value gives
     fewer than 99 unless no permutation changes the sign.

Also add a DP 16 row to P12.1 ("The tie case of C9.7 part 5. Made on 2026-11-20. | C9.7 part 5 | Part 3 tests only the labellings check code builds; this case tests the ones `permutation_test` makes, and its `>=`."), and name part 5 and DP 16 in header item 5, P0.2 and the last paragraph of P14.

Option B (no new check; say what part 3 is). Header item 5: replace "every permuted labelling must keep the group sizes" with "the permuted labellings that check code builds with the package's `shuffle` must keep the group sizes". Part 3 title: replace with "**The permuted labellings check code builds keep the group sizes.**". Under C9 replace "**True by construction.** None." with "**True by construction.** None. C9.7 part 3 is close to it: it can fail only if `shuffle` is not a permutation or check code is wrong. It is not evidence about the labellings `permutation_test` makes. Part 1 ties those to it, on six tests." DP 15 row: replace "group sizes in every permuted labelling" with "group sizes in every permuted labelling check code builds".

### X1 (unclear) PREREG.md : P14 opening (lines 2093-2095) and P14.2 D-B (lines 2121-2122)

**Problem.** The opening says Roy settled the nine points. Point 3 is settled partly by the lead's amendment D-B, which message 2 does not mention. The sentence about a wrong reading covers readings of Roy's words; D-B is not a reading, so the record does not say what holds if Roy does not want it.

**Evidence.** P14.2: "Message 2 does not mention it." P14.3 point 3: "Outcome: changed as stated in D-A and D-B."

**Fix.** In D-B, after "Message 2 does not mention it." add: "Roy has not said yes or no to it in words. It is carried out in this file as the lead's amendment. It stands unless Roy says otherwise before the stage-1 freeze; if he does, C9.3 and P6.11 are corrected before the freeze."

In the P14 opening replace "He settled them on 2026-11-20, before giving the go." with "They were settled on 2026-11-20, before any go: by Roy's two messages as the lead reads them (P14.2) and, for part of point 3, by the lead's amendment D-B."

### X2 (unclear) PREREG.md : P12.1 intro, last sentence (line 2013); P0.2 [DP n] line (lines 86-87); P14 last paragraph (lines 2210-2211)

**Problem.** DP 15 is the editor's own choice and the lead has not confirmed it. "It is checked with that edit, before the stage-1 freeze." does not say who confirmed it or when. A frozen file should not carry an unconfirmed drafter's choice.

**Evidence.** P12.1: "DP 15 was made on 2026-11-20 ... It was not among the choices confirmed on 2026-11-19. It is checked with that edit, before the stage-1 freeze."

**Fix.** If the lead confirms DP 15: replace "It is checked with that edit, before the stage-1 freeze." with "The lead confirmed it on 2026-11-20."; in P0.2 replace "DP 15 was made on 2026-11-20 (P12.1)." with "DP 15 was made and confirmed on 2026-11-20 (P12.1)."; in P14's last paragraph replace "DP 15 was made on 2026-11-20 with the edit for the decisions above (P12.1)." with "DP 15 was made on 2026-11-20 with the edit for the decisions above and confirmed by the lead that day (P12.1)."

If the lead does not confirm it: remove the second bullet of C9.7 part 1 (and change "six" to "one" there), the DP 15 row, the second paragraph of P11.5, the note in P14.3 point 8, and the DP 15 mentions in header item 5, P0.2, P12.1 and P14.

### X3 (undefined) PREREG.md : P6, paragraph "Calibration read-outs of the voice measure" (lines 1681-1686); C9 paragraph "What is a pass rule here and what is not"

**Problem.** The read-outs are computed inside C9, and P5 says an exception raised inside a check makes it FAIL. The file also says a read-out's value does not enter the verdict of C9. It does not say which holds when a fit of a read-out raises. S17.10 names one case where correct code raises (equalising takes no line).

**Evidence.** P5 opening: "An exception raised inside a check makes that check FAIL". P6: "Their values and words do not enter the verdict of C9." S17.10: "`block_statistic` raises (S17.9) and `permutation_test` lets the error through".

**Fix.** Add at the end of the paragraph "Calibration read-outs of the voice measure": "A word is about a value. If a fit of a read-out raises an exception, there is no value: that is an exception inside C9, and C9 FAILs as P5 says. It is not a chance failure and P7.2 applies."

### X4 (wrong) PREREG.md : P12.1, DP 15 row, 'Why' column

**Problem.** The row says no permutation reached the statistic of any planted case in the scratch run. At f = 1/10 the scratch run gave p = 0.215, so 42 of 199 permutations reached it. The statement is true only for f = 1/1, 1/2 and 1/4.

**Evidence.** P11.4: "10.70, 2.48, 1.16 with `p` = 0.005 each, and 0.054 with `p` = 0.215 at `f` = 1/10". (1 + 42) / 200 = 0.215.

**Fix.** Replace "In the scratch run of P11.4 no permutation reached the statistic of any planted case, so on the planted case alone the count compared is 0." with "In the scratch run of P11.4 no permutation reached the statistic at `f` = 1/1, 1/2 or 1/4 (at `f` = 1/10, 42 of 199 did), so on the case the draft named, `f` = 1/4, the count compared is 0."

### X5 (misleading) PREREG.md : P0.4, second paragraph (lines 100-104); P11.2 item 11 (lines 1932-1933)

**Problem.** P0.4 defines a calibration read-out as one "whose expected range is stated in this file" and lists P6.7, which has none. It also says "one word", while P6.11 carries three and P6.13 two. P11.2 item 11 says "calibration read-outs with expected ranges (P6.7, P6.11 to P6.13)".

**Evidence.** P6.7: "no expected range is stated, and the word is `NO_RANGE`". P6.11: "Three words are given". P6.13: "Two words are given".

**Fix.** P0.4, replace the first two sentences of the paragraph with: "A **calibration read-out** is one of the read-outs of the voice measure P6.7 and P6.11 to P6.13. For P6.11 to P6.13 the expected ranges are stated in this file before the run; P6.7 has none. Each is reported with its values and one word for each stated range, `WITHIN_RANGE` or `OUTSIDE_RANGE`; P6.7 carries `NO_RANGE` (P6.14)."

P11.2 item 11, replace "They are calibration read-outs with expected ranges (P6.7, P6.11 to P6.13)" with "They are calibration read-outs (P6.11 to P6.13 with expected ranges, P6.7 with none)".

### X6 (unclear) PREREG.md : P6.7 (lines 1663-1666)

**Problem.** P6.7 says "blocks, labels and rotation as in C9.3". C9.3 now says every line is rotated (f = 1/1), so "rotation as in C9.3" reads as every line, which is not f = 1/10.

**Evidence.** C9.3: "In every `H` block (train and test) every line is rotated: the share is `f` = 1/1."

**Fix.** Replace the first sentence of P6.7 with: "(calibration read-out, no range) The planted difference at `f = 1/10`: blocks `ORD[0:240]`; in every `H` block (train and test) the share `f` = 1/10 of the lines is rotated, by the rule at the head of C9; `B = 199` and label `"voice|C9c|1/10"`."

### X7 (minor) PREREG.md : P12.3, G1 row (line 2069)

**Problem.** The G1 row says finding PF14 is accepted as written, in the clause it names. PF14's fix wrote the FAIL wording and rates for C9.4 and C9.5 into P9.2 and P7.5. That wording was removed on 2026-11-20; only its C9.3 wording remains.

**Evidence.** design/REVIEW_0B_PREREG_FIXTURES.md PF14 fix: "A FAIL of C9.4 is written `FAIL (statistical part; a-priori false-fail rate 1.0%)`, of C9.5 ...". P9.2 now names C9.3 only.

**Fix.** In the G1 row, after "each in the clause it names" add: ". Of PF14 only the wording for C9.3 is still in P7.5 and P9.2: its wording for C9.4 and C9.5 went out on 2026-11-20 with D-A (P14.2)".

### X8 (minor) PREREG.md : C9, paragraph "What is a pass rule here and what is not" (lines 1425-1431)

**Problem.** Read cold, the C9 section says the read-outs do not enter the verdict but does not say what a value outside its range means. The reader has to go to P6.14 or P7.5.

**Evidence.** The paragraph ends: "Their values do not enter the verdict of C9."

**Fix.** Add at the end of the paragraph: "A value outside its expected range is reported as `OUTSIDE_RANGE` beside the overall verdict and comes to Roy. It is not a FAIL (P6.14, P7.5)."

### X9 (minor) PREREG.md : Header table, Date row (line 5)

**Problem.** The Date row still says 2026-11-19 only, while the file now carries changes and Roy's words of 2026-11-20.

**Evidence.** Line 5: "| Date | 2026-11-19 |"

**Fix.** Replace with: "| Date | 2026-11-19 (draft); changed 2026-11-20 (see \"Changes between this draft and the freeze\" below) |". Line 15 is not touched.

## 3. The edit that applied X0 to X9 and wrote in the go: the editor's report

## Result

X0 to X9 and the go are applied to `PREREG.md`; the folder is ready for the stage-1 freeze as far as this file goes. `freeze.py check` still reports not frozen (exit 3) and no longer reports the placeholder. No other file in the folder was touched, and nothing was created there.

- **File:** `c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/PREREG.md`
- **sha256:** `c6f4781300dcee4bbf31a51526b19947a55456853ac9ae28f2963ae26a03080c`
- **Size:** 171,457 bytes, 2,349 lines (before: `bcfc0efc…563c`, 161,509 bytes, 2,211 lines)
- **Line 15, exactly:** `GO (Roy, 2026-11-20, verbatim): "ok lets make the design" - confirmed as the go the same day when the lead asked (P14.4).`

## One row per finding

| Id | Status | What and where |
|---|---|---|
| X0 | applied with change | Option A as ruled: C9.7 says "All five parts are exact", part 5 is added word for word with `[DP 16]`, part 3 is retitled, and the DP 16 row is in P12.1. Part 5 and DP 16 are named in header item 5, P0.2, P11.5, the P12.1 intro and the last paragraph of P14.3. My additions are listed below. |
| X1 | applied with change | D-B in P14.2 carries your replacement text. I kept the verifier's two following sentences ("It is carried out… It stands unless Roy says otherwise before the stage-1 freeze…"); see open point 1. The P14 opening is your three sentences plus "This section is the record of both. The GO line in the header quotes the go." Header item 1 had the same "Roy settled its nine open points" wording and is brought into line. |
| X2 | applied | DP 15 confirmed by the lead on 2026-11-20, in P12.1 intro, P0.2 and the last paragraph of P14.3. Each now also names DP 16. |
| X3 | applied | Verifier's three sentences added at the end of the paragraph "Calibration read-outs of the voice measure" before P6.11. |
| X4 | applied with change | DP 15 "Why" sentence replaced as written. In the same row "group sizes in every permuted labelling" became "…every permuted labelling check code builds", the same defect X0 names. |
| X5 | applied | P0.4 calibration paragraph and P11.2 item 11, as written. |
| X6 | applied | First sentence of P6.7, as written. |
| X7 | applied | G1 row of P12.3, as written. |
| X8 | applied | Two sentences added at the end of "What is a pass rule here and what is not" under C9. |
| X9 | applied | Date row as you ruled, including "go given 2026-11-20". |
| P7.5 | applied with change | The second paragraph is split. The first half keeps `[R 20261120 D-A; L D-B]`. The code-defect path is now a third paragraph that says it is the lead's and follows from P10.5, P7.2 and P7.3, tagged `[L; from P10.5, P7.2, P7.3]`. I added a one-bullet definition of `[L; from …]` to P0.2 so the tag is defined. |
| Go | applied | Line 15 as above. New `### P14.4 The go (2026-11-20)` after P14.3: Roy's message as a blockquote line, your question word for word, the three answers, the one Roy chose, and what the go covers and does not. Header gains two dated items (the X corrections; the go). G10 row says the placeholder was replaced on 2026-11-20. P14.1 gains a pointer to message 3. P14.2 now reads "Neither of the two messages of P14.1 was the go… The go came in a third message (P14.4)." P14.3 point 6 outcome now says the go was given. |

My additions under X0, beyond the ruled text:
- **C9.7 intro:** part 5's test is not one of the 65, and its 100 fits are not among the 7,800 of C9.6.
- **"What a pass of each part shows":** part 5 is the part that tests the package's own labellings, and it also tests `>=` and the absolute value. It does not show the labels are shuffled at all; part 1 shows that.
- **"Independent backing" under C9:** one sentence on where part 5's expected values come from.
- **P11.4:** a scratch bullet for this edit with the tie-case numbers.
- **P11.5:** 100 more fits, under one second in scratch.

## Tie-case computation for X0

The claim "every `T_r` is `T_obs` or `-T_obs` exactly" holds, by derivation and by computation.

- **Derivation from S17.6 to S17.10:** Both training sets have 4 characters, so nothing is drawn. Write u = D(t2) and v = D(t3) on the given labels, so `T_obs` = u − v. Swapping the train labels swaps the two models and turns u, v into −u, −v exactly, since a float difference negates exactly. Swapping the test labels turns the statistic into v − u. Each group mean is over one block. So every size-keeping labelling gives u − v or −(u − v) exactly, with no need for letter symmetry in the model.
- **Script:** `tie_case.py` is my own stand-alone copy of S11.1 to S11.3, S11.10 and S17.4 to S17.10. It reads `letter_prior.py` and `alphabet.py` from their original location and checks their sha256 against P3.1 (both match).
- **Result under the development seed:**
  - `T_obs` = 14.050861147567307.
  - 51 of the 99 `T_r` equal `+T_obs` and 48 equal `−T_obs`; none is anything else.
  - No fit raised and no fit drew anything.
  - `count_ge` = 99 and `p` = 1.0.
  - A count with `>` gives 0; a count without the absolute value gives 51.
  - A wrong build that shuffles all four labels together makes `block_statistic` raise in 35 of 99 permutations.
- **Three other seeds:** same `T_obs`, `count_ge` 99, `p` 1.0; the +/− splits were 43/56, 54/45 and 41/58.
- These match the verifier's numbers (14.0509, 51, 35).

## Checks after the edit

- **Phrase search:** "GO: PENDING", "has not been given", "not been given", "is not the go" and "to be quoted" have no hits. The remaining hits are all true now:
  - "pending" on two lines about the learning log (C8.17, C8.16).
  - "pending" in the G10 row: "The status line does not say the go is pending; the GO placeholder line stayed until Roy gave the go", which I put in the past tense.
  - "Before giving the go" only inside Roy's message 1.
- **Citations:**

  | Family | Cited | Found |
  |---|---|---|
  | P ids | 142 | 142 |
  | S ids (ranges expanded) | 168 | 168 |
  | C ids | 111 | 110 |
  | DP ids | 16 | 16 |
  | G rulings | 13 | 13 |
  | FX ids | 17 | 17 |
  | F rules of `freeze.py` | 16 | 16 |
  | D points | 4 | 4 |
  | Fixture items written `group.item` | 35 | 35 |
  | Fixture names in the C8 rows | 25 | 25 |
  | Fixture groups | 14 | 14 |
  | Sub-items and structure | 29 | 29 |

  The one C id not found is "C3b", which the file itself says is a generator name, as before. DP 7 is retired by name. The sub-item checks cover P7.2 steps, C9.7 parts 1 to 5, P11.2 items, P6.14 parts, P12.2 notes, P14.3 points 1 to 9, the P14.4 heading, the P7.5 paragraphs and tag, and the DP 16 row.
- **Roy's words:** exactly three blockquote lines, in order: message 1 (369 bytes, unchanged), message 2 (37 bytes, unchanged), message 3 `> ok lets make the design` (23 bytes) under P14.4. Message 3 also appears in quotes on line 15 and inside your quoted question.
- **`freeze.py check`:** "stage 1: not frozen", "stage 2: not frozen", 11 of 23 named stage-1 files do not exist yet, exit 3, no placeholder line.
- **Folder:** still holds only `BUILD_SPEC.md`, `FIXTURES.json`, `PREREG.md`, `freeze.py`, `pytest.ini`, `scripts/`, `design/`, `oracles/`. Nothing in the other stage-1 files pins the hash of `PREREG.md`.

## Sentences about a pending go in other stage-1 files

None states that the go is pending or not given. These mention it as a rule and I did not edit them:
- `freeze.py` line 41 (docstring, refusal condition F6c): `c. a line of PREREG.md contains "GO: PENDING" (Roy's go is not yet quoted); [0b]`
- `freeze.py` lines 535–536 and 625: the refusal and check messages that print only while the placeholder is present.
- `scripts/build_pool_sample.py` line 4 and `scripts/vendor_copy.py` line 4: usage comments ending "(step 0c; needs Roy's go)".
- `BUILD_SPEC.md` line 46: "goes in a dated amendment and needs Roy's go."

`FIXTURES.json`, `pytest.ini` and `scripts/fixtures_build.py` have no sentence about the go.

## Not settled; for the lead

1. **X1, how far your replacement reaches.** I read "replace its sentence 'Roy has not said yes or no to it in words. ...'" as replacing that one sentence. So D-B still says the amendment stands unless Roy says otherwise before the stage-1 freeze, and that C9.3 and P6.11 are corrected before the freeze if he does. If you meant to drop that commitment, delete those two sentences.
2. **The go came before a new pass rule.** C9.7 part 5 (DP 16) and the other X corrections were written in after the go. The header now says so, and says the rulings are yours, not Roy's. The hand-off to Roy should probably say it too.
3. **Facts I recorded as you gave them.** I could not check your message to Roy about D-B, your question about the go, the three answers, or his choice. In P14.4 the wording of the answers is marked as yours.
4. **The new tag `[L; from …]` in P0.2 is my choice.** If you would rather have no new tag, drop the P0.2 bullet and the tag; the paragraph already says in words whose it is.
5. **The X findings exist only in scratch.** P11.4 names the file and the verifier's folder, labelled as not part of the record. Earlier rounds have their records under `design/`, which I may not edit.
6. **"No other stage-1 file changed on 2026-11-20"** (header) is an existing sentence. If step 0c runs today it creates 11 stage-1 files; you may want it to read "no other existing stage-1 file".
7. **Left as they were.** The P14 title still reads "The nine points put to Roy, and how they were settled", though P14.4 is now inside it. The P2.3 command comment still reads "or while the GO line above is still the placeholder"; it is a rule about the command.
8. **Limit of part 5.** A build that never shuffles returns the same three values on the tie case. The file says so and points to part 1.
9. **One flag deviation.** `tie_time.py` (timing only, 0.014 s for the 100 fits) ran without `-I` so it could import my own scratch module. Everything else ran with `-I -B -X utf8`.

Files are in C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_go_editor/:
- PREREG_before.md
- PREREG_after.md
- diff_go.txt
- tie_case.py
- tie_case_out.txt
- tie_time.py
- cite_check_go.py
- cite_check_go_out.txt
- freeze_check_out.txt

## 4. The pre-freeze verification

Ready to freeze: True

PASS. The folder is ready for the stage-1 freeze. I found no defect that must be fixed first. Nine small wording points are listed as defects, all marked not blocking; each has replacement text if the lead wants it. Any edit to PREREG.md changes its hash and the digest below, and should be followed by a re-run of `freeze.py check` and the phrase search.

WHAT I CHECKED (read-only in the folder; a hash, size and mtime snapshot of all 113 files was identical before and after my work)

1. The go.
- Line 15 of PREREG.md is byte-exact the ruled text. The string "GO: PENDING" occurs 0 times in PREREG.md.
- P14.4 exists after P14.3. It has Roy's message 3 as the blockquote line `> ok lets make the design` (23 bytes), the lead's question word for word (compared after unwrapping), the three answers, and the one Roy chose. It labels the wording of the question and the answers as the lead's.
- PREREG.md has exactly three blockquote lines. Messages 1 and 2 are byte-identical to the pre-edit copy (369 bytes with 5 curly apostrophes; 37 bytes).
- Nothing else is presented as Roy's words. The go phrase appears only on line 15, in the blockquote, and inside the lead's quoted question.
- No sentence in any stage-1 file says the go is pending, not given or still to come. The remaining hits are all rules or code about the placeholder, not statements that the go is missing:
  - freeze.py line 41 (rule F6c in the docstring), line 145 (the constant), line 368 (a docstring), lines 535-536 and 625 (messages printed only while the placeholder is present);
  - PREREG.md P2.3 (the command comment) and the G10 row (past tense);
  - "needs Roy's go" in scripts/vendor_copy.py line 4, scripts/build_pool_sample.py line 4, BUILD_SPEC.md line 46 and freeze.py line 528.

2. X0 to X9 and P7.5. Each ruled sentence is present exactly once (22 strings compared by script). No stale phrase remains ("All four parts", "It is checked with that edit", "still to come", and so on).
- X0, derivation from S17.6, S17.9 and S17.10: both training sets have 4 characters, so nothing is drawn. Shuffling within train and within test gives four labellings. Swapping the train labels swaps the two models and negates each D exactly; swapping the test labels swaps the two terms of T. So every T_r is +T_obs or -T_obs exactly, count_ge is 99 and p is (1+99)/(1+99) = 1.0. A labelling with both train blocks or both test blocks under one label raises.
- X0, my own stand-alone computation (hash-checked letter_prior.py and alphabet.py read from their original place; 5 seeds; 3 ways of taking the mean): T_obs = 14.050861147567307; 51 at +T_obs and 48 at -T_obs under the development seed; none other; 0 equalising draws; count_ge 99; p 1.0; `>` gives 0; no absolute value gives 51; a joint shuffle raises in 35 of 99. All four group-breaking labellings raise. This matches the editor's and the first verifier's numbers.
- DP 15 and DP 16 are marked confirmed in P0.2, the P12.1 intro and the last paragraph of P14.3; the DP 16 row says so too.
- Counts after part 5 are right: 65 tests (1+1+2+1+60); 7,735 labellings (4x199+999+60x99); 7,800 fits; 64 tests in part 4; six tests in part 1; part 5 is stated as one more test of 100 fits, outside the 65 and the 7,800.

3. Whole-file read of PREREG.md (all 2,349 lines) and my own citation script.
- Citations: 142 of 142 P ids, 168 of 168 S ids (ranges expanded), and all C ids except the generator name "C3b", which the file explains. DP 1 to 16 (DP 7 retired by name), FX1 to FX17, G1 to G13 and D-A to D-D all resolve. 35 of 35 `group.item` names exist. The P and C ids cited by BUILD_SPEC.md, freeze.py, pytest.ini and the scripts exist.
- Counts: 23 named stage-1 files and 98 in all; 75 oracle files (4 executed, 71 evidence); 158 fixture items in 14 groups, 117 outside the S21 comparison; the P4.8.4 table equals meta.counts; 97 enumerations; 12 checks; S23.1 has 36 rows.
- P3 hashes recomputed and equal: the 5 vendored sources, the seed file, the pool, the proposal, the 4 executed oracles, ORACLE_MANIFEST.json and python.exe. P3.6 and P3.7 still hold today (same version string, flags, 38 start-up modules, 3 from site-packages, pytest 8.4.2, three .pth files).
- No contradiction with BUILD_SPEC.md: its only C9 mentions are "check 9f" and a plan tag, and the `permutation_test` signature of S20.2 matches the part 5 call.

4. Fixtures. The rebuild to my scratch folder is byte-equal to FIXTURES.json: 4016 cross-checks passed, 0 failed, S21 comparison all agree. BUILD_SPEC.md sha256 equals the pin S21_COPIED_FROM in fixtures_build.py.

5. Dry freeze, in two throwaway copies under my scratch folder.
- Both prep scripts ran for real with --repo-root, in both orders, and gave the same bytes. Every hash and byte count equals P3.1, P3.4 and P3.5, including the two manifests (11,489 bytes 76b5f04d...; 2,368 bytes 19155508...). The manifest shows 1,534 cue lines with min_lines_required 1000, and 3,600 voice-check dialogues.
- The design manifests matched the copy's design files with no change.
- `freeze.py spec` succeeded with no hand edit of PREREG.md: "FROZEN_SPEC.json written: 98 files, at 2026-11-20T13:40:38Z, sha256 62c5a6291fe2352029d9510dd7137d2e646e6c4542d36214ae12ac8647975e2a". The real freeze will print a different sha256 because of the time field; my second copy, frozen six minutes later, printed 9e013e7e....
- A time-independent value the lead can compare: the sha256 of the "files" object (the F9 form) was a93c0141d206269a7b49bce1714688977d6804eda715b8725529963491e359a2 in both copies. The real freeze gives the same value if no stage-1 byte changes first.
- `freeze.py check` then printed FREEZE CHECK OK (exit 0). A second `spec` was refused.
- With stage-2 files added (parta/__init__.py, parta/vendor/load.py, scripts/run_checks.py, tests/conftest.py) the check stayed OK. A file added under corpus/ and one under oracles/ were each reported as `extra` (exit 1). A .py file in the root was `extra`, and one byte added to PREREG.md was `changed`.
- An unlisted file placed under design/ before the freeze did not stop `spec` and was not reported.

6. The real folder.
- `freeze.py check` prints "stage 1: not frozen", "stage 2: not frozen", 11 of 23 named files missing, no placeholder line, exit 3.
- Both prep scripts with --dry-run exit 0 and wrote nothing.
- The folder holds only BUILD_SPEC.md, FIXTURES.json, PREREG.md, freeze.py, pytest.ini, scripts/ (4 files), design/ and oracles/. There is no parta/, corpus/, tests/, results/ or FROZEN_*.json.
- design/ (9 + 17 rows) and oracles/ (75 rows) match their manifests with no unlisted file.
- C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119/ does not exist yet; its parent does.

7. STEP 0c, in the order the stage-1 files prescribe. `<python>` is C:/Users/roypo/miniconda3/envs/mercy311new/python.exe. Run from the folder.
 a. Make the local folder by hand (PREREG header row, P2.6, P14.3 point 5): New-Item -ItemType Directory -Path "C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119"
 b. <python> -I -B -X utf8 scripts/vendor_copy.py --dry-run, then <python> -I -B -X utf8 scripts/vendor_copy.py (P3.1; docstring V1 to V5). It writes the 5 vendored files, corpus/personality_default.txt, parta/vendor/VENDOR_MANIFEST.json and the seed section of corpus/CORPUS_MANIFEST.json.
 c. <python> -I -B -X utf8 scripts/build_pool_sample.py --dry-run, then <python> -I -B -X utf8 scripts/build_pool_sample.py (P3.5; B1 to B11). It writes the three pool files and the pool section. Steps b and c may run in either order.
 d. Compare the 11 new files with P3.1, P3.4 and P3.5 (expected values are in "hashes"). See in corpus/CORPUS_MANIFEST.json that the cue file has at least 1,000 lines and the voice-check file 3,600 dialogues (P3.5). A different hash must be explained in "Changes between this draft and the freeze" before freezing.
 e. <python> -I -B -X utf8 freeze.py check. Expect exit 3, "0 of 23 named", no placeholder line.
 f. <python> -I -B -X utf8 freeze.py spec. Expect "FROZEN_SPEC.json written: 98 files, at ..., sha256 ..." (P2.1, P2.3).
 g. <python> -I -B -X utf8 freeze.py check --require spec. Expect FREEZE CHECK OK.
 h. Copy the printed sha256 into the hand-off to Roy the same day (P2.3, P14.3 point 7).
 No stage-2 file may exist before step f: no __init__.py, no parta/vendor/load.py, no tests/ (F6e refuses).

FOR THE LEAD, NOT DEFECTS
- The editor kept the verifier's two sentences in D-B after your replacement ("It is carried out... It stands unless Roy says otherwise before the stage-1 freeze..."). They are true as written. Delete them only if you meant to drop that commitment.
- The go was given before C9.7 part 5 and the other X corrections were written in. The header says so. The hand-off to Roy should say it too (see defect 2).
- I could not check the facts of P14.4 (your question, the three answers, Roy's choice) or your message to Roy about D-B. They are recorded as the task gave them.
- The findings file exists only in scratch: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_roy_decisions_X_findings.md, sha256 b56098e59b852c64a4d5c907e3bfcf22e20c390d6f82ccf850bd1414cf9c6836, 18,724 bytes (see defect 9).

My scratch folder: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_go_verifier/ . The two throwaway copies under it (copyA, copyB) hold their own FROZEN_SPEC.json; copyA also holds a FROZEN_CODE.json from a probe. They are not the record.

### Hashes at the time of that verification

EXISTING STAGE-1 FILES in c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/ (sha256, bytes):
PREREG.md c6f4781300dcee4bbf31a51526b19947a55456853ac9ae28f2963ae26a03080c 171457 (2,349 lines)
BUILD_SPEC.md 0036800165ee60dc829ef585b9e150f535239529ce1d92c4eca86b696c256f65 115255
FIXTURES.json c112f9c31c537c680730cbd8c4b3e2ad24b00da29c3b95efee074feed66227c4 603967
freeze.py cd22ba38713758a529dc96f3bfae9e597bac459911bddb8dc2910456edebbd25 33240
pytest.ini ccd0dae85f67e401067af2d5c7099c719a407a5742f7800ac95ad81783b152ce 3549
scripts/copy_oracles_0a.py 294254321a22e2864c467744ae28e2b82fbff1b22efc9ddcdb6fc1d6ebc56ed4 5640
scripts/vendor_copy.py 683ba153fec6c4b3d675ac1bfaa1db9a743136fbe058398d3bacc5c3d8f71d46 13556
scripts/build_pool_sample.py 3bd194d1e9f935dd7dcf74c862efabcea281077e1382b99b4ec20983dd566280 30143
scripts/fixtures_build.py 3da8607cebbf3f61b9431204512c50a31e2cc7e93be891d095e5dc6e3f778b3f 183138
oracles/ORACLE_MANIFEST.json 4e0d505d4a4186bd5b058e5009fca2f1cf777dd1abb949662c43418f037ec851 27701
design/DESIGN_MANIFEST.json 5b71aabbd5d31650b2b54b9e40a9c53576b5ba64294182d3b8ecc5624b329bbb 2649
design/DESIGN_MANIFEST_0B.json a1324be2bddb984e810a424277bef5b990840e223eef907ee762fb75513d1b4f 5389
The 75 oracle files: every one matches its sha256 and byte count in oracles/ORACLE_MANIFEST.json. The four executed ones: ref2.py 072bdebc23f4b97cbc081923ce319fed77f4e51f584f530c909896b46e7df95e 14978; ref2_output.txt 170aac2b04813773e7f331e3c3db4074582bdddf145a7307f0875cac284b1be5 4741; v3check_rederive3/core.py 41f1df18ffece858d58761879155383097f952881e1e7954b76f9b6379580187 10904; v3check_rederive3/walks.py f76cd3fb8109e438b882c60c6b640b11419bfb4016f4ffb1b824392dafbfd7fd 12994.

THE 11 STAGE-1 FILES STEP 0c WILL WRITE (values from my dry freeze; all equal PREREG P3.1, P3.4, P3.5):
parta/vendor/mercy_v5_min/events.py bff13d9bc5d07c141ecae921ac8749794d092ceecb1ea3b29133849ab1aa76fb 7712
parta/vendor/mercy_v5_min/contracts.py 30498d28bf15d3e4fb38df15b2e23fdaee5a3247867d9babd7538651fbb0ab18 4274
parta/vendor/identity_prior/letter_prior.py 03822730609b9694466cc02aff889ea32a52231878d52cbf47dcc38020bba528 5270
parta/vendor/identity_prior/alphabet.py 2288a63256375a5b8ccf1a6def135db10ef87ffa7264bf1656ccda4ce499e27c 1044
parta/vendor/megahal_port/segment.py a139b8c7426194ddcb00d02996285e540374fc32e9050cad4e03ec9d275e1644 833
parta/vendor/VENDOR_MANIFEST.json 19155508ae377a86f8cb91b6cff7811c5c48a1da22f9ac998ce4c41ef4139c11 2368
corpus/personality_default.txt 0eba71383012cab3031349cefda2c01b833ec6037eed954a5b3ff4f0a25d5c53 20435
corpus/pool_sample_v1.jsonl 335fb83540aae221f78482374d86d894c9a9ef1564001159e95ec1805dfa9bd6 1243066
corpus/pool_cues_v1.jsonl 4fdfafd0c2e9863b249333dc4c4eed2996d6a5832318e822ff1e68ceec9df10d 243946
corpus/pool_voicecheck_v1.jsonl a937bcf248c3bc033855c4afd666d548e9cf69614aedb60af408ba69fb56964f 4335016
corpus/CORPUS_MANIFEST.json 76b5f04df3999ab2fc1245d2b684e10a29e3b94b32ade68d22f38acccb89737b 11489

DRY FREEZE (throwaway copy): FROZEN_SPEC.json, 98 files, at 2026-11-20T13:40:38Z, sha256 62c5a6291fe2352029d9510dd7137d2e646e6c4542d36214ae12ac8647975e2a. The real freeze prints another sha256 because of the time field. Time-independent digest of its "files" object (sha256 of json.dumps(files, sort_keys=True, separators=(",", ":"))): a93c0141d206269a7b49bce1714688977d6804eda715b8725529963491e359a2. The real freeze gives this value only if no stage-1 byte changes first.

OTHER: proposal 547e2251c85eb575ee957bfb582c8614edeab542fc937b78d2a15f28d24e7f32 93947; pool.jsonl 877cca2a66d9c64790b36676feb376abd36e21260d25cbb7ce997ac88af45945 49537811; python.exe 50bfb90ee93bb0cb51175b546f133798dfe4b778677d95d81391e7bf6d85e5ac; pre-edit PREREG.md bcfc0efcc42474af9785e3f293218e73b9a0f461900b6b6295d7cf34d008563c 161509; X findings file (scratch only) b56098e59b852c64a4d5c907e3bfcf22e20c390d6f82ccf850bd1414cf9c6836 18724.

### Its wording points Y0 to Y8 (none blocking)

### Y0 (misleading) PREREG.md : P12.1 intro, lines 2102-2104

**Problem.** The sentence says the independent check found that no part of C9.7 tested the labellings permutation_test itself makes. That overstates finding X0. The same file says under C9 that those labellings are tied to check code's through part 1, and that part 1 shows the shuffling on six tests. It is a reason sentence; no rule depends on it.

**Evidence.** X0: "The package's own labellings are tied only through the count in part 1, on five null sets." PREREG lines 1567-1574: "they are tied to those only where part 1 repeats a whole test" and "Part 1 shows the shuffling, on six tests."

**Fix.** Replace "DP 16 was made on 2026-11-20 too, after an independent check of that edit found that no part of C9.7 tested the labellings `permutation_test` itself makes." with "DP 16 was made on 2026-11-20 too, after an independent check of that edit found that part 3 of C9.7 tested only the labellings check code builds, so that the labellings `permutation_test` itself makes were tested only through the count of part 1."

### Y1 (unclear) PREREG.md : P14.4, after the paragraph "What it does not cover." (end of file)

**Problem.** P14.4 is where a reader looks for what the go covers. It does not say that the corrections X0 to X9, one of which adds a pass rule (C9.7 part 5), were written into the file after the go. Only the header says so.

**Evidence.** Header lines 68-70: "The corrections were written into this file after Roy gave the go (the next item) and before the stage-1 freeze. One of them adds a pass rule (item 1)." P14.4 has no such sentence.

**Fix.** Add at the end of P14.4: "**What was written into this file after the go.** The corrections for the findings X0 to X9 (the second item of "Changes between this draft and the freeze") were written in after the go and before the stage-1 freeze. They are the lead's rulings. One of them adds a pass rule, C9.7 part 5 (DP 16)." Whether or not this is added, say the same in the hand-off to Roy.

### Y2 (unclear) PREREG.md : C9.7 opening, lines 1507-1508

**Problem.** The opening says none of the five parts depends on how large or how small a p-value is. Part 5 requires p == 1.0. The meaning is that no part can fail by chance, but the words no longer fit part 5.

**Evidence.** Line 1507: "All five parts are exact. None depends on how large or how small a p-value is." Line 1547: "must return `T_obs != 0`, `count_ge == 99` and `p == 1.0`".

**Fix.** Replace "All five parts are exact. None depends on how large or how small a p-value is." with "All five parts are exact. None can fail by chance. Parts 1 to 4 do not depend on how large or how small a p-value is; part 5 requires `p == 1.0`, which correct code returns under every seed."

### Y3 (minor) PREREG.md : Header, "Changes between this draft and the freeze", second entry, item 1 (lines 71-76)

**Problem.** The header says every change before the freeze is listed. Three changes of the second 2026-11-20 edit are not named: the opening of C9.7 (five parts; part 5 outside the 65 tests), item 5 of the first entry (reworded and extended), and one word in P14.3 point 8 ("part" became "work").

**Evidence.** My diff of the pre-edit copy against the file: hunks at old lines 39-41, 1464-1466 and 2194 are not in any item's clause list.

**Fix.** In item 1 replace "(X0; C9.7 parts 3 and 5, "What a pass of each part shows" and "Independent backing" under C9; DP 16; P11.4; P11.5)" with "(X0; the opening of C9.7 and its parts 3 and 5, "What a pass of each part shows" and "Independent backing" under C9; DP 16; item 5 of the first entry of this list; P11.4; P11.5; one word in P14.3 point 8)".

### Y4 (minor) PREREG.md : Header, first entry, line 62

**Problem.** "No other stage-1 file changed on 2026-11-20." If step 0c runs today it writes eleven stage-1 files on that date. They are new, not changed, but a reader of the frozen file could trip on it.

**Evidence.** freeze.py check: "stage-1 files that do not exist yet (11 of 23 named)". Dry freeze stamp 2026-11-20T13:40:38Z.

**Fix.** Replace "No other stage-1 file changed on 2026-11-20." with "No other stage-1 file that existed then changed on 2026-11-20. The eleven stage-1 files that step 0c writes (P3.1, P3.4, P3.5) did not exist when these edits were made."

### Y5 (minor) PREREG.md : P4.9.2, line 730

**Problem.** A leftover of X5. P4.9.2 says each calibration read-out is recorded "with its values and its word". P6.11 carries three words and P6.13 two.

**Evidence.** P6.11: "Three words are given". P6.13: "Two words are given". P0.4 now says "one word for each stated range".

**Fix.** Replace "each with its values and its word (P6.14)" with "each with its values and its word or words (P6.14)".

### Y6 (minor) PREREG.md : P4.8.1, line 621

**Problem.** P4.8.1 names the kinds of expected outcome that may be stated in a clause with no value in FIXTURES.json. The three expected values of C9.7 part 5 (T_obs != 0, 99, 1.0) are stated in the clause and are not in FIXTURES.json. Other clauses already do the same (C9.2 `D == 0.0`, C6.8 `N` is 348), so this is a loose sentence and not a broken rule. The fixture counts of P4.8.3 are not affected.

**Evidence.** P4.8.1: "`FIXTURES.json` holds every literal expected value that is a number, a string or a structure computed from an oracle." FIXTURES.json has no item for C9.7; the rebuild is byte-equal with 158 items.

**Fix.** After "(the list of C8.16; `exact_prob` of `i love zebra` in C3.5)." add: "The three expected values of C9.7 part 5 are stated in that part too: they follow from S17.6, S17.9 and S17.10 by the argument given there, and no oracle computes them."

### Y7 (minor) PREREG.md : P12.1 table, DP 15 row, line 2121

**Problem.** The DP 16 row says in the row that the lead confirmed it. The DP 15 row says only "(Made on 2026-11-20.)". The confirmation of DP 15 is stated in the P12.1 intro, P0.2 and P14.3, so nothing is missing; the two rows just differ.

**Evidence.** Line 2121: "(Made on 2026-11-20.)". Line 2122: "Made on 2026-11-20 and confirmed by the lead that day."

**Fix.** In the DP 15 row replace "(Made on 2026-11-20.)" with "(Made on 2026-11-20 and confirmed by the lead that day.)".

### Y8 (minor) PREREG.md : P11.4, last bullet (lines 2065-2069); header lines 66-67

**Problem.** The header relies on the ten findings X0 to X9, and P11.4 points to them in the session scratch folder, which a clean-up can remove. The step-0b rounds have their records under design/; this round has none. No text is untrue.

**Evidence.** The findings file is C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_roy_decisions_X_findings.md, sha256 b56098e59b852c64a4d5c907e3bfcf22e20c390d6f82ccf850bd1414cf9c6836, 18,724 bytes. In my second throwaway copy an unlisted file under design/ did not stop `freeze.py spec` (98 files, same files digest) and was not reported by `check`.

**Fix.** No change to PREREG.md is needed. Put the sha256 above into the hand-off. If a kept copy is wanted, the lead can copy the file into design/ (for example design/REVIEW_GO_X0_X9_20261120.md) without touching the two design manifests; that does not affect the freeze, before or after it.

## 5. What the lead did with Y0 to Y8

Y0 to Y7 were applied by hand to `PREREG.md` on 2026-11-20 with the verifier's replacement text (Y1 with one more sentence naming these corrections; the header's list of changes gained an entry for them). Y8: this file is the kept copy of the findings. After these edits the lead ran `freeze.py check`, the phrase search for a pending go, and step 0c. No independent pass was made over these last edits.
