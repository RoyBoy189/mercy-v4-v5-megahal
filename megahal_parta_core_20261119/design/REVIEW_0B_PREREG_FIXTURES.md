# Step 0b review: prereg_fixtures

## Verdict

FIXTURES.json is sound: it rebuilds byte for byte and I found no wrong value in 7,998 independent recomputations. PREREG.md is not ready to freeze as drafted. Three clauses make a correct build FAIL or go VOID (C3.4 with FX9 at maxlen 3; C10.4 on typing.io / typing.re; the amendment tag that freeze.py refuses). Three more do the same under a literal reading (freeze check run as a process against C10.2; C2.3; C10.5.1 on the vendored `from alphabet import`). The no-reroll claim is not enforced before the first registered result, because the seed hashes a clock time and nothing pins the first FROZEN_CODE.json. Coverage gaps: nothing ties a reply to the stream or checks a record's rng fields; learned order never differs from log order; several fixture items are named by no check. The stated false-fail rates are right (C9.4 1.0%, C9.5 0.67%). Running time is about 1.6 to 2 hours, not the plan's 45 minutes.

Smaller points, not counted as defects:
- The draw order of the random contexts in C1 and C2 is not fixed.
- P4.3.5 "No two uses share a key" is not true: C8 rows share BASE|C8 and a partner ordinal, and the three tau runs of each child share a run seed.
- C3 (b1) and C8.7 give no tau for `a b c d e f g`; the fixture uses 0/1.
- The P4.8.2 intro and P12.2 note 9 are stale: FIXTURES.json exists and holds C8.10, C8.12, C8.14 and C8.15.
- The C1b header cites S5.1 to S5.14 but C1b.6 cites S5.15.
- On W the cut-subset search of C5.7 will cover only about a third of replies. In my 180-walk samples, z had more than 12 symbols in 62% of replies on S and 73% on Q. The best-path search covers all.

## Confirmed

- FIXTURES.json reproduces byte for byte: fixtures_build.py --out <scratch> gave 583,105 bytes, sha256 4c9275380d1e4c01160381010f02514b537e210d21acab109df0b9f6f3d0b687, identical under cmp, in 10 s. The builder reported 3,908 cross-checks passed, 0 failed, and all 41 S21 comparison rows agree.
- Independent recomputation with my own code written from the BUILD_SPEC text (intake, tables, canonical bytes, P, H, G, seed weights, walk enumeration, exact_prob, ledger_for_path, min_switches plus a cut-subset brute force, restore, stream, generator): 7,998 comparisons, 0 mismatches. It covered all 13 content groups: tiny (483 comparisons, including all 36 enumerations, 9 ledgers, 10 X cases, 6 bits-per-word rows, both dial tables, the sampler literal), overlap, mixed, guard_cuts, edge_cases, seed_rule, surface (all 11 cases with CASE/SEP rows), canonical_bytes (1,068 / 8,071 / 16,741 bytes and their sha256), c0_intake (23 cases, word counts 0,1,0,1,1,3,4,4,2,1,1,60 and 1,2,2,2,2,2,2,1,0,1,0), misc, c8_degenerate (including 1/715 and the 5,000-word line: V 8, n_0 5,001, 26 forward cells), generators (15 anchor corpora; the c3b dev measurement of 32,782 leaves, max 728, 1,005 starts, 6,604 complete replies, 2,690 left out).
- All 12 convention_differences are adapted correctly. I recomputed each adapted value from the build-spec rule: V 12 against vocabulary 11, cut-reply H, footprint against depth1_total, row order and draw numbers, X with open ends, exact_prob with maxlen, w_int (2524524503, 6459963230, 3482918758), multi-position seeds, integer W and T. The one oracle disagreement (greedy passes return 2 for `i love zebra`) is recorded correctly.
- Every one of the 157 fixture items has a `source` entry. The file is ASCII with LF line ends. Its recorded build_spec_sha256_when_copied (dddf7cf4…37a8e7) equals the BUILD_SPEC.md now on disk.
- Every check has the fixtures it needs, except the maxlen-3 enumerations of the FX9 corpora that C3 (b1) asks for (see the first defect).
- All 156 distinct S ids cited in PREREG.md exist in BUILD_SPEC.md (218 clauses, 24 sections), and so does every S id cited in FIXTURES.json. I read each citation against its clause and found no citation that says something the clause does not, apart from the content defects listed.
- P3 inputs verified on disk: 5 vendored sources, 4 executed oracles, the seed file, the pool, the proposal, python.exe and the three .pth files all match the stated sha256 and byte counts. oracles/ holds 76 files (75 plus the manifest). The LAYER0 cases are at layers.py lines 23 to 36.
- P3.6 and P3.7 verified by a scratch probe: the same sys.version, flags and Unicode 14.0.0; 38 start-up modules; exactly three from site-packages (_distutils_hack, pywin32_bootstrap, pywin32_system32); pytest 8.4.2.
- P3.5 pool sample: my own rebuild from pool.jsonl by the stated rule gave the same three files as the draft's dry run. Q: 7,780 lines (3,890 / 3,890), 1,243,066 bytes, sha256 335fb835…. Cues: 1,534 lines, 243,946 bytes, 4fdfafd0…. Voice-check: 3,600 dialogues, 26,878 lines, 4,335,016 bytes, a937bcf2…. No wordless line. All of CUE[0..999] have a voice word in S and in Q. Q has 18 seed lines of 40 words or more and S has none (longest 25). `qzx9` and `7vvk` are in no seed line.
- False-fail arithmetic recomputed exactly: P(Bin(60, 0.1) >= 13) = 0.00568; P(Bin(60, 0.5) <= 17 or >= 43) = 0.00107; union 0.00675; exact joint 0.00670, so 'at most 0.7%' holds. C9.4 is exactly 10/1000. The threshold comparisons are exact in floats (10/100 <= 0.10, 50/100 <= 0.50, 10/1000 <= 0.01, 2/200 <= 0.01). The permutation null is valid for the labelling by place in a shuffled order.
- Stated sizes add up: W 12,000; WC 2,400; C5 6,000 walks and 48,000 string measurements; 800 contexts in C1; 220 contexts in C9.1; 8,000 stream draws; 800 + 1,000 + 6,000 = 7,800 fits; D1 200 + 20 + 5 = 225 entries; prefixes 349, 350, 439, 620, 798; the cue rows used stay below 1,000.
- Running time estimate, about 1.6 to 2 hours in one process. C9 about 49 min (measured 0.83 s per 240-block fit and 0.19 s per 60-block fit with the letter model). C6.7 about 15 min (4,500 scripted steps; canonical bytes of S measured at 0.18 s, 1.57 MB). D4 about 14 min (canonical bytes of Q measured at 5.05 s, 28.1 MB; replay 2.8 s; C4.10 and C4.11 each rebuild per record). W and WC about 10 min. The rest about 10 min. No pass rule depends on time.
- House conventions are present: GO placeholder (and freeze.py refuses while it stands); a list of changes between draft and freeze; two-stage freeze with commands; amendment files; 13 VOID conditions each with a mechanism; verdict words per check and overall; a 10-item list of what the result does not establish.
- Oracle names the prereg relies on exist: CHK Tab._n, ClassTables.holds and .lines, G, exact_prob without maxlen, X_brute_cuts, walks.seed_weights; REF Tab(backward=True), Tab.P, Tab.G, and min_switches_dp(words, occ) for any corpus.
- Audit-hook probe: a child started with pipes raises exactly one subprocess.Popen event and no write-open event, and hash('a') differs between the two processes. The vendored files import only allow-listed modules, except `alphabet` (see defects).
- Failure protocol: every re-run after an amendment or a VOID uses the same seed and all random inputs derive from BASE, so a re-run cannot change a statistical outcome. The only reroll route I found is before the first registered result (see defects).

## Defects

### PF0 (wrong) PREREG.md : C3 inputs (b1), last item; C3.4; P4.8.2 row FX9

**Problem.** (b1) enumerates the three FX9 corpora 'from START at tau 1/1, maxlen 3', and C3.4 requires the FX9 values 1/48, 1/4, 1/8 from those enumerations. At maxlen 3 the four-word reply `a b c e` cannot come out uncut (S10.7, S10.15), so correct code gives 0 and C3.4 fails. FIXTURES.json holds no maxlen-3 enumeration of these corpora.

**Evidence.** My enumeration at maxlen 3 on voice `a b c`, `x c e`, tau 1/1: `a b c` cut_fwd 1/2, `x c` 1/8, `x c e` cut_fwd 3/8; there is no `a b c e`. FIXTURES edge_cases.a_b_c_e_equals_a_heard_line has exact_prob_at_maxlen_3 = "0/1" and its note says the reply comes out uncut only at maxlen 5 or more. The three FX9 enumerations in FIXTURES are at maxlen 40, 5 and 40.

**Fix.** Replace 'the three corpora of FX9 from `START` at `tau` 1/1, `maxlen` 3' with: 'the three corpora of FX9 from `START` at `tau` 1/1, each at the `maxlen` its FX9 enumeration states: 40 for `b x` / `y c` / `a b c d`, 5 for `a b a c`, 40 for `a b c` / `x c e`. On the third corpus `exact_prob` of `a b c e` at `maxlen` 3 is 0 (FX9 `exact_prob_at_maxlen_3`).'

### PF1 (wrong) PREREG.md : C10.4 (and P8.8)

**Problem.** The rule allows a later entry of sys.modules only if it is built-in or frozen, has a file under Lib or DLLs, or has a file or path under the folder. On Python 3.11 `import typing` puts two entries, `typing.io` and `typing.re`, into sys.modules. They are classes with no file, no path and no spec. The vendored events.py and segment.py import typing, and typing is on the C10.5 allow-list. A literal C10.4 therefore fails on every correct run, and a C10.4 failure makes the run VOID.

**Evidence.** Scratch probe on the pinned interpreter with the house flags: after importing the C10.5 allow-list plus ast, codecs, shutil, subprocess, 98 later modules; the only two that break the rule are ('typing.io', file None, spec None) and ('typing.re', None, None), both of type typing._DeprecatedType, not ModuleType. typing is not in the 38-name start-up snapshot.

**Fix.** In C10.4 replace 'a module whose file or path is under the folder.' with: 'a module whose file or path is under the folder; or one of the two entries `typing.io` and `typing.re`, which `typing` itself puts into `sys.modules` on Python 3.11 and which are classes, not modules (no file, no path, no spec). Each such entry is listed in the result.'

### PF2 (wrong) PREREG.md : P10.1 (tag); P2.6 (basetemp name); P2.1 last paragraph, P2.2 and P12.2 note 5 (oracles/)

**Problem.** Three mismatches with the other stage-1 files. (1) P10.1 names a second amendment of a day `20261125b`; freeze.py accepts only `20261125_b` and refuses the other name. (2) P2.6 says the pytest folder must be `<local folder>/pytest_tmp`; pytest.ini says `pytest_basetemp`. (3) P2.1 says no file may be added under oracles/ after stage 1, and P12.2 note 5 says 'freeze.py closes oracles/ at stage 1'. freeze.py does not: only corpus/ is closed, and a file added under oracles/ is taken into stage 2 and not reported between the freezes. So that rule has no detecting mechanism, and P2.2's stage-2 list differs from rule F4.

**Evidence.** freeze.py TAG = r"\d{8}(?:_[b-z])?": re.match on 'AMENDMENT_20261125b.md' gives None, on 'AMENDMENT_20261125_b.md' it matches. pytest.ini names pytest_basetemp three times. freeze.py line 153 STAGE1_CLOSED = ["corpus"], line 154 STAGE2_TREES includes "oracles"; rules F4 and F11 say the same in words.

**Fix.** P10.1: 'a second amendment on one day adds an underscore and a lower-case letter from b (`20261125_b`), as `freeze.py` rule F8 requires.' P2.6: write `pytest_basetemp` in both places. P2.1 last paragraph: 'No file may be added under `corpus/` after the stage-1 freeze; `freeze.py check` reports one as extra. `freeze.py` does not close `oracles/`: a file added there before the stage-2 freeze is frozen as a stage-2 file (F4) and is not reported between the two freezes (F11). The oracle loader lives under `tests/` by this file's choice. At step 12 the review lists every file under `oracles/` against `ORACLE_MANIFEST.json`; a file not in the manifest is a finding.' P2.2: add 'every file under `oracles/` that stage 1 does not cover, and every `AMENDMENT_<tag>.md` and `.json` that exists'. P12.2 note 5: delete 'because `freeze.py` closes `oracles/` at stage 1'.

### PF3 (undefined) PREREG.md : P2.4, P2.5, P8.4 against C10.2 and P8.3

**Problem.** P2.3 and P8.4 describe the freeze check as the command `freeze.py check`, run by run_checks.py at the start and the end. C10.2 allows exactly three subprocess.Popen events in the main process and P8.3 makes any other process a VOID. If the builder runs the check as a command, every run is VOID. The drafters' own pending fix to P2.5 ('should call freeze.py check --require spec,code') points that way. The prereg does not say the check must be an import.

**Evidence.** Probe: one child launch gives one subprocess.Popen audit event, so two freeze commands would make five. freeze.py already offers the import route: 'Other code may import this file: verify(require) returns the same findings as "check"'.

**Fix.** Replace P2.4 with: 'The freeze check runs at the start and at the end of every run of `run_checks.py`, and both outcomes are written into the result. `run_checks.py` does it in its own process: it imports `freeze` from the folder root and calls `freeze.verify(require=("spec", "code"))`. It never starts `freeze.py` as a command, because C10.2 allows exactly three process launches.' In P2.5 and P8.4 write 'the freeze check of P2.4' in place of the command.

### PF4 (misleading) PREREG.md : P4.3.2, P4.3.3, P7.6, P8.11 (with freeze.py F1, F9)

**Problem.** P4.3.3 and P7.6 say a failure cannot be rerolled. Before the first registered result that is not enforced. The seed is the sha256 of the bytes of FROZEN_CODE.json, and those bytes include the clock time 'at'. Deleting the file and running `freeze.py code` again on identical code gives a new seed. The seed is known as soon as the file exists, so C9.4 and C9.5 can be tried under it and the freeze redone if they would fail. P8.11 only covers a change after the first registered result, and no VOID condition covers a replaced first code freeze.

**Evidence.** freeze.py cmd_code: doc = {"at": now_utc(), "files": ...}; first_code_sha256() hashes the whole file. Rule F9: 'Before that, nothing in this script pins it: the runner must record its hash in every result.' Rule F7 refuses only while the file exists.

**Fix.** P4.3.2, first sentence: 'The string `"parta-core|" + h`, where `h` is the sha256 hex digest of `json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8")` and `files` is the "files" object of the first `FROZEN_CODE.json`. The "at" time is not hashed, so freezing the same stage-2 bytes again gives the same seed.' Add to P4.3.3: 'Between the stage-2 freeze and the first registered result no check is run under the registered seed: `run_checks.py --dev` takes only the seed of P4.3.1.' Replace P8.11 with: 'The seed in a registered result is not the one P4.3.2 gives; or `FROZEN_CODE.json` was written more than once; or it changed after the first registered result | `freeze.py code` appends one line (file name, sha256, "at") to `FREEZE_LOG.jsonl` each time it writes a freeze file and never rewrites that log. `run_checks.py --registered` refuses unless the log has exactly one line for `FROZEN_CODE.json` whose sha256 is that of the file on disk. It records the seed and that sha256; every later run and the report compare.' (This needs the matching change in freeze.py F1 and F9; the lead decides.)

### PF5 (misleading) PREREG.md : C3 (no part) and C4.9 to C4.11

**Problem.** No check ties a reply to the stream. C3.1 tests the chooser with a stand-in stream and C3.2 tests the stream alone. C4.11 recomputes a record from its own rng fields and C6.7 compares two runs of the same code, so both are the package against itself. C4.9 checks field names only. S16.3 step 2 (the stream's turn is the partner event's ordinal), the stream key in the record and the draw order of S11.7 are therefore untested. Example of wrong code that passes everything: a driver that builds `Stream.for_walk(run_seed, 0, 0)` for every step, so every reply of a session uses the same draws.

**Evidence.** Read of C3.1 to C3.8, C4.1 to C4.12 and C6.7: the only literal stream value is FX4 (one draw, below(12) = 7), which never passes through the walk. `rng.turn`, `rng.key_sha256` and `rng.run_seed` appear in no pass rule.

**Fix.** Add C3.9: '(c) For every reply of W and WC, test code takes its own stream copy (C3.2) with the run seed and turn of P4.6, and goes through the rows in `draw` order. Seed draw: `u = below(the sum of the listed w_int, or the number of candidates if all are 0)`; the smallest-index rule of S11.5 over the listed candidates gives the seed word. Every other row: `u = below(row.p[1])`; the smallest-index rule over the candidate weights that test code computes from RAW by the formula of C2.2, sorted by symbol, gives `row.sym`.' Add C4.13: 'In every record of D1 to D4: `rng.run_seed` is the session's run seed (P4.6.3); `rng.turn == events_before - 1`, the ordinal of the partner line (S16.3 step 2); `rng.walk == 0`; `rng.key_sha256` equals the key of S11.1 from the test-side copy; `rng.draws` equals the number of rows; and the replay of C3.9 reproduces the record's rows.'

### PF6 (undefined) PREREG.md : C3 inputs (b2) and C3.5; FIXTURES.json groups.generators.items.walk_enumeration_c3b.starts

**Problem.** (b2) says the partner line of all voice words makes 'every voice word a candidate and the tape picks each in turn'. A candidate with w_int 0 beside a positive one cannot be drawn (S9.4). The prereg does not say whether the tape visits it. If it does, its mass is 0 and C3.5's 'summed leaf mass divided by the probability of that seed' is 0/0. If it does not, those seed words are never enumerated, although FIXTURES counts one start per voice word (1,005 starts).

**Evidence.** Under the development seed 34 of the 100 c3b corpora have such a word (41 words). Example, c3b corpus 10: lines `d a`, `a d b`, `d c b`, N = 3; candidates (a, 1235585093, 2), (b, 1235585093, 2), (c, 2977044472, 1), (d, 0, 3).

**Fix.** Replace the three inputs of (b2) with: '(i) mode `input_word` with the partner line made of every distinct word of the corpus, sorted, joined by one space. The tape visits only choices whose weight is above 0 (S11.5), so a candidate with `w_int` 0 beside a positive one is not reached here; their number is recorded. (ii) For each such word: mode `input_word` with that word alone as the partner line (one candidate, drawn with weight 1 by S9.5). (iii) Mode `input_word` with the partner line `zz`. (iv) Mode `none`.' In C3.5 write 'divided by the mass of the seed choice, which is above 0 for every seed the tape visits'. Change the FIXTURES sentence to match.

### PF7 (unclear) PREREG.md : C2.3

**Problem.** The first sentence states for every context that the candidate set equals the symbols RAW shows right after x1. The second sentence gives a different set for a seen pair at tau 0/1. For that case the first sentence is false (the candidates are a proper subset whenever the pair narrows the choice), so a check written from the first sentence fails correct code.

**Evidence.** TINY, forward context (love, my), tau 0/1: candidates are cat and dog (FIXTURES tiny.dial_table_love_my, T = 6). RAW shows cat, dog and name after `my`. S8.6 states the two cases separately.

**Fix.** Replace C2.3 with: 'Support. For a one-symbol context, for an unseen pair, and for a seen pair at `tau` above 0: the candidate set equals the set of symbols that RAW shows right after `x1` (in that reading direction). For a seen two-symbol context at `tau = 0/1`: the candidate set equals the set of symbols that RAW shows right after the pair. `[P §6.1 Generation support]`'

### PF8 (undefined) PREREG.md : C10.5 part 1

**Problem.** The scan covers every .py file under parta/, which includes the five vendored files. `parta/vendor/identity_prior/letter_prior.py` has `from alphabet import SIZE, SYMBOLS, normalize`. The bare name `alphabet` is not on the allow-list and is not a `parta` module name, and the vendored file may not be edited. A scan written from the rule as it stands fails C10 on correct code.

**Evidence.** Line 22 of mercy_model_v5/experiments/identity_prior_20261101/letter_prior.py (sha256 03822730…). It is the only import in the five vendored files outside the rule; the others import json, math, os, collections.abc, dataclasses, pathlib, types, typing, enum, unicodedata, __future__ and `.contracts`.

**Fix.** Add to C10.5 part 1: 'The five vendored files are scanned too. One import in them is allowed by name, in that file only: `from alphabet import …` in `parta/vendor/identity_prior/letter_prior.py`; the loader supplies `alphabet` while that file loads (S20.3).'

### PF9 (unclear) PREREG.md : C3 inputs (b1), C3.4, C3.7 part 6, P4.8.3

**Problem.** Several fixture items are named by no check, so it is not stated whether the registered run compares them. Among them is the one fixture that separates the guard rule of S10.7 ('cut even if the boundary symbol would have come next') from a guard that draws first: guard_cuts.line_of_exactly_maxlen_words. C3.7 part 6 as worded ('sampled maxlen words and drew no END') is also satisfied by the wrong guard.

**Evidence.** Items with no check naming them: guard_cuts.line_of_exactly_maxlen_words and a_b_a_maxlen_3_all_starts; mixed.same_line_in_two_classes; c8_degenerate.one_line; seed_rule.my_my_dog_repeated_word, i_love_my_dog_four_candidates, wordless_dots, wordless_empty_string; tiny.dial_table_backward_name_my; 34 of the 36 tiny enumerations (seeded starts and tau 1/2); 5 of the 9 tiny ledgers. On the line `a b c d` at maxlen 4 my enumeration gives one leaf `a b c d`, cut_fwd, mass 1, exact_prob 0; a draw-first guard would give it uncut.

**Fix.** Add to (b1): 'the one line `a b c d` from `START` at `tau` 0/1, `maxlen` 4 (FX8 `line_of_exactly_maxlen_words`); `a b a` at `maxlen` 3 from `START` and with the partner lines `a` and `b`, at each `tau` (FX8 `a_b_a_maxlen_3_all_starts`).' Add to C3.4: 'on the line `a b c d` at `maxlen` 4: one leaf of mass 1 with `cut_fwd` true, `whole_line.seed` true, X = 0 with the end open, and `exact_prob` 0.' Replace C3.7 part 6 with: '`cut_fwd` is true exactly when the forward half has `maxlen` words. When it is false the forward half has fewer than `maxlen` words and its last row is `END`. The same holds for `cut_bwd`, the backward half and `START`.' Add to P4.8.3: 'Every item of `FIXTURES.json` outside the group `build_spec_s21_comparison` is compared in the registered run by the check its group serves in P4.8.2, in the form that check uses for the items it names. `run_checks.py` records the number of items compared per group; it must equal `meta.counts`.'

### PF10 (unclear) PREREG.md : C8 table (new row); C1b.2, C7.1, C6.4

**Problem.** In every corpus and session of the prereg the order in which lines are learned equals their order in the log. So the rules that depend on the difference cannot fail: S5.13 (source lists in learned order), S6.2 (`learned` index), S4.9 with choice D 6 (first-seen is the smallest (lid, index), not the first learned). A build that sorts source lists by line id, or takes first-seen by learning order, passes every check. The log allows the difference (S3.7: a `partner:human` line with `on_answer` followed by a line with `now`).

**Evidence.** The scripted driver answers each partner line at once, so learned order is id order in D1 to D4 and C6.7; all corpora use `learn` `now`. My computation of the proposed case: learned [[0, E00000000], [1, E00000002], [2, E00000001]]; heard forward cell c_0[(), hal] with sources [[E00000002, 1], [E00000001, 2]]; heard case row [partner:human, hal, HAL, 2, E00000001, 2]; canonical bytes 4,628 long, sha256 b6740fd8ae022d3d8e7645b6f2393a4d4570eb9691341241d3ac0e811f707084 (from my implementation, so the lead should have fixtures_build.py produce it).

**Fix.** Add row C8.17: '**C8.17** learned order differs from log order (S3.9, S4.9, S5.13, S6.2) | Four lines appended with `LineLog`, no driver: `E00000000` `seed` `Hal x` (`now`); `E00000001` `partner:human` `b HAL` (`on_answer`); `E00000002` `partner:human` `HAL c` (`now`); `E00000003` `self` `hal x`, `answers` `E00000001`, `status` `ok`. | `learned` is `[[0, E00000000], [1, E00000002], [2, E00000001]]`; `N` 3; `df[hal]` 3. The heard forward cell `c_0[(), hal]` has the source list `[[E00000002, 1], [E00000001, 2]]`. The heard `case` row for `hal` is `[partner:human, hal, HAL, 2, E00000001, 2]`. Replay of the file gives the canonical bytes of the live tables, and they equal the FX13 value.' Add the item to FIXTURES group c8_degenerate.

### PF11 (unclear) PREREG.md : P4.9.1, P8.9, P8.13

**Problem.** A registered run that stops before writing its result leaves no line in results/RUN_HASHES.jsonl. P8.9's mechanism reads only that file, so the next `--registered` starts with no refusal and no VOID note. P8.13's mechanism ('no CHECKS file exists for the run folder') needs a link between run folder and result that P4.9 does not define. The seed is fixed, so this cannot change a statistical outcome, but a stopped registered run can go unreported.

**Evidence.** P4.9.1 appends to RUN_HASHES.jsonl only after the result file is written. P4.9.2 lists no run-folder field.

**Fix.** Add to P4.9.1: 'Before its first check `run_checks.py` appends a start line to `results/RUN_HASHES.jsonl`: mode, UTC stamp, `BASE` and the name of its run folder under the local folder. The line it appends at the end carries the same stamp.' P8.13 mechanism: 'A start line in `results/RUN_HASHES.jsonl` with no result line of the same stamp. The run folder it names is kept.' P8.9 mechanism: '`run_checks.py --registered` reads `results/RUN_HASHES.jsonl` and refuses if it holds a registered start line, with or without a result, and no amendment or VOID note is dated after it.'

### PF12 (misleading) fixtures_build.py : line 2367, group_spec_comparison (FIXTURES.json groups.build_spec_s21_comparison.build_spec_sha256_when_copied)

**Problem.** The sha256 of BUILD_SPEC.md 'when copied' is a literal typed into the builder. It is never compared with the file. BUILD_SPEC.md must still change before the freeze (the drafters' own open items), and after any edit a rebuild writes the old hash again and still says all_agree true, with the S21 numbers not re-read.

**Evidence.** grep: the literal "dddf7cf459311cefc0a952f83bb78899a0e33137fc35af2791957df6c237a8e7" is at line 2367 and the script never reads BUILD_SPEC.md. Today it happens to equal the file on disk.

**Fix.** In group_spec_comparison: `S21_COPIED_FROM = "dddf7cf4…37a8e7"`; `now = sha256_hex((ROOT / "BUILD_SPEC.md").read_bytes())`; `if now != S21_COPIED_FROM: raise SystemExit("BUILD_SPEC.md has changed since its S21 numbers were copied (now %s). Read S21 again, correct the printed column, then update S21_COPIED_FROM." % now)`; write both hashes into the group.

### PF13 (minor) FIXTURES.json : item `source` maps in groups surface, seed_rule, canonical_bytes and the corpus items (built by scripts/fixtures_build.py); PREREG.md P4.8.1

**Problem.** P4.8.1 says 'Each value names its source'. Every item has a `source` entry, but some expected values that checks compare have no key of their own in it, so their source is only implied.

**Evidence.** Scan of the 157 items: `fallbacks` and `from_heard` in all 11 surface items (the source map names only case_rows, sep_rows, text); `N`, `total` and `seed_draws` in the seed_rule items; `bytes` and `rows` in the 3 canonical_bytes items (only sha256 is named); `learned` in the corpus items of tiny, overlap, mixed and seed_rule. main() only checks that an item has a `source` key.

**Fix.** In fixtures_build.py add to the source maps: surface `"fallbacks": "hand rule S14.5, S14.6 (restore_spec)"`, `"from_heard": "hand rule S14.3 (restore_spec)"`; seed items `"N": "adapt:N_df"`, `"total": "adapt:seed"`, `"seed_draws": "hand rule S9.7"`; canonical_bytes `"bytes": "adapt:canonical"`, `"rows": "adapt:canonical (row counts)"`; corpus items `"learned": "adapt:N_df"`. Or change P4.8.1 to 'Each item names the source of its values'.

### PF14 (minor) PREREG.md : P9.2 and P7.5

**Problem.** P9.2 says a FAIL of C9.3, C9.4 or C9.5 is written with its a-priori false-fail rate. C9.3 has no computed rate (stated under C9), and P7.5 lists rates for C9.4 and C9.5 only. The verdict line for a C9.3 FAIL is therefore undefined.

**Evidence.** C9 'A-priori false-fail rates': 'C9.3 has no computed rate.'

**Fix.** P9.2: 'A FAIL of C9.4 is written `FAIL (statistical part; a-priori false-fail rate 1.0%)`, of C9.5 `FAIL (statistical part; a-priori false-fail rate at most 0.7%)`, and of C9.3 `FAIL (statistical part; no a-priori rate was computed)`. Each counts as FAIL.' P7.5, in the brackets: '(1.0% for C9.4, at most 0.7% for C9.5; none was computed for C9.3)'.
