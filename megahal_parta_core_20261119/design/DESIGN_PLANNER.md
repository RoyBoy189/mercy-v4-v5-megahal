# Part A core: implementation plan (2026-11-19)

Nothing was created, edited or run beyond read-only inspection and hashing.

## 0. Facts verified on disk that change the lead's design

- **`events.py` cannot be copied alone.** Line 14 is `from .contracts import Actor, JsonValue`. `contracts.py` (137 lines, stdlib only) must be vendored beside it in one sub-package so the relative import resolves.
- **`letter_prior.py` line 24 is `from alphabet import ...`** (top-level name). A verbatim copy needs a loader that aliases `sys.modules["alphabet"]` only while the module executes.
- **Only two oracle scripts load cleanly:** `v3check_rederive3/core.py` (no side effects) and `walks.py` (needs a top-level `core`).
  - `ref2.py` prints at module level, so it must be exec'd with stdout captured.
  - `attack.py` and `attack3.py` exec `ref2.py` from a hard-coded absolute path and print at module level.
  - `extra.py` loads the pool and runs 18,000 walks at import.
  - So attack and extra scripts are kept as evidence files only; their fixture values go into `FIXTURES.json`.
- **The seed file has CRLF endings:** 20,435 bytes, 349 `\r\n`, 349 non-blank lines, 19,737 characters, all ASCII. It must be copied in binary and split with `splitlines()`.
- **Pool rows are not uniform.** PersonaChat rows chain (`context[t] == response[t-1]`, 140,250 times). EmpatheticDialogues rows do not (24,505 breaks; turn_idx 1, 3, 5). There are 33,985 dialogues (23,078 ED, 10,907 PersonaChat).
- **`-I` ignores `PYTHONHASHSEED`.** Hash randomisation is therefore on and differs per process, which is what the two-process check needs; it cannot be pinned.
- **The TEMP checker scripts still exist today** (dated Nov 15). Copy them first.
- **The local non-OneDrive folder exists:** `C:/Users/roypo/Desktop/IdenityExperiments_local/`.

sha256 values to record (computed today):

| file | sha256 | bytes |
|---|---|---|
| `mercy_v5/events.py` | `bff13d9bc5d07c141ecae921ac8749794d092ceecb1ea3b29133849ab1aa76fb` | 7712 |
| `mercy_v5/contracts.py` | `30498d28bf15d3e4fb38df15b2e23fdaee5a3247867d9babd7538651fbb0ab18` | 4274 |
| `identity_prior_20261101/letter_prior.py` | `03822730609b9694466cc02aff889ea32a52231878d52cbf47dcc38020bba528` | 5270 |
| `identity_prior_20261101/alphabet.py` | `2288a63256375a5b8ccf1a6def135db10ef87ffa7264bf1656ccda4ce499e27c` | 1044 |
| `megahal/segment.py` | `a139b8c7426194ddcb00d02996285e540374fc32e9050cad4e03ec9d275e1644` | 833 |
| `fixtures/personality_default.txt` | `0eba71383012cab3031349cefda2c01b833ec6037eed954a5b3ff4f0a25d5c53` | 20435 |
| `proposal_ref/ref2.py` | `072bdebc23f4b97cbc081923ce319fed77f4e51f584f530c909896b46e7df95e` | 14978 |
| `proposal_ref/ref2_output.txt` (CRLF) | `170aac2b04813773e7f331e3c3db4074582bdddf145a7307f0875cac284b1be5` | 4741 |
| `v3check_rederive3/core.py` | `41f1df18ffece858d58761879155383097f952881e1e7954b76f9b6379580187` | 10904 |
| `v3check_rederive3/walks.py` | `f76cd3fb8109e438b882c60c6b640b11419bfb4016f4ffb1b824392dafbfd7fd` | 12994 |
| `v3check_adversarial3/attack.py` | `355c2131828fdcad41138cfa51d384e72199751d1ba0e527b63ee06a23872528` | 13838 |
| `v3check_adversarial3/attack_output.txt` | `133bb95ab78937d712550ffe2c9468cd96ac44e06f6d201e6eb7a34cb42558c1` | 10583 |
| `v3check_adversarial3/attack3.py` | `9bb7126e3f4019f10061311b2ee73ec00e22042bc659863035d5b216c2bb0851` | 1672 |
| `v3check_adversarial3/attack3_output.txt` | `315ff83ab3e9becb85f0dd8db660a47bc488fb2b6613b58c9a24ff41420634c2` | 239 |
| `pool.jsonl` | `877cca2a66d9c64790b36676feb376abd36e21260d25cbb7ce997ac88af45945` | 49537811 |
| the proposal (version restated; not edited) | `547e2251c85eb575ee957bfb582c8614edeab542fc937b78d2a15f28d24e7f32` | 93947 |

### Challenges to the lead's decisions

Decisions 1, 5, 6, 8 and 9 are accepted as written. The rest are accepted with these changes.

- **D2 (vendoring).** Vendor five files, not four: add `contracts.py`. Also copy the seed file itself, in binary.
- **D3 (oracles).** Execute only `ref2.py`, R3 `core.py` and `walks.py` (for `seed_weights` only). Guard-cut X needs a fresh test-side brute force, because R3's `X_brute_assign` always adds START and END.
- **D4 (log).** The "answers" link alone cannot say when corpus lines are learned, since they have no reply. Add a payload field `learn` with values `now`, `on_answer`, `never`.
- **D4 (sampler).** Sample in integers, not floats. With tau = a/b, G has exact integer weights (section 3.6). The walk takes an injected `Chooser`, so tests enumerate every branch of the real walk code and compare exact fractions.
- **D7 (seeds).** The random property checks in the registered run use seeds derived from the code-freeze hash, so they run on corpora never seen during development.
- **D10 (order).** Freeze in two stages. Stage 1 freezes spec, prereg, fixtures, manifests, vendored files, oracles and corpora before any package code exists. Stage 2 freezes package, checks and tests before the one registered run.

## 1. Folder and file tree

Folder: `c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/`
Local data (outside OneDrive): `C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119/`

```
megahal_parta_core_20261119/
  BUILD_SPEC.md              self-contained spec of the core; cites the proposal by sha256; stage-1 frozen
  PREREG.md                  checks C0-C10, pass rules, read-outs, VOID, failure protocol; stage-1 frozen
  FIXTURES.json              every literal expected value in section 4, with its source file and line
  freeze.py                  `freeze.py spec | code | check` (pattern: fresh_prose_1_20261116/fp.py)
  FROZEN_SPEC.json           stage-1 freeze {at, files:{name: sha256}}
  FROZEN_CODE.json           stage-2 freeze (parta/, scripts/, tests/)
  parta/
    __init__.py              version string only
    symbols.py               START, END, class names, format versions
    paths.py                 HERE, LOCAL_ROOT, run-dir creation (refuses an existing dir)
    rng.py                   Stream (sha256 counter mode), Chooser protocol, StreamChooser
    log.py                   LineLog over the vendored EventLog; ids, payload, learning schedule
    intake.py                segment, fold, surface pieces, lossless rebuild
    tables.py                Tab, ClassTables, Tables, learn_line, build_tables, canonical bytes
    estimator.py             P (PPM-C with floor), H bits per word
    walk.py                  G in integers, seed weights, seeded walk with length guard, exact_prob
    ledger.py                Row, ReplyRecord, footprint, whole-line flags, ledger_for_path, persist
    switches.py              SourceIndex, min_switches (domain check, open boundaries, runs)
    surface.py               restore (CASE/SEP, voice first, first-seen ties, fallback)
    turn.py                  one turn: append partner line, walk, restore, append reply, learn, record
    voice.py                 bpc, D, equal-size subsample, block permutation test
    corpus.py                hash-verified loaders: seed, pool sample, cues, voice-check sample
    checks.py                c0() ... c10(), all_checks(), readouts(); each returns {"pass", ...evidence}
    vendor/
      __init__.py
      VENDOR_MANIFEST.json   source path, sha256, bytes for each vendored file
      load.py                verify sha256, then load (alias trick for `alphabet`)
      mercy_v5_min/__init__.py   ours, one docstring line
      mercy_v5_min/events.py     verbatim
      mercy_v5_min/contracts.py  verbatim
      identity_prior/letter_prior.py   verbatim
      identity_prior/alphabet.py       verbatim
      megahal_port/segment.py          verbatim
  oracles/
    ORACLE_MANIFEST.json     source path, sha256, role (executed / evidence only)
    load.py                  verify sha256; import R3 core; exec ref2 with stdout captured
    ref2.py, ref2_output.txt
    v3check_rederive3/core.py, walks.py
    v3check_adversarial3/attack.py, attack_output.txt, attack3.py, attack3_output.txt   evidence only
  corpus/
    CORPUS_MANIFEST.json     pool sha, selection rule, sha256 and counts of each file below
    personality_default.txt  verbatim binary copy (CRLF kept)
    pool_sample_v1.jsonl     dialogues ranked 0-999: scale corpus
    pool_cues_v1.jsonl       dialogues ranked 1000-1199: cue lines, never learned
    pool_voicecheck_v1.jsonl dialogues ranked 1200-4799: blocks for C9
  scripts/
    vendor_copy.py           one-time binary copies plus manifests (run before stage-1 freeze)
    build_pool_sample.py     verifies the pool sha, writes the three sample files and manifest
    run_checks.py            registered run -> results/CHECKS_<utc>.json
    run_readouts.py          descriptive read-outs -> results/READOUTS_<utc>.json
    child_determinism.py     child process for C6
  tests/
    conftest.py              sys.path insert, autouse socket block
    brute.py                 test-side exhaustive X over exact symbol sequences; TapeChooser enumerator
    test_vendor.py test_corpus.py test_intake.py test_log.py test_tables.py test_estimator.py
    test_walk.py test_ledger.py test_switches.py test_surface.py test_voice.py
    test_checks.py           asserts the same booleans as checks.py (one implementation, two interfaces)
  results/                   timestamped only, never overwritten; dev/ holds development pytest output
  REVIEW_<date>.md           the independent adversarial review
  REPORT.md                  written after the registered run
```

## 2. BUILD SPEC: resolved issues

| id | Rule the core follows |
|---|---|
| R3 | X over a source set is defined only if every scored symbol (words, plus START/END when included) is held by a line of that set; coverage is checked before the greedy pass. Otherwise the result is `defined: false` with the missing symbols, never a count. An empty source set is undefined. |
| R4 | Only the first forward step (from START or from the seed) has one context symbol and is depth 1 by construction; it carries `first_fwd: true`. The first backward step has context `(f_1, v)` and is depth 2 whenever `c_2 > 0`. Footprint = depth-1 rows excluding the `first_fwd` row. |
| R8b | The walk records `cut_fwd` and `cut_bwd` separately. If `cut_fwd`, END is left off the scored sequence. If `cut_bwd`, START is left off and `active` starts as every `(l, p)` holding `y_1`. An undefined step is an internal error (`WalkInvariantError`), never a cut. |
| R8d | Restore the most frequent form; a tie goes to the form first seen in log order (line ordinal, then piece index). The first-seen position is stored with each count, so replay reproduces it. |
| R8g | The core inherits nothing from the port except `segment.py` verbatim: not D1, D4, D5, D7, nor symbol-level layers 1-2. The port's results are not evidence for it. D6 (empty model gives no text plus a status flag) is adopted explicitly. |
| N3 | Word pieces are runs of `str.isalnum()` characters (so `don't` gives `don`, `'`, `t`). Fold is `str.lower()`, applied once per piece. The interpreter's `unicodedata.unidata_version` is recorded. |
| N4 | Per-walk key = `sha256("parta-core-v1|run_seed|turn|walk_index")`; block i = `sha256(key ‖ i as 8 bytes big-endian)`. `below(T)` takes 128 bits per block and rejects values at or above `(2^128 // T) * T`. Draw order: seed word, forward words, backward words. Candidates are sorted by symbol code point. One draw is consumed at every choice point, including single-candidate ones. |
| N5 | `event_id = "E%08d" % ordinal`, the zero-based position in the file. Log order is file order. Opening a log whose ids do not match their positions is refused. |
| N6 | `kind = "line"`. `actor` = `operator` (seed), `partner` (partner:*), `system` (self). `observed_at = float(ordinal)`, a logical clock with no wall time. `provenance` = `{source, sha256, row}` for corpus lines, else `{}`. `authorization = None`. Class lives in `payload["class"]`. |
| N7 | Every line of the 349-line seed is class `seed`, session `seed:megahal_personality`, turn = line index. Pool sample: session `pool:<corpus>:<dialogue_id>`, turn = line index j. Odd j (the replier) is `seed`, even j is `partner:human`. This is a test convention and does not decide decision 4. |
| N8 | A wordless line is logged byte-exact and adds nothing: no counts, no CASE/SEP, not in N or df. A wordless partner line gives no seed and a START walk. An empty voice gives `status: "no_voice"`, text `""`, a reply event with empty text, and a record marked as a generation failure. |
| N9 | A line is learned at its own position if `learn == "now"` (corpus intake). If `learn == "on_answer"` it is learned at the position of the first later event whose `answers` equals its id. A trailing unanswered partner line is not learned. `self` and `partner:llm` lines are `never`. |
| N10 | Canonical bytes = `json.dumps(obj, sort_keys=True, separators=(",",":"), ensure_ascii=False, allow_nan=False)` in UTF-8. Counts are rows `[k, [ctx...], w, count, [[lid, pos], ...]]` sorted by `(k, ctx, w)`. src lists stay in append order, so replay also checks order. Tables contain no floats. |
| N11 | `maxlen` counts sampled words per direction. The seed, START and END are not counted. The cut test runs before each draw, so a direction that has drawn `maxlen` words is cut even if END would have come next. |
| N12 | H is taken over the symbols the walk drew: sequence = `[START unless cut_bwd] + words + [END unless cut_fwd]`. Each word and END is predicted from up to two preceding symbols actually present, and the sum is divided by the number of predicted symbols. `H.scope` is `full`, `cut_fwd`, `cut_bwd` or `cut_both`; read-outs never pool scopes. |
| N13 | Every check names its corpus, size and seed (section 4). Checks are added for the seed / no-seed / uniform-fallback rule, the `f_1 = END` rule and X undefined. |
| N14 | Surface coverage is checked at beta = 0 on both corpora (C7), and intake has a lossless round-trip check (C0). |
| N15 | bpc is over normalised characters (`alphabet.normalize`, 28 symbols, context up to 5). `chars` is the normalised length. |
| N16 | `seed_mode` is `input_word` (the rule of section 3.7) or `none` (every walk starts at START, forward only). Both are built and checked; every record carries the mode. No ruling on decision 6 is made or needed. |
| N17 | Voice vocabulary = words with `c_0 > 0` in the `seed` forward table, END excluded. With own-line learning out, voice = class `seed` only. V (for the floor) includes END. |

Two further gaps a builder hits, resolved the same way:

- **E1, seed weights.** `w_int(v) = floor(ln((N+1)/(df+1)) * 2^32 + 0.5)`. If all are 0, each weight is 1. This is the only place a float enters sampling.
- **E2, the null on standalone text.** The 349-line seed has no conversations. Its permutation block is the line, and results are flagged as such. Pool text uses the dialogue as the block.

Out of scope, listed in the build spec with the reason:

| id | Why out |
|---|---|
| R1, R5, R6, R7, R8a, R8c, R8f | Part B only (turn-pair seeds, relevance reading, blinding, exchange store, hash ties). |
| R2, N1, N2 | Need own-line learning and its cap. |
| R8e | Needs borrowing (beta > 0). |
| N18 | No issue; the uniform fallback covers it. |
| Section 6.1 "Mix" row; the 0.25 probability of the mixed example; X over seed + heard as a per-reply field; per-table footprint; borrowed share | Need beta > 0. The X values of the mixed example are in scope, because `min_switches` takes any source set. |
| Echo reasons from `repetition.py`; candidates and readings; K > 1 and "identical walks kept once" | Decision 6 or Part B. K is fixed at 1 (section 3.11). |

## 3. Modules

Sentinels are `"<START>"` and `"<END>"`. They contain non-alphanumeric characters, so no folded word can equal them.

### 3.1 `rng.py`
- `class Stream(run_seed: str, turn: int, walk: int)` with `.key_hex` and `.below(total: int) -> int`.
- `class Chooser(Protocol): choose(weights: Sequence[int], total: int) -> int`.
- `class StreamChooser(stream)`: inverse CDF over the given order.
- Pitfall: no `random` module anywhere in the package.

### 3.2 `log.py`
- `class LineLog(path)`
  - `append_line(text, cls, session, turn, *, learn, answers=None, status=None, provenance=None) -> Event`
  - `events() -> Iterator[Event]` (fresh disk read)
- `learning_schedule(events) -> list[str]`: learned line ids, in learning order.
- Payload: `{"text": str, "class": str, "learn": "now"|"on_answer"|"never", "answers": str|null, "status": "ok"|"no_voice"|null}`.
- Ported from: nothing; wraps vendored `events.py` 109-199.
- Pitfalls:
  - EventLog reads the whole file on open and has no tail recovery, so a run dir is never reused.
  - fsync on every append: logs go to `LOCAL_ROOT` only.
  - Reject `answers` that does not point to an earlier partner line.

### 3.3 `intake.py`
- `@dataclass(frozen=True) Intake(words: tuple[str,...], forms: tuple[str,...], seps: tuple[str,...])` with `len(seps) == len(words) + 1` (lead, inner, trail; `""` when absent).
- `intake(text) -> Intake`; `rebuild(forms, seps) -> str`; `fold(piece) -> str`.
- Ported from: vendored `segment.py` 16-33.
- Pitfalls:
  - `'İ'.lower()` contains U+0307, which is not alphanumeric. Folded symbols are never re-segmented.
  - A wordless line has `words == ()` and `seps == (text,)`.

### 3.4 `tables.py`
```
Tab:          c[k]:   dict[tuple[str,...], dict[str, int]]                   k = 0,1,2
              src[k]: dict[tuple[str,...], dict[str, list[tuple[str,int]]]]
              n[k]:   dict[tuple[str,...], int]
              count(k, ctx, w), total(k, ctx), distinct(k, ctx), successors(k, ctx)   all read by .get
ClassTables:  cls; fwd: Tab; bwd: Tab; lines: dict[lid, tuple[str,...]]  (learned lines with at least one word)
              case: dict[word, dict[form, [count, first_lid, first_piece]]]
              sep:  dict[(a, b), dict[sepstring, [count, first_lid, first_piece]]]   a or b may be START / END
Tables:       by_class {"seed", "partner:human"}; N: int; df: dict[str,int]; learned: list[lid];
              said: list[(lid, words)]   (class self lines, for the whole-line flag only; never counted)
```
- `learn_line(tables, lid, cls, text) -> None`
- `build_tables(events, exclude=frozenset()) -> Tables`
- `canonical_bytes(tables) -> bytes`; `tables_sha256(tables) -> str`; `from_canonical(b) -> Tables`
- `voice_vocab(tables) -> frozenset[str]`
- Ported from: R3 `core.py` Tab.add 21-30 and ClassTables 44-60; ref2 `Tab.learn` 19-28.
- Pitfalls:
  - Plain dicts only. ref2's `depth_src` (55-58) creates entries on read; C2 checks the table hash is unchanged after all reads.
  - Backward table reads `END, w_m..w_1, START` and stores original positions (`L - i`). Do not copy the `rederive_lens` convention.
  - The empty separator `""` at a boundary is stored as an entry, or boundary coverage fails.
  - `exclude` gives retraction for free; one test.

### 3.5 `estimator.py`
- `P(tab, w, ctx, exact=False) -> float | Fraction`: iterative; a level is skipped when its context is unseen; floor `1/(V+1)` with `V = len(c[0][()])`.
- `H(tab, words, has_start=True, has_end=True) -> dict` with `bits_per_word`, `terms`, `scope`.
- Ported from: ref2 `Tab.P` 36-42 and `bits_per_word` 75-77.
- Pitfall: P is never called by the walk.

### 3.6 `walk.py`
With tau = a/b, `d1 = c_1[(x1,)]`, `n1 = n_1(x1)`:
```
two-word context seen:  W(w) = b*n1*c_2(w) + a*q2*c_1(w)     T = n1*(b*n2 + a*q2)
otherwise:              W(w) = c_1(w)                        T = n1
x1 never a context:     None
```
- `G(tab, ctx, tau) -> tuple[list[tuple[str,int]], int] | None` (sorted candidates with W > 0, and T).
- `seed_candidates(partner_words, tables) -> list[tuple[str, int, int]]` (word, w_int, df), sorted.
- `walk(tables, partner_words, *, tau, seed_mode, maxlen, chooser) -> WalkResult`
- `exact_prob(tables, words, seed_word, tau) -> Fraction` (complete walks, summed over seed positions).
- `WalkResult(words, seed_word, seed_pos, seed_reason, cut_fwd, cut_bwd, rows, draws)`.
- `seed_reason` is one of `drawn`, `uniform_all_zero`, `no_voice_word`, `wordless_partner`, `mode_none`.
- Ported from: R3 `core.py` G 63-78, walk 133-204, sample 115-126, exact_prob 325-358; `walks.py` seed_weights 10-25.
- Pitfalls:
  - R3 lines 177-178 and 195-196 set `cut` on an undefined step; do not copy.
  - `f_1 = END` when the forward half is empty.
  - After a forward cut the backward half still runs.
  - ref2 line 366 and the adversarial sampler draw in dict order; do not copy.

### 3.7 `ledger.py`
Row:
```
{"i": index in START,y_1..y_n,END, "sym", "dir": "bwd"|"seed"|"fwd", "table": "voice", "depth": 0|1|2,
 "ctx": [...], "support": [[lid,pos],...], "p": [W,T], "draw": n, "first_fwd": bool}
```
Per-reply record (one canonical JSON line in `ledger.jsonl`):
```
{"format":"parta-reply-v1", "reply_id", "answers", "status":"ok"|"no_voice", "words", "text",
 "seed_mode", "seed":{"word","reason","candidates":[[w,w_int,df]],"N"},
 "tau":[a,b], "beta":[0,1], "K":1, "maxlen", "rng":{"run_seed","turn","walk","key_sha256","draws"},
 "cut":{"fwd","bwd"}, "rows":[...], "footprint", "depth1_total",
 "X":{"seed":{"defined","value","missing","open_start","open_end",
              "runs":[{"symbols","holders":[[lid,start_pos]],"classes"}]}},
 "whole_line":{"seed","self","heard"}, "H":{"bits_per_word","terms","scope"},
 "surface":{"fallbacks":[...]}, "tables_sha256", "events_before"}
```
- `build_record(tables, walk_result, cfg, ...) -> dict`
- `ledger_for_path(tables, words, seed_pos, cut_fwd=False, cut_bwd=False) -> list[Row]`
- `footprint(rows) -> int`; `whole_line_flags(tables, words) -> dict`; `append_record(path, record) -> None`
- Ported from: R3 `core.py` 159-165 and 186-187; ref2 `ledger_fwd` 120-130 and `ledger_seeded` 137-152.
- Pitfalls:
  - Every reference script counts the first step in the depth-1 figure.
  - The seed row's support is every voice position of the word (`src_0`), never narrowed.
  - Rows are stored in reply order, with `draw` giving the sampling order.

### 3.8 `switches.py`
- `class SourceIndex(lines: Mapping[lid, Sequence[str]], classes: Mapping[lid, str])`
- `min_switches(words, index, open_start=False, open_end=False) -> dict`
- Ported from: R3 `X_greedy` 228-248; ref2 `min_switches` 267-281; `attack3.py` `X_open` 10-21.
- Pitfalls:
  - ref2's greedy returns 2 for `i love zebra` where its DP returns None.
  - Holders are sorted before output (sets differ in order per process).
  - Own lines are never source lines.
  - Empty reply with both boundaries gives X = 1; with both open it is undefined.

### 3.9 `surface.py`
- `restore(tables, words, cut_fwd=False, cut_bwd=False) -> tuple[str, list[int]]` (text, fallback positions).
- Voice entry first; heard only if voice has none. Fallback is lower case, one space, nothing at a boundary.
- Ported from: R3 `walks.py` `surf` 236-251 (counts only; boundaries and restore are new).
- Pitfall: counts are not merged across classes.

### 3.10 `voice.py`
- `bpc(model, text) -> float | None`
- `train(lines, name) -> LetterPrior`
- `equalise(lines_a, lines_b, stream) -> tuple[list, list]`: whole lines in seeded order while the running total stays at or under the smaller set's total.
- `D(text, voice_model, heard_model) -> float | None`
- `block_statistic(blocks, labels, train_ids, test_ids, stream) -> float`
- `permutation_test(blocks, labels, train_ids, test_ids, B, stream) -> dict`
- Ported from: vendored `letter_prior.py` 30-116 and `alphabet.py` 21-32.
- Pitfalls:
  - Scoring text whose line ids are in the training set raises (rule 2).
  - D is None when the heard set is empty.
  - Every permutation repeats the whole procedure, including equalising.

### 3.11 `turn.py`, `corpus.py`, `checks.py`
- `RunConfig(run_seed, tau, seed_mode, maxlen=40)`.
- `take_turn(log, tables, partner_text, partner_cls, session, turn, cfg) -> dict`:
  1. Append the partner line.
  2. Walk on tables that do not yet hold it.
  3. Restore the surface text.
  4. Append the reply with `answers`.
  5. Learn the partner line if `partner:human`.
  6. Append the record.
- `load_seed() -> list[str]`; `load_pool_sample()`, `load_cues()`, `load_voicecheck()`. Each verifies sha256 over raw bytes, then decodes.
- Pool selection rule:
  - Rank dialogues by `sha256("parta-pool-sample-v1|corpus|dialogue_id")`.
  - Within a dialogue, sort rows by `turn_idx`.
  - Emit a row's context unless it equals the previous row's response, then emit the response.
  - 1,000 dialogues should give about 7,000-8,500 lines. My chained-only count was 7,074, which undercounts EmpatheticDialogues; the builder records the exact figure.
- `checks.py` follows `megahal/layers.py`: `_check(ok, **evidence)` and `all_checks() -> {"pass", "checks": {...}}`.

## 4. Checks

Common settings:
- **Corpora:** S = the 349-line seed; Q = `pool_sample_v1`.
- **Cues:** the first 1,000 lines of `pool_cues_v1`, passed to the walk without learning.
- **Tau grid:** 0, 1/2, 1. `maxlen` 40 unless stated.
- **Walk set W:** 2 corpora x 3 taus x 2 seed modes x 1,000 replies = 12,000 walks.
- **Seeds:** development uses `"dev-20261119"`. The registered run uses `"parta-core|" + sha256(FROZEN_CODE.json)`.

| check | Inputs | Pass rule | Backing | Port layer / 6.1 row |
|---|---|---|---|---|
| **C0 intake** | 12 cases of `megahal/layers.py` 23-36; 11 added (`İstanbul`, `Straße ß`, `don't`, `x_y`, NBSP, fullwidth, combining mark, `²³`, `\r\n\t`, `ǅ`, `""`); all 349 seed lines; every line of the three pool files | `rebuild == text` for all; pieces alternate and are non-empty; inner seps non-empty; fold idempotent; no word equals a sentinel. Expected 349/349. | port layer 0 | L0 analogue; N14 |
| **C1 estimator** | Tiny corpus; 300 random corpora x 20 queries; 200 contexts on each of S and Q (40 of each kind: seen pair, seen word with unseen pair, known words unseen together, unknown word, START-initial); both directions | Fixtures to 1e-6; sum = 1 exactly in Fractions on tiny; \|sum - 1\| <= 1e-9 (fsum, V types plus unknown bucket); package vs ref2 `Tab.P` <= 1e-12 | ref2, `ref2_output.txt` 1-13 | L1 analogue; "Estimator fixture", "Normalisation" |
| **C2 G support** | Every 1- and 2-word context of S and Q, both directions, each tau; 200 unseen pairs with seen x_1; 50 unseen x_1 | Sum of W equals T exactly; support is a subset of `c_1` successors; at tau 0 support equals `c_2` successors; unseen pair equals G_1; unseen x_1 gives None; `tables_sha256` unchanged after all reads; vs R3 `G` and ref2 `G` <= 1e-12 on tiny and 300 random corpora | R3 core, ref2 | "Generation support" |
| **C3 walk** | (a) sampler: every r in `range(T)` at 50 contexts. (b) exhaustive enumeration of the real walk by tape on the fixtures below and 100 random corpora (alphabet <= 5, <= 5 lines, length <= 4, maxlen 6). (c) walk set W. (d) seed-rule fixtures. | (a) each word is hit by exactly W values of r. (b) total mass = 1 exactly; fixtures exact; vs R3 `exact_prob` <= 1e-12. (c) 100% of adjacent pairs attested in voice `c_1`; at tau 0 every 3-symbol window without a missing boundary attested in voice `c_2`; every word in the voice vocabulary; seed in the partner line and in the reply; no backward rows in mode `none`; cut flags match counts; 0 invariant errors. (d) exact. | ref2, R3 core, `attack_output.txt` | L2 and L3 analogues; "Pair attestation", "Dial" |
| **C4 ledger** | Fixtures; walk set W | Fixtures exact; walk rows equal `ledger_for_path`; every support non-empty and each entry holds the word and its context in that line; seed support equals `src_0` of the word; depth 2 iff `c_2 > 0`; at tau 0 footprint = 0 and depth-1 total = 1 for every reply; rows = drawn symbols + seed; record round-trips; record recomputed from the stored key is byte-identical | ref2 `ledger_*`, R3 `walks.py` 96-122 | L5; "Ledger" (beta = 0) |
| **C5 switches** | Fixtures; 300 random corpora (alphabet 2-8, 1-8 lines of 1-6 words) x (20 walked replies at maxlen 6 + 20 arbitrary strings of length 0-6 over the vocabulary plus one unknown symbol); walk set W | Fixtures exact; package equals the test brute force (cap 20,000 assignments; at least 90% not skipped), R3 `X_brute_cuts` and ref2 DP on closed sequences; undefined exactly when a symbol is missing; for uncut replies X = 0 iff a whole source line; unattested 3-symbol windows <= 2X; runs concatenate to the scored sequence, number X + 1, every holder verified by direct search; on W, X is defined for every reply | ref2, R3 core, `attack_output.txt`, `attack3_output.txt` | L5; both "Source switches" rows |
| **C6 replay** | (a) S, Q, and a 225-turn session on S (200 `partner:human`, 20 `partner:llm`, 5 wordless). (b) 5 prefixes. (c) two child processes, 500 turns per tau on S. (d) rerun. | Live tables equal replay-from-disk bytes; prefix replays equal live checkpoints; a trailing unanswered line is not learned; `partner:llm` and wordless lines change no table; children report different `hash("a")` and identical sha256 of log, tables, ledger and texts; same seed identical, different seed differs; `build_tables(exclude={L})` leaves no entry for L | new | L6; "Replay" |
| **C7 surface** | Walk set W; fixtures | Every word has a voice CASE entry and every inner pair a voice SEP entry; drawn boundaries have SEP entries; fallbacks occur only at cut boundaries; `intake(restore(y)).words == y`; fixtures: `{HAL:3, Hal:1}` gives `HAL`; `{" ":5, ", ":1}` gives `" "`; a 1-1 tie gives the first seen; voice entry wins over a more frequent heard entry | spec lines 141-149 | L6 tie-breaking; "Surface" at beta = 0 |
| **C8 degenerate** | Empty corpus; one line; one-word line `yes`; two-word line; `a a a`; wordless partner (`""`, `...`); no voice word; loop corpus at maxlen 4; duplicate lines; a 5,000-word line; a `partner:llm` line | Empty voice gives `no_voice`, text `""`, H null, X undefined, a reply event, and the partner line learned afterwards; `yes` adds exactly the cells of spec 185-186 and walks to `yes` with P = 1, X = 0 in both modes; wordless and no-voice-word inputs give START walks; cut cases set flags, open X, H scope and boundary fallback | spec 182-186; port D6 | L8 |
| **C9 voice** | See below | See below | vendored `LetterPrior` | L4, L7 |
| **C10 isolation** | The whole run | `socket.socket.connect`, `connect_ex`, `socket.create_connection` and `socket.getaddrinfo` raise, with 0 attempts; AST scan of `parta/` finds only allow-listed stdlib imports; at the end every loaded module is a builtin, a stdlib file outside site-packages, or a file in this folder; interpreter path and version match | house rule | — |

### Fixtures (all in `FIXTURES.json`)

**Tiny corpus.** Voice: `i love my dog`, `i love my cat`, `my name is hal`, `i like green tea`.
- V = 12, n0 = 20, q0 = 12, floor = 0.0769230769.
- P(dog|-) = 0.060096; P(dog|my) = 0.196715; P(dog|love my) = 0.348357; P(name|love my) = 0.098357; P(zebra|love my) = 0.007212; sum at `love my` = 1.
- G at `love my`: tau 0 dog 1/2, cat 1/2; tau 1/2 dog 4/9, cat 4/9, name 1/9; tau 1 dog 5/12, cat 5/12, name 1/6.
- H: `i love my dog` 0.74; `i love my name is hal` 0.899; `my dog is green` 4.086 (to 5e-4, and to 1e-12 against ref2).
- From START, `i love my name is hal`: tau 0 gives 0; tau 1 gives 1/12 with steps 3/4, 2/3, 1, 1/6, 1, 1, 1.
- Seeded `i love my name is hal`: tau 0 gives 0 for every seed; tau 1 gives i 1/9, love 1/6, my 1/9, name, is and hal 1/3.
- Seeded `i love my dog`: tau 1 gives 5/18, 5/12, 5/18, 5/6; tau 0 gives 1/3, 1/2, 1/3, 1.

**Ledger rows** (word, depth, line ids).
- Forward `i love my name is hal`: i (1, [1,2,4]); love (2, [1,2]); my (2, [1,2]); name (1, [3]); is (2, [3]); hal (2, [3]); END (2, [3]). Depth-1 total 2, footprint 1.
- Forward `i love my dog`: depth-1 total 1, footprint 0.
- Seed `name`: START (2, bwd, [1,2]); i (2, bwd, [1,2]); love (1, bwd, [1,2]); my (2, bwd, [3]); name (0, seed, [3]); is (1, fwd, [3], first_fwd); hal (2, fwd, [3]); END (2, fwd, [3]). Footprint 1.
- Seed `my`: seed row [1,2,3]; love depth 1 bwd; name depth 1 fwd (first_fwd). Footprint 1.

**X on the tiny corpus.**
- `i love my name is hal` = 1 (left-to-right runs `START i love my` held by lines 1 and 2, then `name is hal END` held by 3).
- `i love my dog` = 0; `my name is hal` = 0.
- `i love my` = 1 scored closed, 0 with `open_end`.
- `i love zebra` undefined, missing `[zebra]`.
- Empty reply = 1.

**Overlapping pair** `a b c d e` / `x b c d y`.
- From START at tau 0 the four replies each have P = 1/4.
- X(`a b c d y`) = 1, runs `START a b c d` | `y END`.

**Mixed example** (voice `a b z`, heard `d b c`, reply `a b c`).
- X over seed only: undefined, missing `[c]`.
- X over seed + heard: 1, runs `START a b` (v1) | `c END` (h1).
- Seed `b` has voice positions `[(v1, 2)]`.
- The same line in two classes gives one run held by both.

**Guard cuts.**
- Line `a b c d e f g`, maxlen 4 from START: `a b c d`, P 1, cut_fwd, X = 0 (closed scoring would give 1).
- Seed `d`, maxlen 2: `b c d e f`, both cut, X = 0 (closed 2).
- Line `a b a`, tau 1, maxlen 4: `a b a` 9/16 with X 0; `a` 1/4 with X 1; cut `a b a b` 3/16 with X 1 (closed 2).

**Edge cases.**
- Lines `b x`, `y c`, `a b c d`: reply `b c` has P = 1/48 from START at tau 1 and X = 1.
- Line `a b a c`: reply `a c` has P = 1/4 from START at tau 1 and X = 1.
- Voice `a b c`, `x c e`; heard `a b c e`: reply `a b c e` has P = 1/8 from START at tau 1, X over seed = 1, `whole_line.seed` false, `whole_line.heard` true.

**Seed rule** (tiny corpus with its four cues learned as `partner:human`, N = 8).
- `do you like birds`: only candidate `like`, idf 0.587787; reply `i like green tea` with P = 1 at tau 0.
- `dogs`: no seed, reason `no_voice_word`, START walk.
- `my dog`: weights 0.810930 and 1.504077, so P(seed = dog) = 0.649707.
- Single line `a b`, input `a b`: all weights 0, uniform over a and b.
- Seed `dog`: forward half empty, backward context `(END, dog)`, depth 2.

### C9 in detail

Blocks are dialogues of `pool_voicecheck_v1`.

Statistic: T = mean D over held-out V blocks minus mean D over held-out H blocks, with models trained on the train blocks after equalising.

P-value: p = (1 + #{|T_perm| >= |T_obs|}) / (1 + B).

- **9a proper distribution.**
  - Sum over 28 symbols = 1 within 1e-9 and minimum p > 0 at 220 contexts on a model trained on S.
  - An empty model gives 1/28.
  - `"  Hello,  World!\n\t2nd "` has `chars == 17`.
- **9b identities.**
  - Identical models give D == 0.0 exactly.
  - Empty heard gives None.
  - Overlap of train and scored ids raises.
- **9c planted difference.**
  - 240 blocks; H-type blocks have a share f of their lines passed through a fixed 13-place letter rotation.
  - For f = 1, 1/2, 1/4: T > 0 and p <= 0.01 at B = 199, with T(1) > T(1/2) > T(1/4).
  - f = 1/10 is reported only.
- **9d same-corpus split.**
  - 240 unaltered blocks with random labels: two-sided p > 0.01 at B = 999.
  - A-priori false-fail rate 1%.
- **9e null calibration.**
  - 60 disjoint datasets of 60 blocks (40 train, 20 test, labels 30/30), B = 99 each.
  - Pass iff #(p <= 0.10) <= 12 and 18 <= #(p <= 0.50) <= 42.
  - A-priori false-fail rates about 0.7% and 0.1%.
- **9f equal sizes.**
  - In every fit the two training sets differ by at most 2% in normalised characters.
- **Descriptive only.**
  - Seed lines (blocks of one line, E2) against pool lines.
  - Mean D over 10 subsample seeds.

C9 is estimated at 20-25 minutes; the whole suite under 45 minutes.

### Read-outs (no pass rule)

On S and Q, per tau and seed mode, 1,000 replies each:
- whole-line replay rate (`whole_line.seed`);
- distribution of X;
- footprint;
- cut rate;
- reply length;
- H by scope;
- share of seeded walks by reason;
- share of whole seed lines that restore to their exact original text.

## 5. Prereg outline (`PREREG.md`)

1. **Header.** Scope sentence; Roy's go quoted verbatim with date; "this file, BUILD_SPEC.md, FIXTURES.json and the manifests are hashed into FROZEN_SPEC.json before any package code exists". A list of changes made between draft and freeze.
2. **Purpose.** An instrument check: does the code compute what BUILD_SPEC.md says. No hypothesis about reply quality.
3. **Inputs.** A table with the sha256 of each vendored file, oracle file, corpus file and the pool. Interpreter `C:/Users/roypo/miniconda3/envs/mercy311new/python.exe` (3.11.13), flags `-I -B -X utf8`.
4. **Declared rules.** A pointer to the resolved-issue table (section 2) and the out-of-scope list.
5. **Checks C0-C10.** Inputs, sizes, seeds and pass rules as in section 4. Stated explicitly: development runs use the development seed; the registered run uses the seed derived from the code-freeze hash and happens once.
6. **Read-outs.** Listed, with "no pass rule; numbers are taken only from the registered run".
7. **Failure protocol.**
   - Any FAIL: write a dated amendment naming the failing result, the cause and the files to change.
   - Then fix, write a new dated code freeze, and re-run the whole suite. The failing result is kept.
   - No criterion changes after results; a pass obtained by changing one is void.
   - Fixes may not add data or hand-written special cases.
8. **VOID conditions.**
   - a network attempt;
   - a loaded module outside stdlib and this folder;
   - any stage-1 or stage-2 hash mismatch at start or end of the run;
   - a different interpreter;
   - a result file overwritten;
   - a second registered run without an amendment;
   - a write outside this folder and the local data folder.
9. **Verdict words.**
   - Per check: `PASS` or `FAIL`.
   - Overall: `INSTRUMENT_CHECKS_PASS`, `INSTRUMENT_CHECKS_FAIL` or `VOID`.
   - C9d and C9e carry their stated false-fail rates.
10. **What it does and does not establish.**
    - Establishes: the implementation matches the build spec on the named inputs, is deterministic across processes, and rebuilds from its log.
    - Does not establish: reply quality; that X or the footprint track anything a reader would call recombination; any tau setting; anything about borrowing, own-line learning, Part B or live conversation; anything about the port; decisions 4 or 6.
11. **Amendments.** Empty at freeze.

Commands and file naming:
- **Freeze:** `<python> -I -B -X utf8 freeze.py spec`, later `freeze.py code`, and `freeze.py check` at the start and end of every run.
- **Format:** `{at, files: {name: sha256}}`; a second `freeze` of the same stage is refused.
- **Amendments:** `AMENDMENT_<YYYYMMDD>.md` plus `AMENDMENT_<YYYYMMDD>.json` (hash of the amendment and of each changed file, written before the re-run), with `FROZEN_CODE_<YYYYMMDD>.json` beside the kept original.
- **Errata:** `ERRATA_<YYYYMMDD>.md` beside the report.
- **Never edited:** the stage-1 files and the proposal.

## 6. Build order

| slice | Work | Tests / definition of done |
|---|---|---|
| 0a | Copy oracle scripts out of TEMP (binary) and write `ORACLE_MANIFEST.json`. Do this first. | Hashes equal the table in section 0 |
| 0b | Draft `BUILD_SPEC.md`, `PREREG.md`, `FIXTURES.json`, `freeze.py`, `scripts/vendor_copy.py`, `scripts/build_pool_sample.py` | Owner reads the drafts |
| 0c | After the go: run the two prep scripts, write the manifests, run `freeze.py spec` | `freeze.py check` passes; copies equal sources byte for byte |
| 1 | `symbols`, `paths`, `vendor/load`, `corpus`, `conftest` | Vendored hashes verified on load; seed gives 349 lines and 19,737 characters; socket block raises |
| 2 | `intake` | C0 |
| 3 | `log`, `tables` | Tiny-corpus counts; C6 (a), (b); canonical round trip |
| 4 | `estimator` | C1 |
| 5 | `rng`, `walk` | C2, C3 |
| 6 | `ledger`, `turn` | C4, C8 |
| 7 | `switches`, `tests/brute.py` | C5 |
| 8 | `surface` | C7 |
| 9 | `voice` | C9 |
| 10 | `checks`, `run_checks`, `child_determinism`, `run_readouts` | C6 (c), (d); C10; a full development run |
| 11 | Independent adversarial review of code against `BUILD_SPEC.md` by a fresh agent given only the spec and the code; `REVIEW_<date>.md`; fixes | Every finding answered in writing |
| 12 | `freeze.py code`; one registered run; `REPORT.md` | Results timestamped; hashes of local logs recorded |

Definition of done for every slice:
- its tests pass under the pinned interpreter and flags;
- pytest output is saved timestamped in `results/dev/`, failing runs included;
- no file is written outside the folder and the local data folder;
- the slice is small enough to read in one sitting (each module is under about 250 lines).

Steps needing the owner's go:
1. A go on the drafted spec and prereg before slice 0c. Quoted in the prereg, it covers the build and the single registered run.
2. Any amendment that changes a rule or a pass criterion. Bug-fix amendments follow the failure protocol and do not need a new go.
3. Anything beyond the core: beta, own-line learning, Part B, K > 1, any use of the output as a conversational line.

## 7. Risks and open questions for the owner

1. **The TEMP oracle scripts can vanish.** They are the only copies of the R3 and adversarial checkers. Copying them (slice 0a) is a file copy, not an experiment. May it be done as soon as the plan is approved, before the prereg go?
2. **Pool class convention.** For scale tests the replying speaker's lines are class `seed` and the other speaker's are `partner:human`. This touches decision 4 without deciding it. Is that acceptable as a test convention?
3. **Statistical checks among exact ones.** C9d and C9e can fail by chance about 1% and 0.8% of the time with correct code. The alternative is to make them read-outs, which would leave port layers 4 and 7 without a pass rule. I recommend keeping them as checks.
4. **Integer sampling.** Seed weights are rounded to 2^-32 and tau must be a rational. This changes no distribution beyond that resolution, but it is a form the proposal does not state. It is recorded in the build spec only, since the proposal is not edited.
5. **H for cut replies (N12) and the line as block for the standalone seed (E2)** are my rulings, not the proposal's. Either can be switched to "report null" without touching other modules.
6. **OneDrive drift of the code folder itself.** `freeze.py check` at the start and end of each run detects it but cannot prevent it. If drift occurs, the run is VOID and is repeated.

### Critical Files for Implementation
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/PROPOSAL_DETAILED_LOGIC_AND_FORMULAS_20261115.md
- C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/v3check_rederive3/core.py
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/proposal_ref/ref2.py
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/src/mercy_v5/events.py
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_searcher/fresh_prose_1_20261116/fp.py
