## Adversarial review of the Part A core build plan: feasibility, house rules and scope

I found 15 problems. The first two would make a correct build come out VOID or FAIL, or let a failure be quietly rerolled.

### 1. The module allow-list in C10, and the VOID rule built on it, fail on clean code
- **Where:** §4 C10 ("every loaded module is a builtin, a stdlib file outside site-packages, or a file in this folder"), §5.8 VOID ("a loaded module outside stdlib and this folder"), and `tests/test_checks.py` ("asserts the same booleans as checks.py").
- **Problem:** in `mercy311new`, `python -I -B -X utf8 -c pass` already loads `_distutils_hack` and `pywin32_bootstrap` from site-packages. The `distutils-precedence.pth` and `pywin32.pth` files do this; `-I` does not imply `-S`. So the registered run is VOID before any package code runs. Under pytest it is worse: pytest, `_pytest`, pluggy and iniconfig load, plus the plugins pytest loads automatically (`anyio`, `colcon_core_warnings_stderr`, `pytest_cov`, `repeat`, `rerunfailures`). C10 can therefore never pass through `test_checks.py`.
- **Evidence:** I listed `sys.modules` under `-I` and gave `['_distutils_hack', 'pywin32_bootstrap']`. The `pytest11` entry-point listing gave those five plugins. `Lib/site-packages/*.pth` holds `coloredlogs.pth`, `distutils-precedence.pth` and `pywin32.pth`.
- **Change:**
  - The first statement of `run_checks.py` and `child_determinism.py` records the startup module set with file paths. C10 then checks only modules added after that point.
  - The startup set is written into the result, with sha256 of the three `.pth` files.
  - `test_checks.py` skips the module audit part of C10 and says so.
  - Pytest runs with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and `-p no:cacheprovider -p no:tmpdir`. `-I` does not block `PYTEST_*` variables.
  - Alternatively, use `-S` for `run_checks.py`. That departs from the house flags, so it needs Roy's go.

### 2. Random checks can be rerolled by any re-freeze, and the builder decides what counts as a "bug fix"
- **Where:** §4 seeds (the registered seed is `"parta-core|" + sha256(FROZEN_CODE.json)`), §5.7 failure protocol, §6 ("Bug-fix amendments ... do not need a new go"), §7.3.
- **Problem:**
  - Every amendment writes a new `FROZEN_CODE_<date>.json`, so every re-run draws fresh seeds for C1-C5 random corpora, C9d and C9e.
  - C9d and C9e fail by chance about 1% and 0.8% of the time with correct code. After such a chance FAIL, any cosmetic "fix" plus a re-freeze rerolls the check until it passes.
  - The builder alone decides whether a change is a bug fix (no go) or a rule change (go). Nothing stops a rule change being labelled a fix.
- **Change:**
  - Fix the registered seed once, from the first `FROZEN_CODE.json`, and reuse it for every re-run after an amendment. State that in the prereg.
  - A C9d or C9e FAIL with no located defect stands as FAIL with its stated false-fail rate. It goes to Roy, and no re-run clears it.
  - Any change to a stage-1 file (`BUILD_SPEC.md`, `PREREG.md`, `FIXTURES.json`, manifests) needs Roy's go.
  - A code-only bug-fix amendment must name the BUILD_SPEC clause the code broke.
  - `run_checks` refuses the registered seed unless `freeze.py check` passes, and keeps every result written with it.

### 3. Some slices depend on later slices
- **Where:** §6 build order.
- **Problem:**
  - Slice 3 is to pass C6 (a) and (b), but C6(a) needs a 225-turn session through `take_turn`. That needs the walk (slice 5) and `turn` (slice 6).
  - Slice 6 claims C8 and C4's record checks, which require these fields:
    - `X`, from `switches` (slice 7);
    - `text`, `surface.fallbacks` and restore, from `surface` (slice 8);
    - "record recomputed from the stored key is byte-identical", which needs the whole record.
- **Change:**
  - Slice 3: log, tables, canonical round trip, and corpus-intake replay only.
  - Slice 6: ledger rows and footprint only.
  - New slice after `surface`: `turn`, `build_record`, the record parts of C4, C8, and C6 (a) and (b).

### 4. The exhaustive walk enumeration in C3(b) can run for hours, and its oracle does not model the guard
- **Where:** §4 C3(b): "exhaustive enumeration of the real walk by tape ... 100 random corpora (alphabet <= 5, <= 5 lines, length <= 4, maxlen 6) ... vs R3 `exact_prob` <= 1e-12".
- **Problem:**
  - Each walk is replayed from a tape, so cost equals the number of leaves. With about 4 successors per context and up to 6 draws per direction, that is about 4^12 ≈ 16.7 million leaves per seed candidate, times a full walk each. A loop corpus such as `a b a` makes this the normal case.
  - R3 `exact_prob` (core.py 325-358) has no `maxlen`. It also needs a `heard` ClassTables and `beta`. So it cannot match guard-cut paths.
- **Change:** before stage 1, either:
  - cap leaves per corpus (for example 200,000) with a declared skip rule and a minimum number of completed corpora (for example 80 of 100); or
  - set maxlen 3 for this check.

  Compare against R3 only on uncut replies, passing an empty heard table and beta = 0. Time the generator and record the skip rate before stage 1; this needs no package code.

### 5. The C5 rule "at least 90% not skipped" depends on the test generator, not the code
- **Where:** §4 C5 (brute force capped at 20,000 assignments; corpora with alphabet 2-8 and 1-8 lines of 1-6 words; strings of length 0-6).
- **Problem:** R3 `X_brute_assign` takes the product of holder counts over START, the reply and END. With alphabet 2 and 8 lines of 6 words, each word has about 24 holders. A 6-word reply then gives about 24^6 × 8 × 8 ≈ 1.2×10^10, far over the cap. The skip share is a property of the generator, so C5 can FAIL with correct code. That invites changing the corpus parameters after the fact.
- **Change:**
  - Keep literal assignment enumeration (§6.1 asks for it), but only where the product is at most the cap.
  - Always also run a cut-subset brute force: at most 2^(n+1) subsets, with open-boundary variants for guard cuts. It never skips.
  - Either drop the 90% rule, or measure the skip rate of the frozen generator before stage 1 and state the observed figure as the bound.

### 6. The C9f equal-size rule (2%) can fail by design on the C9e datasets
- **Where:** §3.10 `equalise` ("whole lines in seeded order while the running total stays at or under the smaller set's total") and C9f ("differ by at most 2% in every fit").
- **Problem:**
  - In C9e each label has about 20 training blocks, roughly 7,000-14,000 normalised characters.
  - Pool lines reach 613 characters (I measured the maximum over all 198,740 rows).
  - If `equalise` stops at the first line that would overflow, the gap can be one long line, about 4-8%.
  - The wording does not say whether it stops or skips the line and continues.
- **Change:** define `equalise` as skip-and-continue. State the pass rule as the algorithm's own guarantee (the gap is below the shortest line not taken, or below the longest line). Alternatively, compute the worst gap on the frozen voice-check file before stage 1 and set the bound from it.

### 7. The TEMP evidence is at risk, and the copy list is incomplete
- **Where:** §0 ("Copy them first"), slice 0a, §7.1.
- **Problem:**
  - The folder is this session's scratchpad (`.../c14a4036-.../scratchpad`). A reboot or routine cleanup can clear it.
  - The plan copies only R3 `core.py` and `walks.py`, `attack.py` and `attack3.py`, and two output files.
  - It leaves behind:
    - R3 `fixtures.py`, `small.py`, `small2.py`, `extra.py` (`X_free` is the only other open-boundary X);
    - `pool_out.txt` and `small_walks_out.txt`, the evidence behind the proposal's pool claims;
    - `attack2.py` and `attack2_output.txt`, `d6_output.txt`, `rerun.txt`;
    - the `v2check_rederive2/` and `rederive_lens/` folders;
    - the TEMP `proposal_ref/` folder (`ref.py`, and `ref2.py` at 14,982 bytes).
  - Also: the attack outputs (Nov 15 22:14) were produced by exec'ing the OneDrive `ref2.py`, which was edited on Nov 16 10:16. I diffed the TEMP and OneDrive copies: they differ only in docstring line 1, and `rerun.txt` equals `ref2_output.txt` byte for byte.
- **Change:**
  - In 0a, copy both v3 folders whole (without `__pycache__`), the two output files, the TEMP `proposal_ref/`, and `v2check_rederive2/` and `rederive_lens/` into `oracles/evidence/`, with a manifest.
  - Record the docstring-only difference in `ORACLE_MANIFEST.json`.
  - Get Roy's OK for 0a now (§7.1). Delay risks losing the files.

### 8. The scripted session runner is a conversation loop outside the "core only" list
- **Where:** §3.11 `turn.py` / `take_turn`; C6(a) (225-turn session with `partner:human`, `partner:llm` and wordless lines); C6(c) (500 turns per tau); §3.4 `exclude` ("retraction").
- **Problem:** Roy's scope lists the log, intake, tables, estimator, G, walk, ledger, X and bpc, and excludes any live conversation. `take_turn` is the turn loop of §1 (append, walk, restore, append reply, learn). It is scripted, not live, but it is the conversational machinery. Retraction is also not on Roy's list.
- **Change:**
  - Either ask Roy explicitly (add to §7) or rename and shrink it to `replay_driver`. That would be an offline function that appends pre-scripted events and applies the learning schedule, with no "partner" API and no use of output as a reply line.
  - Keep `exclude` only as a test helper, or list it under the question to Roy.

### 9. The canonical serialisation covers only the count rows
- **Where:** §2 N10; §3.4 Tables.
- **Problem:** N10 defines rows only for counts and src. The SEP keys are tuples (`(a, b)`, with START and END possible), which `json.dumps` cannot use as keys. The format of CASE (`[count, first_lid, first_piece]`), `df`, `N`, `lines`, `learned` and `said` is not stated. If any of these is left out or serialised in insertion order, the byte-identical replay check either cannot be written or misses drift in the surface tables.
- **Change:** spell out in BUILD_SPEC one sorted row list per field, for example `["sep", cls, a, b, sep, count, first_lid, first_piece]`, a format version, and a test that `canonical_bytes` covers every attribute of `Tables`.

### 10. Comparisons against the oracles need adapters the plan does not mention
- **Where:** §4 C1, C2, C3 ("package vs ref2 `Tab.P`", "vs R3 `G`", "vs R3 `exact_prob`").
- **Problem:**
  - `ref2.py` line 4 uses `START, END = "<s>", "</s>"`; the package uses `"<START>"` and `"<END>"`.
  - R3 tokenises with `[^\W_]+` over `text.lower()` of the whole line. The package lowers each piece. They differ, for example, on `İ`: R3 gives `i`, `stanbul`; the package gives one word containing U+0307.
  - `walks.py` needs a top-level module named `core`. `ref2.py` runs at module level (a 300-trial loop with `random.Random(5)`).
- **Change:**
  - State that oracles are only ever fed the package's word tuples, never raw text.
  - Add a sentinel map for ref2 and an empty heard table plus beta = 0 for R3.
  - Alias `sys.modules["core"]` only while loading `walks.py`.
  - Compare captured ref2 stdout to `ref2_output.txt` after normalising CRLF.

### 11. The stage-1 freeze leaves out the scripts that produced frozen files
- **Where:** §0 D10 and §5 (stage 1 = spec, prereg, fixtures, manifests, vendored files, oracles, corpora; stage 2 = `parta/`, `scripts/`, `tests/`).
- **Problem:** `vendor_copy.py` and `build_pool_sample.py` are run before stage 1 and create stage-1 files, but are hashed only at stage 2, after they ran. `freeze.py` is in neither stage.
- **Change:** put `freeze.py`, `scripts/vendor_copy.py` and `scripts/build_pool_sample.py` in `FROZEN_SPEC.json`. `freeze.py check` verifies both stages.

### 12. Several VOID conditions are declared but nothing detects them
- **Where:** §5.8 ("a write outside this folder and the local data folder", "a result file overwritten", "a network attempt"); C6(c) child processes.
- **Problem:**
  - No mechanism records file writes.
  - Pytest's `tmp_path` writes under `%TEMP%`.
  - The child processes in C6(c) do not get the parent's socket block.
  - Patching `socket.socket.connect` does not cover `_socket` used directly.
- **Change:**
  - `run_checks.py` and `child_determinism.py` install `sys.addaudithook`. It logs every `open` event with a write mode and every `socket.*` event. Any path outside the two roots, or any socket event, makes the run VOID.
  - Children install the same hook and report their counts to the parent.
  - Development pytest uses `--basetemp` under `LOCAL_ROOT`, or `-p no:tmpdir`.

### 13. Some FIXTURES.json values have no source file to cite
- **Where:** §1 `FIXTURES.json` ("with its source file and line"); fixtures such as:
  - `b c` = 1/48;
  - `a c` = 1/4;
  - the beta = 0 variant of 2c, P = 1/8 (`attack_output.txt` has only beta > 0 enumerations);
  - the `yes` cells;
  - the seed `dog` backward context.
- **Problem:** these values appear in no oracle output. I checked 1/48, 1/8 and the idf values by hand, and they are right. The idf values match ref2 output line 24 (`like` 0.588). Still, values without a source go into a frozen file.
- **Change:** in slice 0b, a small frozen `fixtures_build.py` computes every value from the R3 `G`/`exact_prob` oracle or ref2. Any value derived by hand carries its derivation in `FIXTURES.json`.

### 14. Under `-I`, scripts cannot import the package without an explicit path insert
- **Where:** §1 `scripts/*`, §5 commands.
- **Problem:** `-I` sets `safe_path=True` (verified: `sys.flags.safe_path == True`). Neither the script's folder nor the current directory goes on `sys.path`, so `scripts/run_checks.py` cannot `import parta`. The plan mentions an insert only in `conftest.py`. With no pytest config in the folder, pytest's rootdir is inferred from the arguments.
- **Change:** every script starts with `sys.path.insert(0, ROOT)`, as `megahal/scripts/run_layers.py` line 12 does. Add a frozen `pytest.ini` in the new folder with `testpaths = tests` and the `addopts` from item 1.

### 15. Determinism is claimed without naming its limit, and corpus builds repeat many fsyncs
- **Where:** §5.10 ("does not establish"); E1; §3.2 (fsync on every append).
- **Problem:**
  - E1 uses `math.log`, which comes from the platform maths library. `str.lower` depends on Unicode tables (14.0.0 here).
  - So results are byte-reproducible only on the pinned interpreter, and the plan does not say so.
  - Separately, building Q through `EventLog` costs about 8,000 fsyncs each time. If every check rebuilds it, that is minutes per check.
- **Change:**
  - Add "byte-identity across interpreters or platforms" to "does not establish".
  - Record `sys.version`, `platform.platform()` and `unicodedata.unidata_version`.
  - Build each corpus log once per run in `LOCAL_ROOT`, rebuild tables from that one log in every check, and record the build time.

## Checked and found sound

- **Hashes:** all 16 sha256 values and byte counts in the §0 table match disk, including `pool.jsonl` (`877cca2a…`), the proposal (`547e2251…`) and the four TEMP files.
- **Vendoring:**
  - `events.py` imports only stdlib plus `from .contracts import Actor, JsonValue`; `contracts.py` imports stdlib only. Vendoring both files as a sub-package works.
  - `letter_prior.py` line 24 is `from alphabet import SIZE, SYMBOLS, normalize`. `alphabet.py` (`math`, `unicodedata`) and `segment.py` (`typing`) are stdlib only.
  - I found no licence file or copy restriction in the sources or in `mercy_model_v5/AGENTS.md`.
  - Byte copies only read the sources, so the identity-prior pins (`FOLDER_HASHES_AFTER_v2.json`) and the port's recorded hashes stay valid.
- **Environment:**
  - `C:/Users/roypo/miniconda3/envs/mercy311new/python.exe` exists: 3.11.13, pytest 8.4.2 (with pluggy and iniconfig), unidata 14.0.0.
  - `-I` sets isolated mode and ignores `PYTHONHASHSEED`. Two processes printed different `hash('a')`, so the two-process check is meaningful.
- **Local folder:** `C:/Users/roypo/Desktop` is a plain local folder, not a link. Windows' Desktop shortcut points to `OneDrive\Desktop` instead, so files written there are not synced, but Roy will not see them under "Desktop" in Explorer.
- **Oracle loading:** `ref2.py` has module-level prints and a `random.Random(5)` loop, so it is run with output captured. R3 `core.py` has no module-level effects. `walks.py` guards its pool run behind `__main__` but needs `core`. `attack.py` and `attack3.py` exec a hard-coded ref2 path. The plan's split into executed oracles and evidence-only files is right.
- **Pool:**
  - Row counts:
    - total: 198,740;
    - EmpatheticDialogues: 47,583;
    - PersonaChat: 151,157;
    - rows with direction `listener->speaker`: 0.
  - Text: no `_comma_` tokens, only 11 distinct non-ASCII characters, maximum line 613 characters, 5 texts with no word.
  - No surrogate escapes, so UTF-8 writes through EventLog will not fail.
- **Seed file:** 20,435 bytes with CRLF; 19,737 characters matches `fixtures/MANIFEST.json`.
- **Design choices that hold:**
  - Integer form of G (`W = b·n1·c2 + a·q2·c1`, `T = n1·(b·n2 + a·q2)`), the rejection sampler, and the injected Chooser for enumeration.
  - Sorted holders and candidates, so results do not depend on hash randomisation.
  - Logs outside OneDrive, a refusal to reuse a run directory, failing runs kept, and a single go covering build plus one registered run.
  - Treating `partner:llm` as never learned matches the proposal's table at line 63 and the no-LLM rule.
- **House rules and decisions:**
  - No step needs git.
  - The proposal and the port are never edited.
  - Building both seed modes avoids ruling on decision 6.
  - The pool class convention is correctly flagged as touching decision 4.
