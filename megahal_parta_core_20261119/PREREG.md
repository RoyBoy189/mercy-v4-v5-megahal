# PREREG: Part A core, instrument checks C0 to C10

| | |
|---|---|
| Date | 2026-11-19 (draft); changed 2026-11-20 (see "Changes between this draft and the freeze" below); go given 2026-11-20 |
| Status | Stage-1 document. It is a draft until FROZEN_SPEC.json exists and frozen after that. |
| What it registers | One run of the checks C0, C1, C1b and C2 to C10 on the code that `BUILD_SPEC.md` specifies |
| Build spec | `BUILD_SPEC.md` in this folder (clauses cited as `S7.3`) |
| Source proposal | `megahal_study_20261115/PROPOSAL_DETAILED_LOGIC_AND_FORMULAS_20261115.md`, sections 1 to 3.11 and 6.1, sha256 `547e2251c85eb575ee957bfb582c8614edeab542fc937b78d2a15f28d24e7f32` (93,947 bytes). It is not edited. |
| Folder | `c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/` (called **the folder**) |
| Local data folder | `C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119/` (called **the local folder**; outside OneDrive; it is made by hand at step 0c, before the stage-1 freeze) |

Roy's go for the build and the one registered run:

GO (Roy, 2026-11-20, verbatim): "ok lets make the design" - confirmed as the go the same day when the lead asked (P14.4).

**Changes between this draft and the freeze.** Every change made after Roy reads the draft
and before the stage-1 freeze is listed here, as the house preregs do.

- **2026-11-20: Roy's decisions on the nine points of P14.** Roy read the draft. Its nine
  open points were settled before the go: by his two messages as the lead reads them and,
  for part of point 3, by the lead's amendment D-B. P14 quotes his words and gives the
  lead's reading of them (D-A to D-D). Those two messages were not the go. The go came in
  a third message later that day (P14.4; the third item of this list). The changes made
  with this edit, all in this file:
  1. **Two parts of C9 are now calibration read-outs.** The same-corpus split (C9.4 in the
     draft) and the null calibration (C9.5 in the draft) are no longer pass rules. They
     are the read-outs P6.12 and P6.13, each with an expected range stated here before
     the run. A value outside its range is reported as `OUTSIDE_RANGE` and comes to Roy.
     It is not a FAIL and changes no verdict (D-A).
  2. **C9.3 keeps only its strongest case as a pass rule:** every line of one group
     altered (`f` = 1). The cases `f` = 1/2 and 1/4 and the ordering of the three
     statistics are the read-out P6.11, with the draft's pass rules as their expected
     ranges. P6.7 (`f` = 1/10) is kept, with no range. This is the lead's amendment
     (D-B).
  3. **How ids are kept.** A part that stopped being a pass rule moved to P6 under a new
     id. Its old id stays under C9 as a one-line pointer. No clause was renumbered.
  4. **New words.** A calibration read-out is reported with `WITHIN_RANGE`,
     `OUTSIDE_RANGE` or `NO_RANGE`. These are not check verdicts (P0.4, P6.14, P9.6).
  5. **C9.7 gained exact parts**, so that the permutation test is still tested without
     chance: the p-value is recomputed from the counts, the permuted labellings that
     check code builds with the package's `shuffle` must keep the group sizes, and the
     full repetition of a test is made on five null data sets as well as on the planted
     case the draft named (C9.7 parts 1 to 3; DP 15). A fifth part, a case where every
     permutation ties, was added the same day (C9.7 part 5; DP 16; the second item of
     this list).
  6. **Clauses brought into line:** P0.2 (two new source tags), P0.4, P4.9.2, the opening
     of P5, C9 (its opening, C9.3 to C9.7 and the notes under them), the opening of P6,
     P6.7, P6.11 to P6.14 (new), P7.5, P9.1, P9.2, P9.6 (new), P11.2 (items 7 and 11),
     P11.4, P11.5, P12.1 (DP 9, DP 15) and P14 (rewritten as a record).
  7. **Seed mode `input_word`** is approved for the offline instrument, beside mode
     `none`. No rule changed. Proposal decision 6 stays open (D-C; P11.2 item 7).
  8. **The other seven points of P14** are accepted as drafted. No rule changed (D-D).
  9. **Where this departs from the approved plan.** `design/APPROVED_PLAN_20261119.md`
     lists "same-corpus split not flagged; null calibrated" under what must hold for C9,
     and says that a chance FAIL of C9's two statistical parts stands. For those two
     parts Roy's decision replaces both. The planner's design
     (`design/DESIGN_PLANNER.md`, section 4, 9c) makes `f` = 1/2, `f` = 1/4 and the
     ordering pass rules; the lead's amendment replaces that. The files under `design/`
     are a record and are not edited.

  No other stage-1 file that existed then changed on 2026-11-20. The eleven stage-1 files
  that step 0c writes (P3.1, P3.4, P3.5) did not exist when these edits were made.
  `BUILD_SPEC.md`, `FIXTURES.json`,
  `freeze.py`, `pytest.ini` and the four scripts do not say that C9.3, C9.4 or C9.5 is a
  pass rule, and none states the rule for a statistical FAIL.

- **2026-11-20: corrections after an independent check of that edit.** A verifier read
  the edit above and reported ten findings, X0 to X9. The lead ruled on them the same
  day. The rulings are the lead's, not decisions of Roy's. The corrections were written
  into this file after Roy gave the go (the next item) and before the stage-1 freeze.
  One of them adds a pass rule (item 1). The changes, all in this file:
  1. **C9.7 has a fifth exact part:** a case of four one-line blocks in which every
     permutation ties, so `count_ge` must be 99 of 99 and `p` must be 1.0. It tests the
     labellings `permutation_test` itself makes, and its `>=`. Part 3 tests only the
     labellings check code builds, and its title now says so (X0; the opening of C9.7 and
     its parts 3 and 5, "What a pass of each part shows" and "Independent backing" under
     C9; DP 16; item 5 of the first entry of this list; P11.4; P11.5; one word in P14.3
     point 8).
  2. **The lead's amendment D-B is marked more plainly as the lead's.** Roy has not said
     yes or no to it in words (X1; the opening of P14, and D-B in P14.2).
  3. **DP 15 and DP 16 are confirmed by the lead** (X2; P0.2, P12.1, the last paragraph
     of P14.3).
  4. **An exception in a fit of a read-out** makes C9 FAIL, as P5 says for every
     exception inside a check (X3; the paragraph before P6.11).
  5. **Wording corrected, no rule changed:** the "Why" of DP 15 (X4); the definition of
     a calibration read-out in P0.4 and P11.2 item 11 (X5); the first sentence of P6.7
     (X6); the G1 row of P12.3 (X7); what `OUTSIDE_RANGE` means, said in place under C9
     (X8); the Date row of the header (X9).
  6. **P7.5: the path for a code defect found behind an `OUTSIDE_RANGE`** is now a
     paragraph of its own. It carried the tag of Roy's decision. It is the lead's: it
     follows from P10.5, P7.2 and P7.3. P0.2 gained the tag `[L; from …]` for it.

- **2026-11-20: the go.** Roy gave the go on 2026-11-20, after the nine points were
  settled. It is quoted on the GO line above and in P14.4, with the question the lead
  asked before taking it as the go. Changed with it: the GO line (it was a placeholder
  until then), the Date row, the first item of this list, the opening of P14, P14.1 (a
  pointer), P14.2 (its opening, and D-B), P14.3 point 6, P14.4 (new) and the G10 row of
  P12.3. Only this file changed.

- **2026-11-20: eight wording corrections from the last check before the freeze.** An
  independent verifier read this file with the go written in and made a trial freeze on a
  scratch copy of the folder. It found no defect that had to be fixed before the freeze,
  and listed nine wording points. The lead applied eight of them by hand before the
  stage-1 freeze. They had no independent pass of their own. No rule changed. They are:
  the sentence about other stage-1 files at the end of the first entry of this list; the
  clause list of item 1 of the second entry; one sentence added to P4.8.1; "its word or
  words" in P4.9.2; the opening of C9.7; the reason given for DP 16 in the P12.1 intro; the
  DP 15 row of P12.1; and one paragraph added at the end of P14.4. The ninth point asked
  for a kept copy of the findings X0 to X9. It is
  `design/REVIEW_GO_X0_X9_AND_PREFREEZE_20261120.md`, which
  `design/DESIGN_MANIFEST_0B.json` lists. Only this file changed.

Step 0b had four review rounds, and all four were part of drafting: the three reviews
(`design/REVIEW_0B_SPEC.md`, `design/REVIEW_0B_PREREG_FIXTURES.md`,
`design/REVIEW_0B_SCRIPTS.md`), then ten verifier findings, then eight notes that the lead
ruled on, then eight findings of the final verification. Each round's record is a file under
`design/` that `design/DESIGN_MANIFEST_0B.json` lists. The corrections from all four rounds
were made on 2026-11-19, before the draft went to Roy. They are part of the draft. P12.3
lists the lead's rulings behind them. The last eight corrections were applied by the lead
and had no independent pass of their own.

---

## P0 · How to read this file

- **P0.1** Rules are numbered clauses (`P7.3`, `C4.2`). Amendments and the report cite them by number.
- **P0.2** Each rule carries a source tag:
  - `[L Tn]` is item n of the lead's binding triage of the critics' findings (T1 to T22).
  - `[L Gn]` is item n of the lead's rulings of 2026-11-19 on the three step-0b reviews
    (G1 to G13; P12.3 lists them). A finding of those reviews is named `PF…`
    (`design/REVIEW_0B_PREREG_FIXTURES.md`), `SC…` (`design/REVIEW_0B_SCRIPTS.md`) or `SP…`
    (`design/REVIEW_0B_SPEC.md`).
  - `[L plan]` is the approved plan (`design/APPROVED_PLAN_20261119.md`).
  - `[PL]` is the planner's design (`design/DESIGN_PLANNER.md`, section 4 or 5).
  - `[S…]` is a clause of `BUILD_SPEC.md`.
  - `[P §x]` is section x of the proposal.
  - `[DP n]` is a choice made by the drafter of this file to fill a gap. All are listed in
    P12. The lead confirmed DP 1 to DP 14 on 2026-11-19. DP 15 and DP 16 were made and
    confirmed on 2026-11-20 (P12.1).
  - `[R 20261120 D-x]` is a decision Roy made on 2026-11-20 on the nine points of P14, as
    the lead reads his words. `D-x` is the point of that reading: D-A, D-C or D-D (P14.2).
    P14.1 quotes the words themselves.
  - `[L D-B]` is the lead's amendment of 2026-11-20 to those decisions (P14.2, point D-B).
    It is the lead's, not Roy's.
  - `[L; from …]` is a rule the lead wrote on 2026-11-20 that follows from the clauses of
    this file named after "from". It is the lead's, not Roy's. Only the third paragraph
    of P7.5 carries it.
- **P0.3** Terms defined in `BUILD_SPEC.md` S2 keep their meaning here (line, word, class,
  voice, heard, cut, scored sequence `z`, X, footprint, record, canonical bytes, replay, bpc,
  block, cue). Terms new to this file are defined where they first appear and collected in P4.
- **P0.4** A **check** has a pass rule. A **read-out** is a number that is reported and has no
  pass rule (P6). An assert labelled **true by construction** cannot fail whatever the code
  does right or wrong elsewhere; it is kept, labelled, and not counted as evidence. `[L T14]`

  A **calibration read-out** is one of the read-outs of the voice measure P6.7 and P6.11
  to P6.13. For P6.11 to P6.13 the expected ranges are stated in this file before the
  run; P6.7 has none. Each is reported with its values and one word for each stated
  range, `WITHIN_RANGE` or `OUTSIDE_RANGE`; P6.7 carries `NO_RANGE` (P6.14). These
  words are not check verdicts. A value outside its range is not a FAIL and changes no
  verdict (P7.5, P9.6). `[R 20261120 D-A]`
- **P0.5** "Test code" and "test-side" mean code under `tests/` that the checks call. It is
  written for the checks and is not part of the instrument. Where a check needs independence,
  the test code named there must not read the package's tables (C10.6 enforces this).

---

## P1 · Purpose

- **P1.1** This is an instrument check. The one question is: does the code compute what
  `BUILD_SPEC.md` says it must compute, on the inputs named here? `[L plan §6]`
- **P1.2** There is no hypothesis about reply quality, voice, identity or conversation. No
  number produced here is a finding about any of them.
- **P1.3** No LLM is used anywhere: not in the package, not in the checks, not to judge any
  output. No network is used. Claude runs no git. `[L plan, house rules]`
- **P1.4** The registered run happens once, after the stage-2 freeze (P2). Everything before
  it is development and is labelled as such in every result file.

---

## P2 · What is frozen, and the commands

Freezing means: the sha256 of each listed file is written into a freeze file, and the
freeze check later reports every listed file that differs, is missing, or has an unlisted
file beside it. A frozen file is never edited. A change goes in a dated amendment (P7, P10).
Rules named `F1` to `F15` are the rules in the docstring of `freeze.py`.

- **P2.1** **Stage 1** is frozen at step 0c, after Roy's go is quoted above and before any
  package code exists. It covers: `[L T19]`

| Group | Files |
|---|---|
| Rules | `BUILD_SPEC.md`, `PREREG.md`, `FIXTURES.json` |
| Freeze and test configuration | `freeze.py`, `pytest.ini` |
| Every script that produced a stage-1 file | `scripts/copy_oracles_0a.py`, `scripts/vendor_copy.py`, `scripts/build_pool_sample.py`, `scripts/fixtures_build.py` |
| Manifests | `oracles/ORACLE_MANIFEST.json`, `design/DESIGN_MANIFEST.json`, `design/DESIGN_MANIFEST_0B.json`, `parta/vendor/VENDOR_MANIFEST.json`, `corpus/CORPUS_MANIFEST.json` |
| Vendored files (5) | the five files of table P3.1 under `parta/vendor/` |
| Oracles | every file under `oracles/` at the time of the freeze: the 75 files listed in `oracles/ORACLE_MANIFEST.json` (4 executed, 71 evidence only) and the manifest |
| Corpus files (4) | `corpus/personality_default.txt`, `corpus/pool_sample_v1.jsonl`, `corpus/pool_cues_v1.jsonl`, `corpus/pool_voicecheck_v1.jsonl` |

  That is 98 files: the 23 files of the other six rows, which `freeze.py` names one by one,
  and the 75 oracle files. The two design manifests record the sha256 of the files under
  `design/` that they list. Those files are not frozen one by one; `freeze.py spec` checks
  them against the two manifests once (F6d, F14).

  `oracles/` and `corpus/` are closed at the stage-1 freeze: no file may be added under
  either afterwards, and the freeze check reports one as `extra` (F11). So the code that
  loads the oracles is stage-2 code and lives under `tests/`, never under `oracles/`
  (S20.4). (This differs from the planner's file tree, which had `oracles/load.py`.)
  `[L G6]`
- **P2.2** **Stage 2** is frozen after the independent review (plan step 12) and before the
  registered run. It covers every file under `parta/`, `scripts/` and `tests/` that stage 1
  does not cover (so: the package, `scripts/run_checks.py`, `scripts/run_readouts.py`,
  `scripts/child_determinism.py`, the tests and the oracle loader); `FROZEN_SPEC.json`
  itself, so that the code freeze pins the spec freeze; and every `AMENDMENT_<tag>.md` and
  `AMENDMENT_<tag>.json` that exists in the folder (F4). No file under `oracles/` or
  `corpus/` is a stage-2 file. `[L T19, G6, G7]`
- **P2.3** Commands. `<python>` is the pinned interpreter (P3.6). The freeze commands are
  those of `freeze.py`.

  ```
  <python> -I -B -X utf8 freeze.py spec     stage 1: writes FROZEN_SPEC.json. Refused if it exists,
                                            or while the GO line above is still the placeholder.
  <python> -I -B -X utf8 freeze.py code     stage 2: writes FROZEN_CODE.json. Refused if it exists.
  <python> -I -B -X utf8 freeze.py code --amendment AMENDMENT_<tag>.md
                                            after an amendment: writes FROZEN_CODE_<tag>.json (P10).
                                            Refused if AMENDMENT_<tag>.json does not exist.
  <python> -I -B -X utf8 freeze.py check --require spec,code
                                            verifies both stages against the freeze in force
                                            (a command for a person; run_checks.py never runs it, P2.4)
  <python> -I -B -X utf8 scripts/run_checks.py --dev          development run, seed of P4.3
  <python> -I -B -X utf8 scripts/run_checks.py --registered   the registered run
  ```

  A freeze file has the form `{"at": <UTC time>, "files": {name: sha256}}`. `[PL §5]` A
  freeze written after an amendment has two more keys, `amendment` and `supersedes` (F8).

  `freeze.py spec` and `freeze.py code` each print the sha256 of the freeze file they wrote.
  `freeze.py code` also prints the value `h` of P4.3.2. **The printed values are copied into
  the hand-off to Roy on the day of each freeze.** That copy is the record that a freeze was
  not made twice: a freeze file that is deleted can be written again by the same command,
  and `freeze.py` cannot detect that. `freeze.py` keeps no log of its freezes. `[L G4]`
- **P2.4** The freeze check runs at the start and at the end of every run of
  `run_checks.py`, and both outcomes are written into the result. `run_checks.py` does it
  in its own process: it imports `freeze` from the folder root and calls
  `freeze.verify(require=("spec", "code"))`. It never starts `freeze.py` as a command,
  because C10.2 allows exactly three process launches. The check passes when the returned
  `ok` is true. In a development run made before the stage-2 freeze the outcome names the
  code stage as not frozen. That is recorded, and it is not the mismatch of P8.4.
  `[L plan §6; L G9; PF3]`
- **P2.5** `run_checks.py --registered` must refuse to start unless the freeze check of
  P2.4 passes. `[L T6]`
- **P2.6** Pytest is for development only. It never produces the registered result. It runs
  from the folder, under the pinned interpreter and its flags, as: `[L T1, G5]`

  ```
  PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
  <python> -I -B -X utf8 -m pytest --basetemp "<local folder>/pytest_basetemp"
  ```

  `pytest.ini` holds the other settings, the same ones S20.9 lists:

  ```
  testpaths = tests
  addopts = -p no:cacheprovider -p no:capture -p no:logging
  pythonpath = .
  ```

  - `-p no:cacheprovider` stops pytest writing a `.pytest_cache` folder into the folder.
  - `-p no:capture` turns pytest's output capture off. With capture on, pytest 8.4.2 on
    this machine makes temporary files in `%TEMP%`, calls `socket.gethostname()` and starts
    `cmd.exe`: a write outside the two folders, a socket event and an extra process. So
    test output is printed, not captured, and the fixtures `capsys` and `capfd` cannot be
    used: a test that asks for one fails at set-up with `AttributeError`.
  - `-p no:logging` turns pytest's logging plugin off. That plugin opens the null device
    (`\\.\nul`) for writing once at start-up, which is an open for writing outside the two
    folders. So the fixture `caplog` cannot be used either: reading its records raises
    `KeyError`.
  - `pythonpath = .` puts the folder root on `sys.path` for the tests, because `-I` leaves
    it off. A test can then import `parta` and `freeze`.
  - Pytest deletes its `--basetemp` folder at every start, so it must be that
    `pytest_basetemp` subfolder and never the local folder itself.
  - Pytest does not make the parent of `--basetemp`. The local folder must exist before the
    first pytest run; it is made by hand at step 0c, before the stage-1 freeze.
  - With these settings an audit-hook run of this command, made on 2026-11-19 in a scratch
    copy of the folder, saw no open for writing outside the two folders, no socket event
    and no process launch (P11.4).

  Under pytest the module audit of C10 (parts C10.3 and C10.4) is skipped, and the result
  of C10 says so in words.

---

## P3 · Inputs

All hashes below are sha256 over raw bytes. Unless a row says otherwise they were computed
on 2026-11-19 from the files on disk while drafting. `freeze.py spec` records them again at
the freeze; a difference at that point must be explained in "Changes between this draft and
the freeze".

- **P3.1** **Vendored files.** Copied byte for byte by `scripts/vendor_copy.py` at step 0c,
  before the stage-1 freeze. Paths in the left column are relative to the repository root
  `c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/`. The script also writes
  `parta/vendor/VENDOR_MANIFEST.json` (layout in S19.8). `[S20.3]`

| Source | Copy under `parta/vendor/` | sha256 | Bytes |
|---|---|---|---|
| `mercy_model_v5/src/mercy_v5/events.py` | `mercy_v5_min/events.py` | `bff13d9bc5d07c141ecae921ac8749794d092ceecb1ea3b29133849ab1aa76fb` | 7,712 |
| `mercy_model_v5/src/mercy_v5/contracts.py` | `mercy_v5_min/contracts.py` | `30498d28bf15d3e4fb38df15b2e23fdaee5a3247867d9babd7538651fbb0ab18` | 4,274 |
| `mercy_model_v5/experiments/identity_prior_20261101/letter_prior.py` | `identity_prior/letter_prior.py` | `03822730609b9694466cc02aff889ea32a52231878d52cbf47dcc38020bba528` | 5,270 |
| `mercy_model_v5/experiments/identity_prior_20261101/alphabet.py` | `identity_prior/alphabet.py` | `2288a63256375a5b8ccf1a6def135db10ef87ffa7264bf1656ccda4ce499e27c` | 1,044 |
| `megahal_study_20261115/megahal/segment.py` | `megahal_port/segment.py` | `a139b8c7426194ddcb00d02996285e540374fc32e9050cad4e03ec9d275e1644` | 833 |

- **P3.2** **Executed oracles.** Already in the folder (step 0a). Hashes are those of
  `oracles/ORACLE_MANIFEST.json`; the four files on disk were hashed again while drafting and
  match. `[L T18]`

| File | sha256 | Bytes | Used as |
|---|---|---|---|
| `oracles/ref2.py` | `072bdebc23f4b97cbc081923ce319fed77f4e51f584f530c909896b46e7df95e` | 14,978 | the proposal's reference script (called **REF**): `Tab.P`, `Tab.G`, `bits_per_word`, `p_fwd_from_start`, `p_seeded`, `ledger_fwd`, `ledger_seeded`, `min_switches_dp` |
| `oracles/ref2_output.txt` | `170aac2b04813773e7f331e3c3db4074582bdddf145a7307f0875cac284b1be5` | 4,741 | REF's saved printed numbers (CRLF line ends) |
| `oracles/v3check_rederive3/core.py` | `41f1df18ffece858d58761879155383097f952881e1e7954b76f9b6379580187` | 10,904 | the independent checker build (called **CHK**): `ClassTables`, `G`, `exact_prob`, `SrcIndex`, `X_greedy`, `X_brute_cuts`, `X_brute_assign` |
| `oracles/v3check_rederive3/walks.py` | `f76cd3fb8109e438b882c60c6b640b11419bfb4016f4ffb1b824392dafbfd7fd` | 12,994 | CHK `seed_weights` only |

- **P3.3** **Evidence-only oracle files.** 71 files under `oracles/evidence/`, each with its
  hash in `oracles/ORACLE_MANIFEST.json` (27,701 bytes, sha256
  `4e0d505d4a4186bd5b058e5009fca2f1cf777dd1abb949662c43418f037ec851` as drafted). No check
  imports or executes them.
- **P3.4** **Corpus sources.**

| Source | sha256 | Bytes | Becomes |
|---|---|---|---|
| `megahal_study_20261115/fixtures/personality_default.txt` | `0eba71383012cab3031349cefda2c01b833ec6037eed954a5b3ff4f0a25d5c53` | 20,435 | `corpus/personality_default.txt`, a byte copy (CRLF line ends, 349 lines) `[S19.1]` |
| `mercy_model_v4/experiments/ctp/pool/pool.jsonl` (called **the pool**) | `877cca2a66d9c64790b36676feb376abd36e21260d25cbb7ce997ac88af45945` | 49,537,811 | the three pool sample files of P3.5 |

- **P3.5** **Pool sample files.** `scripts/build_pool_sample.py` writes them at step 0c,
  before the stage-1 freeze, by the rule of S19.3 to S19.6:
  1. Check the pool's sha256 against P3.4. Stop on a mismatch.
  2. Group the pool's rows by `(corpus, dialogue_id)`. Rank the dialogues by
     `sha256("parta-pool-sample-v1|" + corpus + "|" + dialogue_id)`: lower-case hex digest,
     ascending; a tie goes to the smaller `(corpus, dialogue_id)` (S19.3). The pool has no
     tie.
  3. Turn each dialogue into lines by utterance index `u` (S19.4 rules 1 and 2), one line
     per distinct `u`, in order of `u`. Class is `seed` for odd `u` and `partner:human` for
     even `u` (S19.4 rule 3). A dialogue that starts at an unusual `turn_idx` is kept
     (S19.4 rule 4). The pool's `direction` field is not used (S19.4 rule 6). `[L T8, G9]`
  4. Write ranks 0 to 999 to `corpus/pool_sample_v1.jsonl` (the scale corpus **Q**), ranks
     1000 to 1199 to `corpus/pool_cues_v1.jsonl` (cue lines), ranks 1200 to 4799 to
     `corpus/pool_voicecheck_v1.jsonl` (3,600 dialogues, the blocks of C9). One JSON object
     per line with the keys `corpus`, `dialogue_id`, `utt`, `class`, `text`, in rank order
     and then `u` order, in the exact byte form of S19.6 (sorted keys, compact separators,
     UTF-8, one LF after every line).
  5. Write the rule, the counts per corpus and per first `turn_idx`, and the sha256 and byte
     count of each of the three files into `corpus/CORPUS_MANIFEST.json` (layout in S19.8).
     The script stops if the cue file has fewer than 1,000 lines, and it writes
     `min_lines_required` 1000 for that file.

  **The record of their hashes is `corpus/CORPUS_MANIFEST.json`, written at step 0c and
  frozen at stage 1.** They are not registered here by hash, because this file was drafted
  before the three files were written. The checks need at least 1,000 lines in the cue file
  (P4.6.5) and exactly 3,600 dialogues in the voice-check file (C9); both counts must be
  seen in `CORPUS_MANIFEST.json` before the freeze.

  For orientation only: on 2026-11-19 the builder's `--dry-run`, which writes nothing,
  printed what it would write.

| File | Dialogues | Lines (`seed` / `partner:human`) | Bytes | sha256 it would have |
|---|---|---|---|---|
| `corpus/pool_sample_v1.jsonl` | 1,000 | 7,780 (3,890 / 3,890) | 1,243,066 | `335fb83540aae221f78482374d86d894c9a9ef1564001159e95ec1805dfa9bd6` |
| `corpus/pool_cues_v1.jsonl` | 200 | 1,534 (767 / 767) | 243,946 | `4fdfafd0c2e9863b249333dc4c4eed2996d6a5832318e822ff1e68ceec9df10d` |
| `corpus/pool_voicecheck_v1.jsonl` | 3,600 | 26,878 (13,439 / 13,439) | 4,335,016 | `a937bcf248c3bc033855c4afd666d548e9cf69614aedb60af408ba69fb56964f` |

  None of the three has a line with no word. Six dialogues start at an unusual `turn_idx`,
  all in the voice-check file. A separate scratch probe written from the rule above gave the
  same line counts, and two step-0b reviewers rebuilt the three files with their own code
  and got the same bytes.

  The two manifests of step 0c, also for orientation only. Both prep scripts were run for
  real in a scratch copy of the folder on 2026-11-19 (either run order gives the same
  bytes):

| File | Bytes | sha256 it would have |
|---|---|---|
| `corpus/CORPUS_MANIFEST.json` (sections `seed` and `pool`, four rows in `files`) | 11,489 | `76b5f04df3999ab2fc1245d2b684e10a29e3b94b32ade68d22f38acccb89737b` |
| `parta/vendor/VENDOR_MANIFEST.json` (five rows in `files`) | 2,368 | `19155508ae377a86f8cb91b6cff7811c5c48a1da22f9ac998ce4c41ef4139c11` |

  A manifest's hash changes whenever a prep script changes a word it writes into the
  manifest; the three sample files do not depend on that. If step 0c gives other hashes
  for any of the five files above, the difference must be explained in "Changes between
  this draft and the freeze".
- **P3.6** **Interpreter.** `C:/Users/roypo/miniconda3/envs/mercy311new/python.exe`, always
  with the flags `-I -B -X utf8`. Observed while drafting:

| Item | Value |
|---|---|
| `sys.version` | `3.11.13 \| packaged by conda-forge \| (main, Jun  4 2025, 14:39:58) [MSC v.1943 64 bit (AMD64)]` |
| `sys.platform`, `sys.getwindowsversion()[:3]` | `win32`, `(10, 0, 19045)` |
| `unicodedata.unidata_version` | `14.0.0` |
| `sys.flags` under the house flags | `isolated=1`, `dont_write_bytecode=1`, `utf8_mode=1`, `safe_path=True`, `ignore_environment=1`, `no_user_site=1`, `hash_randomization=1` |
| sha256 of `python.exe` | `50bfb90ee93bb0cb51175b546f133798dfe4b778677d95d81391e7bf6d85e5ac` |
| pytest (development only) | 8.4.2 |

  `-I` does not stop the environment's `.pth` files from running. Three exist in
  `Lib/site-packages`: `coloredlogs.pth` (sha256 `dda83a85…e39536`, 147 bytes),
  `distutils-precedence.pth` (`2638ce9e…f5d224`, 151 bytes), `pywin32.pth`
  (`d902584a…44fe4d`, 185 bytes). They add `site-packages` and three pywin32 folders to
  `sys.path` and load the modules of P3.7. The house flags are not changed to avoid this.
  `[L T1]`
- **P3.7** **The frozen list of interpreter start-up modules.** `[L T1]` A start-up module
  **from site-packages** is a module in the first-statement snapshot (C10.3) whose
  `__file__`, or any entry of whose `__path__`, lies under
  `C:\Users\roypo\miniconda3\envs\mercy311new\Lib\site-packages`. The frozen list is exactly
  these three names:

| Module | Where it comes from |
|---|---|
| `_distutils_hack` | `Lib\site-packages\_distutils_hack\__init__.py`, loaded by `distutils-precedence.pth` |
| `pywin32_bootstrap` | `Lib\site-packages\win32\lib\pywin32_bootstrap.py`, loaded by `pywin32.pth` |
| `pywin32_system32` | a namespace package with no file; its path is `Lib\site-packages\pywin32_system32` |

  How it was obtained: a scratch script whose first statement lists `sys.modules` was run on
  2026-11-19 with the pinned interpreter and house flags, three ways (output to a file,
  output to a pipe, and as a child of another such process). All three gave the same 38
  module names and the same three from site-packages. `[DP 13]`

  The full snapshot seen, for comparison (the other 35 are built-in or standard-library
  modules):

  ```
  __main__ _abc _codecs _collections_abc _distutils_hack _frozen_importlib
  _frozen_importlib_external _imp _io _signal _sitebuiltins _stat _thread _warnings _weakref
  _winapi abc builtins codecs encodings encodings.aliases encodings.cp1252 encodings.utf_8
  genericpath io marshal nt ntpath os os.path pywin32_bootstrap pywin32_system32 site stat
  sys time winreg zipimport
  ```

  The rule of C10.3 compares only the site-packages part with the frozen list. The full
  snapshot is written into every result. A difference in the standard-library part is
  reported and is not a VOID condition.

---

## P4 · Definitions used by the checks

### P4.1 Corpora

| Name | What it is |
|---|---|
| **S** | The 349 lines of `corpus/personality_default.txt`, all class `seed`, logged by corpus intake as S19.2 says. |
| **Q** | The lines of `corpus/pool_sample_v1.jsonl`, logged by corpus intake as S19.5 says, each with the class the file gives. |
| **TINY** | Four `seed` lines, in this order: `i love my dog`, `i love my cat`, `my name is hal`, `i like green tea`. Their ids are `E00000000` to `E00000003` (S21). |
| **TINY8** | Eight lines with `learn` `now`, in this order: `do you like dogs` (`partner:human`), `i love my dog` (`seed`), `do you like cats`, `i love my cat`, `what is your name`, `my name is hal`, `do you like tea`, `i like green tea`. Cues are `partner:human`, replies are `seed`. `N = 8` (S21.8). |
| **CUE[i]** | The `text` of line `i` (counting from 0) of `corpus/pool_cues_v1.jsonl`. Its `class` field is not used. |

- **P4.1.1** Every corpus is turned into tables in one way only: its lines are appended to a
  log by corpus intake (S16.6) and the tables are built from that log (S3.1). The logs of S
  and Q are built **once per run** in the run folder under the local folder. Every check
  rebuilds its tables from that one log file. The build time of each is recorded. `[L T22]`
- **P4.1.2** A scripted session never appends to a corpus log. It works on its own copy of
  the log file in a fresh run folder (S16.7).

### P4.2 Dial settings and guard

- **P4.2.1** The dial grid is `tau` = `0/1`, `1/2`, `1/1`. `[L plan §5]`
- **P4.2.2** `maxlen` is 40 unless a check states another value.

### P4.3 Seeds

- **P4.3.1** **Development seed.** Every development run uses the string `dev-20261119`.
  `[PL §4]`
- **P4.3.2** **Registered seed.** The string `"parta-core|" + h`, where `h` is the sha256 hex
  digest of `json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8")` and
  `files` is the `"files"` object of the **first** `FROZEN_CODE.json`. The `"at"` time is
  not hashed, so freezing the same stage-2 bytes again gives the same seed.
  `run_checks.py` gets `h` from `freeze.registered_base_hash()`, in its own process. That
  function raises if `FROZEN_CODE.json` cannot be read, or if a code freeze written later
  pins another sha256 for it; the run then does not start. The file named exactly
  `FROZEN_CODE.json` is never rewritten (P2.3), and a later freeze after an amendment has
  another name (P10.2), so the same seed is derived for every re-run. `[L T6, G4]`
- **P4.3.3** No random input of the registered run can be seen before the stage-2 freeze,
  because the seed depends on the sha256 of every stage-2 file. Between the stage-2 freeze
  and the first registered result no check is run under the registered seed:
  `run_checks.py --dev` takes only the seed of P4.3.1. After an amendment the seed is
  reused, not redrawn, so a failure cannot be rerolled. Writing the first code freeze again
  over other stage-2 bytes would give another seed. `freeze.py` cannot detect that; the
  record against it is the sha256 and the `h` handed to Roy on the day of the freeze (P2.3)
  and the comparison of P8.11. `[L T6, G4]`
- **P4.3.4** `BASE` below means the development seed in a development run and the registered
  seed in the registered run. Every result records `BASE`.
- **P4.3.5** **Package streams.** A walk uses `Stream.for_walk(run_seed, turn, 0)` (S11.1).
  Each check gives its `run_seed` as `BASE` plus a label, for example `BASE + "|D1"`. The
  voice measure uses `Stream.labelled(BASE, label)` with labels that start with `voice`
  (S17.12). The labels are written out in the checks. Some uses share a key, and are meant
  to: the rows of C8 share the run seed `BASE + "|C8"` and their stream `turn` can be the
  same number; the three `tau` runs of each child of C6.7 share one run seed; children A
  and B share theirs so that their outputs can be compared. Each such use runs on its own
  log and its own tables. No pass rule needs two of these streams to differ. The one rule
  that needs a difference (C6.7 part 4) uses another run seed.
- **P4.3.6** **Streams for test inputs.** Random *inputs* of checks (random corpora, random
  contexts, random strings) are drawn with `st = Stream.labelled(BASE, label)` and
  `st.below(n)` (S11.1 to S11.3). Every such label starts with a letter and is written out
  where it is used. "`pick(st, xs)`" means `xs[st.below(len(xs))]`. The stream is itself
  tested against a copy written with `hashlib` alone (C3.2). A fault in it could change
  which inputs are drawn; it could not make a wrong result pass, because every input is
  judged by an oracle or by test code. `[DP 1]`

### P4.4 Random corpora

Each generator makes one corpus from an index `j`. Its lines are logged in order by corpus
intake, so line `i` has the id `"E%08d" % i`.

- **P4.4.1** **GEN(name, j)** is the generator `parta-gen-v1` of `FIXTURES.json` (group
  `generators`, item `generator_rule`, its own clauses G1 to G6; these are not the lead's
  rulings G1 to G13 of P12.3). In short: `st = Stream.labelled(BASE, "gen|" + name +
  "|" + str(j))`; the alphabet is the first `A` letters of `abcdefgh`, with `A` drawn in its
  range; `L` lines, drawn in its range; each line has `m` words, drawn in its range, each
  word one letter drawn from the alphabet; then, where the heard share is above 0 and the
  line is not line 0, one draw `c = st.below(4)` makes the line `partner:human` if `c == 0`
  and `seed` otherwise. Line 0 is always `seed`. A line's text is its words joined by single
  spaces. `FIXTURES.json` holds the first three corpora of each name under the development
  seed as anchors (`generators.anchors_dev_seed`, 15 corpora). Every run, the registered
  one included, makes those 15 corpora again with the run seed `dev-20261119` in place of
  `BASE` and compares them with the anchors, before any check uses GEN. This tests the
  generator, which is test code, against its frozen rule. It uses no registered random
  input. If they differ, every check that uses GEN fails with the reason "generator
  differs from its anchors". `[L T2, T11, G13]`

  The name `c3b`, which `FIXTURES.json` and `scripts/fixtures_build.py` also write "C3b",
  is the name of a corpus generator set and not a clause id: this file has no check C3b,
  and the corpora of that set are inputs of C3.

  | name | Alphabet | Lines | Words per line | Heard share | Corpora |
  |---|---|---|---|---|---|
  | `c1` | 2 to 8 | 1 to 8 | 1 to 6 | 1/4 | 300 |
  | `c1b` | 2 to 8 | 1 to 8 | 1 to 6 | 1/4 | 300 |
  | `c2` | 2 to 8 | 1 to 8 | 1 to 6 | 1/4 | 300 |
  | `c3b` | 2 to 4 | 1 to 4 | 1 to 4 | 0 | 100 |
  | `c5` | 2 to 8 | 1 to 8 | 1 to 6 | 1/4 | 300 |

- **P4.4.2** **GENTEXT(j)** makes text with mixed case, varied separators and wordless
  lines, which GEN does not. It is used for the surface tables and for intake at scale.
  `st = Stream.labelled(BASE, "gentext|" + str(j))`. `A = 2 + st.below(7)`.
  `L = 2 + st.below(7)` lines. For each line, in this order: `c = st.below(4)`, class
  `partner:human` if `c == 0`, else `seed`; `m = st.below(7)` words (0 gives a wordless
  line); `lead = pick(st, ["", " ", "¿"])`; then for each word: `letter = pick(st, the
  first A letters of "abcdefgh")`, `word = letter * (1 + st.below(2))`,
  `form = pick(st, [word, word.upper(), word.capitalize()])`, and, if it is not the last
  word, `sep = pick(st, [" ", ", ", "  ", "-", "'", " — "])`; last,
  `trail = pick(st, ["", ".", "!", " ?"])`. The text is `lead`, then the forms and
  separators in order, then `trail`. 300 corpora, `j` = 0 to 299. `[DP 1]`

### P4.5 The raw index (test-side) `[L T4]`

- **P4.5.1** **RAW(corpus)** is an index that test code builds straight from the raw lines of
  a corpus: the `(lid, class, text)` of each line in log order. It splits each text with the
  vendored `segment()` and folds each word piece with `str.lower()`. It never reads the
  package's tables, `intake` or `learn_line`.
- **P4.5.2** For each class, RAW holds, over the sequences `START, w_1 … w_m, END` of the
  lines with at least one word: the word tuple of each line; every position of every symbol;
  every adjacent pair and every window of three symbols with its positions, in both reading
  directions; for each word, each written form with its count and its smallest
  `(lid, index)`; for each adjacent pair (boundaries included), each separator with its
  count and its smallest `(lid, slot)`; `N` and `df`.
- **P4.5.3** For a scripted session, RAW is built from the lines that the learning rule has
  learned so far, worked out by test code from the script alone (S3.9): corpus lines, then
  each `partner:human` script line once its reply exists.

### P4.6 Walk sets and scripted sessions `[DP 2, DP 3]`

- **P4.6.1** **Walk set W** (12,000 walks). For each corpus `c` in `S`, `Q`; each `tau` in
  the grid, written `a/b`; each seed mode `m` in `input_word`, `none`; and each `i` from 0 to
  999: one call of `walk` on the tables rebuilt from the log of `c`, with the partner words
  of `CUE[i]`, `maxlen` 40 and the chooser of
  `Stream.for_walk(BASE + "|W|" + c + "|" + a/b + "|" + m, i, 0)`. The cue is not logged and
  not learned (S19.7). From each result the check also takes `ledger_for_path`, X over the
  `seed` lines of `c` (open ends as S13.6), the whole-line flags, H, and `restore`.
  `[L plan §5]`
- **P4.6.2** **Cut walk set WC** (2,400 walks). The same, with `i` from 0 to 199, `maxlen` 3
  and `"|WC|"` in place of `"|W|"`. It exists because at `maxlen` 40 almost no reply on S is
  cut, so W alone would not exercise the cut rules at scale.
- **P4.6.3** **Scripted sessions.** Each starts from a fresh copy of a corpus log. Each entry
  has `turn` = its index `k` and the session name of the table. The `run_seed` of a session
  is `BASE`, then `|`, then its name in the first column (`BASE + "|D1"` and so on).

| Name | Session name | Corpus | Entries | `tau` | Seed mode | `maxlen` |
|---|---|---|---|---|---|---|
| **D1** | `c6a` | S | 225, see P4.6.4 | 1/2 | `input_word` | 40 |
| **D2** | `d2` | S | 60: `CUE[220 + k]`, class `partner:human` | 1/1 | `input_word` | 2 |
| **D3** | `d3` | S | 30: `CUE[280 + k]`, class `partner:human` | 0/1 | `none` | 40 |
| **D4** | `d4` | Q | 40: `CUE[310 + k]`, class `partner:human` | 1/2 | `input_word` | 40 |

- **P4.6.4** **D1's script** is `session_a` of `FIXTURES.json` (group `c6_session`), which
  lists all 225 entries. For `k` = 0 to 224, with `j = k % 45`: `[L T11]`
  - `j == 44` (five entries): a wordless line, class `partner:human`, with text number
    `k // 45` of the list `""`, `"..."`, `"?!"`, `"   "`, `"\u2014 \u2014"`;
  - `j` in 10, 21, 32, 43 (twenty entries): class `partner:llm`; these take `CUE[200]` to
    `CUE[219]` in order;
  - every other `j` (two hundred entries): class `partner:human`; these take `CUE[0]` to
    `CUE[199]` in order.
- **P4.6.5** Cue rows used: 0 to 999 by W, 0 to 199 by WC, 0 to 499 by the child processes
  of C6, 0 to 219 by D1, 220 to 279 by D2, 280 to 309 by D3, 310 to 349 by D4. So the cue
  file needs at least 1,000 lines. `scripts/build_pool_sample.py` stops below that number
  and writes `min_lines_required` 1000 into `CORPUS_MANIFEST.json` (S19.8).
- **P4.6.6** **Which stream a reply uses.** A walk of W or WC uses the stream P4.6.1
  names: its `turn` is the cue row `i`. A scripted step does not use the entry's `turn`
  for its stream. It uses `Stream.for_walk(run_seed, ordinal, 0)`, where `ordinal` is the
  position of the partner line's event in the session's log (S16.3 step 2, S15.8). The
  corpus log has one event per corpus line, and each step adds two events. So for entry
  `k` of a session the stream's `turn` is `n_c + 2k`, with `n_c` the number of events of
  the corpus log (349 for S; for Q the number of lines of `corpus/pool_sample_v1.jsonl`).
  The record's `rng.turn` holds that number. The same holds for step `k` of a child of
  C6.7. `[S16.3; PF5]`

### P4.7 Oracle adapters `[L T18]`

- **P4.7.1** REF and CHK are fed the package's word tuples (the output of `intake`), never
  raw text, because their tokenisers differ from S4.
- **P4.7.2** REF is executed with its printed output captured. Its sentinels are `<s>` and
  `</s>`; the adapter maps them to and from `<START>` and `<END>`. The captured output must
  equal `oracles/ref2_output.txt` after CRLF is turned into LF; if not, every check that
  uses REF fails with the reason "oracle output differs".
- **P4.7.3** `walks.py` is loaded with `sys.modules["core"]` set to CHK's `core` only while
  it loads.
- **P4.7.4** CHK's `exact_prob` is called with an empty heard table and `beta = 0`.
- **P4.7.5** REF's functions `bits_per_word`, `p_fwd_from_start`, `p_seeded`, `ledger_fwd`
  and `ledger_seeded` work on REF's own built-in copy of TINY only. On other corpora the
  checks use REF's `Tab` class (`learn`, `P`, `G`) and `min_switches_dp`.
- **P4.7.6** The oracle loader is test code under `tests/` (P2.1, S20.4). It checks each
  oracle file's sha256 against `oracles/ORACLE_MANIFEST.json` before it executes the file.

### P4.8 Fixtures `[L T10]`

- **P4.8.1** `FIXTURES.json` holds every literal expected value that is a number, a string
  or a structure computed from an oracle. An expected outcome that is "the call raises
  `ValueError`" or "the value is 0 for a path the walk cannot take" may be stated in the
  clause of this file itself, with no expected value in `FIXTURES.json` (the list of C8.16;
  `exact_prob` of `i love zebra` in C3.5). The three expected values of C9.7 part 5 are
  stated in that part too: they follow from S17.6, S17.9 and S17.10 by the argument given
  there, and no oracle computes them. Each value in `FIXTURES.json` is produced by
  `scripts/fixtures_build.py` from an executed oracle, or carries a written hand derivation.
  Every item has a `source` map that names the source of each of its expected values
  (`meta.source_tags` explains the tags). The numbers printed in `BUILD_SPEC.md` S21 are a
  reader's copy; the record is `FIXTURES.json`. Its group `build_spec_s21_comparison` sets
  the 41 printed S21 numbers beside the computed ones and records the sha256 of the
  `BUILD_SPEC.md` they were copied from; `fixtures_build.py` stops if `BUILD_SPEC.md` has
  another sha256. `[L T10; PF12, PF13]`
- **P4.8.2** The fixture sets the checks use. "Group" is a group of `FIXTURES.json`
  (`groups.<group>.items.<item>`). In this file an item is written `group.item`, for
  example `guard_cuts.start_maxlen_4`. The last column says where the values must come
  from. P4.8.4 gives the number of items in each group and the checks each group serves.

| Id | Group | Content (build spec section) | Source of the values |
|---|---|---|---|
| FX1 | `tiny` | TINY estimator numbers (S21.2) | REF `Tab.P` executed; the printed decimals of `ref2_output.txt`; exact fractions from the oracle's own code run on exact counts, or by hand derivation from S7.1 |
| FX2 | `tiny` | Bits per word (S21.3) | uncut rows: REF `bits_per_word`; cut rows: hand derivation (the sum of `-log2` of the REF `Tab.P` terms with the contexts of S7.7) |
| FX3 | `tiny` | G at `(love, my)` (S21.4) | CHK `G` and REF `Tab.G`; the integers `W`, `T` by hand derivation from S8.3 |
| FX4 | `tiny` | Stream key, block 0, `u`, `below(12)` (S21.4) | hand derivation: the `hashlib` expressions of S11.1 to S11.3 written out |
| FX5 | `tiny` | Walk probabilities and enumerations on TINY (S21.5) | REF `p_fwd_from_start`, `p_seeded`; CHK `exact_prob` |
| FX6 | `tiny` | The two ledgers (S21.6) | depth, direction, line ids: REF `ledger_fwd`, `ledger_seeded`; positions: CHK `ClassTables` source lists; `p`, `draw`, `i`, `first_fwd`: hand derivation |
| FX7 | `tiny` | X on TINY, with runs and holders (S21.7 table) | closed values: REF `min_switches_dp`, CHK `X_greedy` with runs, CHK `X_brute_cuts`; open-end and undefined rows: hand derivation |
| FX8 | `overlap`, `mixed`, `guard_cuts` | Overlapping pair; mixed example, and one line held in both classes; guard cuts on `a b c d e f g`; `a b a` at `maxlen` 4 and at `maxlen` 3; the one line `a b c d` at `maxlen` 4 (S21.7 list, S10.8) | uncut probabilities: CHK `exact_prob`; X closed: CHK; cut probabilities, open X, H of cut replies, fallbacks: hand derivation |
| FX9 | `edge_cases` | Seed lines `b x`, `y c`, `a b c d` with reply `b c` (1/48 from `START` at `tau` 1, X = 1; enumerated at `maxlen` 40); seed line `a b a c` with reply `a c` (1/4, X = 1; enumerated at `maxlen` 5); voice `a b c`, `x c e` with heard `a b c e` and reply `a b c e` (1/8, X over seed = 1, `whole_line.seed` false, `whole_line.heard` true; enumerated at `maxlen` 40; at `maxlen` 3 its `exact_prob` is 0) | CHK `exact_prob`, CHK `X_greedy` and `X_brute_cuts`; the flags by hand derivation |
| FX10 | `seed_rule` | Seed rule on TINY8 and on the single line `a b` (S21.8) | idf values: CHK `walks.seed_weights`; `w_int`: hand derivation from S9.3 |
| FX11 | `canonical_bytes` | Canonical bytes of the one line `Yes.` in full (S21.9); length and sha256 for TINY and TINY8 | cells and totals: CHK `ClassTables`; the other keys by hand derivation from S5 and S6.2 |
| FX12 | `surface` | The eleven surface cases named in C7.6 and C7.7 (S21.10 and S14) | hand derivation from S14.3 to S14.6 |
| FX13 | `c8_degenerate` | The literal logs, scripts and expected values of C8.1 to C8.10, C8.12, C8.14, C8.15 and C8.17; the ten cells of S5.10 | CHK where a count or probability is meant; otherwise hand derivation with the clause named. C8.17: the schedule of S3.9 written out in `fixtures_build.py`, CHK `ClassTables` fed in learning order, and hand rules S4.7, S4.9 |
| FX14 | `misc` | `"  Hello,  World!\n\t2nd "` normalises to `hello# world# #nd`, 17 characters; the pieces of `don't` | hand derivation from S17.2 and S4.1 |
| FX15 | `c0_intake` | The 23 hand cases of C0 with their expected pieces | hand derivation from S4.1 |
| FX16 | `c6_session` | D1's 225 entries, the five prefix points, the child script | hand: literal inputs `[L T11]` |
| FX17 | `generators` | The corpus generator, its parameters and its anchors; the enumeration of one anchor corpus | hand rule; no oracle for the generator. The enumeration: CHK `G` and `exact_prob` |

- **P4.8.3** A fixture value that has neither source is a defect of `FIXTURES.json` and must
  be fixed before the stage-1 freeze. Where this file states a literal input or an expected
  value that `FIXTURES.json` also holds, the two must be equal at the freeze; `FIXTURES.json`
  is what the checks read.

  **Every item is used.** Every item of `FIXTURES.json` outside the group
  `build_spec_s21_comparison` is compared in the registered run by a check its group serves
  (P4.8.4), in the form that check uses for the items it names. That holds for an item no
  check names. Each check lists in its evidence the items it compared. `run_checks.py`
  records the number of distinct items compared per group; it must equal `meta.counts` of
  `FIXTURES.json`. If it does not for a group, every check that group serves is FAIL with
  the reason "fixture items not compared", and the items left out are listed.
  `[L G13; PF9]`

  What "compared" means:
  - An item with expected values: every expected value in it is compared. Keys named
    `oracle…`, `printed`, `derivation`, `note`, `source`, a layout key, and the key
    `wrong_builds` of the C8.17 item are not expected values.
  - An enumeration is compared at the `maxlen` its own `maxlen` key states
    (`meta.enumerations`: 97 enumerations, at `maxlen` 40, 5, 4, 3 and 2). `[PF0]`
  - Six items hold literal inputs or a rule and no expected value: `c6_session.session_a`,
    `c6_session.prefixes_b`, `c6_session.child_c`, `generators.generator_rule`,
    `generators.c5_extras` and `generators.walk_enumeration_c3b`. Such an item counts as
    compared when the check has taken its inputs from it.
  - Nine items hold neither. Four are pointers to another item
    (`c8_degenerate.loop_corpus_maxlen_4`, `c8_degenerate.refused_inputs`,
    `edge_cases.empty_reply`, `edge_cases.unknown_word`); a pointer is compared through
    the item it names (`refused_inputs` points to the list of C8.16). Four are notes
    (`c6_session.requirement_on_the_cue_file`, `generators.query_and_walk_streams`,
    `mixed.out_of_scope_note`, `seed_rule.mode_none`). One is the development-seed
    measurement `generators.c3b_measurement_dev_seed`, which is not a pass rule by its own
    words. A note or the measurement counts as compared when the check has read it.
  - Two items are tied to the development seed and are compared with the run seed
    `dev-20261119` in every run: `generators.anchors_dev_seed` (P4.4.1) and
    `generators.c3b_anchor_0_enumeration` (C3 inputs b1). `tiny.sampler_literal` names that
    seed as a literal (FX4).
- **P4.8.4** Items per group (`meta.counts`; 158 items in 14 groups, 117 of them outside
  `build_spec_s21_comparison`) and the checks each group serves:

| Group | Items | Serves |
|---|---|---|
| `tiny` | 17 | C1, C1b, C2, C3, C4, C5 |
| `overlap` | 4 | C3, C4, C5 |
| `mixed` | 6 | C4, C5 |
| `guard_cuts` | 7 | C3, C4, C5, C7, C8 |
| `edge_cases` | 5 | C3, C4, C5 |
| `seed_rule` | 11 | C3, C8 |
| `canonical_bytes` | 3 | C6, C8 |
| `surface` | 11 | C7 |
| `c8_degenerate` | 17 | C8 |
| `misc` | 2 | C0, C9 |
| `c0_intake` | 23 | C0 |
| `c6_session` | 4 | C6 |
| `generators` | 7 | C1, C1b, C2, C3, C5 |
| `build_spec_s21_comparison` | 41 | none; it is a reader's comparison (P4.8.1) |

### P4.9 What every result file records `[L T22, DP 12]`

- **P4.9.1** `scripts/run_checks.py` writes `results/CHECKS_<UTC stamp>.json`, opened for
  exclusive creation (an existing name raises). It appends that file's name, sha256 and mode
  to `results/RUN_HASHES.jsonl`. Development results go to `results/dev/`.

  **The start line.** Before its first check `run_checks.py` appends a start line to
  `results/RUN_HASHES.jsonl`: mode, UTC stamp, `BASE` and the name of its run folder under
  the local folder. The line it appends at the end (the result line) carries the same
  stamp. So a run that stopped before writing its result leaves a start line with no
  result line. `[L G13; PF11]`
- **P4.9.2** Fields: mode (`dev` or `registered`); the UTC stamp and the name of the run
  folder (P4.9.1); `BASE`; in a registered run the `h` of P4.3.2; `sys.executable`;
  `sys.version`; `sys.platform` and `sys.getwindowsversion()[:3]`;
  `unicodedata.unidata_version`; the flags of P3.6; the sha256 of `python.exe`; the
  first-statement snapshot of `sys.modules`; the modules loaded after it; the audit counts
  of the main process and of each child; both outcomes of the freeze check of P2.4; the
  sha256 of `FROZEN_SPEC.json`, of every code freeze file and of every amendment file that
  exists; for each check its verdict, its evidence and its duration; the number of fixture
  items compared per group (P4.8.3); the calibration read-outs P6.7 and P6.11 to P6.13,
  each with its values and its word or words (P6.14); the sha256 of every log and ledger file the
  run wrote under the local folder; the build time of each corpus log.
- **P4.9.3** `platform.platform()` and `platform.uname()` must not be called. On this
  machine they call `socket.gethostname()` and start `cmd.exe`, which the audit hook of C10
  counts (seen in a scratch probe on 2026-11-19). The platform is recorded with the two
  `sys` values above. S20.10 says the same.

---

## P5 · The checks

Every check is one function in `parta/checks.py` that returns pass or fail plus evidence.
`run_checks.py` and pytest call the same functions. `[L plan §4]` A check passes only if
every numbered part passes. An id that is kept only as a pointer to a read-out (C9.4 and
C9.5) is not a part. An exception raised inside a check makes that check FAIL, with
the traceback kept, except an input-hash mismatch, which is VOID (P8).

### C0 · Intake is lossless `[S4.1 to S4.6, S4.11]`

**Inputs.** The hand cases are those of FX15, written here as Python string literals.
- (a) Twelve cases taken from the port's layer 0 (`megahal_study_20261115/megahal/layers.py` lines 23 to 36):
  `""`, `"a"`, `"..."`, `"123"`, `"abc123"`, `"  leading and trailing  "`,
  `"double  spaces and\ttab"`, `"line one\nline two"`, `"caf\u00e9 \u2014 na\u00efve"`,
  `"\u65e5\u672c\u8a9e\u306e\u30c6\u30ad\u30b9\u30c8"`, `"\U0001F642 ok \U0001F642"`,
  `("the quick brown fox jumps over the lazy dog. " * 9)[:300]`.
- (b) Eleven added cases: `"\u0130stanbul"`, `"Stra\u00dfe \u00df"`, `"don't"`, `"x_y"`,
  `"a\u00a0b"`, `"\uff21\uff22\uff23\u3000\uff11\uff12\uff13"`, `"cafe\u0301 e\u0301"`,
  `"\u00b2\u00b3"`, `"\r\n\t"`, `"\u01c5"`, `""`. The last repeats the first case of (a).
  It is the planner's list as written, kept so that there are 23, and it adds no evidence.
  `[PL §4]`
- (c) The 349 lines of S.
- (d) The `text` of every line of the three pool sample files.
- (e) Every line of the 300 corpora GENTEXT(j).

**Pass rule.** For every input text:
- **C0.1** `rebuild(forms, seps) == text`.
- **C0.2** `len(seps) == len(words) + 1`; every inner separator is non-empty; every form is
  non-empty; a text with no word gives `words == ()`, `forms == ()`, `seps == (text,)`.
- **C0.3** The forms and separators equal the pieces that test code gets from
  `itertools.groupby(text, key=str.isalnum)`, and each word equals `form.lower()`.
- **C0.4** Expected counts: 23 of 23 hand cases, 349 of 349 lines of S, every pool sample
  line and every GENTEXT line. The numbers of lines in (d) and (e) are recorded.
- **C0.5** For the 23 hand cases the pieces equal the hand-written pieces of FX15. Their
  word counts are, in order: (a) 0, 1, 0, 1, 1, 3, 4, 4, 2, 1, 1, 60; (b) 1, 2, 2, 2, 2, 2,
  2, 1, 0, 1, 0. The words of `"don't"` are `don`, `t`. The word of `"\u0130stanbul"` is
  the one string `i` + U+0307 + `stanbul`, kept whole (S4.6). `[L T14]`

**Independent backing.** C0.1 needs no oracle: the output is compared with the input. C0.3
uses a three-line split written in test code, not the vendored `segment()`. C0.5 uses
pieces written by hand; the word counts were also worked out while drafting with `groupby`
on the pinned interpreter. The port's layer 0 is the model for (a).

**True by construction (kept, not evidence).** `fold(fold(x)) == fold(x)` for every word
seen; no word equals `<START>` or `<END>`. `[L T14]`

**See also** C7.7 for the round trip of U+0130 through `restore`.

### C1 · The scoring estimator `[S5.5, S7.1 to S7.9]`

**Inputs.**
- TINY and fixtures FX1, FX2.
- 300 corpora GEN(`c1`, j), `j` = 0 to 299, voice tables, each with 20 queries from
  `st = Stream.labelled(BASE, "c1|q|" + str(j))`: for query `r` = 0 to 19, context length
  `k = st.below(3)`; then `k` context symbols in reading order and then one target symbol,
  each `pick(st, U)` with `U` the sorted voice vocabulary followed by `<START>`, `<END>`,
  `zz`; the forward table if `r` is even, the backward table if odd.
- On each of S and Q, in each direction of the voice tables: 200 contexts, 40 of each kind,
  drawn with `st = Stream.labelled(BASE, "c1|ctx|" + corpus + "|" + dir)` from sorted lists
  built from RAW (`corpus` is `S` or `Q`, `dir` is `fwd` or `bwd`). `B` is `<START>` forward
  and `<END>` backward. `zz9` is a symbol in no line. The lists, each sorted with Python's
  built-in order and without repeats: `C2` the seen two-symbol contexts of that direction
  (as tuples in reading order); `C1` the seen one-symbol contexts (`B` among them); `WD`
  the words of the voice; `ED` the words that start a `seed` line (forward) or end one
  (backward); `PR` the symbols the table predicts (the words, and `<END>` forward or
  `<START>` backward).
  - K1: a seen two-symbol context, uniform over the distinct ones.
  - K2: `(zz9, x1)` with `x1` a seen one-symbol context.
  - K3: `(x2, x1)`, both seen one-symbol contexts, the pair not seen (redraw until not seen).
  - K4: `(x2, zz9)` with `x2` a word.
  - K5: the empty context; `(B)`; 19 contexts `(B, w)` with `w` a word that starts a line
    (forward) or ends one (backward); 19 one-symbol contexts `(w)` with `w` a word.

  **The draw order is fixed**, and no other draw is made on this stream:
  1. K1: 40 times `pick(st, C2)`.
  2. K2: 40 times `x1 = pick(st, C1)`.
  3. K3: 40 times: `x2 = pick(st, C1)`, then `x1 = pick(st, C1)`; while `(x2, x1)` is in
     `C2`, draw both again in that order.
  4. K4: 40 times `x2 = pick(st, WD)`.
  5. K5: no draw for the empty context and for `(B)`; then 19 times `w = pick(st, ED)`;
     then 19 times `w = pick(st, WD)`.
  6. Then, for each of the 200 contexts in the order above, the nine symbols of C1.3: nine
     times `pick(st, PR)`.

  A context or a symbol may come up more than once; nothing is redrawn for that.

**Pass rule.**
- **C1.1** On TINY: `V = 12`, `n_0 = 20`, `q_0 = 12`; the five float values of FX1 are
  within 1e-6 of the printed decimals; the exact form equals the five fractions of FX1.
- **C1.2** At every one of the 800 contexts: in the exact form, the sum of `P(w | ctx)` over
  the `V` predicted symbols plus one value for a never-predicted symbol is exactly 1. In the
  float form, `abs(math.fsum(...) - 1) <= 1e-9`. `[P §6.1 Normalisation; DP 5]`
- **C1.3** The float `P` is within 1e-12 of REF `Tab.P`: at every FX1 query on TINY; at
  every query of the 300 corpora; and on S and Q at each of the 800 contexts for ten
  symbols (nine drawn by the same test stream from the predicted symbols, and `zz9`).
- **C1.4** `abs(float(P_exact) - P_float) <= 1e-12` at every query of C1.3.
- **C1.5** Bits per word (FX2). For `i love my dog`, `i love my name is hal`,
  `my dog is green` with no cut: `terms` 5, 7, 5; `bits_per_word` within 1e-12 of REF
  `bits_per_word` and within 5e-4 of 0.74, 0.899, 4.086; `scope` `full`. For the three cut
  rows of S21.3: `terms` 3, 4, 2; `bits` within 1e-6 of the FX2 values; `scope` `cut_fwd`,
  `cut_bwd`, `cut_both`. In the row cut at the backward end the first word is scored from
  the empty context and is counted in `terms`. `[L T13]`

**Independent backing.** REF, executed, and its saved output. The exact sum of C1.2 is
arithmetic in `fractions.Fraction` done by test code over the package's `P`.

**True by construction.** None.

### C1b · Table equality `[S5.1 to S5.15, S3.13; L T4]`

**Inputs.** TINY; TINY8; 300 corpora GEN(`c1b`, j) and 300 corpora GENTEXT(j), `j` = 0 to
299; S; Q.

**Pass rule.** For each corpus, the package's tables are built from the log. For each class
(`seed`, `partner:human`), CHK `ClassTables(lines, cls)` is built from that class's learned
lines as `(lid, words)` in learned order, with the package's intake words (P4.7.1).
- **C1b.1** For both directions and `k` = 0, 1, 2: the package's `c[k]` equals CHK's `c[k]`
  cell by cell (same contexts, same symbols, same counts, nothing extra on either side).
- **C1b.2** The package's `src[k]` equals CHK's `src[k]` cell by cell, as lists: same
  `(lid, position)` entries in the same order. Backward positions are original positions
  (S5.4).
- **C1b.3** The package's `n[k]` equals CHK's `_n[k]`; `c_k(x, w) == len(src_k(x, w))` in
  every cell.
- **C1b.4** The package's `lines` equals CHK's lines; for every word, the forward
  `src[0][()][word]` equals CHK's `holds[word]`.
- **C1b.5** Against RAW (P4.5), not CHK: `N`, `df`, `learned` and `lines` equal the values
  test code gets from the raw lines. A wordless line is in none of them. A class with no
  learned line has empty tables.
- **C1b.6** No value anywhere in the tables is a float (S5.15).

**Independent backing.** CHK's `ClassTables`, an independent build written from the proposal
text; and RAW. CHK is fed the package's words, so C1b does not test intake; C0 does. The
tables also equal the literals of `FIXTURES.json`: on TINY the cells and totals
(`tiny.cells`, `tiny.totals`); on TINY and TINY8 `N`, `df`, `learned`, `V`, `n_0` and `q_0`
(`tiny.counts`, and the `corpus` items of `tiny` and `seed_rule`).

**What C1b cannot show.** In every corpus named here each line has `learn` `now`, so the
order in which lines are learned equals their order in the log. A build that sorted source
lists by line id would pass C1b.2. C8.17 is the case where the two orders differ. `[PF10]`

**True by construction.** None.

### C2 · The generation estimator `[S8.1 to S8.7, S5.12]`

**Inputs.**
- The voice tables of S and of Q, forward and backward: every seen one-symbol context and
  every seen two-symbol context, at each `tau` of the grid.
- On each of those four tables, with
  `st = Stream.labelled(BASE, "c2|unseen|" + corpus + "|" + dir)`: 200 contexts `(x2, x1)`
  with `x1` a seen one-symbol context, `x2` drawn from the sorted vocabulary plus `zz9`,
  redrawn until the pair is not seen; and 50 contexts whose last symbol is `"zz" + str(i)`,
  `i` = 0 to 49 (25 of one symbol, 25 of two).

  **The draw order is fixed**, and no other draw is made on this stream. `C1`, `C2` and
  `WD` are the sorted lists of C1 for that table; `XD` is `WD` followed by `zz9`.
  1. 200 times: `x1 = pick(st, C1)`, then `x2 = pick(st, XD)`; while `(x2, x1)` is in
     `C2`, draw both again in that order.
  2. For `i` = 0 to 24: the one-symbol context `("zz" + str(i))`, with no draw.
  3. For `i` = 25 to 49: `x2 = pick(st, XD)`, giving the context `(x2, "zz" + str(i))`.
- TINY with FX3 (both dial tables: the forward context `(love, my)` and the backward
  context `(name, my)`); the voice tables of the 300 corpora GEN(`c2`, j).

**Pass rule.**
- **C2.1** At every context: the candidates are sorted by symbol, every `W > 0`, and the
  weights sum to `T` exactly.
- **C2.2** At every context of S and Q: `Fraction(W, T)` equals the value of the formula of
  S8.1 computed by test code in fractions from RAW counts alone.
- **C2.3** Support. For a seen one-symbol context, for an unseen pair with a seen `x1`, and
  for a seen pair at `tau` above 0: the candidate set equals the set of symbols that RAW
  shows right after `x1` (in that reading direction). For a seen two-symbol context at
  `tau = 0/1`: the candidate set equals the set of symbols that RAW shows right after the
  pair.
  `[P §6.1 Generation support; S8.6]`
- **C2.4** For an unseen pair with a seen `x1`, the result equals `G` of `(x1)` alone: same
  candidates, same weights, same `T`. For an unseen `x1` the result is `None`.
- **C2.5** `tables_sha256` of each table set is the same before and after all reads of this
  check (S5.12).
- **C2.6** `W / T` is within 1e-12 of CHK `G` and of REF `Tab.G`, and their supports equal
  the candidate set: on TINY (with the FX3 integers exact), on the 300 corpora at every
  seen context, and on S and Q at every seen context (CHK only).

**Independent backing.** RAW counts with the proposal's formula (C2.2, C2.3); CHK and REF
(C2.6).

**True by construction.** None.

### C3 · The stream, the sampler and the walk `[S9, S10, S11]`

**Inputs.**
- (a) Sampler. The candidate weight lists of the first 50 seen forward two-symbol contexts
  of S in sorted order, at `tau = 1/2`; and the five literal lists `[0, 3, 0, 2]`, `[5, 0]`,
  `[0, 0, 1]`, `[1]`, `[2, 0, 0, 7, 0]`. Stream: FX4, and the streams
  `Stream.for_walk(BASE + "|C3a", n, 0)` for `n` = 0 to 7 with the totals `1`, `2`, `3`,
  `7`, `12`, `2**64`, `2**127 + 1`, `2**128 - 1`, 1,000 draws each.
- (b) Exhaustive enumeration. Test code runs the real `walk` with a chooser that replays a
  list of choices (the **tape**), and visits every branch.
  - (b1) Fixture corpora, each at the settings its fixture item states. An enumeration
    "from `START`" uses mode `none`. An enumeration "with seed `v`" uses mode `input_word`
    with the one word `v` as the partner line. Every enumeration is run at the `maxlen` in
    its own `maxlen` key. `[PF0, PF9]`
    - TINY at `maxlen` 40, at each `tau` of the grid: from `START`, and with each of the 11
      voice words as seed (`tiny.enumerations`, 36 enumerations).
    - The overlapping pair from `START` at each `tau` of the grid, `maxlen` 40
      (`overlap.start_walks`).
    - The one line `a b c d e f g` at `tau` 0/1: from `START` at `maxlen` 4
      (`guard_cuts.start_maxlen_4`), and with seed `d` at `maxlen` 2
      (`guard_cuts.seed_d_maxlen_2`).
    - The one line `a b a` from `START` at `tau` 1/1, `maxlen` 4
      (`guard_cuts.a_b_a_tau_1_maxlen_4`); and at `maxlen` 3 from `START`, with seed `a`
      and with seed `b`, at each `tau` of the grid (`guard_cuts.a_b_a_maxlen_3_all_starts`,
      nine enumerations; its `partner_lines` gives the seed draw for the partner lines `a`
      and `b`: one candidate, `w_int` 0, reason `uniform_all_zero`).
    - The one line `a b c d` from `START` at `tau` 0/1, `maxlen` 4
      (`guard_cuts.line_of_exactly_maxlen_words`).
    - The three corpora of FX9 from `START` at `tau` 1/1, each at the `maxlen` its FX9
      enumeration states: 40 for `b x` / `y c` / `a b c d`, 5 for `a b a c`, 40 for
      `a b c` / `x c e`. On the third corpus `exact_prob` of `a b c e` at `maxlen` 3 is 0
      (FX9 `exact_prob_at_maxlen_3`).
    - The anchor corpus `c3b` 0 of the development seed, given as literal lines in
      `generators.c3b_anchor_0_enumeration`: at `maxlen` 3, at each `tau` of the grid, from
      `START` and with each voice word as seed.
  - (b2) 100 corpora GEN(`c3b`, j), `j` = 0 to 99 (alphabet at most 4, at most 4 lines,
    line length at most 4), at `maxlen` 3, at each `tau` of the grid, with these inputs
    each: `[L T2; DP 6; PF6]`
    - (i) mode `input_word` with the partner line made of every distinct word of the
      corpus, sorted, joined by one space. The tape visits only choices whose weight is
      above 0 (S11.5), so a candidate with `w_int` 0 beside a positive one is not reached
      here; their number is recorded.
    - (ii) For each such word: mode `input_word` with that word alone as the partner line
      (one candidate, drawn with weight 1 by S9.5).
    - (iii) Mode `input_word` with the partner line `zz`.
    - (iv) Mode `none`.
- (c) Walk sets W and WC (P4.6).
- (d) Seed rule: FX10 on TINY8 and on the single line `a b`.

**Pass rule.**
- **C3.1** (a) For each weight list and every `u` in `range(T)`, given to the package's
  chooser through a stand-in stream whose `below` returns `u`: the index returned is the
  smallest `i` with `u < W_0 + … + W_i`. So exactly `W_i` values of `u` return index `i`, and
  an entry of weight 0 is never returned.
- **C3.2** (a) The key, block 0, `u` and `below(12) = 7` of FX4 are exact. The 8,000 draws
  equal those of a test-side copy of S11.1 to S11.3 written with `hashlib` alone. The
  stream's draw count equals the number of calls.
- **C3.3** (b) In every enumeration the leaf masses sum to exactly 1. The mass of a leaf is
  the product, over the choices the tape made, of `weights[choice] / total` as the chooser
  received them (the seed choice included).
- **C3.4** (b) The fixture values are exact: FX5 (7 replies from `START` at `tau` 1/1 with
  `i love my name is hal` at 1/12; 0 at `tau` 0/1), FX8 (four replies at 1/4; `a b c d` with
  probability 1 and `cut_fwd`; `b c d e f` with both cuts; `a b a` 9/16, `a` 1/4, cut
  `a b a b` 3/16), FX9 (1/48, 1/4, 1/8, each at the `maxlen` of (b1); and `exact_prob` of
  `a b c e` at `maxlen` 3 is 0). For every enumeration named in (b1), every outcome of the
  fixture is met exactly: words, cut flags, probability, number of leaves. Two cases that
  tell the guard of S10.7 from a guard that draws first: `[PF9]`
  - on the one line `a b c d` at `maxlen` 4: one leaf of mass 1 with `cut_fwd` true,
    `whole_line.seed` true, X = 0 with the end open, and `exact_prob` 0;
  - on the one line `a b a` at `maxlen` 3 from `START`: at `tau` 0/1 the one outcome
    `a b a` with `cut_fwd` true and mass 1; at `tau` 1/2 `a` 1/6 uncut and `a b a` 5/6 cut;
    at `tau` 1/1 `a` 1/4 uncut and `a b a` 3/4 cut. No outcome is `a b a` uncut.
- **C3.5** (b) For every seed word the tape visits and every reply reached uncut, the
  summed leaf mass divided by the mass of the seed choice, which is above 0 for every seed
  the tape visits, equals the package's `exact_prob(tables, words, seed_word, tau, maxlen)`
  exactly. The seeded values of FX5 hold with `maxlen` 40. `exact_prob` of `i love zebra`
  on TINY, at each `tau` of the grid and `maxlen` 40, is 0 from `START` and with seed
  `love`, and the call does not raise (S10.15).
- **C3.6** (b2) The same quantity is within 1e-12 of CHK `exact_prob`, **only** for replies
  no split of which reaches the guard: for a walk from `START`, fewer than 3 words; for a
  seeded reply, at every position of the seed word fewer than 3 words before it and fewer
  than 3 after it. The number of replies left out by this rule is recorded. `[L T2]`
- **C3.7** (c) For every reply of W and WC, checked against RAW of the corpus:
  1. every adjacent pair of `z` is adjacent in some `seed` line (S10.11);
  2. at `tau = 0/1`, every window of three symbols of `z` is a stretch of some `seed` line
     (S10.12);
  3. every word is a word of some `seed` line (S10.13);
  4. with a seed: the seed word is one of the cue's words (by the test-side split of C0.3)
     and is in a `seed` line; the reason is `drawn` or `uniform_all_zero`; the candidates
     listed are exactly the distinct cue words found in `seed` lines, sorted, each with the
     `df` that RAW gives and the `w_int` of S9.3;
  5. in mode `none`: no seed, reason `mode_none`, no backward row;
  6. `cut_fwd` is true exactly when the forward half has `maxlen` words. When it is false
     the forward half has fewer than `maxlen` words and the last forward row is `END`. The
     same holds for `cut_bwd`, the backward half and `START` in a seeded walk. A walk with
     no seed has no backward half, and its `cut_bwd` is false (S10.8);
  7. no `WalkInvariantError` was raised (S10.8, S10.10).
- **C3.8** (d) FX10 exact: for `do you like birds` the one candidate `like` with its
  `w_int`, reason `drawn`, and at `tau` 0/1 the reply `i like green tea` with probability 1;
  for `dogs` no candidate, reason `no_voice_word`, a walk from `START`; for `my dog` the two
  `w_int` values, so the seed is `dog` with probability `w_int(dog) / (w_int(dog) +
  w_int(my))`; for the line `a b` with partner line `a b`, both weights 0, reason
  `uniform_all_zero`, each seed with mass 1/2; with seed `dog` the forward half is empty and
  the first backward context is `(<END>, dog)`. Also exact, from the other items of FX10:
  for `my my dog` the same two candidates as for `my dog` (a repeated word is one
  candidate); for `i love my dog` the four candidates `dog`, `i`, `love`, `my` with their
  `w_int` and the total 18144304597; for `...` and for `""` no candidate, reason
  `wordless_partner`, no seed draw. `[PF9]`
- **C3.9** (c) The reply is tied to the stream. For every reply of W and WC, test code
  takes its own stream copy (C3.2) with the run seed and `turn` of P4.6.6, and goes through
  the rows in `draw` order (S11.7, S11.11). `[L G13; PF5]`
  1. Seed draw, if there is a seed row: the weights are the listed `w_int` of the
     candidates in their listed order, or 1 each if all are 0. `u = below(their sum)`, and
     the smallest-index rule of S11.5 gives the seed word.
  2. Every other row: test code computes the candidates of the row's `ctx` from RAW counts
     by the formula of C2.2, as the integer weights `W` and the total `T` of S8.3, sorted
     by symbol. `T` must equal `row.p[1]`. Then `u = below(T)`, and the smallest-index rule
     over those weights gives `row.sym`.
  3. The test-side copy has then made exactly as many calls of `below` as the reply has
     rows.

**Independent backing.** A test-side copy of the stream (C3.2, C3.9); the chooser's own view
of the weights (C3.3); CHK `exact_prob` and REF (C3.4 to C3.6); RAW (C3.7, C3.9); CHK
`seed_weights` (C3.8).

**True by construction.** In C3.7: the seed word is at `seed_pos` in the reply; `draws`
equals the number of rows. These are bookkeeping asserts.

**Recorded.** Leaves per enumeration; the count left out in C3.6; in (b2) the number of
candidates with `w_int` 0 beside a positive one; in W and WC the number of replies by reason
and by cut flags.

### C4 · The ledger and the record `[S12, S7.6 to S7.8, S15]`

**Inputs.** FX6; every leaf of the enumerations (b1) of C3; W and WC; the records of D1 to
D4.

**Pass rule.**
- **C4.1** The rows of FX6 are exact, field by field, for both ledgers of
  `i love my name is hal` and for seed `my`; `footprint` 1, 1, 1 and `depth1_total` 2, 2, 2;
  for `i love my dog` from `START`, `footprint` 0 and `depth1_total` 1. `[L R4 in S12.6]`
  The same holds for all nine ledgers of `tiny.ledgers`. Those are the four above, at
  `tau` 1/1, and five more: `i love my dog` from `START` at `tau` 0/1; `i love my dog`
  with seed `dog` at `tau` 0/1 and at 1/1; `i like green tea` with seed `like` at `tau`
  0/1; `i love my name is hal` from `START` at `tau` 1/2. It also holds for the `rows`,
  `footprint` and `depth1_total` of every reply item of FX8 and FX9. In the mixed example
  the seed row for `b` has the support `(voice line, 2)` (`mixed.seed_b_voice_positions`).
  `[PF9]`
- **C4.2** For every walk of W, WC and (b1): the rows the walk wrote equal
  `ledger_for_path` of its result (S12.10).
- **C4.3** Row shape, for every such walk: rows are in the order of `z`; `z[row.i] ==
  row.sym` with `i` counted over the scored sequence `[L T13]`; the number of rows is
  `len(z)` with a seed and `len(z) - 1` without; exactly one row has `first_fwd` true; the
  `draw` values follow S11.7.
- **C4.4** Support, checked against RAW: for every sampled row the support is not empty and
  equals, as a list in the order of S5.13, **every** place RAW shows `sym` next to its
  context (both context symbols at depth 2, the nearer one at depth 1; before `sym` for a
  forward row, after it for a backward row). `depth` is 2 exactly when RAW shows the
  two-symbol context followed by `sym`. `[P §6.1 Ledger]`
- **C4.5** The seed row: depth 0, `ctx` `[]`, `p` null, `draw` 0, and support equal to every
  position of the word in the `seed` lines per RAW, in log order.
- **C4.6** At `tau = 0/1`: `footprint == 0` and `depth1_total == 1` for every reply of W and
  WC (S12.7).
- **C4.7** Whole-line flags of every reply of W, WC, D1 to D4 equal the test-side answer
  from RAW: `seed` is true exactly when the word sequence equals that of a `seed` line,
  `heard` likewise for learned `partner:human` lines, `self` likewise for the earlier
  non-empty replies of the session. They are computed on the word sequence whether or not
  the reply was cut. `[L T13]`
- **C4.8** H of every reply of W and WC: `terms` and `scope` follow S7.6 to S7.8 from the
  cut flags; `bits` is within `1e-9 * max(1, bits)` of the sum of `-log2` of REF `Tab.P`
  over the same symbols and contexts, with REF's table built from the corpus's `seed`
  lines; `bits_per_word == bits / terms` within 1e-12.
- **C4.9** Every record of D1 to D4 has exactly the fields of S15.2; a status `no_voice`
  record equals S15.4; the only floats are `H.bits` and `H.bits_per_word`; the record's
  `text` equals the text of the reply line in the log.
- **C4.10** For every record of D1 to D4: `tables_sha256` equals the hash of the tables
  rebuilt from the first `events_before` events of the session's log (S15.3).
- **C4.11** For every record of D1 to D4: recomputing it from that log prefix and the
  record's own `rng.run_seed`, `rng.turn`, `tau`, `seed_mode` and `maxlen` gives the same
  line of `ledger.jsonl` byte for byte (S15.6).
- **C4.12** In every record of D1 to D4, `seed.N` and each candidate's `df` equal the
  values test code gets from the lines learned before that turn (P4.5.3). This is the
  independent test of "learned after the reply" (S3.6, S16.3).
- **C4.13** The record is tied to the stream. In every record of D1 to D4: `[L G13; PF5]`
  1. `rng.run_seed` is the session's run seed (P4.6.3);
  2. `rng.turn == events_before - 1`, the ordinal of the partner line (S16.3 step 2,
     S15.8), and it is the number P4.6.6 gives for that entry;
  3. `rng.walk == 0`;
  4. `rng.key_sha256` equals the key of S11.1, in hex, from the test-side stream copy
     (C3.2) made with that run seed and `turn`;
  5. `rng.draws` equals the number of rows;
  6. the replay of C3.9, run on the record's `rows` and `seed.candidates` with RAW of the
     lines learned before that turn (P4.5.3), reproduces the seed word and every row's
     `sym`. For a `no_voice` record there is nothing to replay and `rng.draws` is 0.

**Independent backing.** REF's ledgers and CHK's source lists (C4.1); RAW (C4.4 to C4.7,
C4.12); REF `Tab.P` (C4.8); a test-side copy of the stream and RAW (C4.13). C4.2, C4.10
and C4.11 compare the package with itself; they test determinism and the stated identities,
not correctness.

**True by construction.** A record survives `json.loads(json.dumps(...))` unchanged.

### C5 · Minimum source switches `[S13]`

**Inputs.**
- FX7, FX8 and FX9, including the mixed example over two source sets (the `seed` line alone;
  `seed` and `partner:human` lines together).
- 300 corpora GEN(`c5`, j), `j` = 0 to 299. These have lines of both classes. For each:
  - 20 walked replies at `maxlen` 6: walk `n` = 0 to 19 uses `tau` = grid[`n % 3`], mode
    `input_word` if `n` is even and `none` if odd, the words of corpus line `n % L` as
    partner words, and `Stream.for_walk(BASE + "|C5|" + str(j), n, 0)`. Open ends are the
    cut flags. Source set: the `seed` lines.
  - 20 arbitrary strings from `st = Stream.labelled(BASE, "c5|str|" + str(j))`: length
    `st.below(7)` (0 to 6), each symbol `pick(st, U)` with `U` the sorted vocabulary of all
    lines followed by `zz`. Each string is measured against two source sets (the `seed`
    lines; all lines of both classes) with all four settings of (`open_start`, `open_end`).
- W and WC, source set = the `seed` lines of the corpus.

**The test-side searches** (`tests/brute.py`). Both take open ends. Both return "undefined"
when the source set is empty, the sequence is empty, or a word is in no source line.
`[L T3]`
- **CUTS**: try every subset of the cut points of `z`; a subset counts if every piece is a
  contiguous stretch of one source line (looked up in a set of all such stretches built from
  the raw lines); the answer is the size of the smallest subset.
- **PATH**: a best-path (Viterbi) minimum over assignments of a `(line, position)` to every
  symbol of `z`, where a step costs 0 if it moves to the next position of the same line and
  1 otherwise.
- **ASSIGN**: literal enumeration of every such assignment. It is run only where the product
  of the holder counts of the symbols of `z` is at most 20,000.

**Pass rule.**
- **C5.1** FX7, FX8 and FX9 are exact: values, `defined`, `reason`, `missing`, runs and
  holders. This includes: `i love my` is 1 closed and 0 with the forward end open;
  `i love zebra` is undefined with `missing` `[zebra]`; no word and both ends closed is 1;
  no word and both ends open is undefined (`empty_sequence`); an empty source set is
  undefined (`empty_source_set`); the mixed example is undefined over the `seed` line alone
  and 1 over both classes; `a b c d` cut forward is 0; `b c d e f` cut at both ends is 0;
  the cut reply `a b a b` is 1; for the line `a b c` held once in each class
  (`mixed.same_line_in_two_classes`), X of `a b c` is 0 over the `seed` line alone and 0
  over both classes, with one holder in the first case and both lines as holders in the
  second, and `whole_line.seed` and `whole_line.heard` are both true. `[PF9]`
- **C5.2** On the random set (6,000 walked replies and 48,000 string measurements), for
  every case, with none skipped: the package's result equals CUTS and equals PATH, in value
  or in being undefined. `[L T3]`
- **C5.3** On the random set, where ASSIGN ran, the package equals ASSIGN. How many cases it
  ran on is a read-out, not a pass rule. `[L T3; P §6.1 Source switches, properties]`
- **C5.4** On the random set, for closed sequences with every word in a source line: the
  package equals CHK `X_brute_cuts` and REF `min_switches_dp`.
- **C5.5** `defined` is false exactly when test code finds an empty source set, an empty
  sequence, or a missing word; `reason` is the first that applies (S13.4); `missing` equals
  the distinct missing words, sorted.
- **C5.6** For every defined result, on the random set and on W and WC:
  1. the runs joined in order equal `z` and there are `X + 1` of them;
  2. for every run, the holders are exactly the places where a raw source line holds the
     whole run, each with that line's class, sorted (direct search in the line text);
  3. with both ends closed, `X == 0` exactly when the words equal the whole word sequence
     of a source line;
  4. the number of three-symbol windows of `z` found in no source line is at most `2 * X`.
- **C5.7** On W and WC: X over the `seed` lines is defined for every reply (S13.10), and the
  package equals PATH for every reply. CUTS is run only where `z` has at most 12 symbols,
  and there the package equals CUTS. How many replies that covers is a read-out (P6.6), not
  a pass rule. `[L G12]`
- **C5.8** The same reply measured again after the order of the source lines given to
  `SourceIndex` is reversed gives the same value and the same sorted holders (S11.8).

**Independent backing.** Three test-side searches written without the package; CHK and REF.
There is no "at least 90% not skipped" rule: CUTS and PATH never skip on the random set,
whose sequences have at most 15 symbols.

**True by construction.** None.

**Recorded.** The share of cases ASSIGN ran on. For W and for WC, per corpus: the number of
replies whose `z` has at most 12 symbols (the coverage of CUTS) and the number with more. A
step-0b reviewer's sample of 180 walks per corpus had more than 12 symbols in 62% of the
replies on S and 73% on Q, so on W CUTS is expected to cover about a third of the replies.
PATH covers all of them.

### C6 · Replay and determinism `[S3, S6, S11.8, S15.3, S16]`

**Inputs.** The corpus logs of S and Q; sessions D1 to D4; FX11; three child processes.

**Pass rule.**
- **C6.1** Canonical form. The bytes of FX11 are exact (1,068 bytes and their sha256).
  `canonical_bytes(from_canonical(b)) == b` for the tables of TINY8, S and Q.
  `from_canonical` refuses a `format` other than `parta-tables-v1`. The canonical object has
  exactly the ten keys of S6.2, every row list is sorted as S6.2 says, and no value is a
  float.
- **C6.2** Coverage. A test lists every attribute of `Tables`, `ClassTables` and `Tab` from
  `__slots__` and the set equals the left column of S6.4. For each attribute, changing one
  value in a copy of the TINY8 tables changes the canonical bytes. `[L T17]`
- **C6.3** Corpus replay. For S and for Q: the canonical bytes of the tables held live while
  the log was written equal those rebuilt from the log file read afresh from disk, at the
  full log and at the prefixes of 0, 1, 100, 200, 349 events (S) and 0, 1, 1000, 4000 and
  the full count (Q). `[P §6.1 Replay]`
- **C6.4** Session replay. For D1 to D4: after the last step, the canonical bytes of the
  live tables equal those rebuilt from the session's log file. For D1 also at the five
  prefixes of FX16, of 349, 350, 439, 620 and 798 events: the tables rebuilt from the first
  that many events of the log equal the live tables as they were when the log had that many
  events. `[PL §4]`
- **C6.5** Not yet answered means not learned (S3.9). The prefixes of 350, 620 and 798
  events end with a partner line that has no reply yet (entries 0, 135 and 224). Rebuilt
  from them, `learned` does not hold that line's id, and the canonical bytes equal those of
  the prefix one event shorter.
- **C6.5b** What changes the tables, in D1, comparing canonical objects before and after
  each step: after a `partner:llm` step and after a wordless step, at most the key `said`
  differs; after a `partner:human` step with words, `learned` has gained exactly that line's
  id, and no row of class `seed` has changed in `lines`, `cells`, `totals`, `case` or `sep`.
- **C6.6** The logs of D1 to D4 open without error, and every event id is `"E%08d"` of its
  position (S3.5). In every event of those logs `actor` is `operator` for class `seed`,
  `partner` for `partner:human` and `partner:llm`, and `system` for `self` (S3.2).
- **C6.7** Two processes. `scripts/child_determinism.py` is started three times with the
  pinned interpreter and the house flags, with pipes for its output (never
  `subprocess.DEVNULL`). Each child builds its own log of S and, for each `tau` of the grid,
  runs 500 scripted steps on a fresh copy: `CUE[0]` to `CUE[499]`, class `partner:human`,
  session name `c6c`, `turn` = the step index, mode `input_word`, `maxlen` 40 (the child
  script of FX16). Children A and B use `run_seed` `BASE + "|C6c"`. Child C
  uses `BASE + "|C6c-other"`. Each child reports `hash("a")` and, per `tau`, the sha256 of
  its log file, of its canonical table bytes, of its `ledger.jsonl`, and of its reply texts
  joined by `"\n"`. `[L plan §5]`
  1. A and B report different values of `hash("a")`. (This shows the two processes had
     different hash seeds. `-I` ignores `PYTHONHASHSEED`, so it cannot be set.)
  2. A and B report the same twelve sha256 values.
  3. The main process hashes A's and B's log and ledger files itself and gets the reported
     values; it replays A's logs and gets A's reported table hashes.
  4. C's reply-text hash differs from A's for at least one `tau`.
- **C6.8** Removing a line (a test helper, not a package function): test code drops the
  event `E00000100` from the event list of S and calls `build_tables`. The canonical bytes
  then do not contain the string `E00000100`, and `N` is 348. `[L T16]`

**Independent backing.** Disk against memory (C6.3, C6.4); separate processes with different
hash seeds (C6.7); the script alone (C6.5).

**What C6 cannot show.** The scripted driver answers each partner line at once, so in D1 to
D4 and in C6.7 lines are learned in the order of their ids. Replay of a log in which a
later line is learned before an earlier one is tested by C8.17. `[PF10]`

**True by construction.** C's `ledger.jsonl` hash differs from A's, because a record stores
its run seed and stream key. Only the reply texts (C6.7 part 4) are evidence that the seed
matters.

### C7 · Surface tables and restoration `[S4.7 to S4.10, S14]`

**Inputs.** TINY8; the 300 corpora GENTEXT(j); S; Q; W and WC; FX8, FX12.

**Pass rule.**
- **C7.1** Table equality. On TINY8, the 300 corpora, S and Q: for both classes the
  package's `case` and `sep` equal RAW's, entry by entry: same words and pairs (boundary
  pairs included, the empty separator at a boundary included), same forms and separators,
  same counts, same first `(lid, index)` or `(lid, slot)` (S4.7 to S4.9). `[L T4]`
- **C7.2** For every reply of W and WC, checked against RAW of the `seed` lines: every word
  has a CASE entry; every inner pair has a SEP entry; every boundary that was not cut has a
  SEP entry. `[S14.7; L T4]`
- **C7.3** For every reply of W and WC: `fallbacks` is exactly, in this order, `["sep", 0]`
  if `cut_bwd` plus `["sep", n]` if `cut_fwd`; `from_heard` is empty (S14.5 to S14.7).
  `[L G2]`
- **C7.4** For every reply of W and WC: each written form and separator is the one test code
  picks from RAW by S14.4 (highest count; a tie goes to the smallest first `(lid, index)`);
  the text is their concatenation in the layout of S14.2.
- **C7.5** For every reply of W and WC: splitting the restored text with the test-side split
  of C0.3 and folding gives back the reply's words (S14.8).
- **C7.6** The cases of FX12 are exact (text, `fallbacks`, `from_heard`, and the CASE and SEP
  rows). Each is one small log and one word sequence given to `restore`:

  | Case in FX12 | Log | Words | Must give |
  |---|---|---|---|
  | `most_frequent_form` | `seed` lines `HAL`, `Hal`, `HAL`, `HAL` | `hal` | `HAL` |
  | `tie_goes_to_first_seen` | `seed` lines `Hal`, `HAL` | `hal` | `Hal` |
  | `most_frequent_separator` | `seed` line `hello, there`, then `hello there` five times | `hello`, `there` | `hello there` |
  | `voice_entry_wins_over_more_frequent_heard` | `seed` line `hello there`; `partner:human` line `Hello, there` three times | `hello`, `there` | `hello there`; `from_heard` empty |
  | `heard_serves_what_voice_lacks` | `seed` line `hello there`; `partner:human` line `Good day!` | `good`, `day` | `Good day!`; all five items in `from_heard` |
  | `fallback_when_no_table_has_it` | empty | `zebra`, `dog` | `zebra dog`; all five items in `fallbacks` (S14.5) |
  | `boundary_separators` | `seed` line `"  Hello, World!  "` | `hello`, `world` | the line back exactly |
  | `cut_boundaries_are_not_looked_up` | the same line; both ends cut | `hello`, `world` | `Hello, World` with `["sep", 0]` and `["sep", 2]` (S14.6) |
  | `empty_word_sequence` | any | none | `""`, no fallback (S14.10) |

  Also the two cut cases of FX8: `a b c d` with `["sep", 4]`, and `b c d e f` with
  `["sep", 0]` and `["sep", 5]`. `FIXTURES.json` lists `fallbacks` and `from_heard` in the
  order of the slots in the text. This check compares the two lists as lists in that order
  (S14.5).
- **C7.7** U+0130 round trip (FX12 cases `capital_i_with_dot_round_trip` and
  `capital_i_with_dot_forced_fallback`). `[L T14]` With the one `seed` line
  `"\u0130stanbul"`: the reply's one word restores to that same text, and splitting the
  text again gives the same one word. With an empty log (the CASE fallback forced):
  `restore` writes the word itself, lists `["case", 1]` among the fallbacks, and splitting
  that text gives the two words `i` and `stanbul` (S14.9).

**Independent backing.** RAW, built from the raw lines with the vendored `segment()` and
never from the package's tables. `[L T4]` The cases of FX12 are hand values. In every
corpus of C7.1 learned order equals log order, so "first seen" by learning order and by the
smallest `(lid, index)` are the same there; C8.17 is the case that tells them apart (S4.9).
`[PF10]`

**True by construction.** None.

### C8 · Degenerate cases `[S18, S3.7 to S3.9, S3.12 to S3.15, S4.9, S5.10, S5.13, S6.2, S7.9, S8.2, S12.10, S13.2, S17.9, S17.10]`

Each row is one small log built by the check. Every row but C8.16 takes its literal inputs
and expected values from `FIXTURES.json`, which holds them in full; the list under the
table names the item of each row. Row C8.16 states its inputs here, and each has one
expected result: the call raises. Scripted steps use mode `input_word`, `maxlen` 40 and
`run_seed` `BASE + "|C8"` unless the row says otherwise. "All branches" means the tape
enumeration of C3.

| Part | Exact input | Must hold |
|---|---|---|
| **C8.1** empty voice (S18.1) | An empty log; one scripted step `hello there`, class `partner:human`, `tau` 1/1. | The record equals S15.4 (`status` `no_voice`, `text` `""`, `H` null, X undefined with `empty_source_set`, no rows, 0 draws, `seed.N` 0). The log then holds the partner line and a `self` line with empty text and status `no_voice`. Afterwards `N` is 1, `learned` is `[E00000000]`, `said` is empty. |
| **C8.2** one-word line (S18.2) | One `seed` line `Yes.`. All branches at each `tau`, from `START` and with partner `yes`; also partner `no`. | The ten cells are those of S5.10 and the canonical bytes are FX11. Every branch gives the reply `yes` with mass 1, X = 0, `whole_line.seed` true, text `Yes.`. Partner `yes`: one candidate `[yes, 0, 1]`, reason `uniform_all_zero`. Partner `no`: reason `no_voice_word`. |
| **C8.3** two-word line; a corpus of one line | One `seed` line `Hello there!`. All branches at `tau` 1/1 from `START`, with seed `hello` and with seed `there`. Separately, one `seed` line `My name is HAL.`: all branches at `tau` 0/1 and 1/1, from `START` and with each of its four words as seed. | Every branch gives `hello there` with mass 1; the text is `Hello there!`. Second log: every branch gives `my name is hal` with mass 1, X = 0, and the text is `My name is HAL.`. |
| **C8.4** a word three times; loop; short guard (S18.8, S18.10) | One `seed` line `a a a`, `maxlen` 4. All branches from `START` and with seed `a`, at `tau` 0/1 and 1/1. | The seed row's support is positions 1, 2 and 3 of the line. The leaves, their masses, cut flags, X with open ends, `H.scope` and fallbacks equal FX13; the masses sum to 1; the uncut mass of each reply equals `exact_prob`, which adds over the positions of the seed word. |
| **C8.5** wordless partner (S18.4) | TINY, then scripted steps `""`, `"..."` and `"?!"`, class `partner:human`, `tau` 1/2. | Reason `wordless_partner`, no seed, candidates `[]`, no backward row. After each step at most `said` differs in the canonical object. |
| **C8.6** no voice word (S18.5) | TINY with partner `dogs` and with partner `Zebra crossing!`. S and Q with partner `qzx9 7vvk`. | Reason `no_voice_word`, candidates `[]`, a walk from `START`. For S and Q the check first confirms from RAW that neither `qzx9` nor `7vvk` is in a `seed` line. |
| **C8.7** loop with a short guard (S18.10) | The cases of FX8: one `seed` line `a b a`, mode `none`, `tau` 1/1, `maxlen` 4, all branches; one `seed` line `a b c d e f g` at `tau` 0/1, from `START` at `maxlen` 4 and with partner `d` at `maxlen` 2. | `a b a b`: `cut_fwd` true, X = 1 with the forward end open, `H.scope` `cut_fwd`, fallback `["sep", 4]`. `a b c d`: `cut_fwd`, X = 0. `b c d e f`: both cut flags, X = 0, `H.scope` `cut_both`, fallbacks `["sep", 0]` and `["sep", 5]`. |
| **C8.8** duplicate lines (S18.11); very long line (S18.15) | `seed` lines `a b`, `a b`. Separately, one `seed` line `" ".join("w%d" % (i % 7) for i in range(5000))`. | Duplicates: every forward cell has count 2 and names both ids in log order; the reply `a b` has probability 1 and X = 0 with one run held by both lines at position 0. Long line: `N` 1, 5,000 words, `V` 8, `n_0` 5,001; the tables pass C1b.1 to C1b.4; `exact_prob` of `w0 w1` from `START` at `tau` 0/1 is 1/715. |
| **C8.9** `partner:llm` (S18.12) | TINY, then one scripted step `do you like dogs`, class `partner:llm`, `tau` 0/1. | The seed is `like`; the reply is `i like green tea`. The log gains `E00000004` (`learn` `never`) and `E00000005` (`self`, status `ok`). `N` stays 4, `learned` is unchanged, there is no `partner:human` line, and only `said` differs in the canonical object. |
| **C8.10** wordless corpus lines (S18.3) | `seed` lines `""`, `"..."`, `yes`, `"?!"`. | Four events in the log. `N` 1, `learned` `[E00000002]`, `lines` holds only that id, and no row of the canonical form names another id. |
| **C8.11** all weights 0 (S18.6) | One `seed` line `a b`; partner `a b`; all branches (FX10). | Candidates `[a, 0, 1]` and `[b, 0, 1]`, `N` 1, reason `uniform_all_zero`, two seed branches of mass 1/2, reply `a b` in both. |
| **C8.12** repeated partner word (S18.7) | TINY8, partner `dog dog DOG`. | Exactly one candidate, `dog`. |
| **C8.13** empty forward half (S18.9) | TINY8, partner `dog`, `tau` 0/1, all branches (FX10). | One branch: `i love my dog`. The first forward draw is `<END>` (`first_fwd` true, depth 1). The first backward row is `my` with context `[<END>, dog]` at depth 2. |
| **C8.14** unanswered line (S18.13) | TINY, then one appended `partner:human` line `hello` with `learn` `on_answer` and no reply. | Replay gives the canonical bytes of TINY alone. |
| **C8.15** repeated own reply (S18.14) | One `seed` line `yes`; scripted steps `no`, `maybe`, class `partner:human`, `tau` 1/2. | Record 1: `whole_line.self` false. Record 2: `whole_line.self` true. Both: `whole_line.seed` true. |
| **C8.16** refused input (S18.16, S8.2, S3.7, S3.8, S3.12, S3.14, S3.15, S7.9, S12.10, S13.2, S17.9, S17.10) | See the list below. | Each call raises `ValueError` (for the run folder of S3.14: any exception), and no log file and no table changed. |
| **C8.17** learned order differs from log order (S3.9, S4.9, S5.13, S6.2) `[L G13; PF10]` | Four lines appended with `LineLog`, no driver: `E00000000` `seed` `Hal x` (`learn` `now`); `E00000001` `partner:human` `b HAL` (`on_answer`); `E00000002` `partner:human` `HAL c` (`now`); `E00000003` `self` `hal x` (`never`), `answers` `E00000001`, `status` `ok`. The tables are taken live (`Replayer.apply` on each event) and by replay of the file. | Both give: `learned` `[[0, E00000000], [1, E00000002], [2, E00000001]]`; `N` 3; `df[hal]` 3; `said` `[[E00000003, [hal, x]]]`; nothing left pending. The heard forward cell `c_0[(), hal]` has count 2 and the source list `[[E00000002, 1], [E00000001, 2]]`, in that order. The heard `case` row for `hal` is `[partner:human, hal, HAL, 2, E00000001, 2]`. The canonical bytes of the live tables equal those of the replayed tables and equal the FX13 value: 4,628 bytes, sha256 `b6740fd8ae022d3d8e7645b6f2393a4d4570eb9691341241d3ac0e811f707084`. |

**C8.16 list.** `maxlen` 0; `maxlen` -1; `tau` `(3, 2)`; `tau` `(-1, 2)`; `tau` `(1, 0)`;
`tau` `(2, 4)`; `tau` `(0, 2)`; `tau` `0.5`;
seed mode `keyword`; class `user`; `learn` `later`; a `seed` line with `learn` `on_answer`;
a `partner:llm` line with `learn` `now`; a `self` line with no `answers`; a `self` line with
`status` null; a `partner:human` line with `answers` set; `answers` naming an event that
does not exist; `answers` naming a `seed` line; a second `self` line answering the same
partner line; opening a log file whose second event id is `E00000005`; whose `kind` is
`note`; whose payload lacks `learn`; whose payload has a sixth key; creating a run folder
that exists; appending the text `"\ud800"`; `H` of the TINY voice forward table with no
word and both ends cut (S7.9); `ledger_for_path` on TINY from `START` with the words
`i love zebra` at `tau` 1/1, and with the words `i love my name` at `tau` 0/1 (S12.10);
`SourceIndex` given the two lines `()` and `(a)` (S13.2); `permutation_test` given the call
written out below (S17.10); `block_statistic` given the call written out below (S17.9).

Unless a case names another call: a `maxlen`, `tau` or seed-mode case is one direct call of
`walk` on the TINY tables with the partner words `my`, `dog`, the chooser
`StreamChooser(Stream.for_walk(BASE + "|C8", 0, 0))` and, for the arguments the case does
not set, `tau` `(1, 2)`, mode `input_word` and `maxlen` 40. A class, `learn`, `answers` or
`status` case is one call of `LineLog.append_line` on a fresh copy of the TINY log. A
log-file case is `LineLog(path)` on a file that test code wrote. "No log file and no table
changed" is judged on that TINY log and its tables.

No dial is reduced for the caller: `(2, 4)` and `(0, 2)` are not in lowest terms
and are refused, like a float (S8.2). `[L G3]`

The `block_statistic` call of the list (S17.9, signature of S20.2). Items are `(id, text)`
pairs:

```
blocks    = {"b0": [("b0:0", "ab")],
             "b1": [("b1:0", "abcdef"), ("b1:1", "ghijkl")],
             "b2": [("b2:0", "cd")],
             "b3": [("b3:0", "ef")]}
labels    = {"b0": "V", "b1": "H", "b2": "V", "b3": "H"}
train_ids = {"b0", "b1"}
test_ids  = {"b2", "b3"}
stream    = Stream.labelled(BASE, "voice|C8|s17_9")
block_statistic(blocks, labels, train_ids, test_ids, stream)
```

The voice training set is the one line `ab` (2 characters) and the heard training set is
the two lines `abcdef` and `ghijkl` (6 characters each). The voice set has the smaller
total, so the target is 2, and `equalise` takes no heard line in either seeded order
(S17.6). The heard training set then has no character, and the call must raise
`ValueError` (S17.9). Nothing else is wrong with the call: the train and test ids are
disjoint, both test groups have one block with two characters, and no item id is used
twice.

The `permutation_test` call of the list (S17.10, signature of S20.2):

```
blocks    = {"b0": [("b0:0", "ab")],
             "b1": [("b1:0", "cd")],
             "b2": [("b2:0", "ef")],
             "b3": [("b3:0", "")]}
labels    = {"b0": "V", "b1": "H", "b2": "V", "b3": "H"}
train_ids = {"b0", "b1"}
test_ids  = {"b2", "b3"}
permutation_test(blocks, labels, train_ids, test_ids, 1, BASE, "voice|C8|s17_10")
```

The test block `b3` has the one line `""` and so no normalised character. The call must
raise `ValueError` before it computes `T_obs` (S17.10). Nothing else is wrong with the call:
the two training sets have 2 characters each, so equalising would keep both whole, and the
label starts with `voice` (S17.12).

**Fixture item of each row.** In `c8_degenerate` unless another group is named: C8.1
`empty_corpus`; C8.2 `one_word_line` and `canonical_bytes.one_line_Yes`; C8.3
`two_word_line` and `one_line`; C8.4 `line_a_a_a`; C8.5 `wordless_partner`; C8.6
`no_voice_word`; C8.7 `loop_corpus_maxlen_4` (a pointer to
`guard_cuts.a_b_a_tau_1_maxlen_4`), `guard_cuts.start_maxlen_4` and
`guard_cuts.seed_d_maxlen_2`; C8.8 `duplicate_lines` and `line_of_5000_words`; C8.9
`partner_llm_line`; C8.10 `wordless_corpus_lines`; C8.11
`seed_rule.single_line_a_b_uniform`; C8.12 `repeated_partner_word`; C8.13
`seed_rule.seed_dog_empty_forward_half`; C8.14 `unanswered_partner_line` (its bytes are
those of `canonical_bytes.tiny_four_replies`: 8,071 bytes); C8.15 `repeated_own_reply`;
C8.16 `refused_inputs` (a pointer to the list above); C8.17
`learned_order_differs_from_log_order`.

**What C8.17 tells apart.** A build that sorts source lists by line id gives canonical bytes
with sha256 `1d1a74f65284635f5eef3a734e68304365edba12329a29f924718703f299e2f9`. A build
that takes "first seen" by learning order gives
`96d0a2840417e0ae302b83b859abbc103c1ea2f8be3c16dfc7dc10a7a457b0e0` and the `case` row
`[partner:human, hal, HAL, 2, E00000002, 1]`. Both are in the item under `wrong_builds`.
They are not expected values: a correct build gives neither.

**Independent backing.** The text of S18 and S5.10; CHK for the counts and probabilities of
C8.2 to C8.4, C8.8 and C8.14; hand values, each with its clause, for the rest. C8.17: the
schedule of S3.9 written out in `scripts/fixtures_build.py`, CHK `ClassTables` fed the heard
lines in learning order, and hand rules S4.7 and S4.9; the length and sha256 of its
canonical bytes equal the values a step-0b reviewer computed with separate code.

**True by construction.** None.

**Not tested.** The limit of 10^8 events in one log (S3.5).

### C9 · The voice measure `[S17, S11.10]`

**Blocks.** A block is one dialogue of `corpus/pool_voicecheck_v1.jsonl`: all its lines, both
classes, as items `(id, text)` with id `corpus + ":" + dialogue_id + ":" + str(utt)`. The
3,600 block ids, in file order, are put in the order
`ORD = shuffle(ids, Stream.labelled(BASE, "voice|C9|order"))` (S11.10). `[DP 9]`

**Labels and splits.** Wherever a part takes a list of blocks, the block at even place in
that list is labelled `V` and at odd place `H`. The first two thirds of the list are the
train blocks and the last third the test blocks. So 240 blocks give 160 train (80 `V`, 80
`H`) and 80 test (40, 40); 60 blocks give 40 train (20, 20) and 20 test (10, 10).

**The statistic and the test** are those of S17.9 and S17.10:
`T = (mean D over V test blocks) − (mean D over H test blocks)` and
`p = (1 + number of permutations with |T_r| >= |T_obs|) / (1 + B)`. Every permutation
repeats the whole procedure, equalising included.

**The planted change.** A fixed 13-place rotation of the letters `a` to `z` and `A` to `Z`
(`codecs.encode(text, "rot_13")`), applied to line `j` (from 0) of a block when
`((j + 1) * a) // b > (j * a) // b` for the share `f = a/b`. For `f = 1` that is every line;
for `1/2` lines 1, 3, 5, …; for `1/4` lines 3, 7, 11, …; for `1/10` lines 9, 19, ….

**What is a pass rule here and what is not.** `[R 20261120 D-A; L D-B]` The parts of this
check are C9.1, C9.2, C9.3, C9.6 and C9.7. C9.3 is the one statistical part: chance can
fail it. The other four are exact. The same-corpus split and the null calibration (C9.4
and C9.5 in the draft) and the weaker cases of the planted difference are **calibration
read-outs** (P6.7 and P6.11 to P6.13). Check code computes them inside this check, in
every run, with the inputs, sizes, seeds and labels the draft gave them, because C9.6 and
C9.7 test every fit of them. Their values do not enter the verdict of C9. A value outside
its expected range is reported as `OUTSIDE_RANGE` beside the overall verdict and comes to
Roy. It is not a FAIL (P6.14, P7.5).

**Pass rule.**
- **C9.1** (9a, proper distribution) With a model trained on the 349 lines of S: at each of
  220 contexts the 28 probabilities sum to 1 within 1e-9 and the smallest is above 0. The
  contexts are the empty string and, for `i` = 0 to 72, the first 1, 3 and 5 characters of
  the normalised line `i` of S. A model trained on nothing gives 1/28 for every symbol.
  FX14 holds: `chars` of that string is 17.
- **C9.2** (9b, identities) Two models trained on the same lines give `D == 0.0` exactly for
  any block. A heard model trained on no character gives `D` `None`. Scoring an item whose
  id is in the training ids of either model raises `VoiceLeakError`. For a block of two
  lines, `bpc` equals the two `bits` added, divided by the two `chars` added, with each
  line's `bits` and `chars` taken by test code from the vendored `LetterPrior.bits` on that
  line alone. `[L T5]`
- **C9.3** (9c, planted difference, strongest case) Blocks `ORD[0:240]`. In every `H` block
  (train and test) every line is rotated: the share is `f` = 1/1. `B = 199`, label
  `"voice|C9c|1/1"`. Pass when `T_obs > 0` and `p <= 0.01`. This is the one statistical
  part of C9 (P7.5). The cases `f` = 1/2 and 1/4 and the ordering of the three statistics
  are not pass rules of this part since 2026-11-20. They are the calibration read-out
  P6.11, and `f` = 1/10 is the read-out P6.7. `[PL §4; L D-B]`
- **C9.4** (9d, same-corpus split) Not a part of this check since 2026-11-20. It is the
  calibration read-out P6.12. `[R 20261120 D-A]`
- **C9.5** (9e, null calibration) Not a part of this check since 2026-11-20. It is the
  calibration read-out P6.13. `[R 20261120 D-A]`
- **C9.6** (9f, equal sizes) `[L T5]` For every fit of C9.3 and of the read-outs P6.7 and
  P6.11 to P6.13 (the observed one and every permutation: 200 + 200 + 400 + 1,000 + 6,000
  = 7,800 fits, the same fits as in the draft), check code
  rebuilds the two training sets from the permuted labels and calls `equalise` with the
  stream label S17.10 names for that fit. Each time: the set with the smaller total of `chars` is returned whole; the other
  set's kept lines are some of its lines; and the remaining gap (target minus the total
  kept) is smaller than the `chars` of the shortest line not taken, or every line was taken.
  `chars` is counted by test code with the vendored `normalize`. The reported `info` equals
  the test-side numbers.
- **C9.7** (9g, the test is what S17.10 says) `[DP 9]` All five parts are exact. None
  can fail by chance. Parts 1 to 4 do not depend on how large or how small a p-value is;
  part 5 requires `p == 1.0`, which correct code returns under every seed. "The 65 tests" are the permutation
  tests of C9.3 (1), P6.7 (1), P6.11 (2), P6.12 (1) and P6.13 (60). Part 5 makes one
  more test, on four blocks of its own. It is not one of the 65, and its 100 fits are
  not among the 7,800 of C9.6.
  1. **The whole test, repeated.** For six of the tests, check code repeats every
     permutation itself. It builds the permuted labels with `shuffle` and the two streams
     S17.10 names for permutation `r`, and calls `block_statistic` with the stream S17.10
     names for that fit. That gives its own `T_obs` and its own `T_r` for `r` = 1 to `B`.
     Three things must hold: its `T_obs` is within 1e-9 of the returned `T_obs`; the
     number of `r` with `|T_r| >= |T_obs|`, counted by check code from its own numbers,
     equals the returned `count_ge`; and the returned `p` equals
     `(1 + that number) / (1 + B)` exactly. The six tests are:
     - the planted difference at `f` = 1/4 (P6.11; 240 blocks, `B = 199`, label
       `"voice|C9c|1/4"`). This is the test the draft named;
     - the null data sets `d` = 0 to 4 of P6.13 (60 blocks each, `B = 99`, labels
       `"voice|C9e|0"` to `"voice|C9e|4"`). In these the labels carry no difference, so
       the count is not expected to be 0 and the comparison `|T_r| >= |T_obs|` is really
       exercised. `[DP 15]`
  2. **The p-value is the stated formula.** For each of the 65 tests: the returned `B` is
     the `B` that was given; `count_ge` is an integer from 0 to `B`; and
     `p == (1 + count_ge) / (1 + B)` exactly, with the right side computed by test code
     from the two returned integers. (Python's `/` on two integers gives the correctly
     rounded quotient, so there is one right value.) `[S17.10]`
  3. **The permuted labellings check code builds keep the group sizes.** For every
     permutation of the 65 tests (4 × 199 + 999 + 60 × 99 = 7,735 labellings), in the
     labels check code builds as part 1 says, which C9.6 needs too: the train ids and the
     test ids are those given; every block has exactly one label, `V` or `H`; and the
     numbers of train
     blocks labelled `V` and `H` and of test blocks labelled `V` and `H` equal those of
     the given labels (80, 80, 40, 40 for 240 blocks; 20, 20, 10, 10 for 60). `[S17.10]`
  4. **The statistic is the vendored model's.** For the observed fit and the first five
     permutations of every permutation test of C9.3, P6.11, P6.12 and P6.13 (1 + 2 + 1 +
     60 = 64 tests, the same 64 as in the draft), a statistic that test code computes
     with the vendored `LetterPrior` alone, from the sets `equalise` returned, is within
     1e-9 of `block_statistic`.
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

**The one statistical part.** C9.3 can fail with correct code, if chance hides the planted
difference. No a-priori false-fail rate was computed for it. With `B = 199`, `p <= 0.01`
holds only when at most one of the 199 permutations reaches `|T_obs|`. In a scratch run
under the development seed (P11.4) the statistic at `f` = 1/1 was 10.70 bits per character
and no permutation of 199 reached it (`p` = 0.005). A FAIL of C9.3 with no located code
defect stands and comes to Roy (P7.5). `[L D-B]`

**What a pass of each part shows.** C9.3 shows the measure responds to a difference planted
in every line of one group. It does not show that the response grows with the share
altered; P6.11 and P6.7 report that. C9.7 shows that `permutation_test` returns the stated
count over the stated permutations and the stated formula for `p`, on the tests each part
names. Part 3 tests the labellings that check code builds with the package's `shuffle`.
The function does not return its own labellings, so they are tied to those only where
part 1 repeats a whole test. Part 5 is the part that tests the labellings
`permutation_test` itself makes: on its four blocks, one that breaks a group size makes
the call raise, and an exception inside a check makes it FAIL (P5). Part 5 also tests
the `>=` and the absolute value in the count. It does not show that the labels are
shuffled at all: a build that never shuffles returns the same three values there. Part 1
shows the shuffling, on six tests. No pass rule shows that the p-value is not too small
when there is no difference. P6.12 and P6.13 report that, each with its expected range. No
part shows that D measures voice.

**The port's layers.** The planner's design maps C9 to the port's layer 4 (planted
difference, then a same-corpus split) and layer 7 (null calibration)
(`design/DESIGN_PLANNER.md`, section 4). Since 2026-11-20, of layer 4 only the strongest
planted case has a pass rule here (C9.3). Its same-corpus split is the read-out P6.12, and
layer 7 is the read-out P6.13. Neither has a pass rule. `[R 20261120 D-A; L D-B]`

**Seed text against pool text: read-out only.** `[L T9]` See P6.9. No p-value is computed.
The 349 seed lines are one source with no conversations, so they are in effect one block,
and no valid permutation of block labels exists. Permuting their lines would be the
line-by-line null that the proposal's rule 3 forbids (S17.11).

**Independent backing.** The vendored `LetterPrior` and `normalize`, called directly by test
code (C9.1, C9.2, C9.6, C9.7); check code's own repetition of the permutations and its own
arithmetic for `p` (C9.7). The expected values of C9.7 part 5 follow from S17.6, S17.9
and S17.10 by the argument given in that part; a stand-alone computation with the two
letter-model source files gave the same values (P11.4). The expected ranges of the
read-outs rest on binomial arithmetic, given where each range is stated (P6.12, P6.13).

**True by construction.** None.

### C10 · Isolation `[S1.3, S11.9, S16.1, S20.8 to S20.10; L T1, T20, T21]`

**Inputs.** The whole run: the main process and the three child processes of C6.7.

**Mechanisms.**
- Every script puts the folder root on `sys.path` itself, before it imports anything from
  the folder, because `-I` leaves the script's folder off `sys.path`. It does its
  standard-library imports before that insert, so that no file in the folder root can take
  the place of a standard-library module (S20.8). `[L T21, G9]`
- In `scripts/run_checks.py` and `scripts/child_determinism.py` the order is fixed:
  1. the first statement imports `sys` and records `sys.modules` as (name, file, path
     entries); `[L T1]`
  2. then the audit hook is installed, before any other module of the standard library or
     of the folder is imported, apart from what the hook itself needs (`os`, which is
     already loaded at start-up); `[L T20]`
  3. then the script's other standard-library imports;
  4. then the `sys.path` insert; `[L T21]`
  5. then the imports from the folder (`freeze`, `parta`, `tests`).

  The hook comes before the other imports so that it sees them. The insert comes after the
  standard-library imports, as S20.8 requires.
- The audit hook is installed with `sys.addaudithook`. It cannot be removed. It counts, and
  keeps the first 20 of each kind:
  - **write-opens outside the roots:** an `open` event whose path is a string, whose mode
    contains `w`, `a`, `x` or `+` or whose flags have any of `os.O_WRONLY`, `os.O_RDWR`,
    `os.O_APPEND`, `os.O_CREAT`, `os.O_TRUNC`, and whose absolute, case-normalised path is
    under neither the folder nor the local folder. An `open` event whose first argument is
    an integer file descriptor is not counted (it wraps a handle that is already open, such
    as a pipe to a child);
  - **socket events:** any event whose name starts with `socket.`;
  - **other file changes outside the roots:** `os.mkdir`, `os.rename`, `os.remove`,
    `os.rmdir` and `shutil.*` events with a path outside both roots; `[DP 10]`
  - **other processes:** `subprocess.Popen`, `os.system`, `os.exec`, `os.spawn`,
    `os.posix_spawn` and `os.startfile` events other than the three child launches of C6.7.
    `[DP 10]`

  A path that starts with the Windows extended-length prefix `\\?\` is compared without it.
  That holds for both kinds that compare a path with the roots (write-opens and other file
  changes). Pytest deletes the old `pytest_basetemp` folder through such paths. `[L G5]`
- Each child installs the same hook and reports its counts and its module records to the
  main process.

**Pass rule.**
- **C10.1** In the main process and in each child: 0 write-opens outside the roots, 0 other
  file changes outside the roots, 0 socket events. `[L T20]`
- **C10.2** Exactly three `subprocess.Popen` events in the main process, each starting the
  pinned interpreter with `-I -B -X utf8` and `scripts/child_determinism.py`; 0 in the
  children; 0 of the other process events anywhere.
- **C10.3** Start-up modules. In the main process and in each child, the modules **from
  site-packages** in the first-statement record are exactly the three of P3.7. `[L T1]`
- **C10.4** Later modules. At the end of the run, every module in `sys.modules` that is not
  in the first-statement record is one of: a built-in or frozen module; a module whose file
  is under `<prefix>\Lib` or `<prefix>\DLLs` and not under `<prefix>\Lib\site-packages`
  (`<prefix>` is `C:\Users\roypo\miniconda3\envs\mercy311new`); a module whose file or path
  is under the folder; or one of the two entries `typing.io` and `typing.re`, which `typing`
  itself puts into `sys.modules` on Python 3.11 and which are classes, not modules (no
  file, no path, no spec). Each such entry is listed in the result. The same holds in each
  child. `[L T1; PF1]`
- **C10.5** Source scan of the package (test code parses every `.py` file under `parta/`
  with `ast`): `[DP 10]`
  1. every import is of a module under `parta` or of a standard-library module in this
     list: `__future__`, `abc`, `bisect`, `collections`, `contextlib`, `copy`, `dataclasses`,
     `enum`, `fractions`, `functools`, `hashlib`, `heapq`, `importlib`, `io`, `itertools`,
     `json`, `math`, `numbers`, `operator`, `os`, `pathlib`, `re`, `string`, `struct`,
     `sys`, `types`, `typing`, `unicodedata`. Only `parta/checks.py` may also import `ast`,
     `codecs`, `shutil`, `subprocess` and `tests`. The five vendored files under
     `parta/vendor/` are scanned too. One import in them is allowed by name, in that file
     only: `from alphabet import …` in `parta/vendor/identity_prior/letter_prior.py`. That
     file is a byte copy that may not be edited (S20.3), and `alphabet` there is the
     vendored file beside it, which the loader places in `sys.modules` only while
     `letter_prior.py` loads (S20.3). The relative import `from .contracts import …` in
     `parta/vendor/mercy_v5_min/events.py` is an import of a module under `parta`. A
     submodule of a listed module counts as that module (`collections.abc`, which two
     vendored files import); `[PF8, SP7]`
  2. so nothing under `parta/` imports `random`, `time`, `datetime`, `socket`, `platform`
     or any network module (S1.3, S11.9). Durations are measured by `scripts/run_checks.py`,
     which is not part of the package;
  3. no file under `parta/` or `scripts/` calls `input` or reads `sys.stdin` (S16.1: no
     chat entry point). `[L T16]`
- **C10.6** Independence scan: `tests/brute.py` and `tests/rawindex.py` import nothing from
  `parta` except `parta.symbols` and `parta.vendor.load`. `[DP 10]`
- **C10.7** Every file under `scripts/`, except `scripts/copy_oracles_0a.py`, has an
  explicit `sys.path` insert of the folder root before its first import of anything from
  the folder, and its module-level imports of the standard library come before that
  insert (S20.8). `[L T21, G9]` The exception: `copy_oracles_0a.py` was written and run at
  step 0a, before this rule. It imports only the standard library, makes no insert, and it
  is not edited now because it produced files that stage 1 freezes (S20.8 names the same
  exception).

**How C10 feeds the verdict.** A failure of C10.1 to C10.4 makes the whole run **VOID**
(P8): the run was not isolated, so its other results are not evidence. A failure of C10.5 to
C10.7 is a plain FAIL: it is a defect in the code.

**Under pytest.** The audit hook is installed by the first statements of
`tests/conftest.py`, with the same counting rules. C10.3 and C10.4 are skipped, and C10's
evidence carries the sentence "module audit skipped under pytest". Pytest and its
dependencies load from site-packages, so the audit cannot pass there. C10.2 is judged only
in a pytest run that also ran C6.7. A failure of C10 under pytest is a development FAIL,
never a VOID: only `run_checks.py` gives a VOID. `[L T1, G5]`

**Independent backing.** The interpreter's own audit events; the source files themselves.

**True by construction.** None.

---

## P6 · Read-outs (no pass rule)

These numbers are reported from the registered run only. Development runs may print them;
those copies are not reported. No read-out can change a verdict. `[L plan §5]` P6.7 and
P6.11 to P6.13 are calibration read-outs (P0.4): each has an expected range, or says that
it has none, and is reported as P6.14 says.

- **P6.1** On W, for each corpus, each `tau` and each seed mode (1,000 replies per cell):
  the share of replies with `whole_line.seed` true; the distribution of X; the distribution
  of `footprint`; the share cut (forward, backward, both); reply length in words (minimum,
  median, maximum); H `bits_per_word` by `scope`, never pooled across scopes (S7.8); the
  share of walks by seed reason. `[PL §4]`
- **P6.2** Beside the whole-line rate: how many voice lines (`seed` lines) have `maxlen`
  words or more, for S and for Q at `maxlen` 40 and at `maxlen` 3. Such a line can never
  come out whole and uncut from a `START` walk (S10.14). `[L T15]`
- **P6.3** On W: among replies with `whole_line.seed` true and no cut, the share whose
  restored text equals the exact original text of some `seed` line with that word sequence.
- **P6.4** The same quantities as P6.1 on WC.
- **P6.5** C3: leaves per enumeration (total and largest); how many replies C3.6 left out;
  in (b2), how many candidates had `w_int` 0 beside a positive one and were reached by
  input (ii). `[L T2; PF6]`
- **P6.6** C5: the share of random-set cases on which ASSIGN ran. For W and for WC, per
  corpus: the number and the share of replies whose `z` has at most 12 symbols, which is
  the coverage of the cut-subset search in C5.7, and the number with more. `[L T3, G12]`
- **P6.7** (calibration read-out, no range) The planted difference at `f = 1/10`: blocks
  `ORD[0:240]`; in every `H` block (train and test) the share `f` = 1/10 of the lines is
  rotated, by the rule at the head of C9; `B = 199` and label `"voice|C9c|1/10"`. Reported:
  `T_obs`, `count_ge` and `p`. Reported only: no expected range is stated, and the word is
  `NO_RANGE`. `[PL §4; L D-B]`
- **P6.8** C9.6: the largest remaining gap and the largest gap as a share of the target,
  over all fits.
- **P6.9** Seed text against pool text. `[L T9]` Voice training items: the lines of S with
  even index. Held-out seed items: the lines of S with odd index. Heard training items: the
  lines of blocks `ORD[480:600]`. Held-out pool items: the lines of blocks `ORD[600:720]`.
  For `s` = 0 to 9: equalise the two training sets with
  `Stream.labelled(BASE, "voice|seedpool|" + str(s))`, train both models, and compute D of
  the held-out seed items taken as one block and D of the held-out pool items taken as one
  block. Reported: the mean of each D over the ten subsample seeds, and the ten values.
  **D only. No p-value** (reason under C9).
- **P6.10** The full first-statement module record; the modules loaded later; the duration
  of each check; the build time of each corpus log; the sizes of S and Q (lines, lines per
  class, word types of the voice).

**Calibration read-outs of the voice measure** (P6.11 to P6.13, and P6.7 above).
`[R 20261120 D-A; L D-B]` The blocks, the order `ORD`, the labels and splits, the statistic,
the test and the planted change are those defined at the head of C9. Each read-out below
has the inputs, sizes, seed labels and statistics that the draft's part of C9 had, so no
number is lost. Check code computes them inside C9 in every run (C9.6 and C9.7 test every
fit of them). Their values and words do not enter the verdict of C9. A word is about a
value. If a fit of a read-out raises an exception, there is no value: that is an
exception inside C9, and C9 FAILs as P5 says. It is not a chance failure and P7.2
applies.

- **P6.11** **Planted difference, weaker cases** (in the draft: part of C9.3). Blocks
  `ORD[0:240]`. In every `H` block (train and test) a share `f` of the lines is rotated,
  for `f` = 1/2 and for `f` = 1/4. `B = 199`, labels `"voice|C9c|1/2"` and
  `"voice|C9c|1/4"`. Reported for each `f`: `T_obs`, `count_ge` and `p`. Also reported:
  whether `T_obs(1/1) > T_obs(1/2) > T_obs(1/4)` holds, with `T_obs(1/1)` taken from C9.3.

  Expected ranges. They are the draft's pass rules for these cases:
  - at `f` = 1/2: `T_obs > 0` and `p <= 0.01`;
  - at `f` = 1/4: `T_obs > 0` and `p <= 0.01`;
  - the ordering holds.

  Three words are given, one for each line above. No a-priori probability was computed
  for any of the three. In a scratch run under the development seed (P11.4) the statistics
  were 10.70, 2.48 and 1.16 bits per character for `f` = 1/1, 1/2 and 1/4, and no
  permutation of 199 reached any of them (`p` = 0.005 each). `[PL §4; L D-B]`
- **P6.12** **Same-corpus split** (in the draft: C9.4, 9d). Blocks `ORD[240:480]`,
  unaltered. `B = 999`, label `"voice|C9d"`. Reported: `T_obs`, `count_ge` and the
  two-sided `p` (S17.10 compares absolute values).

  Expected range: `p > 0.01`. One word is given.

  A-priori probability that correct code is within the range: about 99.0%. Under random
  labels the p-value is uniform on 1/1000 … 1, so `P(p <= 0.01) = 10/1000`.

  This read-out would be within its range for almost any statistic. It is kept because it
  is the port's "same-corpus split" layer. `[R 20261120 D-A]`
- **P6.13** **Null calibration** (in the draft: C9.5, 9e). 60 disjoint data sets, `d` = 0
  to 59, each the 60 blocks `ORD[60 * d : 60 * d + 60]`, unaltered. `B = 99`, label
  `"voice|C9e|" + str(d)`. Reported: for each `d`, `T_obs`, `count_ge` and `p`; and two
  counts over the 60 p-values: how many are at or below 0.10, and how many are at or below
  0.50.

  Expected ranges:
  - at most 12 of the 60 p-values are at or below 0.10;
  - at least 18 and at most 42 of them are at or below 0.50.

  Two words are given, one for each count.

  A-priori probability that correct code is within both ranges: about 99.3%. With `B = 99`
  each p-value is uniform on 1/100 … 1, and the 60 are taken as independent, as the draft
  took them. The number at or below 0.10 is Binomial(60, 0.1), and
  `P(13 or more) = 0.0057`. The number at or below 0.50 is Binomial(60, 0.5), and
  `P(17 or fewer, or 43 or more) = 0.0011`. So at most 0.0068 that either count is outside
  its range. Counting the two together exactly (each p-value at or below 0.10 with
  probability 0.10, above 0.10 and at or below 0.50 with 0.40, above 0.50 with 0.50) gives
  0.0067. `[R 20261120 D-A]`
- **P6.14** **How a calibration read-out is reported.** `[R 20261120 D-A]`
  1. Each is written into the result file (P4.9.2) and the report with its values, its
     expected range as stated here, and one word per range: `WITHIN_RANGE` when the stated
     condition holds, `OUTSIDE_RANGE` when it does not, `NO_RANGE` for P6.7. Check code
     works the word out from the condition as written here, with the same comparisons
     (`>`, `<=`) on the returned numbers. In whole numbers the conditions on `p` are:
     `p <= 0.01` at `B = 199` is `count_ge <= 1`; `p > 0.01` at `B = 999` is
     `count_ge >= 10`; `p <= 0.10` and `p <= 0.50` at `B = 99` are `count_ge <= 9` and
     `count_ge <= 49`. The comparison on the float `p` gives the same answer for every
     possible count (worked out while drafting, P11.4).
  2. The words are not check verdicts. They are never written `PASS` or `FAIL`. They do
     not enter P9.1 to P9.3, and an `OUTSIDE_RANGE` is not a failure under P7.2.
  3. Every `OUTSIDE_RANGE` of the registered run is stated in the summary of the report,
     beside the overall verdict, with the a-priori probability given here, or with the
     words "no a-priori probability was computed" (P6.11). It comes to Roy (P7.5).
  4. As for every read-out, a development run may print these, and those copies are not
     reported.

---

## P7 · Failure protocol

- **P7.1** Every result is kept: passing, failing and VOID, development and registered. A
  result file is never overwritten or deleted (P4.9.1). `[L plan]`
- **P7.2** **A check FAILs in the registered run.** The result stands and is reported. Then:
  1. Look for the defect. Write a dated amendment (P10) that names the failing result file,
     the failing clause of this file, the cause, and the files to change, and quotes the UTC
     stamp of that run's start line.
  2. If the defect is in the package, the amendment must name the `BUILD_SPEC.md` clause the
     code broke. `[L T6]`
  3. If the defect is in check or test code (stage 2, outside the instrument), the amendment
     must name the clause of this file that the code failed to carry out, and show the
     expected value's independent source. `[DP 11]`
  4. Fix, write a new code freeze under a dated name (P10.2), and re-run the **whole** suite
     with the **same registered seed** (P4.3.2). `[L T6]`
  5. The report gives both results.
- **P7.3** A code-only amendment needs no new go from Roy. **Any change to what a stage-1
  file says needs Roy's go**, quoted in the amendment with its date. The stage-1 file itself
  is still not edited: the amendment states the new rule or value, in new files, and the
  next code freeze pins those files (P10.2). `[L T6]`
- **P7.4** **No criterion changes after a result.** A pass obtained by changing a pass rule,
  an input, a size, a tolerance or a seed after seeing a registered result is void, unless
  Roy's go covers that exact change; the earlier FAIL is then still reported beside the
  later result, and the later result is never called the first registered result.
  `[PL §5; house rule]`
- **P7.5** **A chance failure stands.** C9 has one statistical part that is a pass rule:
  C9.3, the planted difference with every line of one group altered. A FAIL of C9.3 with no
  located code defect stands as FAIL. No a-priori false-fail rate was computed for it, and
  the result says so beside the FAIL (P9.2). No re-run clears it. It goes to Roy.
  `[L T6; PF14; L D-B]`

  **A calibration read-out outside its range is not a failure.** This holds for P6.11,
  P6.12 and P6.13 (P6.7 has no range). The value is reported as `OUTSIDE_RANGE`, beside the
  overall verdict, with its a-priori probability where one was computed (P6.14). It does
  not make C9 or the run FAIL, and it does not change the overall verdict. No re-run is
  made to clear it. It goes to Roy. `[R 20261120 D-A; L D-B]`

  **If a code defect is then found behind an `OUTSIDE_RANGE`.** This paragraph is the
  lead's. It is not a decision of Roy's: it follows from P10.5, P7.2 and P7.3. The fix
  changes a stage-2 file, so it needs an amendment and a new code freeze (P10.5). The
  amendment names the result file, the clause of the read-out and the cause, and quotes
  the UTC stamp of that run's start line, as P7.2 step 1 says for a FAIL. The whole suite
  is then re-run with the same registered seed (P7.2 step 4), and the report gives both
  results. The expected ranges are part of this file. Like every rule in it, they are
  not changed after a result without Roy's go (P7.3). `[L; from P10.5, P7.2, P7.3]`
- **P7.6** **No reroll.** There is no second registered run without an amendment or a VOID
  note (P7.8, P8.9). A re-run after an amendment uses the same seed, so it meets the same
  random inputs. Before the first registered result no check is run under the registered
  seed (P4.3.3), and freezing the same stage-2 bytes again gives the same seed (P4.3.2).
  `[L T6, G4]`
- **P7.7** Fixes may never be "add data" or a hand-written special case for a failing input.
  `[house rule]`
- **P7.8** **A VOID run** is kept. A dated note `VOID_<tag>.md` quotes the UTC stamp of the
  run's start line and states the condition, the mechanism that caught it and the cause. If
  the cause can be removed without changing a frozen file (for example OneDrive altered a
  file and it is restored to its frozen bytes), the run is repeated with the same registered
  seed. If not, P7.2 or P7.3 applies. `[DP 12]`
- **P7.9** A development failure needs no amendment before the stage-2 freeze. It is fixed,
  and the failing development output stays in `results/dev/`. The report lists every failing
  development run. `[L plan §8]`

---

## P8 · VOID conditions

A VOID run gives no verdict on the checks. Each condition has the mechanism that detects it.

| # | Condition | Mechanism |
|---|---|---|
| P8.1 | A network attempt: any socket event in the main process or a child | The audit hook (C10.1). `[L T20]` |
| P8.2 | A file opened for writing, or made, renamed or removed, outside the folder and the local folder | The audit hook (C10.1). `[L T20]` |
| P8.3 | A process started other than the three children of C6.7 | The audit hook (C10.2). Such a process has no hook and cannot be audited. `[DP 10]` |
| P8.4 | A stage-1 or stage-2 hash mismatch at the start or the end of the run: the freeze check reports a frozen file as `changed` or `missing`, a file as `extra`, or an `error` (in a development run made before the stage-2 freeze, the error `required stage is not frozen: code` is left out, P2.4) | The freeze check of P2.4, made by `run_checks.py` in its own process at both points. A registered run does not start on a mismatch (P2.5). |
| P8.5 | A vendored file, oracle file or corpus file fails its hash on load | The loaders check sha256 before use and raise (S19.8, S20.3, P4.7.6). `run_checks.py` turns that error into VOID. |
| P8.6 | A different interpreter or different flags | `run_checks.py` and each child compare `sys.executable`, `sys.version`, `unicodedata.unidata_version` and the flags of P3.6 with the values of P3.6. |
| P8.7 | The start-up modules from site-packages are not the three of P3.7 | C10.3. `[L T1]` |
| P8.8 | A module loaded after start-up from outside the standard library and the folder (the two `typing` entries of C10.4 are not such modules) | C10.4. `[L T1]` |
| P8.9 | A second registered run while an earlier registered start line is named by no amendment and no VOID note | `run_checks.py --registered` reads `results/RUN_HASHES.jsonl` and refuses if it holds a registered start line, with or without a result, whose UTC stamp is quoted in no `AMENDMENT_<tag>.md` and in no VOID note in the folder. The report lists that file against the amendments and notes. `[L plan §6; PF11]` |
| P8.10 | A result file was overwritten, altered or removed | Results are opened for exclusive creation. At report time every result line of `results/RUN_HASHES.jsonl` must match a file on disk by sha256. |
| P8.11 | The seed in a registered result is not the one P4.3.2 gives; or the sha256 of `FROZEN_SPEC.json`, of `FROZEN_CODE.json` or of a `FROZEN_CODE_<tag>.json` differs between two result files that both record it (development results included) | `run_checks.py` records the seed and the sha256 of every freeze file (P4.9.2). Before it starts, every run compares them with every earlier result named in `results/RUN_HASHES.jsonl` and under `results/dev/`; the report repeats the comparison. `freeze.py` cannot detect this itself: a deleted freeze file can be written again. The sha256 printed at each freeze is in the hand-off to Roy (P2.3). `[L T6, G4; SC5]` |
| P8.12 | A child process did not report, or reported another interpreter | The main process requires three complete reports (C6.7, P8.6). |
| P8.13 | The run stopped before writing its result (crash outside a check, power loss) | A start line in `results/RUN_HASHES.jsonl` with no result line of the same stamp (P4.9.1). The run folder it names is kept. `[PF11]` |

- **P8.14** An exception inside a check is FAIL, not VOID, unless it is the hash error of
  P8.5.
- **P8.15** OneDrive can alter a file in the folder during a run. P8.4 detects that. It
  cannot be prevented. `[L plan §9]`

---

## P9 · Verdict words

- **P9.1** Per check (C0, C1, C1b, C2, C3, C4, C5, C6, C7, C8, C9, C10): `PASS` or `FAIL`.
  A check is `PASS` only if every numbered part passed. The failing parts are listed. The
  parts of C9 are C9.1, C9.2, C9.3, C9.6 and C9.7; the ids C9.4 and C9.5 are pointers to
  read-outs and are not parts.
- **P9.2** A FAIL of C9.3 is written `FAIL (statistical part; no a-priori rate was
  computed)`. It counts as FAIL. C9.3 is the only statistical part that is a pass rule.
  `[L T6; PF14; L D-B]`
- **P9.3** Overall, one of:
  - `VOID`: any condition of P8 holds. This comes before the other two.
  - `INSTRUMENT_CHECKS_PASS`: not VOID, and all twelve checks are `PASS`.
  - `INSTRUMENT_CHECKS_FAIL`: not VOID, and at least one check is `FAIL`.
- **P9.4** Only a result of `run_checks.py --registered` carries an overall verdict that is
  reported as the registered verdict. A development result carries the same words with the
  prefix `DEV_`.
- **P9.5** `INSTRUMENT_CHECKS_PASS` means "the code computes what the build spec says on the
  named inputs". It is not a statement about replies. The report must not paraphrase it as
  more than that (P11).
- **P9.6** **Words of the calibration read-outs.** Each calibration read-out (P6.7, P6.11
  to P6.13) carries `WITHIN_RANGE`, `OUTSIDE_RANGE` or `NO_RANGE` (P6.14). These are not
  verdict words. They do not enter P9.1 or P9.3: an `OUTSIDE_RANGE` does not make C9
  `FAIL`, and the overall verdict can be `INSTRUMENT_CHECKS_PASS` beside it. The report
  states every `OUTSIDE_RANGE` beside the overall verdict (P6.14 part 3).
  `[R 20261120 D-A]`

---

## P10 · Amendment and errata naming

- **P10.1** An amendment is two files beside this one: `AMENDMENT_<tag>.md` (what failed or
  what must change, the clause, the cause, the files, and Roy's go quoted if it changes what
  a stage-1 file says) and `AMENDMENT_<tag>.json` (the sha256 of the `.md` and of every
  changed or new file, written **before** the re-run and before the amendment freeze).
  `<tag>` is the date as `YYYYMMDD`; a second amendment on one day adds an underscore and a
  lower-case letter, starting at `b` (`20261125_b`, then `20261125_c`), as `freeze.py` rule
  F8 requires. `[PL §5; L G7; SC1]`
- **P10.2** After an amendment, `freeze.py code --amendment AMENDMENT_<tag>.md` writes
  `FROZEN_CODE_<tag>.json` beside the first `FROZEN_CODE.json`, which is kept and never
  rewritten. The command refuses if `AMENDMENT_<tag>.json` does not exist, and the new
  freeze pins both amendment files. An amendment file that the code freeze in force does
  not pin is reported by the freeze check as `extra`, and an edited one as `changed`.
  There is **no second freeze of stage 1**: `FROZEN_SPEC.json` is written once and stage-1
  files are never edited (P7.3). No `FROZEN_SPEC_<date>.json` is ever written (F15). The
  freeze check verifies stage 1 against `FROZEN_SPEC.json` and stage 2 against the code
  freeze in force (F10). `[L G7, G9; SC3]`
- **P10.3** Errata are corrections of a statement in a report or read-out. They go in
  `ERRATA_<YYYYMMDD>.md` beside `REPORT.md`. The report itself is not edited. `[PL §5]`
- **P10.4** A VOID note is `VOID_<tag>.md`, with `<tag>` formed as in P10.1 (P7.8).
- **P10.5** Never edited: every stage-1 file after its freeze, every freeze file, every
  result file, every amendment once its `.json` is written, and the proposal. A stage-2 file
  changes only under an amendment, followed by a new code freeze.
- **P10.6** The section "Amendments" at the end of this file stays empty. Amendments are
  separate files, because this file is frozen.

---

## P11 · What the result establishes and what it does not

- **P11.1** If the verdict is `INSTRUMENT_CHECKS_PASS`, it establishes, for the named inputs
  and the pinned interpreter:
  1. intake, the tables, both estimators, the walk, the ledger, X, restoration and the voice
     measure compute what `BUILD_SPEC.md` says, as far as the parts of C0 to C9 test them;
  2. the tables are rebuilt byte for byte from the log, and two processes with different
     hash seeds give identical logs, tables, ledgers and texts;
  3. the run touched no network and wrote nothing outside its two folders.
- **P11.2** It does **not** establish:
  1. anything about reply quality, voice, identity or conversation;
  2. that X or the footprint tracks anything a reader would call recombination;
  3. that any setting of `tau`, `maxlen` or the seed mode is a good one;
  4. anything about borrowing (`beta > 0`), own-line learning, more than one walk per turn,
     echo reasons, or any part of Part B (S1.5);
  5. the voice difference D for generated replies. It is out of scope: a reply is made of
     voice word pairs, so D is positive by construction; the remedy the core could use
     (rebuilding the voice model without the reply's supporting lines) is not built.
     `[L T7]`
  6. anything about the port in `megahal_study_20261115/`, whose results are not evidence
     here and are not changed by this;
  7. proposal decisions 4 and 6. The pool class convention (S19.4) is a test convention
     only. `[L T8]` Roy's approval of seed mode `input_word` covers the offline instrument
     only. Decision 6, Mercy's conversational no-echo decision, stays open (P14.2, D-C);
     `[R 20261120 D-C]`
  8. **byte-identical results on another interpreter or platform.** `math.log` and
     `math.log2` come from the platform's maths library, and `str.lower`, `str.isalnum` and
     NFKC depend on the Unicode tables (14.0.0 here). Results are byte-reproducible only on
     the pinned interpreter; `[L T22]`
  9. behaviour on inputs the checks do not name, for example a log near 10^8 events;
  10. that the driver is fit for a live conversation. It is offline and scripted, with no
      chat entry point; `[L T16]`
  11. that the permutation p-value of the voice measure is well calibrated when there is
      no difference, or that the measure detects a planted difference weaker than one in
      every line of a group. No pass rule covers either. They are calibration read-outs
      (P6.11 to P6.13 with expected ranges, P6.7 with none), and the verdict
      `INSTRUMENT_CHECKS_PASS` can stand beside an `OUTSIDE_RANGE` (P9.6).
      `[R 20261120 D-A; L D-B]`
- **P11.3** A `FAIL` or `VOID` establishes only what its evidence shows. It is reported with
  that evidence.
- **P11.4** **Scratch work done while drafting.** It is not part of the record and proves
  nothing about the package, which did not exist when it was done. Files are under
  `C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_prereg/`.
  - `snap.py`: the start-up modules of P3.7.
  - `hook_probe.py`: what an audit hook sees from `platform.platform()`,
    `subprocess.DEVNULL`, a child launch with pipes and ordinary file writes (P4.9.3, C6.7,
    C10).
  - `pool_probe.py`: the line counts of P3.5, from a second implementation of the rule;
    that S has no line of 40 words or more and Q has 18 such `seed` lines; that `qzx9` and
    `7vvk` are in no `seed` line of S or Q; that all of `CUE[0]` to `CUE[999]` have a word
    found in S and in Q.
  - `tree_probe.py`: with CHK's `G` and an earlier draft of the small-corpus generator,
    the enumerations of C3 (b2) totalled 37,934 leaves over 100 corpora and three dial
    settings, at most 1,825 for one corpus and setting, and agreed with CHK `exact_prob`
    within 2e-16 on the replies C3.6 compares. `scripts/fixtures_build.py` makes the same
    measurement on the registered generator under the development seed and stores it in
    `FIXTURES.json` (`generators.c3b_measurement_dev_seed`): 32,782 leaves over 1,005
    starts, at most 728 for one start, 6,604 complete replies, 2,690 of them left out of
    the comparison with CHK, and 41 words in 34 of the 100 corpora with `w_int` 0 beside a
    positive one.
  - `c9_sim.py`: a stand-alone copy of S17.6 to S17.10 that calls the two letter-model
    source files directly, run on the voice-check dialogues with the development seed and
    the block order, labels and splits of C9. Results: the planted difference (C9.3 at
    `f` = 1/1, P6.11 at 1/2 and 1/4) gave the statistics 10.70, 2.48, 1.16 with `p` =
    0.005 each, and 0.054 with `p` = 0.215 at `f` = 1/10 (P6.7); the same-corpus split
    (P6.12; C9.4 in the draft) gave `p` = 0.418; the null calibration (P6.13; C9.5 in the
    draft) gave five p-values at or below 0.10 and twenty-five at or below 0.50; the rule
    of C9.6 held in all 7,800 fits, with a largest gap of 315 characters, 3.9% of its
    target (so a fixed 2% rule would have failed, as the critics said). The three groups
    of fits (planted, same-corpus, null) took about 14, 16 and 22 minutes when run side by
    side on this machine. That is more than the planner's estimate of 20 to 25 minutes for
    C9. No pass rule depends on run time. These numbers say that the rule of C9.3 and the
    expected ranges of P6.11 to P6.13 can be met on this data. They are not results of the
    package and they are not the registered inputs: the registered run uses another seed.
  - Scratch work of the step-0b correction of this file (2026-11-19) is in the folder
    `parta_0b_fix_prereg/` beside `parta_0b_prereg/`: a copy of this file as it was before
    the correction, the dry-run output of the two prep scripts, a real run of both in a
    scratch copy of the folder (the manifest hashes of P3.5), and the citation check (every
    `S` clause and every `FIXTURES.json` item this file names).
  - Scratch work of the second correction of this file (2026-11-19) is in the folder
    `parta_0b_round2_fixer/` beside them: the audit-hook run of the pytest command of P2.6
    in a scratch copy of the folder, and the citation check made again.
  - Scratch work of the third correction of this file (2026-11-19) is in the folder
    `parta_0b_round3_fixer/` beside them: copies of the five changed files as they were
    before it, the check of the `block_statistic` case of C8.16 against the vendored
    `normalize`, a pytest probe of `capsys`, `capfd` and `caplog` under the three options,
    and the citation check made again. The final verification is in
    `parta_0b_round3_verifier/`: a rebuild of `FIXTURES.json`, both prep scripts and both
    freezes run in a scratch copy of the folder, and the audit-hook run of the pytest
    command with and without each of the three options.
  - Scratch work of the edit of 2026-11-20 (Roy's decisions, P14) is in the folder
    `parta_roy_decisions_editor/` beside them: a copy of this file as it was before the
    edit, the arithmetic for the a-priori probabilities of P6.12 and P6.13 and for the
    whole-number form of the conditions of P6.14 (`probs.py`), and the citation check
    made again.
  - Scratch work of the second edit of 2026-11-20 (the findings X0 to X9 and the go) is
    in the folder `parta_go_editor/` beside them: a copy of this file as it was before
    the edit, the citation check made again, and `tie_case.py`. The findings themselves
    are the file `parta_roy_decisions_X_findings.md` in the folder above these, and the
    verifier's work is in `parta_roy_decisions_verifier/`. `tie_case.py` is a
    stand-alone copy of S11.1 to S11.3, S11.10 and S17.4 to S17.10 that runs the two
    letter-model source files from their original place after checking their sha256
    against P3.1. On the four blocks of C9.7 part 5, under the development seed and
    three other seeds: both training sets have 4 characters and no fit draws anything;
    `T_obs` is 14.05 bits per character under every seed; every one of the 99 `T_r` is
    `T_obs` or `-T_obs` exactly (51 and 48 under the development seed); `count_ge` is
    99 and `p` is 1.0. A count made with `>` gives 0, and a count without the absolute
    value gives 51 under the development seed. A wrong build that shuffles the four
    labels together makes `block_statistic` raise in 35 of 99 permutations under that
    seed. The 100 fits took under one second.
- **P11.5** **Running time.** A step-0b reviewer estimated about 1.6 to 2 hours for the
  whole suite in one process: C9 about 49 minutes, C6.7 about 15, D4 about 14, W and WC
  about 10, the rest about 10. That is an estimate from scratch measurements of the parts.
  It is unmeasured until the build exists. No pass rule depends on time. `[L G11]`

  The edits of 2026-11-20 changed none of the fits the draft's parts of C9 made: the
  read-outs P6.11 to P6.13 are the same fits. They added two things to the work. C9.7
  part 1 repeats five null data sets (500 fits on 60 blocks each). That is not in the
  reviewer's estimate. By the scratch timing of P11.4 (6,000 such fits in about 22
  minutes) it is about 2 more minutes. That too is an estimate. C9.7 part 5 makes 100
  fits on four blocks of one line each; in the scratch computation of P11.4 they took
  under one second.

---

## P12 · Drafter's choices and notes

- **P12.1** Each choice below fills a gap that the planner's design, the triage and the
  build spec left open. The lead confirmed DP 1 to DP 14 on 2026-11-19. DP 7 is not in this
  table any more: the lead ruled on it (G12), so C5.7 carries `[L G12]` and the ruling is a
  row of P12.3. The number is not reused. DP 15 was made on 2026-11-20, in the edit that
  carried out Roy's decisions (P14). It was not among the choices confirmed on 2026-11-19.
  The lead confirmed it on 2026-11-20. DP 16 was made on 2026-11-20 too, after an
  independent check of that edit found that part 3 of C9.7 tested only the labellings check
  code builds, so that the labellings `permutation_test` itself makes were tested only
  through the count of part 1. The lead confirmed it that day.

| # | Choice | Clause | Why |
|---|---|---|---|
| DP 1 | Test inputs are drawn with the package's own `Stream` under named labels; the generator GENTEXT | P4.3.6, P4.4.2 | `FIXTURES.json` already defines the corpus generator on that stream. GENTEXT adds mixed case, varied separators and wordless lines, which that generator lacks. |
| DP 2 | W is made by direct calls of `walk` on unchanged tables, with one run seed per cell. A second set, WC, uses `maxlen` 3. | P4.6.1, P4.6.2 | S19.7 says a direct call of `walk` neither logs nor learns its cue. At `maxlen` 40 almost no reply is cut, so the cut rules would not be exercised at scale without WC. |
| DP 3 | Sessions D2, D3 and D4, and the settings of D1 (`tau` 1/2, mode `input_word`, `maxlen` 40) | P4.6.3 | D1's script is in `FIXTURES.json`, but not its settings. D2 gives records cut at both ends, D3 records in mode `none`, D4 records on a corpus with both classes. |
| DP 4 | The expected split of every line also comes from a test-side `groupby` | C0.3 | It makes intake's check independent of the vendored `segment()`. |
| DP 5 | Normalisation is tested exactly in fractions as well as to 1e-9 in floats | C1.2 | S7.5 states it exactly. The proposal's row asks for 1e-9. |
| DP 6 | The extra input `zz` per corpus in C3 (b2); leaf mass taken from the chooser's weights | C3 | Mass from the chooser does not depend on the rows under test. |
| DP 8 | Three child launches (two with one seed, one with another); the main process re-hashes the children's files | C6.7 | The planner listed "two children" and "different seed differs" separately. |
| DP 9 | C9: block order, labels by place, two thirds train, the rotation rule for a share `f`, and part C9.7 | C9; the read-outs P6.7 and P6.11 to P6.13 use the same order, labels, splits and rotation | T11. C9.7 ties `permutation_test` to `block_statistic` and to the vendored model, which its return value alone does not show. |
| DP 10 | C10: other file changes and other processes are counted; the import allow-list; the independence scan; the scan for `input` | C10 | T20 names write-opens and sockets. A folder made or a file removed outside the roots is also a write outside them, and a process without the hook cannot be audited. The allow-list is strict: a module not on it needs an amendment. |
| DP 11 | An amendment for a defect in check or test code names the clause of this file | P7.2 | T6 covers package defects. A defect in a check breaks no build-spec clause. |
| DP 12 | `results/RUN_HASHES.jsonl`; VOID notes; a VOID run may be repeated with the same seed | P4.9, P7.8, P8.9, P8.10 | The VOID conditions "overwritten result" and "second registered run" needed a mechanism. |
| DP 13 | The start-up rule compares only the site-packages part of the snapshot | P3.7, C10.3 | That part is what T1 is about. The full list is recorded. |
| DP 14 | The platform is recorded with `sys.platform` and `sys.getwindowsversion()`, not `platform.platform()` | P4.9.3 | On this machine `platform.platform()` raises a socket event and starts `cmd.exe`. Under T20 that would make every run VOID. |
| DP 15 | The full repetition of a permutation test is also made on the null data sets `d` = 0 to 4 of P6.13. (Made on 2026-11-20 and confirmed by the lead that day.) | C9.7 part 1 | Once the same-corpus split and the null calibration were read-outs, no pass rule ran the test where its count is not expected to be 0. In the scratch run of P11.4 no permutation reached the statistic at `f` = 1/1, 1/2 or 1/4 (at `f` = 1/10, 42 of 199 did), so on the case the draft named, `f` = 1/4, the count compared is 0. Five null sets make the count and the formula for `p` an exact test. Parts 2 and 3 of C9.7 (the formula on all 65 tests; group sizes in every permuted labelling check code builds) were asked for by the lead with the edit. |
| DP 16 | The tie case of C9.7 part 5. Made on 2026-11-20 and confirmed by the lead that day. | C9.7 part 5 | Part 3 tests only the labellings check code builds; this case tests the ones `permutation_test` makes, and its `>=`. |

- **P12.2** Notes on the other stage-1 files. Each is a point where this file had to choose
  a reading. All ten are settled. Notes 1, 3, 4, 8 and 10 were open when this file was
  drafted on 2026-11-19. The lead settled them that day, and the clauses they touch follow
  the outcome.
  1. **Order and form of `fallbacks` and `from_heard`.** *Settled.* S14.5 states both: the
     order of the slots in the text, and the `[kind, slot]` form for both lists.
     `FIXTURES.json` lists them that way (`groups.surface.assumptions`), and C7.3 and C7.6
     compare them as lists in that order.
  2. **An unreduced dial.** *Settled by G3.* S8.2 now refuses a dial that is not in lowest
     terms, and C8.16 lists `(2, 4)` and `(0, 2)` among the calls that must raise.
  3. **`platform.platform()`.** *Settled.* S20.10 and P4.9.3 both forbid the call (DP 14).
  4. **Cue lines in sessions.** *Settled.* S19.7 says cue lines are never taken in as
     corpus, and that a direct call of `walk` (W and WC) neither logs nor learns its cue. In
     the scripted sessions and the child processes a cue used as a `partner:human` script
     entry is logged in that session's own log copy and learned when it is answered. S19.7
     says that too.
  5. **The oracle loader.** *Settled by G6.* It lives under `tests/` (P2.1, S20.4), and
     `freeze.py` closes `oracles/` at stage 1.
  6. **No second spec freeze.** *Settled by G9* (P10.2, `freeze.py` rule F15).
  7. **`scripts/copy_oracles_0a.py` has no `sys.path` insert.** *Settled by G9.* S20.8 and
     C10.7 name it as the one exception.
  8. **C9.6 and the package.** *Settled: nothing changes.* `permutation_test` returns no
     record of its equalising, so C9.6 calls `equalise` again on the same sets and stream
     labels. S17.10's result gets no field for the gap.
  9. **Fixture names.** *Settled.* `FIXTURES.json` exists. Every group and item this file
     names is in it, and it holds the literal cases of every C8 row but C8.16, whose only
     expected result is that each call raises.
  10. **Two uses with one stream key.** *Settled.* S11.1 forbids one key string only for
      two uses whose draws a check needs to be different. Two uses on different logs, or
      with different settings, may share a key, and S11.1 names P4.3.5 as the list of every
      such case (rows of C8; the three `tau` runs of a child of C6.7; children A and B).
      Each runs on its own log, and no pass rule needs two of them to differ.
- **P12.3** **The lead's rulings of 2026-11-19 on the step-0b review findings**, as this
  file carries them. They are settled and are not questions for Roy.

| Id | Ruling | Where in this file |
|---|---|---|
| G1 | Every fix a reviewer wrote is accepted as written unless a ruling below changes it | The findings that name this file: PF0 to PF11, PF13, PF14, SC0, SC1, SC3, SC5, SC6, SC7, SC14 and SP7, each in the clause it names. Of PF14 only the wording for C9.3 is still in P7.5 and P9.2: its wording for C9.4 and C9.5 went out on 2026-11-20 with D-A (P14.2) |
| G2 | Surface at a cut boundary: no lookup; the separator is empty and is listed as a fallback | C7.3, C7.6, C8.7 (S14.6) |
| G3 | The actor of a class-`self` line stays `system`. The dial must be a fraction `a/b` in lowest terms with 0 ≤ a ≤ b; anything else is refused | C8.16 for the dial (S8.2). The actor rule is in S3.2 and is tested by C6.6. |
| G4 | The registered seed is made from the `files` object of the first `FROZEN_CODE.json`, not from its bytes; no check runs under it before the first registered result; every run records and compares the freeze hashes; the printed hashes go to Roy; there is no log of freezes | P2.3, P4.3.2, P4.3.3, P4.9.2, P7.6, P8.11 |
| G5 | Pytest: capture off, logging plugin off, `pythonpath = .`, the folder name `pytest_basetemp` | P2.6, C10 (mechanisms: the `\\?\` prefix; under pytest) |
| G6 | `oracles/` is closed at the stage-1 freeze, like `corpus/`; the oracle loader lives under `tests/` | P2.1, P2.2, P4.7.6 |
| G7 | An amendment is two files; no amendment freeze without the `.json`; the same-day tag has an underscore | P2.3, P10.1, P10.2 |
| G8 | One subsample per fit in the block statistic (build spec D 19) | C9 (S17.9); nothing changed here |
| G9 | Build-spec and script details: rank order, byte form of the sample files, manifest layouts, the pool's `direction` field, standard-library imports before the insert, cue file minimum 1,000, no `FROZEN_SPEC_<date>.json`, the freeze check made in the process | P2.4, P2.5, P3.5, P4.6.5, P10.2, C10 mechanisms, C10.7 |
| G10 | The status line does not say the go is pending; the GO placeholder line stayed until Roy gave the go | header. Roy gave the go on 2026-11-20, and the placeholder was replaced by it that day: the GO line quotes it (P14.4) |
| G11 | Running time: about 1.6 to 2 hours by a reviewer's estimate, unmeasured | P11.5 |
| G12 | C5: the cut-subset search runs only where `z` has at most 12 symbols and its coverage is a read-out; the best-path search runs on every reply. The reviewer's smaller points are fixed | C5.7, P6.6; C1 and C2 inputs (draw order), P4.3.5, C3 (b1) and C8.7 (`tau` 0/1), P4.8.2, P12.2 note 9, C1b header |
| G13 | New checks and rules: C8.17 and its fixture, C3.9, C4.13, the added enumerations, every fixture item compared with a count per group, the start line | C8.17, C3.9, C4.13, C3 (b1), C3.4, P4.8.3, P4.8.4, P4.9.1, P8.9, P8.13 |

---

## P13 · Amendments

None. (This section stays empty; see P10.6.)

---

## P14 · The nine points put to Roy, and how they were settled

The draft put nine points to Roy. They were settled on 2026-11-20, before the go: by
Roy's two messages as the lead reads them (P14.2) and, for part of point 3, by the lead's
amendment D-B. The go came later the same day (P14.4). This section is the record of
both. The GO line in the header quotes the go.

### P14.1 Roy's words (2026-11-20, verbatim)

Message 1. Roy put it to the lead with the question "do you agree with this:".

> Before giving the go, I’d settle two P14 decisions. I’d report C9.4 and C9.5 as calibration results because chance alone can fail them. I’d also approve input_word for the offline instrument alongside the unseeded mode. It deliberately carries a word from the partner’s line into the generated reply, so Mercy’s conversational no-echo decision would stay open

The lead agreed, proposed one amendment (D-B below) and labelled it as the lead's, and
said that the other seven points could be accepted as drafted.

Message 2. Roy sent it after that.

> go ahead with adding the seven points

Message 3, the go, came after these two. It is quoted in P14.4.

### P14.2 The lead's reading of those words

What follows is the lead's reading of messages 1 and 2. It is not Roy's words. **If this
reading is wrong on any point, the point is corrected before the stage-1 freeze.**
Neither of the two messages of P14.1 was the go for the build and the registered run.
The go came in a third message (P14.4).

- **D-A.** C9.4 (same-corpus split) and C9.5 (null calibration) are no longer pass/fail
  parts of check C9. They are reported as calibration read-outs (P6.12, P6.13). The
  expected range of each is stated in this file before the run. A value outside its range
  is reported as outside its range and comes to Roy. It is not a FAIL and it does not
  change the overall verdict (P6.14, P7.5, P9.6).
- **D-B.** This is the lead's amendment. The lead proposed it to Roy before message 2 and
  labelled it as the lead's. Message 2 does not mention it. Roy has not said yes or no to
  it in words. On 2026-11-20, before the go, the lead told Roy that the amendment was the
  lead's and asked him to say so if he wanted all of C9.3 kept as a check. Roy's next
  message was the go (P14.4); he did not object. That is not a yes in words, so the
  amendment stays labelled as the lead's. It is carried out in this file as the lead's
  amendment. It stands unless Roy says otherwise before the stage-1 freeze; if he does,
  C9.3 and P6.11 are corrected before the freeze. The amendment is this: C9.3 (the
  planted difference is detected) is treated the same way where chance can fail it. Only
  its strongest case stays a pass/fail part: every line of one group altered (share
  `f` = 1), with `T_obs > 0` and `p <= 0.01`. The cases `f` = 1/2 and `f` = 1/4 and the ordering
  `T_obs(1/1) > T_obs(1/2) > T_obs(1/4)` are calibration read-outs (P6.11). So is
  `f` = 1/10 (P6.7), which was a read-out in the draft too. No a-priori false-fail rate
  was computed for the `f` = 1 case. A FAIL of it with no located code defect stands and
  comes to Roy (P7.5).
- **D-C.** Seed mode `input_word` is approved for the offline instrument. It is built and
  checked beside mode `none`. The approval covers the instrument only. Mercy's
  conversational no-echo decision (proposal decision 6) stays open. Any use of a reply as
  a conversational line needs its own prereg and go.
- **D-D.** The other seven points (1, 2, 4, 5, 6, 7 and 8 below) are accepted as drafted.

### P14.3 The nine points, in the order the draft had them

Each point is given as the draft put it, in short, and then its outcome.

1. **The scripted driver.** The core includes an offline driver that feeds pre-written lines
   through log, walk, reply and learning (S16; sessions D1 to D4 and C6.7 here). It is
   needed to test "learned after the reply" and replay. It has no chat entry point, and
   C10.5 checks that. The draft asked whether an offline driver is inside "core only".
   **Outcome: settled as drafted.** The driver is inside the core. `[R 20261120 D-D]`
2. **The pool class convention.** In the pool sample the replying side of each dialogue is
   class `seed` and the other side `partner:human` (S19.4, P3.5). It is a test convention
   and brushes against proposal decision 4 without deciding it.
   **Outcome: settled as drafted.** The convention stands as a test convention only, and
   decision 4 stays undecided (P11.2 item 7). `[R 20261120 D-D]`
3. **Statistical parts of C9.** In the draft C9.3, C9.4 and C9.5 were pass/fail parts.
   C9.4 and C9.5 could fail with correct code about 1.0% and at most 0.7% of the time, and
   C9.3 had no computed rate. The draft named the alternative: make them read-outs, which
   leaves the null of the voice measure with no pass rule.
   **Outcome: changed as stated in D-A and D-B.** C9.4 and C9.5 are the calibration
   read-outs P6.12 and P6.13. Of C9.3 only the case `f` = 1 is a pass rule; the weaker
   cases are the read-out P6.11. The null of the voice measure has no pass rule
   (P11.2 item 11). The exact parts of C9 stay pass rules, and C9.7 now also recomputes
   the p-value. `[R 20261120 D-A; L D-B]`
4. **Rulings that are the lead's, not the proposal's.** Bits per word for a cut reply
   (S7.7); exact-integer sampling with seed weights rounded at 2^-32 (S8.2, S9.3); a dial
   that must be a fraction in lowest terms between 0 and 1, anything else refused (S8.2);
   no lookup of the surface at a boundary the length guard cut (S14.6); one subsample per
   fit in the voice statistic, where the proposal's rule 1 says "repeat with several seeds,
   report the mean" (S17.9; the mean over seeds is kept only in the read-out P6.9); and no
   p-value for seed text against pool text (P6.9). These six are the ones most likely to
   matter to Roy. The full list is `BUILD_SPEC.md` S23.1 (36 rows). It includes two places
   where the build spec says a sentence of the proposal is wrong: the depth of the first
   backward step (S12.6) and "X is defined for every walked reply" (S13.4).
   **Outcome: settled as drafted.** The rulings stand as `BUILD_SPEC.md` S23.1 lists them.
   `[R 20261120 D-D]`
5. **The local folder.** Logs go to
   `C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119/`. That is
   not the Desktop that Explorer shows (which is the OneDrive one). The folder is made by
   hand at step 0c, before the stage-1 freeze. The report will give the full path.
   **Outcome: settled as drafted.** `[R 20261120 D-D]`
6. **One go covers the build and one registered run.** After the stage-2 freeze the run
   happens once. Its seed is fixed by the frozen code, and no check is run under that seed
   before the run (P4.3). A failure is handled by P7: a FAIL stands and is reported; a fix
   that changes only code needs no new go from Roy and is re-run with the same seed (P7.3);
   any change to what a stage-1 file says needs Roy's go. Anything beyond the core
   (borrowing, own-line learning, Part B, any use of a reply as a conversational line)
   needs its own prereg and go.
   **Outcome: settled as drafted.** The go that Roy gave later on 2026-11-20 (P14.4)
   covers the build and one registered run. `[R 20261120 D-D]`
7. **The freeze hashes come to Roy.** On the day of each freeze the hand-off gives Roy the
   sha256 that the freeze command printed, and after the stage-2 freeze also the value `h`
   that the seed is made from (P2.3). He is asked to keep them. They are the record that a
   freeze was made once: `freeze.py` cannot detect a freeze file that was deleted and
   written again, and it keeps no log (P8.11).
   **Outcome: settled as drafted.** `[R 20261120 D-D]`
8. **Running time.** The whole suite is estimated at about 1.6 to 2 hours in one process.
   That is a reviewer's estimate and is unmeasured until the build exists (P11.5). A run
   that stops part-way is VOID and is repeated with the same seed (P7.8, P8.13).
   **Outcome: settled as drafted.** P11.5 notes about 2 more minutes for the work added to
   C9.7 on 2026-11-20. `[R 20261120 D-D]`
9. **Seeding from the partner's line.** In seed mode `input_word` a reply grows from a word
   of the partner's line, so the reply contains that word (S9.8, S10.13). Sessions D1, D2
   and D4, the child runs of C6.7 and half of W use this mode; mode `none` is built and
   tested beside it. The core is an instrument and no reply is used as a conversational
   line. The draft asked whether building and checking the `input_word` mode is acceptable
   inside the core.
   **Outcome: settled as drafted, with the scope of D-C.** The mode is approved for the
   offline instrument only. Proposal decision 6 (the no-echo ruling) stays open
   (P11.2 item 7). `[R 20261120 D-C]`

**Not questions for Roy.** The lead's rulings G1 to G13 on the step-0b review findings are
settled; P12.3 lists them in one place. The ten notes on the other stage-1 files are
settled too (P12.2). Five of them were open for the lead when this file was drafted on
2026-11-19 (notes 1, 3, 4, 8 and 10) and were settled that day. The drafter's choices DP 1
to DP 14 other than DP 7 were confirmed by the lead on 2026-11-19 (P12.1). DP 15 was made
on 2026-11-20 with the edit for the decisions above and confirmed by the lead that day
(P12.1). DP 16, the tie case of C9.7 part 5, was made that day after an independent check
of that edit, and the lead confirmed it that day too (P12.1).

### P14.4 The go (2026-11-20)

Message 3. Roy sent it on 2026-11-20, after messages 1 and 2.

> ok lets make the design

The lead did not take this as the go without asking. The lead's question to Roy, word for
word, is the next paragraph. The words in it are the lead's, apart from the five words of
Roy's that it quotes.

*You wrote "ok lets make the design". Is that your go to build Part A? If it is, I quote
those words with today's date in the prereg, freeze the spec and prereg, build the code,
and run the checks once. I won't treat it as the go unless you confirm, because the go
gets frozen word for word.*

The lead offered three answers. Their wording is the lead's:

1. "Yes, that is the go"
2. "Not yet, drafts first"
3. "I meant something else"

Roy chose the first: "Yes, that is the go".

So the go was given on 2026-11-20. The GO line in the header quotes message 3 with that
date.

**What the go covers.** Step 0c (the local folder, the vendored files, the corpus files
and their manifests), the build, both freezes and the one registered run (P14.3 point 6).

**What it does not cover.** Anything outside the core: borrowing, own-line learning,
Part B, and any use of a reply as a conversational line each need their own prereg and go
(P14.3 point 6). After the stage-1 freeze, any change to what a stage-1 file says needs a
new go from Roy, quoted in the amendment (P7.3).

**What was written into this file after the go.** The corrections for the findings X0 to
X9 (the second item of "Changes between this draft and the freeze") were written in after
the go and before the stage-1 freeze. They are the lead's rulings. One of them adds a pass
rule, C9.7 part 5 (DP 16). Eight wording corrections from the last check before the freeze
were written in then too (the last item of that list); none of them changes a rule.
