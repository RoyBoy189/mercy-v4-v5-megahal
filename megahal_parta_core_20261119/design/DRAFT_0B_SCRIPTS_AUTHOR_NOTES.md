STEP 0b REPORT: freeze.py, pytest.ini, scripts/vendor_copy.py, scripts/build_pool_sample.py

All four files are drafts. Nothing is frozen. "spec" and "code" were not run in the project folder. Both prep scripts were run there with --dry-run only. I wrote no other file in the project folder.

Folder: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/

| File | Bytes | sha256 (as left on disk) |
|---|---|---|
| freeze.py | 27,879 | 1a8d5d03fb4f6deaac6bb9df4670bc3b6971d1f3d75c50bd642c599dc12b224c |
| pytest.ini | 2,229 | 45d11c70e418fa98ce18558f6f3409043feccaf622bb7db1ef1c8aa2980d2419 |
| scripts/vendor_copy.py | 13,556 | 683ba153fec6c4b3d675ac1bfaa1db9a743136fbe058398d3bacc5c3d8f71d46 |
| scripts/build_pool_sample.py | 30,163 | 093f37020ad061c18d69c507ed7e49759ee7a309af64e6da2adac3e13d441689 |

All four are LF, ASCII, standard library only, and read no clock except the "at" field of a freeze.

---

## 1. What each file does

### 1.1 freeze.py
Rules are numbered F1 to F15 in its docstring. Each is tagged [T..] (triage), [0b] (your instructions), [P..] (draft PREREG clause) or [D] (my choice, needs your confirmation).

- **spec** hashes stage 1 into FROZEN_SPEC.json as `{at, files:{name: sha256}}`.
  - Stage 1 = 22 named files (BUILD_SPEC.md, PREREG.md, FIXTURES.json, freeze.py, pytest.ini, the four prep scripts, the four manifests, the five vendored files, the four corpus files) plus every file under oracles/ and corpus/.
  - It refuses if:
    - a. FROZEN_SPEC.json or any FROZEN_CODE*.json exists;
    - b. a named file is missing;
    - c. a line of PREREG.md contains "GO: PENDING";
    - d. a manifest disagrees with the files on disk, or a file under oracles/ or corpus/ is not named in that folder's manifest;
    - e. a stage-2 file already exists;
    - f. an importable file sits in the folder root.
- **code** hashes stage 2 into FROZEN_CODE.json.
  - Stage 2 = every non-stage-1 file under parta/, scripts/, tests/ and oracles/, plus FROZEN_SPEC.json and every AMENDMENT file present.
  - It refuses if FROZEN_CODE.json exists, if stage 1 is not frozen or fails its check, or if parta/, scripts/ or tests/ holds no stage-2 file.
- **code --amendment AMENDMENT_<YYYYMMDD>.md** writes FROZEN_CODE_<YYYYMMDD>.json beside the kept original.
  - The date tag comes from the amendment's file name, never the clock. `_b`, `_c` are accepted for a later amendment on the same day (PREREG P10.1).
  - The new freeze adds keys "amendment" and "supersedes" and pins every earlier freeze and amendment file.
  - It refuses if the amendment file is absent, the target exists, stage 1 fails, or an earlier freeze or amendment file changed.
- **check [--require spec,code]** verifies every frozen stage and names each changed, missing or extra file, plus chain errors.
  - Exit 0 = OK; 1 = a problem; 3 = nothing frozen yet.
  - `verify(require)` and `first_code_sha256()` are importable for run_checks.py.
- **Run in the project folder:** `freeze.py check` printed "NOT FROZEN: neither FROZEN_SPEC.json nor FROZEN_CODE.json exists", exit 3.
  - It listed 12 of 22 named stage-1 files as not yet present: FIXTURES.json, the two manifests, the five vendored files and the four corpus files.
  - It also printed: `PREREG.md holds the placeholder "GO: PENDING" on line(s) 15`.

### 1.2 pytest.ini
- `testpaths = tests`, `addopts = -p no:cacheprovider`.
- The comment gives the exact command for PowerShell, Git Bash and cmd.exe, with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and `--basetemp ".../IdenityExperiments_local/megahal_parta_core_20261119/pytest_basetemp"`.
- It warns that pytest deletes the --basetemp folder at every start, so it must be that subfolder and never the local data folder itself.
- The folder name `pytest_basetemp` follows PREREG P2.6.

### 1.3 scripts/vendor_copy.py
- Reads the six sources once and checks bytes and sha256 against the pins. It stops before writing if any differs.
- Refuses if any destination exists.
- Writes each copy from the hashed bytes and reads it back.
- Writes parta/vendor/VENDOR_MANIFEST.json and adds a "seed" section to corpus/CORPUS_MANIFEST.json.
- Does not write any `__init__.py` or load.py; those are stage-2 package code.
- Flags: `--dry-run`, `--repo-root` (for testing a copy of the folder elsewhere; hashes are checked either way).
- I recomputed all six pinned sha256 values with sha256sum before writing the script. All equal the planner's section 0 table.

### 1.4 scripts/build_pool_sample.py
- Verifies the pool's sha256 and byte count.
- Ranks dialogues by `sha256("parta-pool-sample-v1|corpus|dialogue_id")`, ascending hex, ties by (corpus, dialogue_id).
- Rank ranges: 0-999 to pool_sample_v1, 1000-1199 to pool_cues_v1, 1200-4799 to pool_voicecheck_v1.
- Emits one line per distinct utterance index u, in u order. It stops if two rows give different text for one u.
- Class: u odd = `seed`, u even = `partner:human`.
- Line form: keys corpus, dialogue_id, utt, class, text; sort_keys, compact separators, ensure_ascii=False, UTF-8, LF.
- Each file is parsed back before writing, and checked for characters that `splitlines()` would split on.
- Refuses to overwrite. Adds a "pool" section (rules, whole-pool counts, per-file counts and hashes) to CORPUS_MANIFEST.json.
- Flags: `--dry-run`, `--role-evidence` (recounts the T8 evidence from the raw corpus files; writes nothing), `--repo-root`.

---

## 2. Dry-run output (project folder, pinned interpreter, -I -B -X utf8)

### 2.1 vendor_copy.py --dry-run (exit 0; "would write 6 files and 2 manifests; no destination exists; nothing was written")

| Destination | Bytes | sha256 | Source equals pin |
|---|---|---|---|
| parta/vendor/mercy_v5_min/events.py | 7,712 | bff13d9bc5d07c141ecae921ac8749794d092ceecb1ea3b29133849ab1aa76fb | yes |
| parta/vendor/mercy_v5_min/contracts.py | 4,274 | 30498d28bf15d3e4fb38df15b2e23fdaee5a3247867d9babd7538651fbb0ab18 | yes |
| parta/vendor/identity_prior/letter_prior.py | 5,270 | 03822730609b9694466cc02aff889ea32a52231878d52cbf47dcc38020bba528 | yes |
| parta/vendor/identity_prior/alphabet.py | 1,044 | 2288a63256375a5b8ccf1a6def135db10ef87ffa7264bf1656ccda4ce499e27c | yes |
| parta/vendor/megahal_port/segment.py | 833 | a139b8c7426194ddcb00d02996285e540374fc32e9050cad4e03ec9d275e1644 | yes |
| corpus/personality_default.txt | 20,435 | 0eba71383012cab3031349cefda2c01b833ec6037eed954a5b3ff4f0a25d5c53 | yes |

- Seed facts counted from the bytes: 349 lines, 349 CRLF, 0 bare LF, 0 blank lines, 19,737 characters without line ends, ASCII only.
- Would-be VENDOR_MANIFEST.json: 2,368 bytes, sha256 19155508ae377a86f8cb91b6cff7811c5c48a1da22f9ac998ce4c41ef4139c11.

### 2.2 build_pool_sample.py --dry-run (exit 0; about 7 seconds)

Pool: 49,537,811 bytes, sha256 877cca2a…af45945, equals its pin; 198,740 rows; 33,985 dialogues.

| File | Ranks | Dialogues (ED / PC) | Lines (ED / PC) | seed / partner:human | Bytes | sha256 |
|---|---|---|---|---|---|---|
| corpus/pool_sample_v1.jsonl | 0-999 | 1,000 (658 / 342) | 7,780 (2,728 / 5,052) | 3,890 / 3,890 | 1,243,066 | 335fb83540aae221f78482374d86d894c9a9ef1564001159e95ec1805dfa9bd6 |
| corpus/pool_cues_v1.jsonl | 1000-1199 | 200 (134 / 66) | 1,534 (546 / 988) | 767 / 767 | 243,946 | 4fdfafd0c2e9863b249333dc4c4eed2996d6a5832318e822ff1e68ceec9df10d |
| corpus/pool_voicecheck_v1.jsonl | 1200-4799 | 3,600 (2,470 / 1,130) | 26,878 (10,166 / 16,712) | 13,439 / 13,439 | 4,335,016 | a937bcf248c3bc033855c4afd666d548e9cf69614aedb60af408ba69fb56964f |

- **Unusual first turn_idx:** none in the sample or cue files. Six dialogues in the voice-check file (first turn_idx 2 in 3, 3 in 1, 4 in 1, 6 in 1). They hold 10 lines whose class differs from what list-position parity would give.
- **Lines with no letter or digit:** 0 in all three files.
- **Would-be CORPUS_MANIFEST.json:** with both sections (measured in the scratch copy, either run order), sha256 d1b23925db097ce54cc7850ee7aa0623bfac2fa8f6a3a42da7e83edba18b9ef5. This hash moves if any manifest wording in either script changes. The three data-file hashes do not.
- **Independent agreement:** the draft PREREG P3.5 reports the same line and dialogue counts from its author's own scratch probe.

---

## 3. T8: the rule settled, and the evidence

**Rule (as BUILD_SPEC S19.4 rules 1 to 4; followed without change):**
- PersonaChat: context u = turn_idx, response u = turn_idx + 1.
- EmpatheticDialogues: context u = turn_idx − 1, response u = turn_idx.
- Class: u odd = `seed` (the replying side); u even = `partner:human`.
- No dialogue is dropped.

**Evidence 1: the pool's own builder states the index rule.** File: mercy_model_v4/experiments/ctp/pool/build_pool.py.
- Lines 74-102 (PersonaChat): each source line's two tab fields ("partner turn", "own turn") are appended to one list; row k is (turns[k], turns[k+1]) with turn_idx = k.
- Lines 51-71 (EmpatheticDialogues): turn_idx is the source's utterance_idx of the context, which counts from 1; the response is utterance_idx + 1.

**Evidence 2: pool counts.** The builder recounts these on every run and writes them to the manifest.
- PersonaChat: 151,157 rows, 10,907 dialogues, all starting at turn_idx 0. All 140,250 neighbouring row pairs are one step apart and share an utterance. 162,064 lines.
- EmpatheticDialogues: 47,583 rows, 23,078 dialogues. All 24,505 neighbouring pairs are two steps apart. 95,166 lines.
- First turn_idx in EmpatheticDialogues: 1 in 23,041 dialogues, 2 in 21, 3 in 9, 4 in 6, 6 in 1. So 37 dialogues start at an unusual turn_idx; PersonaChat has none.

**Evidence 3: raw corpus files.** `build_pool_sample.py --role-evidence`, run 2026-11-19, exit 0. It checks the raw files against the sha256 values in POOL_MANIFEST.json.
- Read line by line (the files write commas in text as `_comma_`), the raw EmpatheticDialogues files hold 24,850 conversations and 107,220 utterances. Every conversation starts at utterance_idx 1, has no gap and alternates strictly between two workers.
- build_pool.py read them with csv.DictReader, which treats double quotes as quoting. That gives 23,149 conversations and 99,646 utterances (the numbers in POOL_MANIFEST.json). So 7,574 utterances were lost.
- In all 37 late-starting dialogues, the csv reader did not return every utterance below the first turn_idx. That is why they start late.
- Parity rule against the raw files: in 95,166 of 95,166 EmpatheticDialogues lines, u is odd exactly when the line was written by the worker who did not open the conversation.
- In 162,064 of 162,064 PersonaChat lines, the text equals the raw turn at index u, and u is odd exactly when it is the second tab field.

**A finding nobody had: the pool's `direction` field is wrong on 32 rows.**
- These are the 28 EmpatheticDialogues dialogues that start at an even turn_idx (64 lines).
- There the context is by the replying side and the response by the opener. build_pool.py took the "speaker" to be whoever wrote the lowest utterance it still held.
- So a class rule by row side or by `direction` would be wrong on the same 64 lines that list-position parity gets wrong. Utterance-index parity is right on all of them.
- In the 9 dialogues starting at turn_idx 3, `direction` is right.

**Smaller note.** 19 EmpatheticDialogues pool lines differ from the raw text. A scratch probe (not kept) found all 19 differ only in double-quote characters. The pool's text is used as it is.

---

## 4. Where BUILD_SPEC.md could not be followed as written, or is silent

1. **S19.4 rule 6 is inaccurate.** It says "No pool document states it". build_pool.py states the index rule (section 3, evidence 1). The rule can be stated as documented and verified, not inferred. I suggest adding one sentence that the pool's `direction` field must not be used for class.
2. **S19.6 gives the keys but not the byte form.** I fixed it as sort_keys, separators `(",", ":")`, ensure_ascii=False, LF after every line. Loaders must split on LF only.
3. **S19.3 and S19.8 name one CORPUS_MANIFEST.json but two scripts write to it, and no layout is given.**
   - Each script adds its own section ("seed" / "pool") and refuses to replace an existing one. Either run order gives identical bytes (tested).
   - Layout: `{"format": "parta-corpus-manifest-v1", "files": [{file, section, sha256, bytes, lines}], "seed": {...}, "pool": {...}}`.
   - VENDOR_MANIFEST.json uses the same "files" row form as ORACLE_MANIFEST.json.
   - The corpus and vendor loaders must be written to these layouts.
4. **S20.8 says every script "starts with" the sys.path insert.** My three scripts do their standard-library imports first, then insert the root. With the root at position 0, a `.py` file in the folder root could otherwise shadow a stdlib module. freeze.py reports such root files as "extra" (F13).
5. **S19.3 does not give the sort direction or a tie rule for the rank.** I used ascending hex digest, then (corpus, dialogue_id). PREREG P3.5 says the same.
6. **BUILD_SPEC.md line 6 still says "DRAFT … Roy's go for the build is pending".** `spec` checks the GO placeholder only in PREREG.md, as instructed. That status line would be frozen as it stands unless it is edited before the freeze.
7. **T19 against the planner's tree and PREREG P2.2 on `oracles/load.py`.** T19 puts "oracles" in stage 1; the tree and PREREG put a loader in oracles/ as stage 2. freeze.py handles both: files under oracles/ at the stage-1 freeze are stage 1 and must be in ORACLE_MANIFEST.json; a file added later is a stage-2 file. corpus/ is closed: any added file is "extra" at once.

---

## 5. Points against the draft PREREG.md

- **P10.2 names `FROZEN_SPEC_<YYYYMMDD>.json`.** freeze.py does not write one; your brief gives `spec` no amendment form, and stage-1 files are never edited. A Roy-approved stage-1 change would go into new files named by the amendment, which the next code freeze pins. Decision for you: drop it from P10.2, or ask for `spec --amendment`.
- **P2.5 must call `freeze.py check --require spec,code`.** Plain `check` passes with only stage 1 frozen, which development runs need.
- **P3.5's stop rule is in the builder as `MIN_LINES`** (cue file under 1,355 lines stops the build). If the prereg's number changes before the freeze, that constant must change too.
- **P2.6 also passes `-p no:cacheprovider` on the command line.** It is harmless beside the ini.
- **Nothing in freeze.py pins the first FROZEN_CODE.json until an amendment freeze exists (F9).** The runner must record its sha256 in every result; P8.11 already says so.

---

## 6. My choices in freeze.py that need your confirmation ([D] in its docstring)

- F4: every code freeze also pins FROZEN_SPEC.json and all AMENDMENT files.
- F5: `__pycache__` is ignored with a printed note.
- F6 b, d, e, f: the extra refusals of `spec`.
- F7: `code` requires a clean stage-1 check.
- F8, F10: the chain keys and the single-head rule.
- F12: the exit codes.
- F13: the root-importable guard.
- F14: design/ files are covered only through DESIGN_MANIFEST.json, which `spec` verifies once. T19 does not list them.

---

## 7. Testing, and what it does and does not show

- **Scripted battery on a throwaway copy: 60 of 60 passed.**
  - Copy: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_prepscripts/throwaway/megahal_parta_core_20261119/
  - Script: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_prepscripts/battery.sh
  - Output: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_prepscripts/battery_output.txt
  - These are temp files, not files of record.
- **What it covered:**
  - every refusal of `spec` and `code`;
  - changed, missing and extra detection, including a line-ends-only change and a root-level `os.py`;
  - the amendment chain (`_b`, a forked chain, an edited first freeze, an edited amendment, a deleted FROZEN_SPEC.json);
  - pytest with this ini: 1 passed, no plugins loaded, no `.pytest_cache` or `__pycache__` left.
- **The two prep scripts were run for real inside the throwaway copy only** (with `--repo-root`), to test the write and refuse-to-overwrite paths. The written files had exactly the dry-run hashes, and the copies were byte-equal to their sources. This was a test in scratch, not step 0c.
- **Not tested:**
  - the real PREREG.md, FIXTURES.json and fixtures_build.py (the battery used dummies; FIXTURES.json does not exist yet);
  - the package loaders (not written);
  - OneDrive behaviour during a real freeze.
- **Local data folder:** C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119/ does not exist yet. I did not create it.
