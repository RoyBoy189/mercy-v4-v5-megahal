Reusable repo code for Part A: interfaces, import-or-copy, and pitfalls

Short answer: reuse `mercy_v5.events` as is by importing it, and copy the letter prior and alphabet. Use the MegaHAL layer harness as the pattern for tests and results. Use `proposal_ref/ref2.py` (not on the list, found in an immediate folder) as the source of exact expected numbers. `repetition.py` is mostly not reusable, but its no-echo hard rule in AGENTS.md is a real policy conflict with the beta borrowing dial.

======================================================================
1. mercy_v5.events: append-only log
======================================================================
File: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/src/mercy_v5/events.py

Public interface:
- `SCHEMA_VERSION = 1` (line 16).
- `_EVENT_FIELDS` (lines 17-28) is the fixed set of top-level keys: schema_version, event_id, kind, session, turn, actor, observed_at, payload, provenance, authorization.
- `@dataclass(frozen=True, slots=True) class Event` (lines 39-50):
  - `event_id: str, kind: str, session: str, turn: int, actor: str | Actor, observed_at: float`
  - `payload: Mapping[str, JsonValue] = {}`
  - `provenance: Mapping[str, JsonValue] = {}`
  - `authorization: str | None = None`
  - `schema_version: int = 1`
- Validation in `__post_init__` (lines 52-77):
  - schema_version must equal 1.
  - event_id, kind and session must be non-empty.
  - turn must be a non-negative int, and bool is rejected.
  - actor must be a non-empty str. An `Actor` enum is turned into its `.value`. Any other string is accepted, so the enum is not enforced.
  - observed_at must be a finite int or float, bool rejected, and is stored as float.
  - payload and provenance are round-tripped through JSON with `allow_nan=False`. They must be JSON objects and are stored as MappingProxyType.
  - authorization is None or a non-empty str.
- `Event.to_dict()` (line 79).
- `Event.from_dict(value)` (line 94) rejects missing or unknown top-level fields, naming them in the message.
- `class EventLog(path)` (line 109):
  - `__init__` (line 112) creates the parent directory (`mkdir(parents=True, exist_ok=True)`). It then reads the whole file eagerly into the in-memory `_event_ids` and `_events`, and raises ValueError on a duplicate id.
  - `append(event) -> Event` (line 144): accepts only Event instances (TypeError otherwise). A duplicate id raises `ValueError("duplicate event id: …")`. It writes one line of `json.dumps(sort_keys=True, separators=(",",":"), ensure_ascii=False, allow_nan=False)` and a `"\n"`, opens with `encoding="utf-8", newline="\n"`, then calls `flush()` and `os.fsync()` on every append (lines 156-159). The in-memory cache is updated only after the write succeeds.
  - `contains_on_disk(event_id) -> bool | None` (line 164): a fresh read from disk. Returns True or False, or None if the file is unreadable or corrupt.
  - `replay() -> Iterator[Event]` (line 182): a fresh read from disk that re-checks duplicates.
  - `get(event_id) -> Event | None` (line 192): reads the in-memory cache only.
  - `__iter__` is `replay`; `__len__` is the in-memory count.
- `_read_file` (line 126) opens with `newline=""`. A blank line, malformed JSON or an invalid event raises ValueError naming "line N".

On-disk format: UTF-8 JSONL, one compact object per line with sorted keys and LF endings. `.gitattributes` in mercy_model_v5 forces `*.jsonl eol=lf`.

`Actor` lives in contracts.py:17-22 with values partner, mercy, operator, system, reader. It is not exported eagerly; `mercy_v5.__getattr__` loads it lazily (`__init__.py`:36-60).

Tests (`tests/test_events.py`):
- Round trip, and `os.fsync` called exactly once per append (monkeypatched `mercy_v5.events.os.fsync`).
- Duplicate rejected both in memory and on reopen.
- Corruption reports the exact line number for a broken line, a blank line, or a partial object.
- Non-JSON payload and unknown top-level fields are rejected.
- Imported as `from mercy_v5 import Actor, Event, EventLog`.

Can the speaker class live in payload without changing the file? Yes. Payload is any JSON object with arbitrary keys, e.g. `payload={"text": ..., "class": "partner:llm"}`. A new top-level field is not possible: `from_dict` rejects unknown fields. Since actor is a free string, `actor="partner:llm"` would also validate, but it would differ from the Actor enum vocabulary the rest of v5 uses. payload is the cleaner place.

Pitfalls:
- There is no tail-recovery. A torn final line from a crash mid-write makes `EventLog(path)` raise on construction.
- The whole log is held in memory.
- Every append calls fsync, which is slow for bulk intake of pool text into a log on OneDrive.
- Line ids for the ledger have to be the event_id or an index you choose. The log provides no per-line positions.

Hash pin on events.py: none found. I checked the mercy_model_v5 top-level `*.md` and `*.toml` files and `src/mercy_v5/*.py` for "events.py". `docs/PROVENANCE.json` pins v4 sources and the architecture memo, not events.py. mercy_model_v5 has its own `.git` folder, so it is a separate git repo.

How mercy_v5 is imported:
- pyproject.toml:30-33 sets `[tool.pytest.ini_options] pythonpath = ["src", "."]`, `testpaths = ["tests"]` and `addopts = "-ra"`. This only applies when pytest's rootdir is mercy_model_v5.
- The README (lines 42-43) says `py -3 -m pip install -e .`, but no editable install is present in the mercy311new or base miniconda site-packages. I checked for `__editable__`, `.pth` and mercy entries. An egg-info exists at `src/mercy_model_v5.egg-info`.
- Experiments use `sys.path.insert`, e.g. `experiments/imagination/transfer.py`:23 does `sys.path.insert(0, str(V5)); sys.path.insert(0, str(V5 / "src"))`.
- No conftest.py exists in mercy_model_v5/tests.
- `import mercy_v5` eagerly imports choice, chooser, events, process_memory, retrieval, runtime and turns (`__init__.py`:12-32). All of these are stdlib-only at import time.

Recommendation: import it (sys.path insert of `mercy_model_v5/src`) rather than copy, because the file is the shared contract. Alternatively, copy `Event` and `EventLog` into Part A with a recorded sha256 if Part A should not depend on the whole v5 package import chain.

======================================================================
2. Letter prior and alphabet (identity_prior_20261101)
======================================================================
alphabet.py (c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/experiments/identity_prior_20261101/alphabet.py):
- `SYMBOLS = "abcdefghijklmnopqrstuvwxyz #"` (line 15), `CATCH = "#"`, `SIZE = 28`, `UNIFORM_BITS = log2(28)` (lines 15-18).
- `normalize(text) -> str` (line 21):
  - NFKC, then `.lower()`.
  - Any whitespace run becomes one space; leading and trailing whitespace is stripped.
  - a-z are kept; every other character becomes one `#` each. That covers digits, punctuation, apostrophes and accented letters.
- It is idempotent.

letter_prior.py (same folder):
- `MAX_ORDER = 5`, `VERSION = 1` (lines 26-27).
- `class LetterPrior(name: str = "", max_order: int = 5)` (line 30). State: `counts[k][ctx][sym]`, `totals[k][ctx]`, `lines`, `chars`.
- `update(text) -> int` (line 40): normalizes, then adds one count at every order `0..min(i, max_order)`. There is no update exclusion. Each line starts from an empty context. Returns the normalized length.
- `prob(s, i) -> float` (line 55): `s` must already be normalized. The blend starts at `p = 1/28` and, for each seen context, applies `p = (c + q*p)/(n + q)`, where q is the number of distinct symbols seen after that context (PPM-C escape). There is no symbol exclusion.
- `bits(text) -> {"bits", "chars", "bpc"}` (line 68). `bpc` is None for an empty string.
- `distribution(context) -> {sym: p}` (line 75). It sums to 1.
- `to_json() -> str` (line 81): sorted keys, compact, `ensure_ascii=True`.
- `from_json(text)` (classmethod, line 88): raises on a version mismatch.
- `merged(name, *tables)` (classmethod, line 101): sum of counts.
- `distinct_contexts(order)` (line 115).

Tests (`tests/test_identity_prior.py`; imports via `sys.path.insert(0, ROOT)` at lines 16-18, then `from letter_prior import LetterPrior`, `from alphabet import ...`):
- Alphabet: 28 symbols, known strings (e.g. `"  Hello,  World!\n\t2nd "` gives `"hello# world# #nd"`), idempotent (line 37).
- Determinism, update-order invariance and byte-identical JSON round trip (line 48).
- An empty prior is uniform at 1/28 with bpc equal to log2(28). Every distribution sums to 1 within 1e-9 and has no zeros (line 61).
- `merged` equals sequential updates (line 74).
- The other tests cover derive_seed, measure, probe_replay and so on. They need the experiment's real seed and probe data. They write into `tests/_tmp_identity` and delete it in teardown; `DS.derive` refuses a second write.
- Recorded run (`PYTEST_OUTPUT_v2.txt`): Python 3.11.13 at `C:\Users\roypo\miniconda3\envs\mercy311new\python.exe`, pytest 8.4.2, rootdir mercy_model_v5, configfile pyproject.toml. 15 passed.

Copy, don't import, and don't edit:
- letter_prior.py does `from alphabet import ...` as a top-level module, so it only imports with that folder on sys.path. It would also collide with Part A's own module names; that folder has its own `segment.py`, for example.
- Both files are hash-pinned in `FOLDER_HASHES_AFTER_v2.json`: alphabet.py `2288a632…`, letter_prior.py `03822730…`.

Fit with Part A: the arithmetic is the same blended PPM-C form Part A uses for words (compare `ref2.Tab.P`, below). The 28-symbol alphabet folds case and all punctuation and digits to `#`. Whether that matches the proposal's bits-per-character voice measure has to be checked against the proposal text; I did not read the proposal.

======================================================================
3. repetition.py
======================================================================
File: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/src/mercy_v5/repetition.py

Constants and helpers:
- `ECHO_RULE_VERSION = "no-partner-words-or-phrases-session-v1"` (line 22).
- `surface_words(text) -> tuple[str, ...]` (line 32): NFKC, casefold, `'` normalized, Unicode word regex.
- `word_stem(token)` (line 40): strips ing, es, ed or s when the token is longer than the suffix plus 2.
- `surface_bigrams(text) -> frozenset[tuple[str, str]]` (line 51).
- `surface_key(text) -> str` (line 56).

`@dataclass(frozen=True, slots=True) class ConversationSurfaces` (lines 61-77):
- Fields: `partner: tuple[str, ...]`, `mercy: tuple[str, ...]`, `partner_mercy: tuple[str, ...] = ()`.
- Derived fields: `partner_words` (stems of `text.content_tokens`) and `partner_bigrams`.
- `from_state(context: ConversationContext, state)` (line 80). `state` needs:
  - `partner_turns` and `mercy_turns`: dicts of session to rows, with the text at `row[2]`;
  - an optional callable `partner_mercy_texts(partner, exclude_session=...)`.

`rejection_reason(candidate: Candidate, surfaces: ConversationSurfaces) -> str | None` (line 96). Return values, in order:
1. `"self_reply_replay_removed"` (`source_kind == "self_history"`)
2. `"already_said_surface"`
3. `"partner_surface_echo"`
4. `"retired_quote_echo_form"`
5. `"near_duplicate_prior_reply"` (at least 6 words and SequenceMatcher ratio of at least 0.9)
6. `"already_said_to_partner"`
7. `"near_duplicate_to_partner"`
8. `"wrapped_partner_echo"` (copied run of at least 6 words covering at least 0.8 of the line)
9. `"partner_word_echo"`
10. `"partner_phrase_echo"`
11. `"repeated_sentence_within_reply"`
12. `None`

`Candidate` (choice.py:27-52) needs:
- non-empty candidate_id, text, source_context, source_kind, source_id, move_identity and family_identity;
- a non-empty provenance tuple;
- optional retrieval_score and metadata.

Pitfalls:
- It is built for whole retrieved candidates, not word walks. Using it from Part A means wrapping each reply in a fake Candidate.
- Two tokenizers disagree. `text.content_tokens` is ASCII `[a-z0-9]+(?:'[a-z]+)?` minus a closed-class list (text.py:12-41). `surface_words` is Unicode.
- Policy conflict to flag: mercy_model_v5/AGENTS.md states a hard rule, "No echo, period". A conversational line may not contain any content word, in any form, or any two-word phrase from any partner turn of the session, and AGENTS.md says not to weaken it. Part A's heard tables and beta borrowing produce exactly such words. If Part A output is ever used as a v5 conversational line, this rule applies; as an instrument it may not. The user needs to decide which.

Recommendation: do not reuse it for generation. At most, import `rejection_reason` as an optional after-the-fact receipt.

======================================================================
4. pool_pin.py and the pool
======================================================================
pool_pin.py (c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/src/mercy_v5/pool_pin.py):
- `POOL_RELATIVE = "mercy_model_v4/experiments/ctp/pool/pool.jsonl"` (line 13).
- `POOL_SHA256 = "877cca2a66d9c64790b36676feb376abd36e21260d25cbb7ce997ac88af45945"` (line 14).
- `POOL_ROWS = 198740` (line 15).
- `MANIFEST_RELATIVE` (line 16).
- `repo_root()` is `Path(__file__).resolve().parents[3]` (line 19).
- `pool_path()` and `manifest_path()` (lines 24-29).
- vectors and pair_fit pins (lines 34-49) are not relevant to Part A.

The pool's own `POOL_MANIFEST.json` records rows 198740 and the same sha at lines 127-128.

Loading:
- `retrieval.load_adjacency_pool(path) -> list[PoolRow]` (retrieval.py:66-92) opens with `encoding="utf-8"`. It raises `CandidateResourceError` on a missing file, a bad row, a blank context or response, or an empty pool. It does not check the hash.
- The hash is checked by callers with a streaming sha256 in 1 MiB chunks:
  - `cli._sha256` and `_source` (cli.py:16-29), which raises `SystemExit("pool hash mismatch…")`;
  - `pool_vectors.build` (pool_vectors.py:38);
  - `pair_fit` (pair_fit.py:129).
- `PoolRow` (retrieval.py:52-63) is frozen with slots: `corpus: str, dialogue_id: str, turn_idx: int, context: str, response: str, direction: str`. Property `source_id = f"{corpus}:{dialogue_id}:{turn_idx}"`.

Raw row example: `{"corpus": "empatheticdialogues", "dialogue_id": "hit:0_conv:1", "turn_idx": 1, "context": "...", "response": "...", "direction": "speaker->listener"}`.

Notes:
- The file is about 49.5 MB.
- Rows are adjacency pairs (context, response), not single lines with a speaker. Turning them into Part A log lines needs a rule: dedupe the context of row t against the response of row t-1, and decide which side is which speaker class.

Recommendation: import `pool_pin` constants and `load_adjacency_pool` (all stdlib), and hash-check with a copy of the 6-line `_sha256` before loading.

======================================================================
5. MegaHAL port (megahal_study_20261115)
======================================================================
Folder: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115

`megahal/segment.py`:
- `WORD = "word"`, `NONWORD = "nonword"`, `Piece = Tuple[str, str]`.
- `segment(text) -> List[Piece]` (line 16): alternating runs split on `str.isalnum()`. It is lossless; `""` gives `[]`.
- `join(pieces) -> str` (line 32).
- This is the natural base for Part A's case and separator side channel: words are the WORD pieces casefolded, and the NONWORD pieces plus original case go to the side channel. Copy or import; it is 34 lines.

`megahal/fixtures.py`:
- `ROOT`, `FIXTURES` (lines 12-13).
- `keywords() -> dict` (line 17, lru_cache).
- `personality() -> tuple[str, ...]` (line 22): non-blank lines of personality_default.txt.
- `manifest() -> dict` (line 27): defined but never called.

`megahal/__init__.py` re-exports Generator, Reply, Lexicon, extract, lexicon, END, END_ID, Model, Score, bits_per_char, NONWORD, WORD, join and segment.

Other signatures, for the baseline only:
- `Model(order=4)` (model.py:21), with `intern`, `lookup`, `text`, `resolve_ci`, `learn(line) -> bool` (line 76), `prob(sym, ctx)` (line 111), `logprob`, `raw_prob`, `successors(ctx, backward=)` (line 133), `stats`.
- `Generator(...)` (generate.py:31), with `.reply(text) -> Reply` (line 50).
- `bits_per_char(model, text) -> Score | None` (score.py:26).
- The errata (`PORT_ERRATA_20261119.md` item 2) confirm `Model.prob` is not normalized: 37/21 on a small case.

How a layer is defined (`megahal/layers.py`):
- Each layer is a zero-argument function (layer2, layer3 have defaulted parameters) returning `_check(ok, **evidence)`, i.e. `{"pass": bool, ...evidence}` (line 39).
- Constants: `SEED = 20261115`, `ORDER = 4`, `K = 50` (lines 18-20).
- Functions: `layer0()` line 44, `layer1()` line 78, `layer2(replies=200)` line 151, `layer3(inputs=1000, oov=50, guard=500)` line 233, and `all_layers() -> {"pass": all(...), "layers": {...}}` line 311.
- The docstring says "One implementation, two interfaces": the runner and pytest assert the same booleans.

How it is run and where results go (`scripts/run_layers.py`):
- `sys.path.insert(0, ROOT)` (line 12).
- It hashes a fixed `FILES` list (lines 16-26): the prereg, `fixtures/MANIFEST.json` and each megahal module.
- It writes `{"run", "python", "platform", "files": {name: sha256}, "result"}` with `indent=2`, `ensure_ascii=False`, utf-8, to `results/LAYERS_0_3.json`, plus a timestamped copy `LAYERS_0_3_<stamp>.json` (lines 42-47). It prints a table and exits 1 on failure.
- The report (section 4) records that runs 1 and 2 were overwritten before the timestamped copy existed. Write a timestamped copy from the start.

How fixtures are hash-checked:
- `fixtures/build_fixtures.py` builds `keywords.json` and `personality_default.txt` from `fixtures/raw/*.rb` and writes MANIFEST.json with sha256 and counts. MANIFEST: keywords sha `71eb0c19…` (39 pairs, 53 swap, 28 aux, 384 banned); personality sha `0eba7138…` (349 lines, 19,737 chars).
- Nothing verifies these hashes at load or test time. The only check is indirect: run_layers records the sha of MANIFEST.json itself. Part A should add a real verify-on-load.

`results/` contains:
- `LAYERS_0_3.json` and `LAYERS_0_3_20261115T062307.json`: identical, 3875 bytes each; python 3.14.2, Windows-10-10.0.19045.
- `PYTEST_OUTPUT.txt`: "9 passed in 19.19s".

`tests/test_layers_0_3.py`:
- Imports `from megahal.generate import Generator`, `from megahal.layers import ...`, `from megahal.model import END_ID, Model`, `from megahal.segment import ...`.
- There is no conftest, pytest.ini, pyproject or `__init__.py`, and I found no ini in the IdenityExperiments top level. So `import megahal` only resolves when pytest is launched as `python -m pytest` with cwd = megahal_study_20261115, which puts cwd on sys.path. That is an inference; the exact command line is not recorded anywhere I read.
- The pycache names `cpython-314` and `pytest-9.0.3`.
- Nine tests: they assert layer booleans and exact values such as `P(b|a,space) = 2/3`, `1/3`, floor `1/22`, the short-line rule, zero unattested pairs, 4- and 5-gram rates below 1, coverage, and `empty_model` status.

Hash-recorded files: `results/LAYERS_0_3.json` records the sha of `PREREG_CORE_20261115.md` and every megahal module. Editing any of them breaks reproducibility of that frozen result, so treat them as read-only and put Part A in a new folder or package.

Also found, not on the list, in `proposal_ref/`:
- `ref2.py` is the "Reference implementation of the proposal (version 3) on tiny corpora. Every worked number in the file comes from here." It contains:
  - `class Tab(backward=False)` (line 9), with `learn(words, lid)` (line 19). It keeps class-free forward and backward counts `c[k]` for k = 0..2 and source lists `src[k][x][w] = [(lid, pos)]`. Positions: START = 0, END = m+1. The backward table reverses the word order.
  - `n` and `q` (lines 30-33).
  - `P(w, ctx)`: blended PPM-C with floor `1/(V+1)` (line 36).
  - `G(ctx, tau)` (line 44).
  - `depth_src` (line 55).
  - `p_seeded` (line 99), `ledger_fwd` (line 120), `ledger_seeded` (line 137).
  - `occ_index`, `min_switches` (greedy) and `min_switches_dp` (lines 257-296).
  - `unsure` and `mix_parts(TV, TH, ctx, tau, beta)` (lines 324-335).
  - A 300-trial property check that greedy equals DP and that zero switches means a whole stored line (from line 349).
- `ref2_output.txt` holds its printed worked numbers.
- It is a script with module-level prints and `import random` at line 254, so it is not importable cleanly. Copy its functions as a test oracle; don't import it.
- `fit_check4.py` relates to relevance and AUROC (Part B).

======================================================================
6. Test and environment conventions
======================================================================
- **mercy_model_v5:**
  - Config is pyproject.toml (pytest pythonpath src and `.`; ruff py310, line-length 100). There is no pytest.ini and no conftest.py.
  - README line 68 says to verify with `py -3 -m pytest -q` and `py -3 -m ruff check src tests experiments`.
  - The recorded identity_prior run used `C:\Users\roypo\miniconda3\envs\mercy311new\python.exe` (3.11.13, pytest 8.4.2).
  - That test file's docstring gives `python -B -m pytest tests -q -p no:cacheprovider -p no:tmpdir`.
- **megahal_study_20261115:**
  - No config files at all; only a `.pytest_cache` exists.
  - Both the results and the pycache say Python 3.14.2. The only 3.14 on this machine (`py -0p`) is `C:\Python314\python.exe`, so that was very likely the interpreter (inference).
- **FABLE_HANDOFF_20261112.md** (line 91) gives the convention `python -B -X utf8 <script>` with interpreter `C:/Users/roypo/miniconda3/envs/mercy311new/python.exe` (that was for Mercy Search, not MegaHAL).
- **REPORT_LAYERS_0_3.md** and **PREREG_CORE_20261115.md** contain no command lines (grep for pytest and python found none in the prereg; the report only says "the runner reproduces the whole result in about 20 seconds").
- **Interpreters on this machine:** `py` defaults to the repo `.venv` (3.13.0, from miniconda base); also C:\Python314 (3.14) and a WindowsApps 3.12. mercy311new is 3.11.13. Part A should name one interpreter in its prereg and record `platform.python_version()` in results the way run_layers does.
- **Sockets in tests:** the v5 tests block the network per test with `monkeypatch.setattr(socket.socket, "connect", fail)` (test_no_echo.py:17, test_no_repetition.py:24, test_retrieval_v2.py:20, test_pair_fit.py:22, test_partner_scope.py:31). One test patches `socket.create_connection` instead (test_architecture_regroup.py:87). It is a per-test fixture, not a global plugin. Part A tests can copy that idiom.

Encoding and newlines on Windows:
- Always pass `encoding="utf-8"`; use `-X utf8` for scripts.
- Write logs with `newline="\n"` as EventLog does.
- `.gitattributes` in mercy_model_v5 forces LF for `*.jsonl`, `*.py` and `*.md`, and marks `experiments/**/out/**` as `-text` (hash-addressed bytes).
- `read_text().splitlines()` in fixtures.py hides CRLF. Any sha256 over text files must be taken over raw bytes, which all existing code does.

Could not find or confirm:
- The exact pytest command used for the MegaHAL tests.
- Any manifest or pin covering `mercy_v5/events.py`.
- Any runtime verification of the MegaHAL fixture hashes; there is none.
- I did not read the PROPOSAL file itself, so the fit between this code and specific Part A formula sections is not checked here.
