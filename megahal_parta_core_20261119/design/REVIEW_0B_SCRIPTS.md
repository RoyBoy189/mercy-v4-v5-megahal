# Step 0b review: scripts

## Verdict

The prep scripts are correct and reproducible, and the core of freeze.py works, but 15 defects should be fixed before the stage-1 freeze. They matter now because freeze.py, pytest.ini and the four scripts are stage-1 files and cannot be edited afterwards. The five that are plainly wrong: (1) the documented pytest command writes to %TEMP%, loads third-party modules and starts cmd.exe; (2) freeze.py refuses the same-day amendment name that PREREG P10.1 prescribes; (3) freeze.py lets files be added under oracles/ after the stage-1 freeze, against P2.1; (4) an amendment freeze does not need or pin AMENDMENT_<tag>.json; (5) build_pool_sample.py demands 1,355 cue lines and cites a prereg that says 1,000. Two items on the already-reported list are themselves inaccurate: MIN_LINES does not duplicate a prereg number (it differs from it), and fixtures_build.py does not import the standard library first. All tests ran on scratch copies under C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_review_scripts/ ; the real folder still has the same 95 files. Every proposed freeze.py and pytest.ini fix was applied to a scratch copy and re-tested there.

## Confirmed

- (e) Oracle files match ORACLE_MANIFEST.json: 75 rows (4 executed, 71 evidence only), 0 sha256 or byte-count mismatches; 76 files on disk under oracles/ (75 plus the manifest), none unlisted. The manifest is 27,701 bytes, sha256 4e0d505d...c851, as PREREG P3.3 says. DESIGN_MANIFEST.json: 9 rows, 0 mismatches. The original sources of the 4 executed oracles still have the same hashes today. oracles/ref2.py differs from its evidence copy only in the line-1 docstring; core.py and walks.py are byte-equal to their evidence copies.
- (f) Nothing from step 0c or later exists: the folder holds 95 files; there is no parta/, corpus/, tests/ or results/ folder, no FROZEN_*.json, no __pycache__. The local data folder does not exist. The file list was identical before and after this review.
- (b) vendor_copy.py --dry-run and build_pool_sample.py --dry-run both exit 0 under -I -B -X utf8 in the real folder and wrote nothing. All 6 vendor/seed sources equal their pins (bytes and sha256). Seed facts: 20,435 bytes, 349 lines, 349 CRLF, 0 bare LF, 0 blank lines, 19,737 characters without line ends, ASCII only (recounted with my own code).
- (b) Pool selection recomputed with my own code from BUILD_SPEC S19: pool 49,537,811 bytes, sha256 877cca2a...5945, 198,740 rows, 33,985 dialogues (23,078 EmpatheticDialogues, 10,907 PersonaChat), 257,230 lines, 0 text conflicts, 33,985 distinct rank digests (no ties). All three files match the script's dry-run and PREREG P3.5 exactly: pool_sample_v1 1,000 dialogues, 7,780 lines (3,890 seed / 3,890 partner:human), 1,243,066 bytes, sha256 335fb835...9bd6; pool_cues_v1 200 dialogues, 1,534 lines (767 / 767), 243,946 bytes, 4fdfafd0...f10d; pool_voicecheck_v1 3,600 dialogues, 26,878 lines (13,439 / 13,439), 4,335,016 bytes, a937bcf2...964f. No text holds a splitlines character; no text is blank.
- (b) Run for real inside two scratch copies (with --repo-root at the real repo): the scripts wrote only under corpus/ and parta/vendor/ of the copy, 11 files in all. Both run orders give byte-identical results: CORPUS_MANIFEST.json 11,478 bytes sha256 d1b23925...9ef5, VENDOR_MANIFEST.json 2,368 bytes sha256 19155508...9c11. A second run of either script is refused (exit 1) and changes nothing. No .pending file and no __pycache__ is left behind.
- (b) Class rule T8 checked against the raw corpus files with my own code and with the script's --role-evidence (same numbers). Raw EmpatheticDialogues: 24,850 conversations, 107,220 utterances, all start at utterance_idx 1, none has a gap, all alternate strictly between at most two workers. Odd u is the replying side on 95,166 of 95,166 EmpatheticDialogues pool lines and 162,064 of 162,064 PersonaChat lines. 37 dialogues start at an unusual turn_idx (2: 21, 3: 9, 4: 6, 6: 1); in the 28 that start at an even turn_idx a list-position rule would be wrong on 64 lines and the pool's direction field is wrong on 32 rows. 6 of the 37 fall in ranks below 4,800, all in the voice-check file (ranks 1840, 2461, 3386, 3445, 3730, 4776); 10 lines there differ from list-position parity, as the dry-run prints. 19 pool texts differ from the raw text.
- (a) freeze.py on a scratch copy. Draft state: check exits 3; spec is refused naming 11 missing files and the placeholder on PREREG line 15; code is refused. With the corpus and vendored files made, spec is refused for the placeholder alone. With the go line replaced, spec writes FROZEN_SPEC.json with 97 files: 21 named plus 76 under oracles/. That equals the table of PREREG P2.1 (3 rules, 2 freeze/test config, 4 scripts, 4 manifests, 5 vendored, 75 oracle files, 4 corpus files) and the approved plan's stage-1 list. A second spec is refused.
- (a) Hashes are over raw bytes: turning LF into CRLF in pytest.ini is reported as changed; one byte appended to a corpus file is reported as changed. A removed oracle file is reported as missing. An extra file under corpus/, a root-level json.py and a root folder with __init__.py are each reported as extra.
- (a) Code freeze: refused while parta/, scripts/ and tests/ hold no stage-2 file; then written (it pins FROZEN_SPEC.json); a second code is refused. After it, a changed, a missing and four extra files under parta/, scripts/, tests/ and oracles/ are all reported. Amendment freeze: FROZEN_CODE.json is kept unchanged; first_code_sha256() imported under -I from another process returned the first freeze's hash (0ca2e949...) after one and after two amendment freezes. An edit to the first FROZEN_CODE.json or to the amendment .md after an amendment freeze is reported as changed. A stray dated freeze, or a deleted first freeze, gives chain errors. A bad date, a missing amendment file and an amendment outside the folder are refused.
- (c) Every import in freeze.py, the five scripts and the three executed oracle .py files is standard library. No socket, subprocess, urllib, http, git or LLM call appears in any of them, and the executed oracles open no file. vendor_copy.py and build_pool_sample.py write only ROOT-relative constant paths; --repo-root is used for reading only.
- (c) fixtures_build.py executes exactly three files (ref2.py, core.py, walks.py) and reads ref2_output.txt. It first requires role 'executed' in ORACLE_MANIFEST.json and equal sha256 and byte count for all four, then executes the very bytes it hashed. It stops if ref2's output differs from the saved output. Run in a scratch copy it rebuilt FIXTURES.json byte for byte: 583,105 bytes, sha256 4c927538...b687, 3,908 cross-checks passed, 0 failed, 113 check names.
- (c) The cross-checks are live. Eight injected faults were each caught: wrong integer weights (167 failures), a perturbed oracle G (1,450), a scaled P (170), a doubled X (79), mislabelled oracle depths (102), a wrong restore (13), perturbed seed weights (2), a wrong intake (88, then a crash). Most checks compare two oracles, the script's spec-written rule with an oracle, or a computed value with a literal. The exceptions (83 evaluations) are in the defects.
- (d) All scripts run under -I -B -X utf8: freeze.py (from the folder and from another working directory), vendor_copy.py, build_pool_sample.py (dry-run, real run in a copy, --role-evidence), fixtures_build.py, and copy_oracles_0a.py (which refuses to overwrite, exit 1, as designed). None imports anything from the folder.
- (g) The documented pytest command (Git Bash form, --basetemp pointed at scratch) runs a trivial test in a scratch copy: rootdir and pytest.ini are picked up, testpaths is tests, cacheprovider is blocked, 0 third-party pytest plugins load (without the variable 5 load: anyio, colcon-core, cov, repeat, rerunfailures), no .pytest_cache or __pycache__ appears in the folder, and tmp_path folders are made under --basetemp. What it does outside the folder is in the defects.

## Defects

### SC0 (wrong) pytest.ini : comment lines 23-27 and line 38 (addopts); also BUILD_SPEC S20.9 and PREREG P2.6, which give the same three settings

**Problem.** The file says --basetemp "keeps pytest's temporary files out of %TEMP%". It does not. With the documented command, pytest's output capture makes temporary files in %TEMP%, imports third-party modules from site-packages, calls socket.gethostname() and starts cmd.exe. This is the write outside the allowed folders, the socket event and the extra process that PREREG P8.1 to P8.3 and P4.9.3 treat as VOID conditions for the registered path.

**Evidence.** An audit hook around pytest.main with the documented options (pytest 8.4.2, PYTEST_DISABLE_PLUGIN_AUTOLOAD=1, --basetemp set) recorded: tempfile.mkstemp twice in C:\Users\roypo\AppData\Local\Temp (from _pytest/capture.py:493, NamedTemporaryFile) plus one probe file made and removed there; subprocess.Popen of 'cmd.exe /c ver'; socket.gethostname. Call chain: _pytest/capture.py:95 _readline_workaround -> readline.py -> pyreadline3/__init__.py:26 platform.system(). Site-packages modules loaded beyond pytest's own: colorama, pyreadline3, readline. With '-p no:capture' added, the same audit shows no temp file, no Popen, no socket event, and only _pytest, iniconfig, pluggy, py, pygments, pytest loaded; 3 tests pass.

**Fix.** Line 38: `addopts = -p no:cacheprovider -p no:capture`. Replace comment lines 26-27 with: `#   - -p no:cacheprovider stops pytest writing a .pytest_cache folder into this folder.` / `#   - -p no:capture turns pytest's output capture off. With capture on, pytest 8.4.2 on this machine makes two temporary files in %TEMP% (--basetemp does not move them) and imports readline, pyreadline3 and colorama from site-packages; pyreadline3 calls platform.system(), which calls socket.gethostname() and starts cmd.exe. Test output is therefore printed, not captured, and the capsys and capfd fixtures are not available.` / `#   - --basetemp keeps the tmp_path folders inside the local data folder.` Add `-p no:capture` to the lists in BUILD_SPEC S20.9 and PREREG P2.6.

### SC1 (wrong) PREREG.md : P10.1 (tag of a second amendment on one day) against freeze.py line 113 (TAG) and rule F8

**Problem.** P10.1 says a second amendment on one day is tagged like `20261125b`. freeze.py accepts only `20261125_b` (with an underscore) and cites P10.1 for that form. An amendment named as the prereg prescribes is refused.

**Evidence.** Scratch copy, after a code freeze: `freeze.py code --amendment AMENDMENT_20261125b.md` -> "REFUSED: the amendment must be named AMENDMENT_<YYYYMMDD>.md, or AMENDMENT_<YYYYMMDD>_b.md (_c, ...) ... got AMENDMENT_20261125b.md", exit 1. `AMENDMENT_20261125_b.md` is accepted and writes FROZEN_CODE_20261125_b.json.

**Fix.** PREREG P10.1, replace the sentence with: "`<tag>` is the date as `YYYYMMDD`; a second amendment on one day adds an underscore and a lower-case letter, starting at `b` (`20261125_b`, then `20261125_c`)."

### SC2 (wrong) freeze.py : lines 153-154 (STAGE1_CLOSED, STAGE2_TREES); docstring rules F4 and F11; against PREREG P2.1 and P2.2

**Problem.** PREREG P2.1 says no file may be added under oracles/ after the stage-1 freeze and that the oracle loader lives under tests/. freeze.py closes only corpus/. A file added under oracles/ between the two freezes is not reported, and `code` then pins it as a legitimate stage-2 file. F4 cites P2.2 for this, but P2.2 lists only parta/, scripts/ and tests/.

**Evidence.** Scratch copy, after the stage-1 freeze: created oracles/load.py and oracles/v3check_rederive3/core2.py -> `freeze.py check` prints FREEZE CHECK OK, exit 0. (The same test with corpus/extra.txt reports `extra`.) With the fix below applied to a scratch copy: `extra oracles/load.py`, exit 1; spec still writes 97 files.

**Fix.** Line 153: `STAGE1_CLOSED = ["corpus", "oracles"]             # no file may ever be added here after stage 1 (F11, PREREG P2.1)`. Line 154: `STAGE2_TREES = ["parta", "scripts", "tests"]      # walked by "code"; stage-1 files left out (F4)`. F4: delete the clause "every file under oracles/ that is not a stage-1 file, so that an oracle loader written during the build is covered [P2.2];". F11 `extra`: "a file under corpus/ or oracles/ that is not in the stage-1 freeze; once stage 2 is frozen, a file under parta/, scripts/ or tests/ that is in neither freeze; ..." and delete the last sentence of F11 ("Between the two freezes a file added under oracles/ is not reported ...").

### SC3 (wrong) freeze.py : cmd_code, lines 500-518; verify, lines 394-407; against PREREG P10.1, P10.2 and P10.5

**Problem.** P10.1 says an amendment is two files and that AMENDMENT_<tag>.json is written before the re-run; P10.2 says the new freeze pins the amendment files. freeze.py writes the amendment freeze when only the .md exists. A .json written or changed afterwards is neither pinned nor reported, so the rule "never edited once its .json is written" is not enforced for it.

**Evidence.** Scratch copy: with only AMENDMENT_20261125.md present, `code --amendment AMENDMENT_20261125.md` wrote FROZEN_CODE_20261125.json (7 files; no .json among them). Creating AMENDMENT_20261125.json afterwards -> `check --require spec,code` prints FREEZE CHECK OK. With the fix applied to a scratch copy: the first command is refused; an amendment file that the freeze in force does not pin is listed as `extra`; a normal amendment still freezes and checks OK.

**Fix.** In cmd_code, before `head = found["stages"]["code"]["file"]`, insert: `twin = f"AMENDMENT_{tag}.json"` / `if not (ROOT / twin).is_file():` / `    raise Refused(f"{twin} does not exist; an amendment is two files and the .json is written before the freeze (PREREG P10.1)")`. In verify, after the `if SPEC_NAME not in frozen2:` block, add: `by_stage["code"]["extra"] += [n for n in amendment_file_names() if n not in frozen2]`. Add to F8: "It refuses if AMENDMENT_<tag>.json does not exist." Add to F11 `extra`: "an AMENDMENT_<tag> file that the code freeze in force does not pin".

### SC4 (wrong) build_pool_sample.py : docstring rule B11 (lines 48-51) and line 143 (MIN_LINES)

**Problem.** B11 says the draft PREREG (P3.5, P4.6) uses cue lines 0 to 1354, and the script stops below 1,355 lines. The PREREG uses cue rows 0 to 999 only and says twice that the cue file needs at least 1,000 lines; FIXTURES.json (c6_session.requirement_on_the_cue_file) also says 1,000. The script would write "min_lines_required": 1355 into the frozen CORPUS_MANIFEST.json, contradicting the prereg it cites. The already-reported note that MIN_LINES "duplicates a prereg number" is inaccurate: the two numbers differ.

**Evidence.** PREREG P3.5: "at least 1,000 lines in the cue file (P4.6.5)". P4.6.5: "Cue rows used: 0 to 999 by W ... So the cue file needs at least 1,000 lines." A search of BUILD_SPEC.md, PREREG.md and design/ for 1354 or 1355 finds them only in this script. The manifest written in the scratch copy has outputs["corpus/pool_cues_v1.jsonl"]["min_lines_required"] = 1355. The file has 1,534 lines, so the build does not stop either way.

**Fix.** Line 143: `MIN_LINES = {"corpus/pool_cues_v1.jsonl": 1000}  # B11: the draft PREREG.md P3.5 and P4.6.5`. B11 first two sentences: "The script stops if the cue file has fewer than 1,000 lines. The draft PREREG.md (P3.5, P4.6.5) uses cue lines 0 to 999." This changes the bytes of CORPUS_MANIFEST.json (not of the three sample files), so its hash will differ from the dry-run values seen so far (10,685 bytes af5acfde... alone; 11,478 bytes d1b23925... with the seed section).

### SC5 (undefined) PREREG.md : P8.11 and P4.3.2 to P4.3.3; freeze.py rules F6a, F7, F8, F9

**Problem.** "Written once, never rewritten" holds only while the freeze file exists. If a freeze file is deleted, the same command writes a new one and `check` passes. This applies to FROZEN_SPEC.json (stage-1 files can be edited and re-frozen), to FROZEN_CODE.json (a new "first" hash, so a new registered seed: the seed can be rerolled before the first registered result), and to FROZEN_CODE_<tag>.json (the same amendment re-frozen over different code). P8.11 covers only FROZEN_CODE.json and only after the first registered result. F9 admits the gap for FROZEN_CODE.json alone. No rule compares the freeze hashes that P4.9.2 makes every result record.

**Evidence.** Scratch copy: (1) deleted FROZEN_SPEC.json, appended a line to BUILD_SPEC.md, ran spec -> written, check OK. (2) Deleted FROZEN_CODE_20261125.json, changed parta/__init__.py, ran `code --amendment AMENDMENT_20261125.md` again -> written (sha256 565f6f26... in place of a286e4f7...), check OK. (3) Deleted every code freeze and amendment file, ran code -> a new FROZEN_CODE.json, first hash 8bf9a5e8... in place of 0ca2e949..., check OK.

**Fix.** Replace the P8.11 row with: "| P8.11 | The seed in a registered result is not the one P4.3.2 gives; or the sha256 of `FROZEN_SPEC.json`, of `FROZEN_CODE.json` or of a `FROZEN_CODE_<tag>.json` differs between two result files that both record it (development results included) | `run_checks.py` records the seed and the sha256 of every freeze file (P4.9.2). Before it starts, every run compares them with every earlier result named in `results/RUN_HASHES.jsonl` and under `results/dev/`; the report repeats the comparison. `freeze.py` cannot detect this itself: a deleted freeze file can be written again. `[L T6]` |". Add to P2.3: "The sha256 that `freeze.py spec` and `freeze.py code` print is copied into the hand-off to Roy on the day of each freeze." Add to freeze.py F9: "A freeze file that is deleted can be written again by the same command; this script cannot detect that. The record is the sha256 printed at each freeze and written into every result (PREREG P4.9.2, P8.11)."

### SC6 (wrong) PREREG.md : P2.6 (code block and the paragraph after it) against pytest.ini lines 13, 16, 20 and 29-31

**Problem.** Two stage-1 files give different pytest commands. PREREG P2.6 names the --basetemp folder `<local folder>/pytest_tmp` and says it "must be that pytest_tmp subfolder". pytest.ini names `.../pytest_basetemp` and says it "must be the pytest_basetemp subfolder shown above". Pytest deletes whatever folder is named, so the name should not be ambiguous.

**Evidence.** PREREG lines 110 and 113 say `pytest_tmp`; pytest.ini lines 13, 16, 20 and 30 say `pytest_basetemp`.

**Fix.** PREREG P2.6: `<python> -I -B -X utf8 -m pytest --basetemp "<local folder>/pytest_basetemp"` and "Pytest deletes its `--basetemp` folder at every start, so it must be that `pytest_basetemp` subfolder and never the local folder itself."

### SC7 (undefined) pytest.ini : [pytest] section (lines 36-38); BUILD_SPEC S20.8; PREREG C10 mechanisms (first bullet)

**Problem.** Under the documented command the folder root is not on sys.path (-I), so a test cannot import parta or freeze. T21, S20.8 and C10.7 cover scripts only. Only the planner's file tree mentions a tests/conftest.py with a sys.path insert; no stage-1 file states it. pytest.ini is frozen at stage 1, so the choice has to be made now.

**Evidence.** Scratch copy, documented command, a test containing `import freeze`: "ModuleNotFoundError: No module named 'freeze'" (1 failed, 2 passed). With `pythonpath = .` added to pytest.ini: 3 passed. With a tests/conftest.py that inserts the root instead: 3 passed.

**Fix.** Add a line to the [pytest] section: `pythonpath = .` and to the comment: `#   - pythonpath = . puts this folder first on sys.path for the tests, because -I leaves it off (T21).` Alternatively add to BUILD_SPEC S20.8: "Under pytest the insert is made by `tests/conftest.py`, a stage-2 file." One of the two must be in a stage-1 file.

### SC8 (misleading) freeze.py : code_chain, lines 339-350 (rule F10)

**Problem.** F10 says the chain of "supersedes" must end at FROZEN_CODE.json. If dated freezes supersede each other in a loop, none is a head, FROZEN_CODE.json is reported as the freeze in force, and no chain error is given. The dated freezes are silently ignored. This needs hand-edited freeze files; `code --amendment` cannot produce it.

**Evidence.** Scratch copy with FROZEN_CODE.json, FROZEN_CODE_20261125.json and FROZEN_CODE_20261125_b.json: after editing the first dated file so that it supersedes the second, `check --require spec,code` reports "stage 2: FROZEN_CODE.json" and no error line about the chain. With the fix: "error code freezes that are not on the chain from FROZEN_CODE.json to FROZEN_CODE.json: [...]", exit 1.

**Fix.** Replace the last line of code_chain (`return heads[0], docs`) with: `off_chain = sorted(set(docs) - seen - {CODE_NAME})` / `if off_chain:` / `    found["errors"].append(f"code freezes that are not on the chain from {heads[0]} to {CODE_NAME}: {off_chain}")` / `    return None, docs` / `return heads[0], docs`.

### SC9 (misleading) fixtures_build.py : check names at lines 869, 669 and 1118; the cross_checks block at lines 2554-2556 (triage T14, PREREG P0.4)

**Problem.** 83 of the 3,908 cross-checks cannot fail and are not labelled true by construction, as T14 requires. "rows: oracle depth-1 figure equals depth1_total" (30) counts the oracle's depth labels twice, once directly and once through rows that copied them. "rows: draw indexes are 0..n-1 without gaps" (30) tests numbers that adapt_rows has just assigned by that rule. "C0: pieces alternate and none is empty" (23) is guaranteed by itertools.groupby. A further 41 ("X: runs join to z and number X + 1") test only x_spec's own output for consistency; they can fail, but compare nothing independent.

**Evidence.** Fault injection in a scratch copy: with the oracle's walk patched to label every depth-2 row as depth 1, "rows: depth rule of S12.3 equals the oracle's depth" fails 97 of 137, but "rows: oracle depth-1 figure equals depth1_total" still passes 30 of 30. Across all eight injected faults the three check names above never failed.

**Fix.** Rename the three checks to end with " [true by construction]" (lines 869, 669, 1118). In the cross_checks block add: `"true_by_construction_total": sum(c["passed"] for c in checks if c["check"].endswith("[true by construction]"))`, and extend the note: "Rows marked [true by construction] cannot fail and are not evidence (T14)." Rebuild FIXTURES.json; its bytes and sha256 will change.

### SC10 (minor) freeze.py : first_code_sha256, lines 242-244; its use in verify, line 407

**Problem.** first_code_sha256() returns the hash of whatever FROZEN_CODE.json holds now. Once an amendment freeze exists, that freeze pins the first file's hash, but the function does not look at the pin. A runner that derives the seed from the function without a passing check gets a seed from an altered file. PREREG P2.5 guards the registered run; nothing guards other callers.

**Evidence.** Scratch copy, after an amendment freeze: changed the "at" value in FROZEN_CODE.json. `check` reports `changed FROZEN_CODE.json`, but first_code_sha256() returns bc101f4e... in place of 0ca2e949... with no error. With the fix it raises Refused, and returns the right hash once the file is restored.

**Fix.** Replace the function body with: `digest = sha256_file(ROOT / CODE_NAME)` / `for name in code_freeze_names():` / `    if name != CODE_NAME and read_freeze(name)["files"].get(CODE_NAME) != digest:` / `        raise Refused(f"{CODE_NAME} does not have the sha256 that {name} pins for it; the seed must not be derived")` / `return digest`. In verify, line 407, use `sha256_file(ROOT / CODE_NAME)` so that check still reports instead of raising.

### SC11 (minor) fixtures_build.py : lines 41-56 (sys.path insert before the standard-library imports)

**Problem.** This is the one script that puts the folder root first on sys.path before importing the standard library. The other three and freeze.py import the standard library first "so that nothing in the folder root can shadow them" (F13). So the already-reported note that the scripts import the standard library first is not true of this script. It imports nothing from the folder, and it runs before any freeze, when `check` does not yet report stray root files.

**Evidence.** Scratch copy with a root-level hashlib.py that raises: `fixtures_build.py` exits with "SHADOWED: the folder root copy of hashlib.py was imported". vendor_copy.py --dry-run and freeze.py check run normally in the same folder.

**Fix.** Move lines 44-45 below the imports and extend the imports to the modules the oracles import at exec time: `import collections, random, re, time  # imported here so that the oracles' own imports cannot be shadowed either`, then `# Standard-library imports first, so that nothing in the folder root can shadow them.` / `ROOT = Path(__file__).resolve().parents[1]` / `if str(ROOT) not in sys.path:  # [T21] -I leaves the script's folder off sys.path` / `    sys.path.insert(0, str(ROOT))`. The output bytes do not depend on this.

### SC12 (minor) fixtures_build.py : main, lines 2462-2466 and 2567 (--out, the FROZEN_SPEC guard, open mode "w")

**Problem.** --out accepts any path, so the script can write outside the folder and the local data folder, and it overwrites an existing file without warning. The guard against rebuilding a frozen FIXTURES.json applies only when --out is absent, so `--out FIXTURES.json` bypasses it.

**Evidence.** Scratch copy with FROZEN_SPEC.json present: `fixtures_build.py` -> "FROZEN_SPEC.json exists: FIXTURES.json is frozen and is not rebuilt in place", exit 1; `fixtures_build.py --out FIXTURES.json` -> "wrote FIXTURES.json", exit 0. (The bytes were identical, so check stayed OK.)

**Fix.** Replace lines 2464-2466 with: `target = (ROOT / "FIXTURES.json").resolve()` / `out_path = Path(args.out).resolve() if args.out else target` / `if out_path == target and (ROOT / "FROZEN_SPEC.json").exists():` / `    raise SystemExit("FROZEN_SPEC.json exists: FIXTURES.json is frozen and is not rebuilt in place")` / `if out_path != target and out_path.exists():` / `    raise SystemExit("refusing to overwrite " + str(out_path))`. Add to the docstring: "--out must name a new file under the folder or the local data folder."

### SC13 (minor) freeze.py : root_importables, lines 266-267 (rule F13)

**Problem.** F13 reports a root folder as importable only if it holds __init__.py. Python also imports a folder that holds only __init__.pyc (a sourceless package) or an __init__ extension module, and with the folder root first on sys.path such a folder hides a standard-library module of the same name. -B stops bytecode being written, not read.

**Evidence.** Scratch copy after the stage-1 freeze: a root folder fractions/ holding only __init__.pyc -> FREEZE CHECK OK. (hashlib/__init__.py in the same test is reported as extra.) With the fix: `extra fractions/__init__.pyc`, exit 1.

**Fix.** Replace lines 266-267 with: `elif p.is_dir() and p.name not in STAGE2_TREES:` / `    out += [f"{p.name}/{q.name}" for q in sorted(p.glob("__init__.*")) if q.suffix.lower() in IMPORTABLE_SUFFIXES]`. F13 text: "... and any folder here that has an __init__ file with one of those suffixes and is not parta, scripts or tests."

### SC14 (minor) pytest.ini : comment lines 29-31; PREREG header line 11 ("it does not exist yet and is made at step 0c")

**Problem.** Pytest does not create the parent of --basetemp. The local data folder does not exist today, and none of the prep scripts makes it; PREREG line 11 says it "is made at step 0c" without saying by what. Until it exists, every test that uses tmp_path errors.

**Evidence.** Scratch copy, --basetemp under a parent folder that does not exist: "ERROR tests/test_trivial.py::test_tmp - FileNotFoundError: [WinError 3]". C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119 does not exist (checked today).

**Fix.** Add to the pytest.ini warning: `# The local data folder itself must exist before the first run: pytest does not make the parent of --basetemp, and every test that uses tmp_path then fails with FileNotFoundError.` In PREREG line 11 replace "is made at step 0c" with "is made by hand at step 0c, before the stage-1 freeze".
