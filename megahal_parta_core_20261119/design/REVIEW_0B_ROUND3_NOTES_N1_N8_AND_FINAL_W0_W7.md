# Step 0b, rounds 3 and 4: eight notes (N1 to N8) and the final verification (W0 to W7)

The round-2 fixer left eight notes (section 6 of its report in `REVIEW_0B_ROUND2_VERIFIER_V0_V9.md`). The lead ruled on them (text in `raw/part-a-step-0b-fixes-round3-*.js`). The round-3 fixer's report:

ROUND-3 FIXER REPORT (Part A core, step 0b) — N1 to N8 applied; all checks clean; nothing frozen, nothing written outside the five permitted files and my scratch folder.

Folder: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/
Scratch: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_round3_fixer/ (before/ copies of the five files, cite.py + cite_out.txt, check_spec.py, n3_check.py, fx_diff.py, FIXTURES_rebuild.json, freeze_check.txt, dry_vendor.txt, dry_pool.txt, pt/ pytest probe)

== ONE ROW PER NOTE ==

N1 — APPLIED WITH CHANGE (PREREG only; BUILD_SPEC not touched for it).
- PREREG C10, "Mechanisms", directly under the audit hook's four counted kinds: "A path that starts with the Windows extended-length prefix `\\?\` is compared without it. That holds for both kinds that compare a path with the roots (write-opens and other file changes). Pytest deletes the old `pytest_basetemp` folder through such paths. `[L G5]`"
- Not added to BUILD_SPEC S20.9: S20.9 only says "a file opened for writing outside the folder and the local data folder"; it does not state how a path is compared (absolute, case-normalised is only in C10). The condition "if S20.9 states the path rule" is, on my reading, not met. Lead may overrule.
- My choice to flag: the tag `[L G5]` (P0.2 requires a source tag; G5 owns `pytest_basetemp`). Change it if the lead wants another id.

N2 — APPLIED. PREREG P4.8.1 now begins: "`FIXTURES.json` holds every literal expected value that is a number, a string or a structure computed from an oracle. An expected outcome that is "the call raises `ValueError`" or "the value is 0 for a path the walk cannot take" may be stated in the clause of this file itself, with no expected value in `FIXTURES.json` (the list of C8.16; `exact_prob` of `i love zebra` in C3.5). Each value in `FIXTURES.json` is produced by ..." (rest unchanged). No fixture item added.

N3 — APPLIED. PREREG C8:
- S17.9 added to the C8 heading tag list and to the C8.16 row's clause list (before S17.10).
- C8.16 list gains "`block_statistic` given the call written out below (S17.9)", followed by a code block with the exact call (signature of S20.2):
  blocks = {"b0": [("b0:0", "ab")], "b1": [("b1:0", "abcdef"), ("b1:1", "ghijkl")], "b2": [("b2:0", "cd")], "b3": [("b3:0", "ef")]}
  labels = {"b0": "V", "b1": "H", "b2": "V", "b3": "H"}; train_ids = {"b0", "b1"}; test_ids = {"b2", "b3"}
  stream = Stream.labelled(BASE, "voice|C8|s17_9"); block_statistic(blocks, labels, train_ids, test_ids, stream)
  plus a paragraph giving the reason (voice total 2 = target; each heard line has 6 characters; equalise takes none in either seeded order; heard training set has no character -> ValueError) and stating that nothing else is wrong with the call (train/test disjoint, both test groups non-empty with characters, no item id reused — so the error cannot be the "empty test group" branch or VoiceLeakError).
- Verified in scratch (n3_check.py) with the hash-checked source of the vendored alphabet.normalize: chars ab=2, abcdef=6, ghijkl=6, cd=2, ef=2; in both possible orders taken=[] total=0 gap=2.
- New stream label "voice|C8|s17_9" starts with `voice` (S17.12) and is used nowhere else. meta.counts unchanged (no fixture item).

N4 — APPLIED (three places). Wording now: the fixtures `capsys` and `capfd` "cannot be used: a test that asks for one fails at set-up with `AttributeError`".
- BUILD_SPEC S20.9; PREREG P2.6 (the `-p no:capture` bullet); pytest.ini comment (the `-p no:capture` item). The caplog wording ("cannot be used ... KeyError") was already right in all three and is unchanged.
- Checked by a scratch pytest 8.4.2 run with the three options (pt/): capsys and capfd -> ERROR at set-up, AttributeError ('NoneType' object has no attribute 'set_fixture'); caplog -> KeyError on reading records; plain test passes.

N5 — APPLIED. G5 description is now "capture off, logging plugin off, `pythonpath = .`, the folder name `pytest_basetemp`" in BUILD_SPEC S23.1 (G5 row) and PREREG P12.3 (G5 row).

N6 — APPLIED. PREREG header paragraph keeps "None yet." and gains: "The three step-0b review rounds were part of drafting and are recorded in `design/` (the two design manifests)." The existing parenthesis about the three reviews is kept (re-wrapped only). See problem 1 below.

N7 — APPLIED. PREREG P7.6: "There is no second registered run without an amendment or a VOID note (P7.8, P8.9)." (paragraph re-wrapped, no other wording change).

N8 — APPLIED. Nothing renamed. PREREG P4.4.1 gains, before its table: "The name `c3b`, which `FIXTURES.json` and `scripts/fixtures_build.py` also write "C3b", is the name of a corpus generator set and not a clause id: this file has no check C3b, and the corpora of that set are inputs of C3."

ALSO: P12.2 note 8 left exactly as the round-2 fixer wrote it. GO placeholder line present exactly once, alone on line 15, unchanged. No clause renumbered.

== FILES CHANGED (sha256, bytes) ==
BUILD_SPEC.md              0036800165ee60dc829ef585b9e150f535239529ce1d92c4eca86b696c256f65   115,255  (was dfe3658e…, 115,172)
PREREG.md                  10305f276fd82ab9052ec04a874a4718f398c98c7db1b704324317a599b6d87b   137,424  (was 608ba165…, 135,257)
pytest.ini                 ccd0dae85f67e401067af2d5c7099c719a407a5742f7800ac95ad81783b152ce     3,549  (was 34c04e45…, 3,484)
scripts/fixtures_build.py  e57025e360a60f03dd11fc7b082711ff84c5196b19367804aac10f304ee908c2   183,067  (was fc350684…, 183,028) — only S21_COPIED_FROM and the 2-line comment above it
FIXTURES.json              15462e5e91ec7bd25ae99432b6fff0a027f8c740c27d0537eefa7dca66d7026b   603,896  (was 29d58b89…, same size)
Unchanged: freeze.py cd22ba38713758a529dc96f3bfae9e597bac459911bddb8dc2910456edebbd25 (33,240); design/, oracles/, the other scripts.
All five: LF only, no tabs, no trailing spaces.

== STEP RESULTS ==
(1) BUILD_SPEC: two hunks only (S20.9 capsys/capfd sentence; S23.1 G5 row). Section S21 byte-identical to before (11,422 bytes, sha256 of the section e21a62fb3ac58f227d56092971a66929fa8e7346002aa2686f961284b0f99eeb). Cited S-ids: 244 distinct, 0 unresolved (220 clauses, 24 sections).
(3) S21_COPIED_FROM = 0036800165ee60dc829ef585b9e150f535239529ce1d92c4eca86b696c256f65. FIXTURES.json rebuilt; second build to scratch with --out is byte-equal. Cross-checks: 4016 passed, 0 failed, 180 true by construction, 121 check names; "BUILD_SPEC S21 comparison: all agree = True". meta.counts: 158 items in 14 groups, 117 outside build_spec_s21_comparison (41). Diff against the previous FIXTURES.json: exactly two lines (build_spec_sha256_at_build and build_spec_sha256_when_copied).
(4) Citation check (round-2 cite.py, copied and adapted for the two deliberate "C3b" mentions in P4.4.1): RESULT ALL RESOLVED, 25 of 25 report rows with 0 unresolved. PREREG cites 164 distinct S-ids, 245 distinct P/C ids (208 numbered P/C clauses), 8 F rules, 14 DP, 17 FX, 10 G, 21 T, 35 group.item fixture items, 17 c8_degenerate items, 11 surface items — all exist. Other files' citations also resolve (FIXTURES.json 107 S / 11 P,C; fixtures_build.py 117 S / 11 P,C; pytest.ini 1 S / 2 P,C; BUILD_SPEC 5 P,C; freeze.py 9 P,C). P4.8.4 table equals meta.counts; 97 enumerations; addopts identical in pytest.ini, P2.6 and S20.9; stage-1 names 23 + 75 oracle files = 98; pinned sha in FIXTURES equals BUILD_SPEC.md now. No stale hash or byte count of a changed file is quoted anywhere in the stage-1 files.
(5) freeze.py check: exit 3, "stage 1: not frozen", "stage 2: not frozen", 11 of 23 named stage-1 files not yet existing (the step-0c ones), "PREREG.md holds the placeholder "GO: PENDING" on line(s) 15". vendor_copy.py --dry-run: exit 0, all 6 sources equal their pins, nothing written. build_pool_sample.py --dry-run: exit 0, pool equals its pin, nothing written. Both dry-run outputs are byte-identical to the round-2 fixer's. Folder listing afterwards: no new file or folder.

== NEW PROBLEMS NOTICED (not fixed) ==
1. N6 versus disk. The sentence says the three review rounds "are recorded in `design/` (the two design manifests)". On disk design/DESIGN_MANIFEST_0B.json lists 7 files: the drafts record, the first review record and the five notes/review .md files. No record of round 2 (verifier V0-V9) or of round 3 (N1-N8) is under design/. The sentence becomes true only when the lead adds those records and remakes DESIGN_MANIFEST_0B.json (I may not edit design/). The same paragraph still also speaks of "the three step-0b reviews" (the three review documents), next to the new "three review rounds" — two different threes in adjacent sentences; a reader may confuse them.
2. PREREG P11.4 lists scratch work of the first and second correction (parta_0b_fix_prereg/, parta_0b_round2_fixer/) but not of this third one (parta_0b_round3_fixer/). Not in N1-N8, so not added.
3. C8.16's existing S17.10 case ("`permutation_test` given a test block whose only line is `""`") is not stated with exact inputs (blocks, labels, ids, B, run_seed, label), unlike the new S17.9 case; S20.11 asks every check to name exact inputs. Same looseness for some other one-line C8.16 cases, but this one is the direct sibling of N3.
4. FIXTURES.json item c8_degenerate.refused_inputs says "PREREG.md lists the refused inputs of S18.16 itself"; the C8.16 list now covers twelve clauses (S18.16, S8.2, S3.7, S3.8, S3.12, S3.14, S3.15, S7.9, S12.10, S13.2, S17.9, S17.10). Wording only; it is a pointer and stays correct as a pointer. Changing it needs an edit to fixtures_build.py outside my permission.
5. Scope of the reworded P4.8.1: it is now true as written, but literal hand-rule expected values that live only in prereg clauses (for example "1/28 for every symbol" in C9.1 — no "1/28" in FIXTURES.json) are neither claimed nor named by it. The lead's two named exceptions (raises; zero for an impossible path) do not cover such a value; the new first sentence avoids a false claim only because it is limited to values "computed from an oracle".
6. The comment above S21_COPIED_FROM now reads "after the third round of step-0b corrections; S21 itself was byte for byte unchanged by the second and the third round". I verified the third round byte for byte; the second-round half repeats the previous comment's claim and was not re-verified by me.

## Final verification

### Verdict

NOT YET CLEAN: 8 defects remain (1 wrong, 1 misleading, 3 unclear, 3 minor). None touches a formula, a fixture value or freeze.py, and none needs BUILD_SPEC.md edited, so the S21 pin stays as it is. Nothing is frozen and I wrote nothing in the folder: all 103 files hashed the same before and after my runs.

Steps asked for:
(1) N1 to N8 are all applied as the lead ruled; P12.2 note 8 is unchanged; the V0-V9 themes hold with one exception (the cue-line rule, defect 1). No list of V0-V9 exists on disk, so I judged them by the themes in the task text.
(2) Consistency: every cited S-, P- and C-id resolves (244 S clauses, 133 P, 111 C), apart from the two deliberate "C3b" mentions. All 35 group.item names, the 17 c8_degenerate items and the 11 surface cases exist. P4.8.4 equals meta.counts (158 / 117, 97 enumerations). These agree in every file: pytest options, the 23 + 75 = 98 stage-1 set, the platform rule, slot order of fallbacks/from_heard, the lowest-terms dial, the seed formula and the amendment tag form. The cue-line rule does not agree: scripts/build_pool_sample.py still says "never learned".
(3) fixtures_build.py --out: exit 0, byte-equal to FIXTURES.json, 4016 cross-checks passed, 0 failed, S21 comparison all agree.
(4) freeze.py check: exit 3, not frozen, 11 of 23 named files not yet existing, placeholder reported on line 15. Both dry runs exit 0 and wrote nothing.
(5) Scratch copy: both prep scripts ran for real and gave the P3.5 hashes. The real DESIGN_MANIFEST_0B.json already lists every design file, so it was not regenerated. spec wrote 98 files and check was OK. A file added under oracles/ (and under corpus/, and a json.py in the root) was reported as extra. An amendment without its .json was refused; tag 20261120b was refused and 20261120_b accepted. The documented pytest command under a whole-process audit hook showed 0 write-opens outside the two folders, 0 socket events and 0 process launches, and a trivial test imported freeze. On a second run pytest deleted the old basetemp through four \\?\ paths, which count as outside unless the prefix is stripped (N1 confirmed). Control runs confirmed what each of the three -p no: options prevents.
(6) No sentence freezes a pending confirmation apart from the GO line and P14. Two would freeze something untrue today: the header sentence of N6 (defect 2) and P12.2 note 4 against build_pool_sample.py (defect 1).
(7) No parta/, corpus/, tests/, results/, FROZEN_*, AMENDMENT_* or VOID_* exists, and the local data folder does not exist. design/ (16 files) and oracles/ (75 files) match their manifests. The GO line is intact and is the only such line.
(8) P14 is restated in open_points_for_roy; three owner questions are missing (defect 3).

Fixer's six "new problems": 1, 2, 3 and 4 are defects 2, 7, 4 and 6. Problem 5 is not a defect, because the reworded P4.8.1 claims only oracle-computed values. Problem 6 is settled: the S21 section is byte-identical in the kept copies from before round 2, before round 3 and now.

Scratch folder: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_round3_verifier/

### Hashes at the time of the verification

Folder: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/ (sha256, bytes)
BUILD_SPEC.md  0036800165ee60dc829ef585b9e150f535239529ce1d92c4eca86b696c256f65  115,255
PREREG.md  10305f276fd82ab9052ec04a874a4718f398c98c7db1b704324317a599b6d87b  137,424
FIXTURES.json  15462e5e91ec7bd25ae99432b6fff0a027f8c740c27d0537eefa7dca66d7026b  603,896
freeze.py  cd22ba38713758a529dc96f3bfae9e597bac459911bddb8dc2910456edebbd25  33,240
pytest.ini  ccd0dae85f67e401067af2d5c7099c719a407a5742f7800ac95ad81783b152ce  3,549
scripts/fixtures_build.py  e57025e360a60f03dd11fc7b082711ff84c5196b19367804aac10f304ee908c2  183,067
scripts/vendor_copy.py  683ba153fec6c4b3d675ac1bfaa1db9a743136fbe058398d3bacc5c3d8f71d46  13,556
scripts/build_pool_sample.py  902b0b2175be205bb8f53da8c675cd57bd5c8267c651859b6876a93cb598f7bf  30,121
scripts/copy_oracles_0a.py  294254321a22e2864c467744ae28e2b82fbff1b22efc9ddcdb6fc1d6ebc56ed4  5,640
For reference, unchanged: design/DESIGN_MANIFEST.json 5b71aabbd5d31650b2b54b9e40a9c53576b5ba64294182d3b8ecc5624b329bbb (2,649); design/DESIGN_MANIFEST_0B.json 92259db6e1ed80d1d8f73b8866ebc24c1437fb60c19fc1638d0ea6d4e3562038 (2,099); oracles/ORACLE_MANIFEST.json 4e0d505d4a4186bd5b058e5009fca2f1cf777dd1abb949662c43418f037ec851 (27,701).
All nine files: LF only, no tabs, no trailing spaces, no BOM.

### The open points for Roy, restated by the verifier

P14 has eight points. Each is given as: the question; what the draft does now; what changes if Roy says no.

1. The scripted driver. Question: does an offline program that feeds pre-written lines through log, walk, reply and learning count as "core only"? Now: it is built (S16) and used by sessions D1 to D4 and the three child processes; it has no chat entry point and a check scans for one. If no: the driver, the four sessions and the child runs go, and "a line is learned only after it is answered" and session replay lose their tests (C4.9 to C4.13, C6.4 to C6.7, several C8 rows).

2. The pool class convention. Question: is it acceptable that in the pool sample the replying speaker's lines are the voice (class seed) and the other speaker's lines are heard (partner:human)? Now: used for the scale corpus Q and the voice-check blocks, labelled a test convention that does not decide proposal decision 4. If no: the class rule, the three sample files, their hashes and every number computed on Q must be redone before the freeze.

3. Statistical parts kept as checks. Question: may three parts of the voice check stay pass/fail although correct code can fail them by chance? Now: C9.4 fails about 1.0% of the time and C9.5 at most 0.7%; C9.3 has no computed rate. Such a FAIL stands, no re-run clears it, and it goes to Roy. If no: they become reported numbers only, and the "no difference" case of the voice measure has no pass rule.

4. Rulings that are the lead's, not the proposal's. Question: does Roy accept six rules? They are: bits per word for a cut reply; exact-integer sampling with seed weights rounded at 2^-32; a dial that must be a reduced fraction between 0 and 1; no surface lookup at a cut boundary; one subsample per fit where the proposal says several seeds and the mean; no p-value for seed text against pool text. Now: all six are in force. If no to one: that clause, its fixtures and its check change before the freeze; the draft says the rest is untouched.

5. The local folder. Question: is C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119/ the right place for logs? It is not the Desktop that Explorer shows. Now: the path is written into the stage-1 files and the folder is made by hand at step 0c; it does not exist yet. If no: the path changes in PREREG, BUILD_SPEC and pytest.ini before the freeze.

6. One go covers the build and one registered run. Question: is one go enough for step 0c, the build, both freezes and the single run? Now: yes; anything beyond the core needs its own prereg and go. If no: a second go is needed before the run, and P2 and P7 must say so.

7. The freeze hashes come to Roy. Question: will Roy keep the sha256 printed at each freeze, and the value h after the second? Now: they are the only record that a freeze was made once, because freeze.py cannot detect a deleted and rewritten freeze file. If no: only the comparison of freeze hashes across result files (P8.11) remains.

8. Running time. Question: is about 1.6 to 2 hours in one process acceptable? Now: that is a reviewer's unmeasured estimate; a run that stops part-way is VOID and repeated with the same seed. If no: sizes must be cut before the freeze.

Missing from the list (defect 3 gives the text):
(a) Seed mode against the no-echo rule (proposal decision 6). Mode input_word grows each reply from a word of the partner's line, so the reply contains that word. D1, D2, D4, the child runs and half of W use it. The draft asks Roy about decision 4 in point 2 but has no matching point for decision 6. BUILD_SPEC S9.8 says only that building both modes "avoids deciding" it.
(b) Re-runs after a failure. P7.3 lets the team fix code and re-run with the same seed without a new go. Point 6 says only "a failure is handled by P7".
(c) Point 4 reads as the full list but names 6 of the 36 rulings in BUILD_SPEC S23.1. Unnamed ones include two places where the build spec says the proposal's own sentence is wrong (first-step depth S12.6, "X is defined for every reply" S13.4), the learn field, and the no_voice status.

### Findings W0 to W7

### W0 (wrong) build_pool_sample.py (and PREREG.md P3.5) : build_pool_sample.py line 24 (rule B3 in the docstring) and line 140 (OUTPUTS); PREREG.md line 269 (P3.5, second orientation table, CORPUS_MANIFEST row)

**Problem.** The script calls the cue file 'cue dialogues; never learned' and writes that string into corpus/CORPUS_MANIFEST.json (pool.outputs['corpus/pool_cues_v1.jsonl'].use), which stage 1 freezes. It is false under BUILD_SPEC S19.7 and PREREG P12.2 note 4: cue lines are used as partner:human script entries in D1 to D4 and in the C6.7 children, and are learned when answered. P12.2 says all ten notes are settled, yet note 4 contradicts this stage-1 script.

**Evidence.** The dry run in the real folder prints 'ranks 1000 to 1199  (cue dialogues; never learned)'. The real run in my first scratch copy wrote '"use": "cue dialogues; never learned"' at line 120 of CORPUS_MANIFEST.json (11,478 bytes, sha256 7141c7d1...). A second scratch copy with the two strings replaced gave 11,489 bytes, sha256 76b5f04df3999ab2fc1245d2b684e10a29e3b94b32ade68d22f38acccb89737b, in either run order; the sample files were unchanged.

**Fix.** Line 24 becomes:
        ranks 1000 to 1199   corpus/pool_cues_v1.jsonl         cue dialogues; never taken in as corpus
Line 140 becomes:
    ("corpus/pool_cues_v1.jsonl", 1000, 1200, "cue dialogues; never taken in as corpus"),
The manifest then changes, so PREREG.md line 269 becomes:
| `corpus/CORPUS_MANIFEST.json` (sections `seed` and `pool`, four rows in `files`) | 11,489 | `76b5f04df3999ab2fc1245d2b684e10a29e3b94b32ade68d22f38acccb89737b` |
The three sample files, VENDOR_MANIFEST.json and every other hash in P3.5 stay as they are. No file pins the hash of build_pool_sample.py.

### W1 (misleading) PREREG.md : header paragraph 'Changes between this draft and the freeze', lines 17 to 22

**Problem.** The N6 sentence says the three review rounds 'are recorded in design/ (the two design manifests)'. On disk design/ records only round 1: DESIGN_MANIFEST_0B.json lists 7 files (two raw outputs, two author notes, three REVIEW_0B_*.md) and DESIGN_MANIFEST.json is the step-0a record. Nothing under design/ records round 2 (V0 to V9) or round 3 (N1 to N8). If frozen as is, the sentence is untrue. The paragraph also uses 'three review rounds' and 'three step-0b reviews' for two different threes.

**Evidence.** design/ holds 18 files: the two manifests and the 16 they list, all hashes equal. No file name or content under design/ refers to a second or third round.

**Fix.** The lead adds one record file per later round under design/ (round 2: the ten verifier findings and the rulings; round 3: the eight notes and the rulings) and remakes design/DESIGN_MANIFEST_0B.json. freeze.py F6d then verifies it; no stage-1 file quotes that manifest's hash and the count stays 98. Then replace lines 17 to 22 with:
**Changes between this draft and the freeze.** None yet. Every change made after Roy reads
the draft and before the stage-1 freeze is listed here, as the house preregs do. Step 0b had
three review rounds, and all three were part of drafting: the three reviews
(`design/REVIEW_0B_SPEC.md`, `design/REVIEW_0B_PREREG_FIXTURES.md`,
`design/REVIEW_0B_SCRIPTS.md`), then ten verifier findings, then eight notes that the lead
ruled on. Each round's record is a file under `design/` that
`design/DESIGN_MANIFEST_0B.json` lists. The corrections from all three rounds were made on
2026-11-19, before the draft went to Roy. They are part of the draft. P12.3 lists the lead's
rulings behind them.
If the lead does not add the two records, replace the fourth sentence with: 'Only the first round has record files under `design/` (listed in `design/DESIGN_MANIFEST_0B.json`); the findings of the other two are carried by the clauses they changed.'

### W2 (unclear) PREREG.md : P14, points 4 and 6, and a new point 9 (lines 1845 to 1869)

**Problem.** The list for the owner leaves out three things he would be agreeing to without seeing them. (a) Point 4 reads as the full list of the lead's rulings but names 6 of the 36 in BUILD_SPEC S23.1, and omits the two places where the build spec says the proposal's own sentence is wrong (S12.6, S13.4). (b) Point 6 says 'A failure is handled by P7' and does not say that P7.3 allows a code fix and a re-run without a new go. (c) Seed mode input_word puts a word of the partner's line into the reply; that touches proposal decision 6 (the no-echo ruling) as directly as point 2 touches decision 4, and has no point.

**Evidence.** BUILD_SPEC S9.8: 'This avoids deciding proposal decision 6 (the no-echo ruling)'; S10.13: 'the seed word is a word of the partner line and is in the reply'. S23.1 has 36 rows (lines 1654 to 1689). P7.3: 'A code-only amendment needs no new go from Roy.'

**Fix.** In point 4, replace the last sentence 'Each can be changed before the freeze without touching the rest.' with:
Each can be changed before the freeze without touching the rest. These six are the ones most likely to matter to you. The full list is `BUILD_SPEC.md` S23.1 (36 rows). It includes two places where the build spec says a sentence of the proposal is wrong: the depth of the first backward step (S12.6) and "X is defined for every walked reply" (S13.4).
In point 6, replace 'A failure is handled by P7.' with:
A failure is handled by P7: a FAIL stands and is reported; a fix that changes only code needs no new go from you and is re-run with the same seed (P7.3); any change to what a stage-1 file says needs your go.
Add after point 8:
9. **Seeding from the partner's line.** In seed mode `input_word` a reply grows from a word of the partner's line, so the reply contains that word (S9.8, S10.13). Sessions D1, D2 and D4, the child runs of C6.7 and half of W use this mode; mode `none` is built and tested beside it. The core is an instrument and no reply is used as a conversational line, so this does not decide proposal decision 6 (the no-echo ruling). Is building and checking the `input_word` mode acceptable inside the core?

### W3 (unclear) PREREG.md : C8.16 list, the S17.10 case (lines 1258 to 1260) and the text after the block_statistic paragraph (after line 1284)

**Problem.** The S17.10 case is 'permutation_test given a test block whose only line is ""'. The call takes seven arguments (blocks, labels, train_ids, test_ids, B, run_seed, label) and none is given, although BUILD_SPEC S20.11 asks every check to name its exact inputs and the sibling S17.9 case now does.

**Evidence.** S20.2: permutation_test(blocks, labels, train_ids, test_ids, B, run_seed, label). The vendored normalize gives 2 characters for 'ab', 'cd' and 'ef' and 0 for ''. The label voice|C8|s17_10 is used nowhere else.

**Fix.** In the list, replace '`permutation_test` given a test block whose only line is `""` (S17.10); `block_statistic` given the call written out below (S17.9).' with:
`permutation_test` given the call written out below (S17.10); `block_statistic` given the call written out below (S17.9).
After the paragraph that ends 'and no item id is used twice.' add:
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

The test block `b3` has the one line `""` and so no normalised character. The call must raise `ValueError` before it computes `T_obs` (S17.10). Nothing else is wrong with the call: the two training sets have 2 characters each, so equalising would keep both whole, and the label starts with `voice` (S17.12).

### W4 (unclear) PREREG.md : C8.16 list, first sentence block (lines 1247 to 1255)

**Problem.** The dial, maxlen, seed-mode, class and learn cases give a refused value but not the call that receives it. BUILD_SPEC names walk for maxlen (S10 inputs) and says only 'the call must raise' for the dial (S8.2, S18.16). A check author must guess between walk, G, exact_prob, ledger_for_path and RunConfig. The row also says 'no log file and no table changed' without naming which log.

**Evidence.** BUILD_SPEC S10 inputs: 'maxlen (an integer >= 1, default 40; any other value must raise)'. S8.2: 'Anything else is refused: the call must raise ValueError (S18.16)'. S20.2 gives walk(tables, partner_words, *, tau, seed_mode, maxlen, chooser) and LineLog.append_line(...). S20.11 asks for exact inputs.

**Fix.** Add before 'No dial is reduced for the caller':
Unless a case names another call: a `maxlen`, `tau` or seed-mode case is one direct call of `walk` on the TINY tables with the partner words `my`, `dog`, the chooser `StreamChooser(Stream.for_walk(BASE + "|C8", 0, 0))` and, for the arguments the case does not set, `tau` `(1, 2)`, mode `input_word` and `maxlen` 40. A class, `learn`, `answers` or `status` case is one call of `LineLog.append_line` on a fresh copy of the TINY log. A log-file case is `LineLog(path)` on a file that test code wrote. "No log file and no table changed" is judged on that TINY log and its tables.

### W5 (minor) fixtures_build.py (then FIXTURES.json rebuilt) : lines 2256 to 2257 (item c8_degenerate.refused_inputs) and lines 2318 to 2319 (item generators.query_and_walk_streams)

**Problem.** Two prose strings that will be frozen are stale. The pointer says PREREG 'lists the refused inputs of S18.16 itself'; the C8.16 list now covers twelve clauses. The note says the query, string and walk streams 'are to be named in PREREG.md with labels that start with a letter'; they are named now, and a walk stream's label starts with a digit (S11.1).

**Evidence.** FIXTURES.json groups.c8_degenerate.items.refused_inputs.see and groups.generators.items.query_and_walk_streams.text, as printed by my scratch reader. PREREG C8.16 row: S18.16, S8.2, S3.7, S3.8, S3.12, S3.14, S3.15, S7.9, S12.10, S13.2, S17.9, S17.10.

**Fix.** Lines 2256 to 2257 become:
        "see": "PREREG.md C8.16 lists the refused inputs itself (S18.16 and the other clauses its row names). They have no "
               "expected value other than 'the call raises', so this file does not repeat them.",
Lines 2318 to 2319 become:
        "text": "This file fixes the corpus generator only. PREREG.md names the streams that draw queries (C1, C2) and "
                "arbitrary strings (C5), with labels that start with a letter, and the walk streams, made with Stream.for_walk (S11.1).",
Then rebuild FIXTURES.json. meta.counts stays 158 / 117 and no file pins the hash of FIXTURES.json or fixtures_build.py. If the lead prefers no rebuild, both strings are harmless as pointers and can stay.

### W6 (minor) PREREG.md : P11.4, after the bullet on the second correction (after line 1742)

**Problem.** P11.4 lists the scratch work of the first and the second correction but not of the third correction or of the final verification, although P2.6 and P3.5 rest on facts those runs re-checked.

**Evidence.** PREREG lines 1735 to 1742 name parta_0b_fix_prereg/ and parta_0b_round2_fixer/ only. Both round-3 folders exist beside them in the scratchpad.

**Fix.** Add after the bullet that ends 'and the citation check made again.':
  - Scratch work of the third correction of this file (2026-11-19) is in the folder
    `parta_0b_round3_fixer/` beside them: copies of the five changed files as they were
    before it, the check of the `block_statistic` case of C8.16 against the vendored
    `normalize`, a pytest probe of `capsys`, `capfd` and `caplog` under the three options,
    and the citation check made again. The final verification is in
    `parta_0b_round3_verifier/`: a rebuild of `FIXTURES.json`, both prep scripts and both
    freezes run in a scratch copy of the folder, and the audit-hook run of the pytest
    command with and without each of the three options.

### W7 (minor) PREREG.md : P12.3, row G5, column 'Where in this file' (line 1814)

**Problem.** The new sentence on the \\?\ prefix in C10 Mechanisms carries the tag [L G5], but the G5 row points only to 'P2.6, C10 (under pytest)', so a reader following G5 does not reach it.

**Evidence.** PREREG lines 1438 to 1440 end with `[L G5]`; line 1814 is the G5 row.

**Fix.** Replace the row with:
| G5 | Pytest: capture off, logging plugin off, `pythonpath = .`, the folder name `pytest_basetemp` | P2.6, C10 (mechanisms: the `\\?\` prefix; under pytest) |

## What was done

The lead applied W0 to W7 by hand on 2026-11-19 with the verifier's replacement text (the header paragraph of `PREREG.md` was written to count four rounds). After that: `FIXTURES.json` rebuilt and compared, `freeze.py check` run, both prep scripts run with `--dry-run`, and the two prep scripts run for real in a scratch copy to obtain the manifest hash that `PREREG.md` P3.5 records. No independent pass was made over these last eight edits.
