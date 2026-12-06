# Step 0b, round 2: the verifier's ten findings (V0 to V9)

The first fix round applied the 44 findings of the three reviews under the lead's rulings G1 to G13 (text of the rulings: `raw/part-a-step-0b-fixes-*.js`, restated in `PREREG.md` P12.3). An independent verifier then checked every fix.

## Verdict

All 44 review findings and rulings G2 to G13 are resolved in the files on disk; none is unresolved or wrongly resolved. The set is still NOT ready for the stage-1 freeze: 10 defects remain, 4 of them contradictions or gaps between BUILD_SPEC.md and PREREG.md that the fixers reported but had no ruling for.

What I ran (real folder read-only; its 103 files and all hashes are identical before and after):
- (1) Citations: BUILD_SPEC.md has 220 clauses in 24 sections, no duplicate. All 162 S ids cited in PREREG.md, 107 in FIXTURES.json and those in the scripts resolve. All 208 P/C ids resolve. All 35 fixture items PREREG names as group.item, the C8 row items and the 11 surface cases exist. meta.counts equals the P4.8.4 table (158 items, 117 outside the S21 comparison, 97 enumerations).
- (2) Names and numbers agree across the files: pytest_basetemp; tag form 20261125_b; 22 named stage-1 files, 97 with oracles/; stage-2 trees parta/, scripts/, tests/; MIN_LINES 1000; the seed formula; the three pytest.ini lines; field shapes of rows, X, H, surface, rng and equalise info. I ran both prep scripts for real in a scratch copy: both manifests have exactly the keys and byte form S19.8 states, and the three sample files have the S19.6 byte form.
- (3) fixtures_build.py --out scratch: byte-equal to FIXTURES.json (sha256 21198fbd...523b), 4,016 cross-checks passed, 0 failed, 180 true by construction, S21 comparison all agree. My own code written from S3.9/S4/S5/S6 reproduces the canonical bytes of `Yes.` (1,068), TINY (8,071), TINY8 (16,741) and C8.17 (4,628 bytes, b6740fd8...7084).
- (4) freeze.py check in the real folder: "not frozen", exit 3, 11 of 22 files missing, GO placeholder on line 15. Both --dry-run prep scripts exit 0 and write nothing; hashes as P3.5 states (would-be CORPUS_MANIFEST 7141c7d1...8c10, VENDOR_MANIFEST 19155508...9c11).
- (5) Throwaway copy:
  - spec writes 97 files; files added under oracles/ and corpus/ are reported extra and block the code freeze.
  - An amendment without the .json is refused; 20261125b is refused, 20261125_b accepted; both amendment files are pinned; an unpinned one is extra, an edited one changed.
  - h is unchanged after deleting FROZEN_CODE.json and freezing the same bytes again (other "at", other file sha256); other stage-2 bytes give another h.
  - With "at" altered after an amendment freeze, registered_base_hash() raises Refused and check reports changed.
  - A supersedes loop is reported as an error; fractions/__init__.pyc and json.py are extra; CRLF is changed.
  - The builder stops on a changed BUILD_SPEC.md, is not shadowed by root hashlib.py/random.py, and refuses to rebuild a frozen FIXTURES.json or overwrite an --out file.
  - Documented pytest command under an audit hook: 6 tests pass, including import freeze and import parta; no socket event, no process, no temp file; only pytest's own modules from site-packages; no .pytest_cache. One write-open outside the two folders remains: the null device (defect 5).
- (6) Nothing from step 0c exists: no parta/, corpus/, tests/, results/, FROZEN_*.json, and no local data folder. PREREG.md line 15 is byte-exact "GO: PENDING - to be quoted verbatim with its date before the stage-1 freeze." and is the only line with the placeholder.

Order of work for the remaining fixes: defects 1 to 4, 7 and 8 edit BUILD_SPEC.md, so afterwards S21_COPIED_FROM in fixtures_build.py must be set to the new sha256 and FIXTURES.json rebuilt (S21 itself is not touched by any proposed fix).

Current sha256: BUILD_SPEC.md af24aba3...7133, PREREG.md 1d7614ca...017f, FIXTURES.json 21198fbd...523b, freeze.py 2c0c9a60...9a25, pytest.ini 64f5c65f...e488, build_pool_sample.py 902b0b21...f7bf, fixtures_build.py 7d29b8fb...a0a9, vendor_copy.py 683ba153...1d46 (unchanged).

Scratch files are in C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_verify/

## Findings

### V0 (wrong) BUILD_SPEC.md : S20.10, last sentence (line 1416-1417); against PREREG.md P4.9.3 and P12.2 note 3

**Problem.** Two stage-1 files state opposite rules. S20.10 says every result records `platform.platform()`. P4.9.3 says the call must not be made. A builder who follows S20.10 makes every run VOID under S20.9 and P8.1/P8.3. The fixers reported it; no ruling covered it.

**Evidence.** Probe under an audit hook with the pinned interpreter and flags: platform.platform() returned 'Windows-10-10.0.19045-SP0' and raised socket.gethostname plus two subprocess.Popen events for cmd.exe. sys.platform and sys.getwindowsversion()[:3] raised none.

**Fix.** S20.10, replace the last sentence with: "Every result records `sys.version`, `sys.platform`, `sys.getwindowsversion()[:3]` and `unicodedata.unidata_version`. `platform.platform()` and `platform.uname()` must not be called: on this machine they call `socket.gethostname()` and start `cmd.exe`, which S20.9 counts as a socket event and an extra process. `[L T22]`" PREREG P4.9.3: replace the italic sentence with "S20.10 says the same." P12.2 note 3: "*Settled.* S20.10 and P4.9.3 both forbid the call (DP 14)." Move note 3 from the open list to the settled list in the P12.2 intro and in the last paragraph of P14. Then set S21_COPIED_FROM to the new sha256 of BUILD_SPEC.md and rebuild FIXTURES.json.

### V1 (wrong) BUILD_SPEC.md : S11.1, last sentence (lines 666-668); against PREREG.md P4.3.5 and P12.2 note 10

**Problem.** The SP12 fix added a 'must': callers must choose run seeds and labels so that `run_seed + "|" + label` is never the same string for two uses. PREREG's own design breaks it and says so in P4.3.5: the C8 rows share `BASE + "|C8"` with equal stream turns, and the three `tau` runs of each C6.7 child share one run seed and the same turns. So a frozen 'must' of the build spec is violated by the frozen checks.

**Evidence.** S11.1 lines 666-668. P4.3.5: "Some uses share a key, and are meant to". P12.2 note 10 lists it as open on 2026-11-19.

**Fix.** S11.1, replace the last sentence with: "Callers must choose run seeds and labels so that `run_seed + "|" + label` is never the same string for two uses whose draws a check needs to be different. Two uses on different logs, or with different settings (another `tau`, another partner line), may share a key; `PREREG.md` P4.3.5 lists every such case." PREREG P12.2 note 10: "*Settled.* S11.1 forbids a shared key only where a check needs the draws to differ. P4.3.5 lists the shared ones." Move note 10 to the settled list in the P12.2 intro and in the last paragraph of P14.

### V2 (undefined) BUILD_SPEC.md : S14.5 (and S14.1, S14.3); against S15.6, PREREG.md C7.3, C7.6, P12.2 note 1 and FIXTURES.json groups.surface.assumptions

**Problem.** The order of `fallbacks` and `from_heard`, and the form of a `from_heard` entry, are stated nowhere in S14. Both lists are in the per-reply record, which S15.6 requires byte for byte. Two conforming builders write different record bytes. No check sees it: C4.11 compares the package with itself and C7.3/C7.6 compare the lists as sets. FIXTURES.json holds slot order as its own assumption.

**Evidence.** FIXTURES.json groups.surface.assumptions: "BUILD_SPEC does not state an order" and "BUILD_SPEC S14.3 does not state their form". PREREG C7.6: "The build spec states no order, so this check compares the two lists as sets".

**Fix.** Append to S14.5: "`fallbacks` and `from_heard` are lists in the order of the slots in the text: `["sep", 0]`, `["case", 1]`, `["sep", 1]`, …, `["case", n]`, `["sep", n]`, each present only if it applies. An entry of `from_heard` has the same `[kind, slot]` form as an entry of `fallbacks`." PREREG C7.3: replace "`fallbacks`, as a set, is exactly" with "`fallbacks` is exactly, in this order,". PREREG C7.6: replace the last two sentences (from "`FIXTURES.json` lists" to "(P12.2 note 1).") with "`fallbacks` and `from_heard` are compared as lists in slot order (S14.5)." P12.2 note 1: "*Settled.* S14.5 states the order and the form." In fixtures_build.py replace the two `assumptions` sentences of the surface group with "Order and form of 'fallbacks' and 'from_heard' follow BUILD_SPEC S14.5." and rebuild.

### V3 (misleading) BUILD_SPEC.md : S19.7 (lines 1195-1196) and S19.3 (line 1125); against S16.3, PREREG.md P4.6.3, P4.6.4, C6.7 and P12.2 note 4

**Problem.** S19.7 says cue lines are "never logged as corpus and never learned", and S19.3 says "cue lines (never learned)". In sessions D1 to D4 and in the C6.7 children, cue lines are script entries of class `partner:human`: they are logged and learned on answer (S16.3). The sentence holds only for the direct walks of W and WC.

**Evidence.** P4.6.3 table: D2 is `CUE[220 + k]`, class `partner:human`. C4.12 tests that those lines are learned after the reply. P12.2 note 4 lists it as open on 2026-11-19.

**Fix.** Replace S19.7 with: "- **S19.7** Cue lines are never taken in as corpus: corpus intake (S16.6) logs none of them. A direct call of `walk` takes a cue's words as the partner line and neither logs nor learns it. A scripted session may use a cue line as a script entry (S16.2). The line is then logged in that session's own copy of the log and, if its class is `partner:human`, learned when it is answered (S16.3). `[L approved plan §5]`" In S19.3 replace "give cue lines (never learned)" with "give cue lines (never taken in as corpus, S19.7)". PREREG P12.2 note 4: "*Settled.* S19.7 now states both uses." PREREG P12.1 row DP 2, 'Why': replace "S19.7 says cues are not logged or learned." with "S19.7 says a direct call of `walk` neither logs nor learns its cue." The label "cue dialogues; never learned" in build_pool_sample.py (B3 and line 140, written into the manifest as `use`) may stay; if it is changed, the CORPUS_MANIFEST hash in P3.5 changes.

### V4 (undefined) PREREG.md : C10, paragraph "Under pytest." (lines 1440-1442); with P2.6 last bullet and P5 intro

**Problem.** P5 says pytest calls the same check functions, and only C10.3 and C10.4 are skipped under pytest. No file says who installs the audit hook there. If tests/conftest.py installs it, the hook counts the one open of the null device by pytest's logging plugin, so C10.1 fails in every pytest run, and a C10.1 failure is written as VOID. C10.2 also cannot hold in a pytest run that did not run C6.7.

**Evidence.** Scratch copy, documented command, hook installed in tests/conftest.py: the hook recorded ('open', '\\\\.\\nul', 'w') before any test ran. A hook installed before pytest starts saw the same single event and nothing else.

**Fix.** Replace the paragraph with: "**Under pytest.** The audit hook is installed by the first statements of `tests/conftest.py`, with the same counting rules. C10.3 and C10.4 are skipped, and C10's evidence carries the sentence "module audit skipped under pytest". Pytest and its dependencies load from site-packages, so the audit cannot pass there. One write-open is not counted under pytest: the open of the null device (`os.devnull`, seen as `\\.\nul`) that pytest's logging plugin makes once at start-up (P2.6). It makes no file. C10.2 is judged only in a pytest run that also ran C6.7. A failure of C10 under pytest is a development FAIL, never a VOID: only `run_checks.py` gives a VOID. `[L T1, G5]`" The other route is `-p no:logging` in addopts, which removes the open (the scripts fixer tested it), but it changes G5 and must then be written into pytest.ini, S20.9 and P2.6 together.

### V5 (unclear) PREREG.md : C8.16 list (lines 1224-1233), C3.5, C6.6; rules added to BUILD_SPEC.md by SP5, SP9, SP10, SP4 and G3

**Problem.** The fixes added five 'must' rules to the build spec that no check tests: S7.9 (H raises), S10.15 (exact_prob returns 0 and never raises), S12.10 (ledger_for_path raises), S13.2 (SourceIndex raises), S17.10 (permutation_test raises). The `actor` value ruled in G3 is also tested nowhere; P12.3 says so itself. A build that ignores any of them passes every check.

**Evidence.** Search of PREREG.md: S7.9, S12.10 and S13.2 are cited only in headers or not at all as pass rules; the C8.16 list has no such call; P12.3 row G3: "no check of this file tests the `actor` field".

**Fix.** Append to the C8.16 list, before "No dial is reduced": "`H` of the TINY voice forward table with no word and both ends cut (S7.9); `ledger_for_path` on TINY from `START` with the words `i love zebra` at `tau` 1/1, and with the words `i love my name` at `tau` 0/1 (S12.10); `SourceIndex` given the two lines `()` and `(a)` (S13.2); `permutation_test` given a test block whose only line is `""` (S17.10)." Add S7.9, S12.10, S13.2 and S17.10 to the citations in the C8.16 row. Append to C3.5: "`exact_prob` of `i love zebra` on TINY is 0 from `START` and with seed `love`, and the call does not raise (S10.15)." Append to C6.6: "In every event of those logs `actor` is `operator` for class `seed`, `partner` for `partner:human` and `partner:llm`, and `system` for `self` (S3.2)." In P12.3 row G3 replace the last sentence with "The actor rule is in S3.2 and is tested by C6.6."

### V6 (unclear) BUILD_SPEC.md : S17.9, last paragraph (lines 1053-1055); S20.2 `errors` line (lines 1342-1343)

**Problem.** S17.9 says the function "must raise" for an undefined statistic and names no exception type. Every other refusal added in step 0b names `ValueError`, and S17.10 says `permutation_test` lets this error through. The S20.2 `errors` line lists S7.9, S12.10, S13.2 and S17.10 but not S17.9.

**Evidence.** S17.9: "the statistic is undefined and the function must raise." S20.2: "ValueError for S18.16, for log refusals and for the direct calls of S7.9, S12.10, S13.2 and S17.10".

**Fix.** S17.9: replace "the statistic is undefined and the function must raise." with "the statistic is undefined and the function must raise `ValueError`." S20.2 `errors` line: replace "S7.9, S12.10, S13.2 and S17.10" with "S7.9, S12.10, S13.2, S17.9 and S17.10".

### V7 (minor) freeze.py : MANIFESTS (lines 161-166) and rule F14; PREREG.md P2.1 table; BUILD_SPEC.md S0.2

**Problem.** The frozen files now cite G1 to G13 and the finding ids SP, PF and SC, and name the three review files. Nothing in stage 1 pins those files: design/DESIGN_MANIFEST_0B.json lists them with correct hashes but is not a stage-1 file and is never verified. The rulings themselves are written only in PREREG P12.3, and BUILD_SPEC S0.2 does not point there.

**Evidence.** freeze.py MANIFESTS has design/DESIGN_MANIFEST.json only. DESIGN_MANIFEST_0B.json has seven rows in the same {file, sha256, bytes} form; all seven hashes match the files on disk. Tested on a scratch copy: with the line below added, spec writes 98 files and check is OK.

**Fix.** freeze.py MANIFESTS: add the line `    "design/DESIGN_MANIFEST_0B.json": [],` after the DESIGN_MANIFEST.json line. F14: replace "the files under design/ other than DESIGN_MANIFEST.json. That manifest records the sha256 of each design file, and "spec" verifies it once (F6d)." with "the files under design/ other than DESIGN_MANIFEST.json and DESIGN_MANIFEST_0B.json. Those two manifests record the sha256 of each design file and of each step-0b record, and "spec" verifies them once (F6d)." PREREG P2.1, Manifests row: add `design/DESIGN_MANIFEST_0B.json`. BUILD_SPEC S0.2: after "`design/REVIEW_0B_SCRIPTS.md`)" add ". `PREREG.md` P12.3 states each ruling". Stage 1 then has 23 named files, 98 in all.

### V8 (minor) PREREG.md : P0.2 ([DP n]), P12 heading, P12.2 intro, last paragraph of P14; BUILD_SPEC.md S0.2 and S23.2; freeze.py docstring lines 21-22

**Problem.** Three stage-1 files would freeze sentences saying that the drafter's choices still need the lead's confirmation (D 3 to D 18, DP 1 to DP 14 except DP 7, the [D] rules of freeze.py) and that open notes are closed before the freeze. No ruling confirmed them. If they are frozen as they stand, the frozen text records an unmet condition; this is the same kind of sentence G10 removed from the status lines.

**Evidence.** BUILD_SPEC S0.2: "needs the lead's confirmation before the freeze". S23.2: "Each needs the lead's confirmation before the stage-1 freeze." PREREG P0.2 and P12 heading: "for the lead to confirm before the freeze". freeze.py line 21-22: "needs the lead's confirmation before the stage-1 freeze".

**Fix.** The lead confirms or changes each choice first. Then: BUILD_SPEC S0.2, replace "Each one is listed in S23.2 and needs the lead's confirmation before the freeze." with "Each one is listed in S23.2. The lead confirmed them on <date>, before the stage-1 freeze." S23.2, replace "Each needs the lead's confirmation before the stage-1 freeze." with "The lead confirmed each on <date>." PREREG P0.2, replace "All are listed in P12 and need the lead's confirmation before the freeze." with "All are listed in P12. The lead confirmed them on <date>." P12 heading: "## P12 · Drafter's choices and notes". P14 last paragraph, replace the last two sentences with "The drafter's choices DP 1 to DP 14 other than DP 7 were confirmed by the lead on <date> (P12.1)." freeze.py lines 21-22: "[D]    a choice of this script's drafter. It fills a gap. The lead confirmed these on <date>."

### V9 (unclear) PREREG.md : P8.9 (condition and mechanism), P7.8, P10.4

**Problem.** After PF11 a start line carries a UTC stamp, but a VOID note and an amendment carry only a date in their names. "No amendment or VOID note is dated after it" has no defined answer when the note is written on the same day as the stopped run. Two VOID runs on one day would also need the same file name `VOID_<YYYYMMDD>.md`.

**Evidence.** P8.9: "refuses if it holds a registered start line, with or without a result, and no amendment or VOID note is dated after it". P10.4: "A VOID note is `VOID_<YYYYMMDD>.md`". P4.9.1: the start line holds "mode, UTC stamp, `BASE` and the name of its run folder".

**Fix.** P8.9 condition: "A second registered run while an earlier registered start line is named by no amendment and no VOID note". P8.9 mechanism, first sentence: "`run_checks.py --registered` reads `results/RUN_HASHES.jsonl` and refuses if it holds a registered start line, with or without a result, whose UTC stamp is quoted in no `AMENDMENT_<tag>.md` and in no VOID note in the folder." P7.8, second sentence: "A dated note `VOID_<tag>.md` quotes the UTC stamp of the run's start line and states the condition, the mechanism that caught it and the cause." P10.4: "A VOID note is `VOID_<tag>.md`, with `<tag>` formed as in P10.1 (P7.8)." P7.2 step 1: add "and quotes the UTC stamp of that run's start line".

## What was done

The lead ruled on V0 to V9 (text in `raw/part-a-step-0b-fixes-round2-*.js`). The round-2 fixer's report:

ROUND-2 FIXER REPORT (Part A core, step 0b)

All ten rulings are applied. Five (V2, V4, V5, V7, V8) carry a small change beyond the ruled text, each listed below for the lead to confirm. Nothing is frozen; the GO placeholder line is unchanged (PREREG.md line 15); nothing under design/ or oracles/ was edited; no git was run.

## 1. One row per ruling

| Id | Status | What and where |
|---|---|---|
| V0 | applied | BUILD_SPEC S20.10: last sentence replaced with the ruled text (`sys.platform`, `sys.getwindowsversion()[:3]`; `platform.platform()` and `platform.uname()` must not be called). PREREG P4.9.3: italic sentence replaced by "S20.10 says the same." P12.2 note 3 is settled with the ruled words. |
| V1 | applied | BUILD_SPEC S11.1: last sentence replaced with the ruled text, citing PREREG P4.3.5. PREREG P12.2 note 10 is settled. P4.3.5 itself needed no change. |
| V2 | applied | BUILD_SPEC S14.5: ruled sentences appended. PREREG C7.3 now reads "`fallbacks` is exactly, in this order, ..." and cites S14.5 to S14.7. C7.6 compares the two lists as lists in slot order (S14.5). P12.2 note 1 is settled. fixtures_build.py: the two "assumptions" sentences are replaced by the ruled sentence (the key name `assumptions` is kept); FIXTURES.json rebuilt. |
| V3 | applied | BUILD_SPEC S19.7 replaced with the ruled text; S19.3 now says "(never taken in as corpus, S19.7)". PREREG P12.2 note 4 is settled; P12.1 row DP 2 "Why" starts with the ruled sentence. build_pool_sample.py was not touched. |
| V4 | applied with change | `-p no:logging` added to addopts in pytest.ini, BUILD_SPEC S20.9 and PREREG P2.6. PREREG C10 "Under pytest" paragraph replaced with the ruled text. Changes beyond the ruling: (a) pytest.ini's numbered list now has six items ("Items 1 and 5 cannot be set in this file"), and the comment "One open for writing remains ..." is replaced by the why-line for `-p no:logging`; (b) S20.9 and P2.6 each gained sentences saying why, and that `caplog` cannot be used; (c) the P2.6 bullet "One open for writing ... remains" is replaced by a sentence giving the audit result; (d) P12.3 row G5 "Where" now reads "P2.6, C10 (under pytest)". Confirmed by audit-hook runs (section 5). |
| V5 | applied with change | PREREG C8.16 list: ruled sentence inserted before "No dial is reduced". S7.9, S12.10, S13.2, S17.10 added to the C8 heading citations and to the C8.16 row. C6.6: ruled sentence appended. P12.3 row G3: last sentence replaced. C8.16 and P12.2 note 2 already said `(2, 4)` must raise `ValueError`, so they are unchanged. Change: the C3.5 sentence reads "`exact_prob` of `i love zebra` on TINY, at each `tau` of the grid and `maxlen` 40, is 0 ..."; I added the `tau` and `maxlen` because S20.11 requires exact inputs. |
| V6 | applied | BUILD_SPEC S17.9: "... must raise `ValueError`." S20.2 errors line: "S7.9, S12.10, S13.2, S17.9 and S17.10". |
| V7 | applied with change | freeze.py: `"design/DESIGN_MANIFEST_0B.json": [],` added to MANIFESTS; F14 text replaced. PREREG P2.1 Manifests row names the file. BUILD_SPEC S0.2: "`PREREG.md` P12.3 states each ruling" added. Change: no count of 22 or 97 files existed in any of the five files (the only "97" is "97 enumerations", which is correct), so I added a sentence to P2.1: 98 files = the 23 that freeze.py names + the 75 oracle files, and what the two design manifests do (F6d, F14). No hash of DESIGN_MANIFEST_0B.json is written anywhere. |
| V8 | applied with change | BUILD_SPEC S0.2 and S23.2, PREREG P0.2, the P12 heading, the P14 last paragraph and the freeze.py `[D]` line carry the ruled text. Changes: (a) P12.2 note 8 (C9.6 and the package) was named in no ruling. To leave no open note I marked it "*Settled: nothing changes.*" (C9.6 calls `equalise` again; S17.10's result gets no field). **The lead should confirm this.** (b) P12.2 intro now says all ten notes are settled; the P14 sentence about "five points" is reworded to match. (c) P12.1 intro gained "The lead confirmed each on 2026-11-19." (d) Row DP 10 lost "so the lead should check it against what the builders will need". |
| V9 | applied | PREREG P8.9 (condition and first mechanism sentence), P7.8 (second sentence, `VOID_<tag>.md`), P10.4 and P7.2 step 1 carry the ruled text. |

Three edits not in any ruling:
- PREREG P0.1: the example id `P5.3` names no clause, so it is now `P7.3`. The citation check found it.
- PREREG P11.4: one bullet naming this round's scratch folder.
- fixtures_build.py: the comment above the pin now says "second round".

## 2. Files changed

| File | Bytes | sha256 |
|---|---|---|
| BUILD_SPEC.md | 115,172 | `dfe3658e0167c5379072c10d5a477effb775e6802e2d338fa8fba1ce59e167fa` |
| PREREG.md | 135,257 | `608ba16573d7a751ab672bc4282edb7d5f71ed81523ad9e3f98e2ab3acb3f100` |
| freeze.py | 33,240 | `cd22ba38713758a529dc96f3bfae9e597bac459911bddb8dc2910456edebbd25` |
| pytest.ini | 3,484 | `34c04e45dcb9028917c390473150bb629d9447278513806cdd994904177431a0` |
| scripts/fixtures_build.py | 183,028 | `fc350684caa4facbed2dad05c3eb7fd4cd49719038c4872e3bb82990d526d3fe` |
| FIXTURES.json (rebuilt) | 603,896 | `29d58b89697727a15609d3c28656df375c26c781fbe6a8e0c35e281924b5dc44` |

- All six are LF only, with no tabs and no trailing spaces.
- vendor_copy.py, build_pool_sample.py and copy_oracles_0a.py have the hashes the verifier recorded.
- BUILD_SPEC.md: all 220 clause ids are the same as before, and section S21 is byte-identical to the pre-round file.
- I re-read the 41 printed S21 values in fixtures_build.py against S21; all agree. `S21_COPIED_FROM` is now the BUILD_SPEC sha256 above.

## 3. Cross-check totals (fixtures_build.py)

- Passed 4,016, failed 0, true by construction 180, 121 check names. These are the same totals as before the round.
- "BUILD_SPEC S21 comparison: all agree = True" (41 rows).
- The second build, written with `--out` to the scratch folder, is byte-equal to FIXTURES.json.
- Against the old FIXTURES.json exactly three values differ: `groups.surface.assumptions` and the two BUILD_SPEC sha256 fields of `build_spec_s21_comparison`.
- `meta.counts` is unchanged: 158 items in 14 groups, 117 outside the comparison group; 97 enumerations.

## 4. Citation-check totals (all resolved)

| What is cited | Count | Unresolved |
|---|---|---|
| PREREG → S ids (ranges expanded; 220 clauses and 24 sections exist) | 163 | 0 |
| PREREG → P and C ids (208 numbered clauses, 244 ids with headings) | 244 | 0 |
| PREREG → F rules / DP / FX / G in tags / T in tags | 8 / 14 / 17 / 10 / 21 | 0 |
| PREREG → fixture items written `group.item` | 35 | 0 |
| PREREG C8 row list → `c8_degenerate` items | 17 | 0 |
| PREREG C7.6 and C7.7 → `surface` items | 11 of 11 | 0 |
| BUILD_SPEC → S ids / P ids / D ids | 244 / 5 / 19 | 0 |
| freeze.py → P ids; pytest.ini → S and P ids | 9; 1 and 2 | 0 |
| FIXTURES.json and fixtures_build.py → S ids | 107 and 117 | 0 |

- All 14 fixture groups are named in PREREG, and every fixture key it names exists.
- The P4.8.4 table equals `meta.counts`.
- freeze.py names 23 stage-1 files (9 plain, 5 manifests, 5 vendored, 4 corpus); the oracle manifest has 75 rows; 98 in all. P2.1 names all of them.
- addopts is the same string in pytest.ini, P2.6 and S20.9.
- No pending-confirmation wording is left in the edited files.

## 5. Tests: 36 of 36 passed

Real folder (read-only commands):
- `freeze.py check` exits 3, says NOT FROZEN, reports "(11 of 23 named)" missing and the placeholder on line 15.
- Both prep scripts with `--dry-run` exit 0; their output equals the verifier's, and the three sample hashes equal PREREG P3.5.
- The folder is byte-identical (103 files) before and after the whole battery, with no FROZEN file, `__pycache__` or `.pytest_cache`.

Throwaway copy (prep scripts run for real, hand-made DESIGN_MANIFEST_0B.json matching the copy):
- The two step-0c manifests have the bytes and sha256 PREREG P3.5 gives (11,478 and 2,368 bytes).
- `spec` is refused for the GO placeholder alone.
- With the placeholder replaced in the copy only, `spec` writes FROZEN_SPEC.json with 98 files (23 named + 75 oracle files). Both design manifests are in it and no other design file is.
- `spec` refuses, and writes nothing, in each of four cases: one byte appended to `design/REVIEW_0B_SPEC.md` ("design/DESIGN_MANIFEST_0B.json: sha256 of design/REVIEW_0B_SPEC.md differs from the file on disk"); the manifest row altered instead; the design file removed; the manifest itself removed.
- After the freeze, `check` is OK, a changed DESIGN_MANIFEST_0B.json is reported as `changed`, and a second `spec` is refused.

Pytest in that copy, hook installed before pytest starts, documented command:
- Exit 0, 7 tests pass; `import freeze` and `import parta` come from the copy.
- No open for writing outside the two folders at all (the only write-open is the `tmp_path` file), no other file change outside, no tempfile event, no socket event, no process launch.
- The same on a second run, and with a failing test.
- Control with the two old options only: exactly one write-open of `\\.\nul`, from pytest's logging plugin.
- A hook installed by the first statements of `tests/conftest.py` gives the same result: 0 with three options, 1 (`\\.\nul`) with two.

Also noted: the DESIGN_MANIFEST_0B.json now in the folder matches its 7 files, and all 18 files under design/ are named by one of the two manifests or are the manifests.

## 6. New problems noticed and not fixed

- **N1, C10 path rule under pytest.** Pytest deletes the previous `pytest_basetemp` through extended-length paths (`\\?\C:\...`). A conftest hook that reads C10's "absolute, case-normalised path" literally counts these as "other file changes outside the roots": 4 events (`shutil.rmtree`, `os.remove`, 2 × `os.rmdir`) in a run that finds an old `pytest_basetemp`. With the prefix stripped the count is 0. C10 and S20.9 do not say how to treat the prefix. Suggested sentence for the C10 hook: "A path that starts with the Windows extended-length prefix `\\?\` is compared without it."
- **N2, C3.5's new value.** The expected 0 for `i love zebra` is stated in PREREG only. P4.8.1 says FIXTURES.json holds every literal expected value. Adding a fixture item would change `meta.counts` (158/117), so I left it.
- **N3, S17.9 has no check.** `block_statistic` "must raise `ValueError`", but the V5 additions cover S17.10 only.
- **N4, "not available" is loose.** `-p no:...` given through pytest.ini does not remove fixture definitions. `capsys` and `capfd` fail at set-up with `AttributeError`; `caplog` can be requested but raises `KeyError` when its records or text are read. I worded `caplog` as "cannot be used ... raises `KeyError`" and left the older `capsys`/`capfd` wording alone.
- **N5, no id for the logging ruling.** It appears under tags `[L T1, T20, G5]`; BUILD_SPEC S23.1 and PREREG P12.3 row G5 still describe G5 as "capture off, `pythonpath = .`, `pytest_basetemp`".
- **N6, header paragraph.** PREREG "Changes between this draft and the freeze" was left as is ("None yet"; it mentions only the three step-0b reviews). This round's corrections are part of the draft in the same way.
- **N7, P7.6 against P8.9.** P7.6 says "no second registered run without an amendment (P8.9)", while P7.8 and P8.9 also allow a repeat after a VOID note. This predates the round.
- **N8, "C3b".** fixtures_build.py and FIXTURES.json use "C3b" for the generator set `c3b` / C3 (b2). It reads like a clause id and is not one.

## 7. Paths

Edited:
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/BUILD_SPEC.md
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/PREREG.md
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/freeze.py
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/pytest.ini
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/scripts/fixtures_build.py
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/FIXTURES.json

Scratch folder: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_round2_fixer/
- `before/` holds the six files as they were.
- `battery.py` and `battery_output.txt` are the tests of section 5.
- `cite.py` and `cite_out.txt` are the citation check.
- `audit_pytest.py` and the `pytest_audit_*.txt` files are the hook runs; `conftest_probe.py` and `conftest_probe_output.txt` are the N1 evidence.
- `FIXTURES_second.json` is the byte-equal second build.
- `edit_prereg.py` holds every PREREG replacement.
