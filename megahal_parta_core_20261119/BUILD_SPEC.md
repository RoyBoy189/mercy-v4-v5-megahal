# BUILD_SPEC: Part A core

| | |
|---|---|
| Date | 2026-11-19 |
| Status | Stage-1 document. It is a draft until FROZEN_SPEC.json exists and frozen after that. |
| Restates | sections 1 to 3.11 and 6.1 of `megahal_study_20261115/PROPOSAL_DETAILED_LOGIC_AND_FORMULAS_20261115.md` (version 3) |
| sha256 of that file | `547e2251c85eb575ee957bfb582c8614edeab542fc937b78d2a15f28d24e7f32` (93,947 bytes; computed 2026-11-19) |
| Folder | `c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/` |

**Scope.** This file specifies the core of Part A: an append-only log, word intake with a
case and separator channel, source-tagged word counts, a scoring estimator, a generator (the
walk) with one dial, a per-word ledger, the source-switch measure X, surface restoration, an
offline scripted driver, and a bits-per-character voice measure. It is a count-based text
generator with full provenance, built as an attribution instrument. It contains no LLM. It
is not a chat system and makes no claim about reply quality.

**Precedence.** The proposal is not edited. For the core, this file wins wherever the two
differ. Every difference is listed in S22 and S23.

---

## S0 · How to read this file

- **S0.1** Rules are numbered clauses (`S7.3`). The prereg and any amendment cite them by number.
- **S0.2** Each clause ends with a source tag:
  - `[P §x]` restates section x of the proposal.
  - `[L id]` is the lead's ruling. The id is a row of the approved plan's resolved-issue table
    (R3, R4, R8b, R8d, R8g, N3 to N17, E1, E2), an item of the binding triage (T1 to T22), or
    one of the lead's rulings on the step-0b review findings (G1 to G13, given on 2026-11-19
    on the three reviews `design/REVIEW_0B_SPEC.md`, `design/REVIEW_0B_PREREG_FIXTURES.md` and
    `design/REVIEW_0B_SCRIPTS.md`. `PREREG.md` P12.3 states each ruling).
  - `[D n]` is the drafter's choice. It fills a gap that neither the proposal nor the lead
    settled. Each one is listed in S23.2. The lead confirmed them on 2026-11-19, before the
    stage-1 freeze. D 1 and D 2 are no longer drafter's choices: the lead ruled on them
    (S23.1).
- **S0.3** "Must" marks a rule the code is checked against. "Property" marks a consequence
  that a check may test. A property labelled *true by construction* cannot fail and is not
  evidence. `[L T14]`
- **S0.4** The checks C0 to C10, their inputs and their pass rules are in `PREREG.md`, not
  here. This file says what the code must compute.
- **S0.5** Numbers printed in S21 were recomputed on 2026-11-19 by a scratch script written
  from this text (path in S21.1). The scratch script is not part of the record. The record is
  `FIXTURES.json`, produced by `scripts/fixtures_build.py` from the executed oracles. `[L T10]`
- **S0.6** This file is a stage-1 file. After the stage-1 freeze it is never edited. A change
  goes in a dated amendment and needs Roy's go. `[L T6, T19]`

---

## S1 · Scope and what is out of scope

- **S1.1** In scope: the log (S3); intake and the surface channel (S4); the count tables (S5)
  and their canonical byte form (S6); the scoring estimator and bits per word (S7); the
  generation estimator (S8); seed words (S9); the walk (S10); the random stream (S11); the
  ledger (S12); minimum source switches (S13); surface restoration (S14); the per-reply
  record (S15); the scripted driver (S16); the voice measure (S17); degenerate cases (S18);
  corpus conventions (S19). `[L approved plan §3]`
- **S1.2** Fixed settings of the core: borrowing dial `beta = 0`; own-line learning off; one
  walk per turn (`K = 1`). `beta` and `K` are recorded in every reply record (S15.2).
  Own-line learning has no switch and no record field: no package function counts a `self`
  line (S5.1). None of the three can be changed through any package function.
  `[P §3.8, §3.11]`
- **S1.3** No LLM anywhere. No network. No `random` module in the package. Only the Python
  standard library and the vendored files of S20.3. `[L approved plan, house rule]`
- **S1.4** How the proposal's section 6.1 rows map to the core:

| 6.1 row | In the core | Clause |
|---|---|---|
| Estimator fixture | yes | S7, S21.2 |
| Normalisation | yes | S7.5 |
| Generation support | yes | S8.6 |
| Mix | **no** (needs `beta > 0`) | S1.5 |
| Pair attestation | the `beta = 0` part only | S10.11 |
| Dial | yes | S10.12 |
| Replay | yes | S3.11, S6 |
| Ledger | the `beta = 0` part only | S12.9 |
| Source switches, fixtures | yes, except the probability 0.25 of the mixed example (needs `beta = 1`). The X values of the mixed example are in scope. | S13, S21.7 |
| Source switches, properties | yes | S13.9 |
| Surface | **no** as written (the row is defined only at `beta > 0`). Replaced by the `beta = 0` property S14.7. | S14.7 |

- **S1.5** Out of scope. None of these is built as a feature, and no check covers them.

| Item | Reason |
|---|---|
| All of Part B: turn-pair table, relevance reading, exchange store, stored replies on the menu, the bake-off (review items R1, R5, R6, R7, R8a, R8c, R8f) | Roy's scope decision of 2026-11-19: core only. `[L T12]` |
| Borrowing (`beta > 0`): the three-case mix, heard tables used by the walk, the `borrowed` mark, borrowed share, heard spans (R8e) | Borrowing is out of the core. `[L T12]` |
| The `beta > 0` parts of the 6.1 rows Pair attestation, Ledger, Surface and Mix | Need borrowing. `[L T12]` |
| The probability 0.25 of the mixed example; X over seed and heard lines as a per-reply field; the footprint given per table | Need borrowing. `min_switches` itself accepts any source set (S13.2). |
| Own-line learning and its capped count `c_V = c_seed + min(c_self, 1 + c_seed)`; the source rule for a capped cell (R2); X and surface tables with own lines learned (N1, N2) | Own-line learning is out of the core. `[L T12]` |
| The voice difference D for generated replies | A reply is made of voice word pairs, so D is positive by construction. The proposal offers two remedies. One rebuilds the voice model without the reply's supporting lines; that is not built. The other reports the borrowed share, which needs borrowing. `[L T7]` |
| More than one walk per turn (`K > 1`); "identical walks kept once" | Part A alone makes one walk. `K > 1` needs Part B's reading to choose among walks. `[L T12]` |
| Echo reasons from `repetition.py`; candidates with their readings; `R` | Proposal decision 6 and Part B. `[L T12]` |
| Any chat entry point; any use of a reply as a conversational line | The driver is offline and scripted (S16). `[L T16]` |
| Retracting a source line from the tables; giving a class a different weight | Not core functions. Removing a line is a test helper only (S16.9). `[L T16]` |
| A live partner whose class the operator states at session start | The scripted driver takes the class of each pre-written line instead (S16.2). |
| A seed dialogue that names no speaker as the system | The log allows it (the caller sets each line's class). No check uses it. |
| Proposal decisions 4 and 6 | Not decided here. S19.4 and S9.8 are conventions that avoid deciding them. (On decision 3 the core follows the proposal's stated rule: `partner:llm` lines are counted in no table, S5.1.) |
| The port's deviations D1, D4, D5, D7 and its symbol-level layers 1 and 2 | Not inherited (S22, R8g). |
| N18 (seed weights when N is tiny) | No issue: the uniform rule S9.5 covers it. |

---

## S2 · Terms and symbols

| Term | Meaning |
|---|---|
| line | One utterance. Its text is stored exactly as given. |
| piece | A maximal run of characters that are all alphanumeric (`str.isalnum()` is true) or all not. A **word piece** is an alphanumeric run. A **separator** is the other kind. |
| form | A word piece as written, case kept. |
| fold | `str.lower()` applied once to a word piece. |
| word | A folded word piece. Words are the model's symbols. |
| `START`, `END` | Boundary symbols. Their exact strings are `"<START>"` and `"<END>"`. |
| symbol | A word, `START` or `END`. |
| class | Who produced a line: `seed`, `self`, `partner:human` or `partner:llm`. |
| voice | The tables of class `seed`. (Own-line learning is off, so no `self` line is counted.) |
| heard | The tables of class `partner:human`. |
| line id (`lid`) | The log's event id of a line (S3.5). |
| position | The index of a symbol in a line's sequence `START, w_1 … w_m, END`: `START` is 0, `w_j` is `j`, `END` is `m+1`. |
| context | The 0, 1 or 2 symbols just before a predicted symbol, in the reading order of the table. |
| `c_k(x, w)` | Count of symbol `w` after the `k`-symbol context `x` (k = 0, 1, 2). |
| `n_k(x)` | Total count after `x`: the sum of `c_k(x, w)` over `w`. |
| `q_k(x)` | Number of distinct symbols seen after `x`. |
| `src_k(x, w)` | The list of `(lid, position)` entries that produced `c_k(x, w)`. |
| `V` | Number of distinct symbols a table has predicted. In a forward table: the word types plus `END`. |
| `N`, `df(v)` | Number of learned lines of classes `seed` and `partner:human` that have at least one word; how many of them contain word `v`. |
| `tau` | The recombination dial, a fraction `a/b` in lowest terms. |
| `maxlen` | Length guard: the most words a walk may sample in one direction. Default 40. |
| seed word | The word a seeded walk grows from. Not to be confused with class `seed`. |
| walk | One run of the generator. It produces a reply. |
| reply | The word sequence `y_1 … y_n` a walk produced. |
| cut | A direction of a walk is cut when it stopped at the length guard and not at its boundary symbol. |
| scored sequence `z` | `START` (left off if the backward end was cut), then `y_1 … y_n`, then `END` (left off if the forward end was cut). See S10.9. |
| depth | 0 for the seed word; 2 for a sampled symbol whose two-symbol context had counted it; otherwise 1. |
| support | The `(lid, position)` entries behind one sampled symbol. |
| footprint | Number of symbols sampled at depth 1, not counting the first forward step. |
| run | A stretch of the scored sequence that is a contiguous stretch of one source line. |
| source set | The lines X is measured against. |
| X | Minimum source switches: the fewest runs that cover the scored sequence, minus 1. |
| ledger | The per-word rows of a reply. |
| record | The per-reply JSON object that holds the ledger and everything else about a reply (S15). |
| canonical bytes | The one byte form of the tables (S6). |
| replay | Rebuilding the tables from the log alone (S3.11). |
| bpc | Bits per normalised character under a letter model (S17). |
| block | One whole conversation, used as the unit of the permutation test (S17.9). |
| cue | A pre-written partner line fed to a walk. |
| pinned interpreter | `C:/Users/roypo/miniconda3/envs/mercy311new/python.exe` (3.11.13), run with `-I -B -X utf8`. |
| local data folder | `C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119/` (outside OneDrive). |

---

## S3 · The log

- **S3.1** A log is one append-only file. It is the only truth: a set of tables is always
  rebuilt from exactly one log. It is stored with the vendored `EventLog` (S20.3): UTF-8, one
  compact JSON object per line, sorted keys, LF line ends, flushed and synced on every append.
  `[P §3.1]`
- **S3.2** Each record has exactly the ten fields of the vendored `Event`: `[L N6, G3]`

| Field | Value in the core |
|---|---|
| `schema_version` | `1` |
| `event_id` | `"E%08d" % ordinal`, where `ordinal` is the zero-based position of the record in the file (S3.5) |
| `kind` | `"line"` |
| `session` | a non-empty string chosen by the caller (S16, S19) |
| `turn` | a non-negative integer chosen by the caller |
| `actor` | `"operator"` for class `seed`; `"partner"` for `partner:human` and `partner:llm`; `"system"` for `self`. *`"system"` for a `self` line is the lead's ruling (G3). The vendored `Actor` enum also has `"mercy"` and `"reader"`; the core never writes them.* |
| `observed_at` | `float(ordinal)`. A logical clock. No wall time is stored anywhere. |
| `payload` | exactly the five keys of S3.3 |
| `provenance` | `{"source", "sha256", "row"}` for a corpus line (S19.2, S19.5); `{}` otherwise |
| `authorization` | `null` |

- **S3.3** Payload keys:

| Key | Type | Meaning |
|---|---|---|
| `text` | string | the line, exact |
| `class` | string | one of `seed`, `self`, `partner:human`, `partner:llm` |
| `learn` | string | `now`, `on_answer` or `never` (S3.6) |
| `answers` | string or null | on a `self` line: the event id of the partner line it answers. `null` on every other line. |
| `status` | string or null | on a `self` line: `ok` or `no_voice` (S10.2). `null` on every other line. |

- **S3.4** The caller sets the class of every line it appends. The class field is new: the
  vendored log code does not have it, so it lives in the payload. `[P §3.1; L N6]`
- **S3.5** **Line id.** The line id of a line is its `event_id`. It is the line's position in
  the log file. Log order means file order. At most 10^8 events fit in one log; an append
  beyond that must raise. *This is the lead's ruling; the proposal says only "the log's event
  id".* `[L N5]`
- **S3.6** **The `learn` field** says when a line enters the tables: `[L N9]`
  - `now`: at its own position. Used for corpus intake.
  - `on_answer`: at the position of the `self` line that answers it. Used for a
    `partner:human` line given to the driver. This is the proposal's "step 5 after step 4":
    the system can never speak from the line it was just given.
  - `never`: the line is logged and enters no table.

  *The field is the lead's ruling. The proposal has no such field; without it a replay would
  have to guess which trailing partner line is unlearned.*
- **S3.7** Allowed combinations. An append with any other combination must raise.

| class | `learn` | `answers` | `status` |
|---|---|---|---|
| `seed` | `now` | null | null |
| `partner:human` | `now` or `on_answer` | null | null |
| `partner:llm` | `never` | null | null |
| `self` | `never` | required | `ok` or `no_voice` |

- **S3.8** `answers` must name an earlier event of class `partner:human` or `partner:llm`
  that no earlier `self` line has answered. Otherwise the append must raise. `[D 12]`
- **S3.9** **The learning schedule.** Read the events in file order. Keep a map `pending`
  from line id to (class, text), empty at the start. For the event at position `i`:
  1. If `learn` is `now`: learn the line (S5.9).
  2. If `learn` is `on_answer`: put it in `pending`. Nothing is learned yet.
  3. If the class is `self`:
     a. Take the words of its text by intake (S4). If there is at least one word, append
        `(lid, words)` to the list `said` (S5.8).
     b. Let `t` be the line named by `answers`. If `t` is in `pending`, remove it and learn
        it now (S5.9).
  4. Otherwise nothing happens.

  A partner line that is never answered stays in `pending` and is never learned. `pending` is
  not part of the tables. `[L N9; D 7]`
- **S3.10** There is exactly one implementation of S3.9 (`Replayer.apply`, S20.2). The driver
  and replay both call it. No other code path may change a table. `[D 7]`
- **S3.11** **Replay** means: open the log file from disk afresh, apply S3.9 to its events
  from an empty state, and take the tables that result. Must: the canonical bytes (S6) of the
  replayed tables equal the canonical bytes of the live tables, for the whole log and for any
  prefix of it. `[P §3.1, §6.1 Replay; L N10]`
- **S3.12** Opening an existing log must refuse (raise) if any record's `event_id` is not
  `"E%08d"` of its position, if `kind` is not `"line"`, if the payload keys are not exactly
  the five of S3.3, or if S3.7 or S3.8 is broken. `[L N5]`
- **S3.13** A line with no word is logged with its exact text and changes no table (S5.9
  step 1). `[P §3.3; L N8]`
- **S3.14** Logs are written only under the local data folder. A run folder is never reused:
  creating a run folder that already exists must raise. The vendored log reads the whole file
  on open and cannot recover a torn last line. `[L approved plan §1, §4]`
- **S3.15** Text that cannot be encoded as UTF-8 (a lone surrogate) must be refused at
  append. `[D 18]`

---

## S4 · Intake and the surface channel

- **S4.1** Split the text into pieces with the vendored `segment()`. Pieces alternate between
  word pieces and separators. Joined in order they give back the text exactly. So `don't`
  gives the word pieces `don` and `t` with the separator `'`. `[P §3.2; L N3]`
- **S4.2** Fold each word piece once with `str.lower()`. The folded pieces are the words.
  `[L N3]`
- **S4.3** Intake returns three tuples for a line with `m` words:
  - `words`: the `m` words;
  - `forms`: the `m` word pieces as written;
  - `seps`: `m + 1` strings. `seps[0]` is the separator before the first word, `seps[j]` the
    separator between word `j` and word `j+1`, `seps[m]` the separator after the last word.
    A missing separator at either end is `""`. An inner separator is never empty.
- **S4.4** `rebuild(forms, seps)` is `seps[0] + forms[0] + seps[1] + … + forms[m-1] + seps[m]`.
  Property: `rebuild(intake(text)) == text` for every string. `[L N14]`
- **S4.5** A line with no word has `words == ()`, `forms == ()` and `seps == (text,)`. For the
  empty string `seps == ("",)`. `[L N8]`
- **S4.6** A word is never segmented or folded again. On the pinned interpreter (Unicode
  14.0.0) the letter U+0130 folds to `i` followed by U+0307, and U+0307 is not alphanumeric.
  So the word for `İstanbul` holds a character that `segment()` would split on. The word is
  kept whole as a symbol. `[L N3, T14]`
- **S4.7** **CASE.** For each class, `CASE[word]` maps each form of that word to an entry
  `[count, first_lid, first_index]`. `first_index` is the word's index in its line (1 to m).
  `[P §3.2; L R8d]`
- **S4.8** **SEP.** For each class, `SEP[(a, b)]` maps each separator string seen between the
  adjacent symbols `a` and `b` to an entry `[count, first_lid, first_slot]`. For a line with
  words `w_1 … w_m` the pairs are `(START, w_1)` with `seps[0]`, `(w_j, w_{j+1})` with
  `seps[j]`, and `(w_m, END)` with `seps[m]`. `first_slot` is that index `j` (0 to m). The
  empty separator `""` at a boundary is stored as an entry like any other. `[P §3.2]`
- **S4.9** `first_lid, first_index` (or `first_slot`) is the smallest `(lid, index)` over all
  occurrences of that form or separator in that class, compared as a pair (line id first).
  This is "first seen in log order", and it does not depend on the order in which lines were
  learned. `[L R8d; D 6]`
- **S4.10** CASE and SEP are kept per class and are never merged across classes. Only classes
  `seed` and `partner:human` have them. `[P §3.2]`
- **S4.11** Properties that are *true by construction* (kept as asserts, not counted as
  evidence): fold is idempotent; no word equals `"<START>"` or `"<END>"`, because a word piece
  has only alphanumeric characters and `<` is not one. `[L T14]`

---

## S5 · The count tables

- **S5.1** Tables exist for two classes: `seed` and `partner:human`. Lines of class `self` and
  `partner:llm` are counted in no table. `[P §3.8]`
- **S5.2** For a learned line with words `w_1 … w_m` (m ≥ 1) form the sequence
  `s = START, w_1, …, w_m, END` at positions `0 … m+1`. `[P §3.3]`
- **S5.3** **Forward table.** For every position `i = 1 … m+1` and every `k` in 0, 1, 2 with
  `k ≤ i`:

  ```
  c_k[(s_{i-k}, …, s_{i-1}), s_i]   += 1
  src_k[(s_{i-k}, …, s_{i-1}), s_i]  append (lid, i)
  ```

  `START` is context only. `END` is predicted. `[P §3.3]`
- **S5.4** **Backward table.** Read `s` right to left: `s' = END, w_m, …, w_1, START`, so
  `s'_j = s_{m+1-j}`. For every `j = 1 … m+1` and every `k` in 0, 1, 2 with `k ≤ j`:

  ```
  c_k[(s'_{j-k}, …, s'_{j-1}), s'_j]   += 1
  src_k[(s'_{j-k}, …, s'_{j-1}), s'_j]  append (lid, m+1-j)
  ```

  `END` is context only. `START` is predicted. **Positions convention:** the stored position
  is the position of the predicted symbol in the original sequence `s` (`START` is 0, `w_j`
  is `j`), not its position in `s'`. The context tuple is in the reading order of `s'`: to
  predict the word before `v` when `v` is followed by `f`, the context is `(f, v)`. `[P §3.3]`
- **S5.5** `n_k(x)` is the sum of `c_k(x, ·)`. `q_k(x)` is the number of distinct symbols
  with `c_k(x, ·) > 0`. A context `x` is **seen** at length `k` when `n_k(x) > 0`. `V` of a
  table is `q_0(())`: 0 for an empty table. `[P §2]`
- **S5.6** `lines[lid]` holds the word tuple of each learned line of the class that has at
  least one word.
- **S5.7** `N` counts the learned lines of classes `seed` and `partner:human` with at least
  one word. `df[v]` counts how many of them contain `v` at least once. `[P §2; L N8]`
- **S5.8** `learned` is the list of line ids counted in `N`, in the order they were learned.
  Must: `N == len(learned)`. `said` is the list of `(lid, words)` of `self` lines with at
  least one word, in log order. `said` is used only for the whole-line flag (S12.8). It is
  never counted. `[D 10]`
- **S5.9** **Learning a line** `(lid, class, text)`, class `seed` or `partner:human`, in this
  order:
  1. Run intake (S4). If there is no word, stop: nothing changes.
  2. Add the forward counts and sources (S5.3) to the class's forward table.
  3. Add the backward counts and sources (S5.4) to the class's backward table.
  4. Set `lines[lid]`.
  5. Update CASE (S4.7) and SEP (S4.8) of the class.
  6. Add 1 to `N`; add 1 to `df[v]` for each distinct word `v`; append `lid` to `learned`.
- **S5.10** There is no short-line rule. A one-word line `yes` adds exactly these cells, each
  with count 1: forward `c_0[(), yes]`, `c_0[(), END]`, `c_1[(START), yes]`, `c_1[(yes), END]`,
  `c_2[(START, yes), END]`; backward `c_0[(), yes]`, `c_0[(), START]`, `c_1[(END), yes]`,
  `c_1[(yes), START]`, `c_2[(END, yes), START]`. `[P §3.3]`
- **S5.11** Data shapes. All containers are plain `dict`, `list` and `tuple`. No
  `defaultdict`.

  ```
  Tab          c[k]:   dict[tuple[str, ...], dict[str, int]]                     k = 0, 1, 2
               src[k]: dict[tuple[str, ...], dict[str, list[tuple[str, int]]]]
               n[k]:   dict[tuple[str, ...], int]
  ClassTables  cls: str;  fwd: Tab;  bwd: Tab
               lines: dict[lid, tuple[str, ...]]
               case:  dict[word, dict[form, [count, first_lid, first_index]]]
               sep:   dict[(a, b), dict[separator, [count, first_lid, first_slot]]]
  Tables       by_class: {"seed": ClassTables, "partner:human": ClassTables}   (both always present)
               N: int;  df: dict[str, int];  learned: list[lid]
               said: list[tuple[lid, tuple[str, ...]]]
  ```

  These are all the attributes. Each class declares them with `__slots__` so that a test can
  list them (S6.6). `[L T17]`
- **S5.12** Must: reading a table never changes it. Every read uses `.get` or a membership
  test. The reference script `ref2.py` creates entries on read; that must not be copied.
  `[L approved plan §4]`
- **S5.13** `src` lists are in the order the lines were learned, and within a line in the
  order of S5.3 and S5.4. Must: `c_k(x, w) == len(src_k(x, w))` in every cell. Learning
  order can differ from log order: a line with `learn` `on_answer` is learned when its
  answer is applied, and a later line with `learn` `now` may have been learned before that
  (S3.9). So a `src` list is not always in line-id order, and it must not be sorted.
- **S5.14** **Voice vocabulary:** the words `w` with `c_0((), w) > 0` in the forward table of
  class `seed`. `END` is not in it. `V` (for the floor of S7.1) does count `END`. `[L N17]`
- **S5.15** The tables hold no floating-point number. `[L N10]`

---

## S6 · Canonical byte form of the tables

- **S6.1** The canonical bytes of a `Tables` object are

  ```
  json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
             allow_nan=False).encode("utf-8")
  ```

  with no trailing newline, where `obj` is the object of S6.2. `[L N10]`
- **S6.2** `obj` has exactly these ten keys. Every list of rows is sorted by the stated key
  with Python's built-in ordering (strings by code point, integers by value, lists element by
  element). `[L T17]`

| Key | Row layout | Sorted by |
|---|---|---|
| `"format"` | the string `"parta-tables-v1"` | |
| `"N"` | integer | |
| `"learned"` | `[index, lid]`; `index` counts from 0 in learning order | `index` |
| `"df"` | `[word, count]` | `word` |
| `"said"` | `[lid, [word, …]]` | `lid` |
| `"lines"` | `[cls, lid, [word, …]]` | `(cls, lid)` |
| `"cells"` | `[cls, dir, k, [ctx, …], w, count, [[lid, pos], …]]` | `(cls, dir, k, ctx, w)` |
| `"totals"` | `[cls, dir, k, [ctx, …], n, q]` | `(cls, dir, k, ctx)` |
| `"case"` | `[cls, word, form, count, first_lid, first_index]` | `(cls, word, form)` |
| `"sep"` | `[cls, a, b, separator, count, first_lid, first_slot]` | `(cls, a, b, separator)` |

- **S6.3** `dir` is `"fwd"` or `"bwd"`. `cls` is `"seed"` or `"partner:human"`. In a `cells`
  row the last element is the `src` list in its stored order (S5.13); it is not sorted, so
  replay also checks the order. One `cells` row exists for every `(cls, dir, k, ctx, w)` with
  a count above 0. One `totals` row exists for every seen context. A class with no learned
  line gives no row.
- **S6.4** Coverage of attributes:

| Attribute | Covered by |
|---|---|
| `Tables.N`, `.learned`, `.df`, `.said` | the keys of the same name |
| `Tables.by_class` | the five per-class row lists; the dictionary key is each row's first element |
| `ClassTables.cls` | the first element of each of its rows |
| `ClassTables.lines`, `.case`, `.sep` | `"lines"`, `"case"`, `"sep"` |
| `ClassTables.fwd`, `.bwd` | the `dir` element of `"cells"` and `"totals"` |
| `Tab.c` | element 5 of a `cells` row |
| `Tab.src` | element 6 of a `cells` row |
| `Tab.n` | element 4 of a `totals` row (element 5, `q`, is the number of cells of that context) |

- **S6.5** `tables_sha256` is the sha256 hex digest of the canonical bytes.
  `from_canonical(bytes)` rebuilds a `Tables` object. Must:
  `canonical_bytes(from_canonical(b)) == b`, and `from_canonical` refuses another `format`.
- **S6.6** Must: a test lists every attribute of `Tables`, `ClassTables` and `Tab` from
  `__slots__` and asserts that the set equals the left column of S6.4. Adding an attribute
  without covering it fails that test. `[L T17]`
- **S6.7** "Byte-identical tables" means equal canonical bytes. `[L N10]`
- **S6.8** A worked instance is in S21.9.

---

## S7 · The scoring estimator and bits per word

- **S7.1** The scoring estimator is blended PPM-C with a uniform floor. For a table `tab`, a
  symbol `w` and a context `ctx` (most recent symbol last):

  ```
  p = 1 / (V + 1)                                  V of S5.5; the +1 is one bucket for any unseen symbol
  for k = 0, 1, 2 with k <= len(ctx):
      x = the last k symbols of ctx
      if x is seen at length k:
          p = (c_k(x, w) + q_k(x) * p) / (n_k(x) + q_k(x))
  P(w | ctx) = p
  ```

  A level whose context is not seen is skipped. Only the last two symbols of `ctx` are used.
  `[P §3.4]`
- **S7.2** Two forms. The exact form uses `fractions.Fraction`. The float form uses Python
  floats with the operations in exactly the order written in S7.1, starting from
  `1.0 / (V + 1)`.
- **S7.3** This estimator scores text. Must: the walk never calls it. `[P §3.4]`
- **S7.4** At any one context, every symbol the table has never predicted gets the same
  value: the floor `1/(V+1)` multiplied by `q_k(x) / (n_k(x) + q_k(x))` at each seen level.
  That value is the unknown bucket of that context. It is not the same at different contexts
  (S21 corpus: 3/104 at the empty context, 3/208 after `my`, 3/416 after `love my`).
- **S7.5** Property: for any context, the sum of `P(w | ctx)` over the `V` predicted symbols
  plus one unknown-bucket value is exactly 1 in the exact form. `[P §3.4, §6.1 Normalisation]`
- **S7.6** **Bits per word H.** H is taken under the forward table of the voice, over the
  scored sequence `z` (S10.9):
  - The predicted symbols are every word of the reply, and `END` if it is in `z`. `START` is
    never predicted.
  - Each predicted symbol is scored with `P` given the one or two symbols just before it in
    `z`, or the empty context if none is before it.
  - `bits` starts at `0.0`. For each predicted symbol, left to right, `bits += -math.log2(p)`,
    where `p` is the float form of `P` (S7.2). The exact form is never used for H. `terms` is
    the number of predicted symbols. `bits_per_word = bits / terms`.

  For a reply that reached both ends this is the proposal's formula: `y_1` is scored given
  `(START)` and `terms = n + 1`. `[P §3.4]`
- **S7.7** **Cut replies.** *This is the lead's ruling; the proposal's formula assumes both
  ends.* If the forward end was cut, `END` is not in `z`, is not predicted and is not counted
  in `terms`. If the backward end was cut, `START` is not in `z`; `y_1` is then predicted from
  the empty context (`P_0`), `y_2` from `(y_1)`, and both are counted in `terms`. `[L N12, T13]`
- **S7.8** `scope` records which case applied: `full`, `cut_fwd`, `cut_bwd` or `cut_both`.
  Read-outs must never pool values of different scopes. `[L N12]`
- **S7.9** H is `null` only for a reply with status `no_voice` (S10.2). Every other reply has
  at least one predicted symbol. A direct call of `H` with no word and both ends cut has no
  predicted symbol and must raise `ValueError`.

---

## S8 · The generation estimator, in exact integers

- **S8.1** The walk uses a second estimator `G` that never looks below one symbol of context.
  With `x_1` the symbol just before `w` and `x_2` the one before that: `[P §3.6]`

  ```
  G_1(w | x_1)      = c_1(x_1, w) / n_1(x_1)
  G_2(w | x_2 x_1)  = (c_2(x_2 x_1, w) + tau * q_2 * G_1(w | x_1)) / (n_2 + tau * q_2)   if (x_2, x_1) is seen
                    = G_1(w | x_1)                                                        otherwise
  ```

- **S8.2** **The dial is a fraction.** `tau` is given as a pair of integers `(a, b)` and means
  `a/b`. It must have `0 ≤ a ≤ b` and `b ≥ 1`, and it must be in lowest terms: `a` and `b`
  share no factor above 1. So `0` is `0/1` and `1` is `1/1`. It is recorded as `[a, b]`.
  Anything else is refused: the call must raise `ValueError` (S18.16). That covers a value
  above 1 (`3/2`), a negative value, `b = 0`, a float, and a fraction not in lowest terms
  (`2/4`, `0/2`). The package never reduces a dial for the caller. *Exact-integer sampling,
  the limits `0 ≤ a ≤ b` and the refusal of an unreduced fraction are the lead's rulings; the
  proposal writes `tau` as a real number and states no range for it.* Lowest terms matter
  because the sampler's draw depends on the total weight (S11.5): at the context of S21.4,
  `1/2` gives `T = 18` and `2/4` would give `T = 36`. `[L N4, G3]`
- **S8.3** **Integer form.** `G(tab, ctx, tau)` takes a context of one or two symbols. Let
  `x_1` be its last symbol, `n1 = n_1((x_1))`.
  - If `(x_1)` is not seen at length 1: the result is undefined (`None`).
  - If `ctx` has two symbols and is seen at length 2, with `n2 = n_2(ctx)` and
    `q2 = q_2(ctx)`: for each `w` with `c_1((x_1), w) > 0`,

    ```
    W(w) = b * n1 * c_2(ctx, w)  +  a * q2 * c_1((x_1), w)
    T    = n1 * (b * n2 + a * q2)
    ```

  - Otherwise: `W(w) = c_1((x_1), w)` and `T = n1`.

  The probability of `w` is `W(w) / T`. `W` and `T` are used as written. They are not divided
  by a common factor. `[L N4]`
- **S8.4** The result is the list of candidates `(w, W(w))` with `W(w) > 0`, sorted by `w`
  with Python's string order, together with `T`.
- **S8.5** Property: the candidate weights sum to `T` exactly.
- **S8.6** Property: `W(w) > 0` only if `c_1((x_1), w) > 0`. So a symbol can be drawn only if
  it has followed the previous symbol somewhere in the table. At `a = 0` and a seen
  two-symbol context, `W(w) > 0` exactly when `c_2(ctx, w) > 0`. `[P §3.6, §6.1 Generation support]`
- **S8.7** `G` is the same function on a forward table and on a backward table. On a backward
  table the context is in backward reading order (S5.4).

---

## S9 · Seed words

- **S9.1** **Candidates.** The seed candidates of a partner line are the distinct words of
  that line (by intake, S4) that are in the voice vocabulary (S5.14), sorted with Python's
  string order. `[P §3.6 step 1, §3.7]`
- **S9.2** The weight the proposal gives a candidate `v` is `idf(v) = ln((N + 1) / (df(v) + 1))`,
  with `N` and `df` of S5.7 at the time of the walk. The partner's current line is not yet
  learned, so it is not counted. `[P §3.7]`
- **S9.3** **Integer weight.** *This rounding is the lead's ruling.* The weight used is

  ```
  w_int(v) = math.floor(math.log((N + 1) / (df(v) + 1)) * 4294967296.0 + 0.5)
  ```

  that is, `idf` rounded to the nearest multiple of 2^-32. This is the only place a float
  enters sampling. `w_int(v) ≥ 0` because `df(v) ≤ N`. For any `N` a log can hold,
  `w_int(v) = 0` exactly when `df(v) = N` (the word is in every learned line). `[L E1]`
- **S9.4** If at least one `w_int` is above 0: draw candidate `v` with probability
  `w_int(v) / sum`. Reason `drawn`. A candidate with weight 0 is listed and cannot be drawn.
- **S9.5** If every `w_int` is 0: draw uniformly, each candidate with weight 1. Reason
  `uniform_all_zero`. `[P §3.6 step 1]`
- **S9.6** If the partner line has no word: no seed. Reason `wordless_partner`. If it has
  words but no candidate: no seed. Reason `no_voice_word`. In both cases the walk starts from
  `START` and runs forward only. `[P §3.6; L N8]`
- **S9.7** One draw is consumed whenever there is at least one candidate, even when there is
  only one (S11.7). No draw is consumed when there is no seed.
- **S9.8** **Seed modes.** `seed_mode` is `input_word` (S9.1 to S9.7) or `none`. In mode
  `none` every walk starts from `START` and runs forward only; the partner line is not
  consulted; no seed draw is consumed; the reason is `mode_none`. Both modes are built. Every
  record carries the mode. This avoids deciding proposal decision 6 (the no-echo ruling).
  `[L N16]`
- **S9.9** When several reasons could apply, the first of this list is recorded: `no_voice`
  (S10.2), `mode_none`, `wordless_partner`, `no_voice_word`, `uniform_all_zero`, `drawn`.
  `[D 15]`

---

## S10 · The walk

Inputs: the tables; the partner line's words (possibly none); `tau = (a, b)`; `seed_mode`;
`maxlen` (an integer ≥ 1, default 40; any other value must raise); a chooser (S11.6).
All sampling is from the voice tables.

- **S10.1** `K = 1`: one walk per turn. `[P §3.11]`
- **S10.2** **Empty voice.** If no line of class `seed` has been learned, there is no walk.
  The result has status `no_voice`, no words, no rows, no draws, both cut flags false, seed
  reason `no_voice`. This adopts the port's deviation D6 on purpose: no text plus a status
  flag. `[L N8, R8g]`
- **S10.3** **Step 1, the seed.** Choose the seed word `v` by S9, or no seed.
- **S10.4** **Step 2, forward.**

  ```
  ctx = (v)  if there is a seed, else (START)
  fwd = []
  loop:
      if len(fwd) == maxlen:  cut_fwd = true;  stop
      (candidates, T) = G(voice forward table, ctx, tau)        undefined -> WalkInvariantError
      draw w from the candidates (S11)
      write the ledger row of w (S12)
      if w == END:  stop
      append w to fwd;  ctx = (last symbol of ctx, w)
  ```

  `[P §3.6 step 2]`
- **S10.5** **Step 3, backward.** Only if there is a seed.

  ```
  f_1 = fwd[0]  if fwd is not empty, else END
  ctx = (f_1, v)
  bwd = []
  loop:
      if len(bwd) == maxlen:  cut_bwd = true;  stop
      (candidates, T) = G(voice backward table, ctx, tau)       undefined -> WalkInvariantError
      draw w from the candidates (S11)
      write the ledger row of w (S12)
      if w == START:  stop
      append w to bwd;  ctx = (last symbol of ctx, w)
  ```

  The backward half is conditioned on the forward half through `f_1`. It runs even when the
  forward half was cut. `[P §3.6 step 3]`
- **S10.6** The reply is `bwd` reversed, then `v` if there is a seed, then `fwd`. The seed
  position is `len(bwd) + 1` (counting from 1).
- **S10.7** **The length guard.** `maxlen` counts sampled words in one direction. The seed
  word, `START` and `END` are not counted. The test runs before each draw. So a direction
  that has sampled `maxlen` words is cut even if its boundary symbol would have come next. A
  reply has at most `2 * maxlen + 1` words. `[P §3.6; L N11]`
- **S10.8** **Cut flags.** `cut_fwd` and `cut_bwd` are recorded separately. Only the length
  guard sets them. An undefined step (`G` returns `None`) is an internal error and must raise
  `WalkInvariantError`; it is never recorded as a cut. Property, for a reply with status
  `ok`: `cut_fwd` is true exactly when the forward half `fwd` has `maxlen` words. When it is
  false, `fwd` has fewer than `maxlen` words and the last forward draw was `END`. In a
  seeded walk the same holds for `cut_bwd`, the backward half `bwd` and `START`. A walk with
  no seed has no backward half, and its `cut_bwd` is false. So a direction that has sampled
  exactly `maxlen` words is always cut, whatever would have come next (S10.7). Example: with
  the one seed line `a b c d` and `maxlen = 4`, a walk from `START` at `tau = 0` gives
  `a b c d` with `cut_fwd` true, with probability 1. `[L R8b, N11]`
- **S10.9** **The scored sequence** `z` is:
  - `START`, unless `cut_bwd`;
  - then the reply's words;
  - then `END`, unless `cut_fwd`.

  For a walk with no seed, `START` is the starting context and is in `z` although it was not
  sampled. H (S7.6), X (S13) and the row index (S12.2) all use `z`. `[P §3.6; L R8b, T13]`
- **S10.10** Property: with `beta = 0` no step is ever undefined. Every two-symbol context a
  walk reaches is seen, because the pair was drawn from the same table one step earlier (or,
  for the first backward step, the pair `v f_1` was drawn from the forward table and so is in
  a seed line).
- **S10.11** Property (pair attestation): every adjacent pair of `z` is adjacent in some seed
  line, at any `tau`. `[P §3.6, §6.1 Pair attestation]`
- **S10.12** Property (dial): at `tau = 0`, every window of three consecutive symbols of `z`
  is a contiguous stretch of some seed line. Because `z` already leaves off an undrawn
  boundary, this covers cut replies too. `[P §3.6, §6.1 Dial]`
- **S10.13** Property: every word of a reply is in the voice vocabulary. In a seeded walk the
  seed word is a word of the partner line and is in the reply. `[P §3.7]`
- **S10.14** Consequence of S10.7: a seed line with `maxlen` or more words can never come out
  whole and uncut from a `START` walk. Read-outs report how many voice lines have `maxlen`
  words or more. `[L T15]`
- **S10.15** **Exact probability.** `exact_prob(tables, words, seed_word, tau, maxlen)` is the
  probability, as a `Fraction`, that a walk yields exactly `words` as a walk cut at neither
  end.
  - `seed_word` is `None`: the product of the forward step probabilities from `(START)`
    through `END`. It is 0 if `len(words) ≥ maxlen`.
  - Otherwise: the sum, over every position `j` where `words[j]` equals the seed word, of
    (forward product from `(v)` over the words after `j` and `END`) times (backward product
    from `(f_1, v)` over the words before `j`, read right to left, and `START`). A position
    is dropped when the words after it number `maxlen` or more, or the words before it number
    `maxlen` or more: that split would be a cut walk.
  - A step whose symbol is not among the candidates of `G` has probability 0. So has a step
    at which `G` is undefined (for example after a word that is in no seed line). The
    function returns 0 for such a path, or adds 0 for that seed position. It never raises
    `WalkInvariantError`.

  This function is for analysis and checks. The walk never calls it. `[L T2]`

---

## S11 · The random stream and the sampler

*Exact-integer sampling is the lead's ruling. The proposal says only "a recorded seed".*

- **S11.1** A stream is identified by a run seed (a string) and a label (a string). Its key is

  ```
  key = sha256(("parta-core-v1|" + run_seed + "|" + label).encode("utf-8")).digest()
  ```

  For a walk the label is `str(turn) + "|" + str(walk_index)`, with `turn` a non-negative
  integer named by the caller and `walk_index = 0` (S10.1). Any other use (S17) takes a label
  that starts with a letter, so under one run seed it cannot collide with a walk's. The key
  string is a plain join, so two different run seeds that hold `|` can meet
  (`for_walk("x|voice", 3)` and `labelled("x", "voice|3|0")` have the same key). Callers
  must choose run seeds and labels so that `run_seed + "|" + label` is never the same string
  for two uses whose draws a check needs to be different. Two uses on different logs, or
  with different settings (another `tau`, another partner line), may share a key;
  `PREREG.md` P4.3.5 lists every such case. `[L N4; D 11]`
- **S11.2** Block `i` (i = 0, 1, 2, …) is `sha256(key + i.to_bytes(8, "big")).digest()`. Its
  value `u` is the first 16 bytes read as a big-endian integer (128 bits). `[L N4]`
- **S11.3** `below(T)` returns an integer in `0 … T-1`, for `1 ≤ T < 2^128`:

  ```
  limit = (2**128 // T) * T
  repeat:  u = value of the next block;  if u < limit:  return u % T
  ```

  Every block read is consumed, also a rejected one. `[L N4]`
- **S11.4** One **draw** is one call of `below`. The stream counts its draws.
- **S11.5** **The sampler.** Given weights `W_0 … W_{r-1}` (non-negative integers, in the
  given order) and their sum `T > 0`: take `u = below(T)` and return the smallest index `i`
  with `u < W_0 + … + W_i`. An entry of weight 0 is never returned. Exactly `W_i` of the `T`
  values of `u` return index `i`. `[L N4]`
- **S11.6** The walk does not hold a stream. It takes a **chooser**: an object with
  `choose(weights, total) -> index`. The package's chooser applies S11.5 to a stream. Tests
  pass a chooser that replays a list of choices, so that every branch of the real walk code
  can be enumerated. `[L approved plan §4]`
- **S11.7** Draw order within a walk: the seed word (if there are candidates), then the
  forward symbols in order, then the backward symbols in order. One draw is consumed at every
  choice, also when there is one candidate. `[L N4]`
- **S11.8** Results never depend on dictionary order or on the process hash seed: candidates
  are sorted (S8.4, S9.1) and holders are sorted (S13.7). `[L N4]`
- **S11.9** Must: the package never imports `random` and never reads a clock.
  `[P §3.6 "No wall clock"; L N4]`
- **S11.10** `shuffle(items, stream)` (used by S17) is Fisher–Yates: for `i` from
  `len(items) - 1` down to 1, `j = below(i + 1)`, swap items `i` and `j`. `[D 11]`
- **S11.11** **What each choice of a walk passes to the chooser.** Every choice is one call
  `choose(weights, total)`, and with the package's chooser one call `below(total)`:
  - the seed word: the weights are the `w_int` of the candidates in the order of S9.1, and
    `total` is their sum (S9.4). Under S9.5 every weight is 1 and `total` is the number of
    candidates;
  - a sampled symbol: the weights are the `W` of the candidates in the order of S8.4, and
    `total` is `T` (S8.3).

  So in a sampled row `p[1]` is the `total` that was passed to `below`, and the seed draw's
  total can be recomputed from the record's `seed.candidates` (S15.2). A reader who makes
  the stream of S11.1 from the run seed and `turn`, and takes the draws in the order of
  S11.7 with these totals, must get the same seed word and the same symbols by the rule of
  S11.5. `[L N4]`

---

## S12 · The per-word ledger

- **S12.1** A reply has one row for every sampled symbol (words, a sampled `START`, a sampled
  `END`) and one row for the seed word if there is one. Rows are stored in the order of the
  scored sequence. `[P §3.6, §3.9]`
- **S12.2** Row fields:

| Field | Type | Meaning |
|---|---|---|
| `i` | int | index of the symbol in the scored sequence `z`, counting from 0 `[L T13]` |
| `sym` | string | the symbol |
| `dir` | string | `fwd`, `bwd` or `seed` |
| `table` | string | always `voice` in the core |
| `depth` | int | 0, 1 or 2 (S12.3, S12.5) |
| `ctx` | list of strings | the context the symbol was drawn from, in the reading order of that table; `[]` for the seed row |
| `support` | list of `[lid, position]` | S12.4, S12.5 |
| `p` | `[W, T]` or null | the weight of the drawn symbol and the total (S8.3); null for the seed row `[D 4]` |
| `draw` | int | index of the draw within the walk, counting from 0 (S11.7) |
| `first_fwd` | bool | true only on the row of the first forward draw |

- **S12.3** **Depth** of a sampled symbol `w` drawn with context `ctx`: 2 if `ctx` has two
  symbols and `c_2(ctx, w) > 0` in the table it was drawn from; otherwise 1. `[P §3.6]`
- **S12.4** **Support** of a sampled symbol: the whole list `src_2(ctx, w)` at depth 2, or
  `src_1((last symbol of ctx), w)` at depth 1, from the table it was drawn from, in stored
  order. In a backward row the positions are original positions (S5.4). Lists are stored
  whole, never shortened. `[P §3.6]`
- **S12.5** **The seed row** has depth 0, `ctx` `[]`, `p` null, and as support every voice
  `(lid, position)` that holds the word: `src_0((), v)` of the voice forward table. The list
  is never narrowed and never empty. Its `draw` is 0. The seed weights are in the record's
  `seed` field (S15). `[P §3.6]`
- **S12.6** **The first-step rule, corrected.** Only the first forward step has one context
  symbol: `(START)` or `(v)`. It is depth 1 by construction and carries `first_fwd: true`.
  The first backward step has the two-symbol context `(f_1, v)` and is depth 2 whenever
  `c_2((f_1, v), w) > 0`. *The proposal's sentence "the first sampled word of a walk has one
  context symbol" is wrong for the backward half; its own ledger shows depth 2 there.* `[L R4]`
- **S12.7** `depth1_total` is the number of rows with depth 1. **`footprint`** is the number
  of rows with depth 1 and `first_fwd` false. Property: at `tau = 0`, `footprint == 0` and
  `depth1_total == 1` for every reply with status `ok`. `[P §3.6; L R4]`
- **S12.8** **Whole-line flags.** `whole_line` has three booleans, `seed`, `self` and
  `heard`. Each is true when the reply's word sequence equals the word sequence of some
  learned `seed` line, some earlier own line in `said`, or some learned `partner:human` line.
  *Lead's ruling:* the flags are computed on the word sequence whether or not the reply was
  cut; the cut flags are recorded beside them (S15). A reply with no word matches no line:
  all three are false. `[P §3.9; L T13]`
- **S12.9** Properties: every sampled row has a non-empty support. Every support entry
  `(lid, pos)` of a sampled row names a seed line that holds `sym` at `pos`. Next to it that
  line holds both context symbols at depth 2, and the last context symbol at depth 1: just
  before `pos` for a forward row, just after `pos` for a backward row. The seed row's support
  is every position of the word in the seed lines. `[P §6.1 Ledger]`
- **S12.10** `ledger_for_path(tables, words, seed_pos, tau, cut_fwd, cut_bwd)` rebuilds the
  rows of S12.2 from a finished path alone (`seed_pos` counts from 1; `None` means a walk
  from `START`). Must: the rows a walk wrote equal the rows this function gives for the
  walk's result. Draw indexes follow S11.7: with a seed, the seed row is draw 0, forward rows
  1 onward, backward rows after them; with no seed, forward rows are 0 onward. If `words`
  holds a step the walk cannot take (the symbol is not a candidate of `G` at its context, or
  `G` is undefined), the function must raise `ValueError`. `[D 4]`
- **S12.11** Number of rows: `len(z)` for a seeded walk; `len(z) - 1` for a walk from `START`
  (its `START` was not sampled and has no row).

---

## S13 · Minimum source switches X

- **S13.1** `min_switches(words, index, open_start=False, open_end=False)` measures a word
  sequence against a source set. The sequence measured is `z = [START unless open_start] +
  words + [END unless open_end]`. `[P §3.6]`
- **S13.2** A **source set** is any set of lines given as `lid → words` with `lid → class`.
  Each source line is the sequence `START, w_1 … w_m, END` at positions `0 … m+1`. The
  function accepts any source set. The per-reply record uses one: the learned lines of class
  `seed` (`by_class["seed"].lines`). Own lines are never source lines. A source line must
  have at least one word. `SourceIndex` must raise `ValueError` for a line with none.
  `[P §3.6; L T12]`
- **S13.3** **Definition.** A run is a stretch of `z` that is a contiguous stretch of one
  source line. `X = (the fewest runs that cover z) − 1`. `[P §3.6]`
- **S13.4** **Domain check, done before the pass.** X is defined only if all three hold;
  otherwise the result has `defined: false`, `value: null`, no runs, and the first reason
  that applies: `[L R3]`
  1. `empty_source_set`: the source set has no line.
  2. `empty_sequence`: `z` is empty (no word and both ends open).
  3. `missing_symbols`: some word of `z` is in no source line. `missing` lists those words,
     distinct and sorted.

  *The proposal says X "is defined for every walked reply". That is wrong in general (its own
  mixed example is undefined over the seed line alone). The reference greedy pass returns a
  count where it should say undefined; that must not be copied.*
- **S13.5** **The pass**, left to right:

  ```
  hold[s] = every (lid, p) at which a source line holds symbol s
  if open_start:  active = hold[z_0]
  else:           active = every (lid, 0)            (z_0 is START)
  current = [z_0];  X = 0;  runs = []
  for each later symbol s of z:
      next = { (l, p) in hold[s]  with  (l, p - 1) in active }
      if next is empty:
          X += 1;  close the run (current, active);  current = [];  next = hold[s]
      active = next;  append s to current
  close the run (current, active)
  ```

  `[P §3.6; L R8b]`
- **S13.6** **Open boundaries.** For a walked reply, `open_start = cut_bwd` and
  `open_end = cut_fwd`: X is taken over the symbols the walk drew. `[P §3.6; L R8b]`
- **S13.7** **Recorded runs.** The result lists the runs of the left-to-right pass (each run
  extended as far right as it will go). Each run is
  `{"symbols": [...], "holders": [[lid, start_pos, class], ...]}`. The holders are every
  place a source line holds the whole run: for each `(l, p)` active when the run closed,
  `start_pos = p − (length of the run − 1)`. Holders are sorted. `[P §3.6, §3.9; D 5]`
- **S13.8** Result fields: `defined` (bool), `value` (int or null), `reason` (string or
  null), `missing` (list), `open_start`, `open_end` (bool), `runs` (list). `[D 5]`
- **S13.9** Properties: `[P §3.6, §6.1 Source switches]`
  1. The pass gives the true minimum.
  2. The runs joined in order equal `z`, and there are `X + 1` of them.
  3. Every holder really holds its run at the stated position.
  4. With both ends closed, `X = 0` exactly when `words` is the whole word sequence of one
     source line. Case and separators are not compared.
  5. With an open end, `X = 0` means one contiguous stretch of a line, not a whole line.
  6. The number of three-symbol windows of `z` that are in no source line is at most `2X`.
  7. X depends only on `z` and the source set: not on the seed word, the order of sampling
     or the depths.
  8. With no word and both ends closed, `X = 1` (runs `START` and `END`).
- **S13.10** Property: with `beta = 0`, X over the seed lines is defined for every reply with
  status `ok`. For status `no_voice` it is undefined with reason `empty_source_set`.
- **S13.11** What X does not say: where the walk changed its evidence (that is in the rows),
  and that the recorded cutting is the only one (several cuttings can reach the minimum).
  `[P §3.6]`

---

## S14 · Surface restoration

- **S14.1** `restore(tables, words, cut_fwd=False, cut_bwd=False)` turns a word sequence
  `y_1 … y_n` into text. It returns the text, a list `fallbacks` and a list `from_heard`.
  `[P §3.2, §3.6 step 4]`
- **S14.2** The text has `n + 1` separator slots and `n` word slots:
  `sep_0 form_1 sep_1 … form_n sep_n`. Slot `j` of the separators belongs to the pair
  `(START, y_1)` for `j = 0`, `(y_j, y_{j+1})` for `0 < j < n`, and `(y_n, END)` for `j = n`.
- **S14.3** **Lookup.** For each word, look in the voice `CASE`; if the word has no entry
  there, in the heard `CASE`. For each pair, look in the voice `SEP`; if the pair has no
  entry there, in the heard `SEP`. Counts are never added across the two. An item served by
  the heard tables is listed in `from_heard`. `[P §3.2; D 3]`
- **S14.4** **Choice.** Among the forms (or separators) of the entry, take the one with the
  highest count. A tie goes to the one first seen in log order: the smallest
  `(first_lid, first_index)`. `[L R8d]`
- **S14.5** **Fallback.** A word with no entry in either table is written as the word itself
  (lower case). An inner pair with no entry gets one space. A boundary pair with no entry
  gets nothing. Each fallback is listed as `["case", j]` (word slot `j`, from 1) or
  `["sep", j]` (separator slot `j`, from 0). `fallbacks` and `from_heard` are lists in the
  order of the slots in the text: `["sep", 0]`, `["case", 1]`, `["sep", 1]`, ...,
  `["case", n]`, `["sep", n]`, each present only if it applies. An entry of `from_heard` has
  the same `[kind, slot]` form as an entry of `fallbacks`. `[P §3.2]`
- **S14.6** **A boundary the guard cut.** *This is the lead's ruling; the proposal can be
  read either way.* If `cut_bwd`, slot 0 is not looked up: its separator is `""` and
  `["sep", 0]` is listed as a fallback. If `cut_fwd`, the same holds for slot `n`. The
  reason: the walk never drew that boundary symbol, so the pair is not part of the reply.
  This matches how H and X treat a cut end, and it keeps heard surface out of every
  `beta = 0` reply. `[L G2]`
- **S14.7** Properties for a walked reply with `beta = 0` (this replaces the 6.1 Surface row,
  which is written only for `beta > 0`): every word has a voice `CASE` entry; every inner
  pair has a voice `SEP` entry; every boundary that was not cut has a voice `SEP` entry;
  `fallbacks` lists exactly the cut boundaries; `from_heard` is empty. `[L N14]`
- **S14.8** Property: if no `case` fallback occurred, `intake(text).words == words`.
- **S14.9** **The U+0130 case.** A line `İstanbul` gives the word `i` + U+0307 + `stanbul`.
  With its `CASE` entry, restoration writes `İstanbul` and S14.8 holds. If the `case`
  fallback is forced (no entry in either table), the text is the word itself, and intake of
  that text gives two words, `i` and `stanbul`. This is the one known way S14.8's condition
  matters: a word that holds a non-alphanumeric character after folding. `[L T14]`
- **S14.10** An empty word sequence restores to `""` with no fallback.

---

## S15 · The per-reply record

- **S15.1** Every reply has one record: one JSON object. `append_record` opens `ledger.jsonl`
  in the run folder for binary append and writes
  `json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"`:
  UTF-8, one LF, never CRLF. The file is append-only. `[P §3.9]`
- **S15.2** The record has exactly these fields:

| Field | Type | Content |
|---|---|---|
| `format` | string | `"parta-reply-v1"` |
| `reply_id` | string | event id of the reply (`self`) line |
| `answers` | string | event id of the partner line |
| `status` | string | `ok` or `no_voice` |
| `words` | list of strings | the reply's words |
| `text` | string | the restored text (S14); equals the reply line's text in the log |
| `seed_mode` | string | `input_word` or `none` |
| `seed` | object | `{"word": string or null, "reason": string (S9.9), "candidates": [[word, w_int, df], …] sorted by word, "N": int}`. `candidates` is `[]` when no candidates were computed. |
| `tau` | `[a, b]` | in lowest terms |
| `beta` | `[0, 1]` | constant |
| `K` | int | `1`, constant |
| `maxlen` | int | |
| `rng` | object | `{"run_seed": string, "turn": int, "walk": 0, "key_sha256": the stream key in hex, "draws": int}` (S15.8) |
| `cut` | object | `{"fwd": bool, "bwd": bool}` |
| `rows` | list | the rows of S12.2 |
| `footprint` | int | S12.7 |
| `depth1_total` | int | S12.7 |
| `X` | object | `{"seed": result of S13.8 over the seed lines}` |
| `whole_line` | object | `{"seed": bool, "self": bool, "heard": bool}` (S12.8) |
| `H` | object or null | `{"bits": float, "terms": int, "bits_per_word": float, "scope": string}` (S7.6 to S7.9) `[D 8]` |
| `surface` | object | `{"fallbacks": […], "from_heard": […]}` (S14) |
| `tables_sha256` | string | hash of the tables the walk read (S6.5) |
| `events_before` | int | number of log events before the reply line (its ordinal) `[D 17]` |

- **S15.3** `tables_sha256` equals the hash of the tables rebuilt from the first
  `events_before` events of the log. The partner line being answered is among them but is not
  yet learned (S3.9). The hash may be cached for as long as the tables are unchanged. `[L T13]`
- **S15.4** For status `no_voice`: `words` `[]`, `text` `""`, `seed`
  `{"word": null, "reason": "no_voice", "candidates": [], "N": N}`, `rows` `[]`, `footprint`
  0, `depth1_total` 0, both cut flags false, `X.seed` undefined with reason
  `empty_source_set`, all `whole_line` flags false, `H` null, `surface` with two empty lists,
  `rng.draws` 0.
- **S15.5** The only floats in a record are `H.bits` and `H.bits_per_word`.
- **S15.6** Must: a record can be recomputed. Given the log up to `events_before` and the
  record's `rng.run_seed`, `rng.turn`, `tau`, `seed_mode` and `maxlen`, the walk, ledger, X,
  flags, H and restoration give back the same record byte for byte on the pinned interpreter.
- **S15.7** Fields of the proposal's ledger that the core does not have: borrowed share, X
  over seed and heard lines, the per-table footprint, stored-reply rows, echo reasons, all
  candidates with their readings, `R` (S1.5).
- **S15.8** **The `rng` object**, field by field:
  - `run_seed`: the run seed of the walk's stream (S11.1). In a scripted step it is
    `RunConfig.run_seed`.
  - `turn`: the `turn` of the stream label (S11.1). It is not the event field `turn` of
    S3.2. In a scripted step it is the ordinal of the partner line's event (S16.3 step 2),
    so there `rng.turn == events_before − 1`.
  - `walk`: `0` (S10.1).
  - `key_sha256`: the stream's key of S11.1 written as 64 lower-case hex characters
    (`Stream.key_hex`). It is the key itself, not a hash of it.
  - `draws`: the number of draws the walk consumed (S11.4, S11.7).

  Property: `rng.draws == len(rows)`. Every sampled row is one draw, and the seed row
  exists exactly when the seed draw was made (S9.7, S12.1). For status `no_voice` both are
  0. `[L N4; D 14, D 17]`

---

## S16 · The scripted driver

- **S16.1** The driver is offline only. It feeds pre-written lines through the log, the walk
  and the learning rule. It exists so that learn-after-reply and replay can be checked. There
  is no chat entry point: no function reads standard input, a socket or a prompt, and no
  command-line program wraps the driver as a conversation. `[L T16]`
- **S16.2** A script is a list of entries `(text, class, session, turn)` with class
  `partner:human` or `partner:llm`. A run has a configuration
  `RunConfig(run_seed, tau, seed_mode, maxlen=40)`.
- **S16.3** **One scripted step**, in this order: `[P §1 steps 1 to 5]`
  1. Append the partner line to the log: `learn` is `on_answer` for `partner:human` and
     `never` for `partner:llm`. Apply the event (S3.9). The tables do not change.
  2. Take the partner line's words by intake. Make a stream with `turn` = the ordinal of the
     partner line's event and `walk_index` 0 (S11.1): `Stream.for_walk(cfg.run_seed, ordinal, 0)`.
     This `turn` is the stream's, and it is recorded as `rng.turn` (S15.8). It is not the
     entry's `turn`, which goes into the event field (S3.2). Run the walk (S10) on the
     tables.
  3. Build the rows (S12), X over the seed lines (S13), the whole-line flags, H (S7.6) and
     the restored text (S14), all on the same unchanged tables.
  4. Append the reply to the log: class `self`, `learn` `never`, `answers` = the partner
     line's id, `status`, text = the restored text, same `session` and `turn` as the partner
     line.
  5. Apply the reply event (S3.9). This adds the reply to `said` and, for a `partner:human`
     line, learns the partner line now.
  6. Append the record (S15) to `ledger.jsonl`.

  Nothing is appended to the log between step 1 and step 4. So the reply's ordinal is the
  partner line's ordinal plus 1, and in every record a scripted step writes:
  `events_before` is the reply's ordinal, `rng.turn == events_before − 1`, `answers` is the
  event id of ordinal `events_before − 1`, and `reply_id` is the event id of ordinal
  `events_before`. (The log itself allows an answer that is not next to its partner line,
  S3.8; the driver never writes one.) `[D 14]`
- **S16.4** With status `no_voice` the steps are the same: the reply line has empty text, and
  the partner line is still learned at step 5 if it is `partner:human`. `[L N8]`
- **S16.5** A `partner:llm` line is logged and answered but never learned. `[P §1, §3.8]`
- **S16.6** **Corpus intake** appends each corpus line with `learn` `now` and applies it. It
  makes no walk and no reply (S19). `items` is a list of
  `(text, class, session, turn, provenance)` in the order to be logged.
- **S16.7** Each corpus log is built once per run, in the local data folder. Checks rebuild
  tables from that one log. A driver session that continues from a corpus works on its own
  copy of the log file in a fresh run folder; the corpus log itself is never appended to
  after it is built. `[L T22]`
- **S16.8** The driver has no learning code of its own (S3.10).
- **S16.9** Removing a source line from the tables is a test helper only: test code filters
  the event list and calls `build_tables`. The package offers no `exclude` argument. `[L T16]`

---

## S17 · The voice measure

- **S17.1** The measure uses the vendored letter model `LetterPrior` (blended PPM-C over
  characters, context up to 5) and the vendored `alphabet.normalize`. It is an offline
  measure over batches of text. It is never computed inside a turn. `[P §3.10]`
- **S17.2** **Normalised characters.** `normalize` applies Unicode NFKC and lower case, turns
  each run of whitespace into one space, strips the ends, keeps `a` to `z` and space, and
  turns every other character into `#`. That is 28 symbols. `chars` of a text is the length
  of its normalised form. All bits per character here are per normalised character.
  `[L N15]`
- **S17.3** **Line score.** `LetterPrior.bits(text)` gives `bits` and `chars` of one line,
  scored from an empty context. A model learns each line from an empty context too.
- **S17.4** **Bits per character of a block** (any list of lines):

  ```
  bpc(block | M) = (sum of bits of its lines) / (sum of chars of its lines)
  ```

  Each line is scored separately from an empty context. Lines are never joined. The value is
  undefined (`None`) when the total of `chars` is 0. `[L T5]`
- **S17.5** **Voice difference.** `D(block) = bpc(block | heard model) − bpc(block | voice model)`.
  `D > 0` means closer to the voice model. `D` is undefined when the heard model was trained
  on no character, or when the block has no character. `[P §3.10]`
- **S17.6** **Equal sizes (`equalise`).** Given two training sets of lines, with totals of
  `chars` `t_A` and `t_B`: the set with the smaller total is kept whole and its total is the
  target. The other set is put in a seeded order (`shuffle`, S11.10, on its given order).
  Walk the **whole** order; take a line if the running total plus its `chars` is at most the
  target; otherwise skip that line and go on. If the totals are equal, both sets are kept
  whole. The function returns the two kept sets and an `info` object:
  `{"larger": "a", "b" or null, "target": int, "taken": int, "gap": int,
  "not_taken_min": int or null}`, where `taken` is the total of the subsampled set, `gap` is
  `target − taken`, and `not_taken_min` is the smallest `chars` among the lines not taken
  (null if every line was taken). The subsampled set is returned in the order its lines
  were taken (the seeded order); the other set in its given order. If the totals are equal
  no draw is consumed, `larger` is null, `taken` equals `target`, `gap` is 0 and
  `not_taken_min` is null. In S17.9 `items_a` is the voice set and `items_b` the heard set.
  `[P §3.10 rule 1, first half; L T5]`
- **S17.7** Property of S17.6: after the walk, the remaining gap (target minus the total
  taken) is smaller than the `chars` of every line not taken, or every line was taken. (This
  is the form check 9f tests.) `[L T5]`
- **S17.8** **What may be scored.** Items are `(id, text)` pairs. A model remembers the ids it
  was trained on. Scoring an item whose id is in the training ids of either model must raise
  `VoiceLeakError`. D is reported for held-out seed-class lines and for partner lines. D for
  generated replies is out of scope (S1.5): the package has no function that scores a reply
  record. `[P §3.10 rule 2; L T7; D 16]`
- **S17.9** **Block statistic.** Inputs: blocks (`block id → list of items`), a label `V` or
  `H` for each block, a set of train block ids and a set of test block ids, and a stream.
  1. The voice training set is the lines of the train blocks labelled `V`; the heard training
     set is the lines of the train blocks labelled `H`; both in block-id order, then line
     order.
  2. Equalise the two sets (S17.6) with the stream. Train one model on each.
     *One subsample per fit is a choice of this file. The proposal's rule 1 says "repeat
     with several seeds, report the mean". Here the subsample is drawn once for the observed
     statistic and once more, with its own stream, in every permutation (S17.10). The mean
     over several subsample seeds is taken only in the read-out of S17.11.* `[D 19]`
  3. For each test block compute `D` (S17.5). A test block with no character is left out.
  4. `T = (mean D over test blocks labelled V) − (mean D over test blocks labelled H)`.

  The train ids and the test ids must be disjoint. If a training set has no character after
  equalising or a test group is empty, the statistic is undefined and the function must
  raise `ValueError`. `[L approved plan §5 C9]`
- **S17.10** **Block permutation test.** The unit is the block: one whole conversation.
  Labels are never permuted line by line. `[P §3.10 rule 3]`
  1. `T_obs` is the statistic on the given labels.
  2. For `r = 1 … B`: shuffle (S11.10) the labels of the train blocks among the train blocks,
     and the labels of the test blocks among the test blocks, each in block-id order, with a
     stream of its own. Then recompute the whole statistic, equalising included, with a
     stream of its own. This gives `T_r`.
  3. `p = (1 + number of r with |T_r| ≥ |T_obs|) / (1 + B)`.

  Shuffling within the train set and within the test set keeps both group sizes.
  `permutation_test` must raise `ValueError` before step 1 if any train block or any test
  block has no normalised character. With that check both test groups are non-empty in
  every permutation. One case can still be undefined: equalising takes no line when every
  line of the larger set has more characters than the smaller set's total. Then
  `block_statistic` raises (S17.9) and `permutation_test` lets the error through; it never
  skips a permutation. The streams come from one run seed and one base
  `label` (S11.1): `label + "|obs"` for the observed equalising; for permutation `r`,
  `label + "|perm|" + str(r) + "|train"` and `… + "|test"` for the two shuffles and
  `… + "|eq"` for its equalising. The result is
  `{"T_obs": float, "B": int, "count_ge": int, "p": float}`. `[D 9]`
- **S17.11** **Text with no conversations.** The 349-line seed is one source of standalone
  statements. It has no conversation blocks, so it is in effect one block, and no valid
  permutation of block labels exists for it. Permuting its lines would be the line-by-line
  null that rule 3 forbids. So for seed text against pool text the package reports D only:
  the mean over 10 subsample seeds. It reports no p-value. `[L E2, T9]`
- **S17.12** Stream labels for S17 are named in `PREREG.md`. Each starts with `voice`.

---

## S18 · Degenerate cases

| # | Case | What must happen |
|---|---|---|
| S18.1 | Empty voice (no learned `seed` line) | S10.2 and S15.4: status `no_voice`, text `""`, H null, X undefined, a reply line is still logged, a `partner:human` line is still learned afterwards. `[L N8]` |
| S18.2 | One-word seed line `yes` | Exactly the cells of S5.10. Every walk gives `yes` with probability 1, in both seed modes. X = 0. `whole_line.seed` true. `[P §3.3]` |
| S18.3 | Wordless line in a corpus (`""`, `...`) | Logged. No table changes. Not in `N`, `df`, `lines` or `learned`. `[L N8]` |
| S18.4 | Wordless partner line | Walk from `START`, reason `wordless_partner`. Its later "learning" changes nothing. |
| S18.5 | Partner line with no voice word | Walk from `START`, reason `no_voice_word`. `[P §3.6]` |
| S18.6 | Every seed weight is 0 | Uniform draw, reason `uniform_all_zero`. `[P §3.6]` |
| S18.7 | The same word twice in the partner line | One candidate. |
| S18.8 | The seed word occurs more than once in a line or reply | The seed row lists every voice position. `exact_prob` sums over positions (S10.15). |
| S18.9 | Forward half empty (`END` drawn first) | `f_1 = END`; the first backward context is `(END, v)`. `[P §3.6 step 3]` |
| S18.10 | A loop in the corpus with a short guard | Cut flags set per direction; X with open ends; H scope other than `full`; fallback at each cut boundary. |
| S18.11 | Duplicate seed lines | Counts add. Both line ids appear in `src` and as holders. |
| S18.12 | `partner:llm` line | Logged and answered. Never learned. The line changes no table. (Its reply is added to `said` like any reply.) |
| S18.13 | Partner line never answered | Never learned (S3.9). |
| S18.14 | Reply equal to an earlier own reply | `whole_line.self` true. |
| S18.15 | Very long line | No special rule. |
| S18.16 | `maxlen < 1`; `tau` outside S8.2; unknown class, `learn`, seed mode | The call must raise `ValueError`. |

---

## S19 · Corpora and class conventions

- **S19.1** **The 349-line seed** is `corpus/personality_default.txt`, a byte copy of
  `megahal_study_20261115/fixtures/personality_default.txt` (20,435 bytes, CRLF line ends,
  sha256 `0eba71383012cab3031349cefda2c01b833ec6037eed954a5b3ff4f0a25d5c53`). The loader
  hashes the raw bytes first, then decodes UTF-8 and splits with `splitlines()`. It must give
  349 lines. `[L approved plan §2]`
- **S19.2** Every line of that file is class `seed`, `learn` `now`, session
  `seed:megahal_personality`, `turn` = the line's index from 0. Provenance is
  `{"source": the corpus file's path relative to the folder, "sha256": that file's hash,
  "row": the index}`. `[L N7]`
- **S19.3** **The pool sample.** `scripts/build_pool_sample.py` writes three files from the
  pool (`mercy_model_v4/experiments/ctp/pool/pool.jsonl`, sha256
  `877cca2a66d9c64790b36676feb376abd36e21260d25cbb7ce997ac88af45945`) and records its rule and counts in
  `corpus/CORPUS_MANIFEST.json`. A dialogue is all pool rows with the same
  `(corpus, dialogue_id)`. Dialogues are ranked by
  `sha256("parta-pool-sample-v1|" + corpus + "|" + dialogue_id)`. Ranks 0 to 999 are the
  scale corpus Q, ranks 1000 to 1199 give cue lines (never taken in as corpus, S19.7), ranks
  1200 to 4799 give the voice-check blocks. **The rank order:** the digest is taken over the
  UTF-8 bytes of that string and written as lower-case hex. Dialogues are sorted by the hex
  digest, ascending; a tie goes to the smaller `(corpus, dialogue_id)`, compared as a pair of
  strings. The rank is the place in that order, counting from 0. (The pool has no tie: its
  33,985 dialogues have 33,985 distinct digests.) The three files are
  `corpus/pool_sample_v1.jsonl` (ranks 0 to 999), `corpus/pool_cues_v1.jsonl` (ranks 1000 to
  1199) and `corpus/pool_voicecheck_v1.jsonl` (ranks 1200 to 4799; one block is one
  dialogue). `[L approved plan §5, G9]`
- **S19.4** **The pool class convention.** *This is the lead's ruling and a test convention
  only. It does not decide proposal decision 4 (whose voice seeds the system).* `[L N7, T8]`
  1. Each pool row is a (context, response) pair with a `turn_idx`. Each side of a row is one
     utterance of its dialogue, with an utterance index `u`:
     - PersonaChat (`corpus` is `personachat`): context `u = turn_idx`, response
       `u = turn_idx + 1`.
     - EmpatheticDialogues (`corpus` is `empatheticdialogues`): context `u = turn_idx − 1`,
       response `u = turn_idx`.
  2. A dialogue's lines are its utterances in order of `u`, one line per distinct `u`. If two
     rows give different text for the same `u`, the build must stop with an error.
  3. The class comes from the utterance index, not from the line's place in the list: `u` odd
     is class `seed`; `u` even is class `partner:human`. The odd utterances belong to the
     speaker who answers the dialogue's opening line (the replying side).
  4. A dialogue whose first row has an unusual `turn_idx` is kept. Its utterance indexes
     simply start later, and rule 3 still gives each line the right speaker.
  5. The builder records the rule and the counts per corpus and per first `turn_idx` in
     `CORPUS_MANIFEST.json`.
  6. Basis for rule 1. The pool's own builder,
     `mercy_model_v4/experiments/ctp/pool/build_pool.py`, documents the utterance-index
     rule. Its `parse_personachat` puts the two tab fields of each source line into one list
     of turns and writes row `k` as `(turns[k], turns[k+1])` with `turn_idx = k`. Its
     `parse_ed` sets `turn_idx` to the source's `utterance_idx` of the context, and that
     index counts from 1. So counting from 0 the rule is rule 1.

     The rule was verified against the raw corpus files on 2026-11-19, by
     `scripts/build_pool_sample.py --role-evidence` and again by an independent review with
     its own code: `u` is odd exactly when the line is by the replying side on 95,166 of
     95,166 EmpatheticDialogues lines and on 162,064 of 162,064 PersonaChat lines.

     Pool counts (the builder counts them again on every run and writes them into
     `CORPUS_MANIFEST.json`): PersonaChat, 10,907 dialogues, all starting at `turn_idx` 0
     with step 1, and in all 140,250 pairs of neighbouring rows the later context equals the
     earlier response; EmpatheticDialogues, 23,078 dialogues, step always 2, neighbouring
     rows never chained, first `turn_idx` 1 in 23,041 dialogues, 2 in 21, 3 in 9, 4 in 6 and
     6 in 1.

     **The pool's `direction` field must not be used to set the class.** It is wrong on 32
     rows: the rows of the 28 EmpatheticDialogues dialogues that start at an even `turn_idx`
     (64 lines). There the context is by the replying side and the response by the side that
     opened the dialogue. A rule by the line's place in the dialogue's list is wrong on the
     same 64 lines. Rule 3 is right on all of them.
- **S19.5** Pool lines are logged with `learn` `now`, session
  `"pool:" + corpus + ":" + dialogue_id`, `turn` = `u`, in rank order and then `u` order.
  Provenance is `{"source": the sample file's path relative to the folder, "sha256": that
  file's hash, "row": the zero-based number of the line in the sample file}`. `[L N7]`
- **S19.6** A pool sample file has one JSON object per line with the keys `corpus`,
  `dialogue_id`, `utt`, `class`, `text`. `utt` is the utterance index `u`, an integer.
  `class` is `seed` or `partner:human` (S19.4 rule 3). `text` is the pool's string,
  unchanged. Dialogues are in rank order (S19.3) and, within a dialogue, lines are in order
  of `u`. **The exact byte form:** each line is

  ```
  json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
  ```

  encoded as UTF-8 and followed by one LF (`"\n"`). The last line has its LF too. There is
  no CRLF, no blank line and no byte-order mark. With sorted keys a line reads
  `{"class":…,"corpus":…,"dialogue_id":…,"text":…,"utt":…}`. Loaders split on LF only:
  `data.decode("utf-8").split("\n")`, whose last element must be `""`. They never use
  `splitlines()`, which also splits on other characters. (The seed file is different: it
  has CRLF line ends and is split with `splitlines()`, S19.1.) `[D 13; L G9]`
- **S19.7** Cue lines are never taken in as corpus: corpus intake (S16.6) logs none of them.
  A direct call of `walk` takes a cue's words as the partner line and neither logs nor
  learns it. A scripted session may use a cue line as a script entry (S16.2). The line is
  then logged in that session's own copy of the log and, if its class is `partner:human`,
  learned when it is answered (S16.3). `[L approved plan §5]`
- **S19.8** **Manifests and loaders.** Every corpus loader reads the raw bytes of its file
  and checks their sha256 against `corpus/CORPUS_MANIFEST.json` before decoding. It raises
  on a mismatch. The value to compare with is the `sha256` of the row of `files` whose
  `file` is the corpus file's path relative to the folder. After the check a pool loader
  decodes UTF-8 and splits on LF only (S19.6); the seed loader follows S19.1.

  Both manifests are written by the two prep scripts at step 0c, in this byte form:
  `json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"`, encoded as UTF-8,
  LF line ends. Paths in them use `/`.

  **`corpus/CORPUS_MANIFEST.json`** is written by two scripts. `scripts/vendor_copy.py` adds
  the section `seed` and the seed file's row in `files`. `scripts/build_pool_sample.py` adds
  the section `pool` and three rows in `files`. Each script refuses to replace a section
  that exists, and either run order gives the same bytes. Layout:

  ```
  {
    "format": "parta-corpus-manifest-v1",
    "files":  [ {"file", "section", "sha256", "bytes", "lines"}, … ],
    "seed":   { … },
    "pool":   { … }
  }
  ```

  - `files` has one row per corpus file (four rows), sorted by `file`. `file` is the path
    relative to the folder (`corpus/pool_cues_v1.jsonl`). `section` is `"seed"` or `"pool"`.
    `sha256` and `bytes` are of the raw file. `lines` is the number of lines.
  - `seed` has the keys `written_by`, `file`, `source`, `class_rule`, `load_rule`, `lines`,
    `blank_lines`, `crlf`, `bare_lf`, `chars_without_line_ends`, `ascii_only`, `line_ends`.
    The counts are taken from the bytes of the seed file.
  - `pool` has the keys `written_by`, `source`, `source_sha256`, `source_bytes`,
    `source_rows`, `source_dialogues`, `rank_rule`, `index_rule`, `class_rule`, `line_rule`,
    `file_form`, `load_rule`, `evidence`, `whole_pool`, `outputs`.
  - `pool.outputs` maps each of the three sample files to an object with the keys `use`,
    `ranks` (`[first rank, last rank]`), `dialogues`, `lines`, `min_lines_required` (1000
    for the cue file, 0 for the other two), `lines_by_class`, `bytes`, `sha256`,
    `first_dialogue`, `last_dialogue` (each `{"corpus", "dialogue_id", "digest"}`) and
    `by_corpus`.
  - `pool.whole_pool` and each `by_corpus` map a corpus name to a counts object with the
    keys `dialogues`, `pool_rows`, `lines`, `lines_by_class`, `first_turn_idx`,
    `step_between_neighbouring_rows`, `neighbouring_rows_that_share_an_utterance`,
    `direction`, `lines_whose_class_differs_from_list_position_parity`,
    `dialogues_with_such_lines`, `lines_with_no_letter_or_digit`. The four that are maps
    (`lines_by_class`, `first_turn_idx`, `step_between_neighbouring_rows`, `direction`) have
    string keys.

  **`parta/vendor/VENDOR_MANIFEST.json`** is written by `scripts/vendor_copy.py`. Layout:

  ```
  {
    "format":      "parta-vendor-manifest-v1",
    "step":        "0c",
    "written_by":  "scripts/vendor_copy.py",
    "source_root": a sentence naming the repository root,
    "notes":       [ three sentences ],
    "files":       [ {"file", "source", "sha256", "bytes", "role", "note"}, … ]
  }
  ```

  - `files` has five rows in the order of the table of S20.3. `file` is the copy's path
    relative to the folder (`parta/vendor/mercy_v5_min/events.py`). `source` is the
    original's path relative to the repository root. `sha256` and `bytes` are of the raw
    file. `role` is `"vendored, verbatim"`.
  - The vendor loader compares each vendored file's sha256 with its row before loading it
    (S20.3).

  A loader needs only `format` and the rows of `files`. The other keys are the record of how
  the files were made. With `sort_keys` the keys of every object are written in sorted
  order, not in the order shown above. `[L G9]`

---

## S20 · Modules, and rules that bind scripts and checks

- **S20.1** The package is `parta/`. One module per section:

| Module | Holds | Section |
|---|---|---|
| `symbols` | the constants of S20.2 | S2 |
| `paths` | folder root, local data folder, `new_run_dir` (refuses an existing folder) | S3.14 |
| `rng` | `Stream`, the chooser, `shuffle` | S11 |
| `log` | `LineLog` over the vendored `EventLog` | S3 |
| `intake` | `intake`, `rebuild`, `fold` | S4 |
| `tables` | `Tab`, `ClassTables`, `Tables`, `learn_line`, `Replayer`, `build_tables`, canonical bytes | S3.9, S5, S6 |
| `estimator` | `P`, `H` | S7 |
| `walk` | `G`, `seed_candidates`, `walk`, `exact_prob` | S8, S9, S10 |
| `ledger` | rows, footprint, whole-line flags, `build_record`, `append_record` | S12, S15 |
| `switches` | `SourceIndex`, `min_switches` | S13 |
| `surface` | `restore` | S14 |
| `driver` | `RunConfig`, corpus intake, the scripted step | S16 |
| `voice` | bpc, D, `equalise`, block statistic, permutation test | S17 |
| `corpus` | hash-checked loaders | S19 |
| `checks` | `c0()` … `c10()`, defined by `PREREG.md` | S0.4 |
| `vendor/load` | hash-checked loading of the vendored files | S20.3 |

- **S20.2** Names and signatures. A builder may add private helpers but must keep these.

  ```
  symbols   START = "<START>"; END = "<END>"
            CLASSES = ("seed", "self", "partner:human", "partner:llm")
            LEARNED_CLASSES = ("seed", "partner:human")
            TABLES_FORMAT = "parta-tables-v1"; RECORD_FORMAT = "parta-reply-v1"
            STREAM_PREFIX = "parta-core-v1"; W_SCALE = 2 ** 32; DEFAULT_MAXLEN = 40
  rng       Stream.for_walk(run_seed, turn, walk=0);  Stream.labelled(run_seed, label)
            Stream.key_hex;  Stream.draws;  Stream.below(total) -> int
            StreamChooser(stream).choose(weights, total) -> int
            shuffle(items, stream) -> list
  log       LineLog(path)
            LineLog.append_line(text, cls, session, turn, *, learn, answers=None,
                                status=None, provenance=None) -> Event
            LineLog.events() -> list[Event]          (a fresh read from disk)
  intake    intake(text) -> Intake(words, forms, seps);  rebuild(forms, seps) -> str;  fold(piece) -> str
  tables    learn_line(tables, lid, cls, text) -> None
            Replayer();  Replayer.tables;  Replayer.pending;  Replayer.apply(event) -> None
            build_tables(events) -> Tables
            canonical_bytes(tables) -> bytes;  tables_sha256(tables) -> str;  from_canonical(b) -> Tables
            voice_vocab(tables) -> frozenset[str]
  estimator P(tab, w, ctx, exact=False) -> float | Fraction
            H(tab, words, cut_fwd=False, cut_bwd=False) -> dict
  walk      G(tab, ctx, tau) -> (list[(symbol, W)], T) | None
            seed_candidates(partner_words, tables) -> list[(word, w_int, df)]
            walk(tables, partner_words, *, tau, seed_mode, maxlen, chooser) -> WalkResult
            WalkResult: status, words, seed_word, seed_pos, seed_reason, seed_candidates, N,
                        cut_fwd, cut_bwd, rows, draws
            exact_prob(tables, words, seed_word, tau, maxlen) -> Fraction
  ledger    ledger_for_path(tables, words, seed_pos, tau, cut_fwd=False, cut_bwd=False) -> list[dict]
            footprint(rows) -> int;  depth1_total(rows) -> int
            whole_line_flags(tables, words) -> dict
            build_record(tables, result, cfg, *, reply_id, answers, text, fallbacks, from_heard,
                         rng, events_before, tables_hash=None) -> dict
                         (called before the reply is applied, so the tables are those the walk read;
                          `rng` is the object of S15.2; `tables_hash` may pass a cached hash, S15.3)
            append_record(path, record) -> None
  switches  SourceIndex(lines, classes);  min_switches(words, index, open_start=False, open_end=False) -> dict
  surface   restore(tables, words, cut_fwd=False, cut_bwd=False) -> (text, fallbacks, from_heard)
  driver    RunConfig(run_seed, tau, seed_mode, maxlen=40)
            intake_corpus(log, replayer, items) -> None
            scripted_step(log, replayer, entry, cfg, ledger_path) -> dict
            run_script(log, replayer, script, cfg, ledger_path) -> list[dict]
  voice     train(items, name) -> VoiceModel;  chars(text) -> int
            bpc(model, items) -> float | None;  D(items, voice_model, heard_model) -> float | None
            equalise(items_a, items_b, stream) -> (list, list, info)
            block_statistic(blocks, labels, train_ids, test_ids, stream) -> float
            permutation_test(blocks, labels, train_ids, test_ids, B, run_seed, label) -> dict
  corpus    load_seed();  load_pool_sample();  load_cues();  load_voicecheck()
  errors    WalkInvariantError;  VoiceLeakError;  ValueError for S18.16, for log refusals and
            for the direct calls of S7.9, S12.10, S13.2, S17.9 and S17.10
  ```

- **S20.3** **Vendored files.** Five files are copied byte for byte into `parta/vendor/`, with
  their sha256 in `VENDOR_MANIFEST.json`. The loader checks each hash before loading and
  raises on a mismatch. `[L approved plan §2]`

| Vendored file | sha256 | Note |
|---|---|---|
| `mercy_v5_min/events.py` | `bff13d9bc5d07c141ecae921ac8749794d092ceecb1ea3b29133849ab1aa76fb` | imports `.contracts`, so both sit in one sub-package |
| `mercy_v5_min/contracts.py` | `30498d28bf15d3e4fb38df15b2e23fdaee5a3247867d9babd7538651fbb0ab18` | |
| `identity_prior/letter_prior.py` | `03822730609b9694466cc02aff889ea32a52231878d52cbf47dcc38020bba528` | does `from alphabet import …`; the loader places `alphabet` in `sys.modules` only while this file loads |
| `identity_prior/alphabet.py` | `2288a63256375a5b8ccf1a6def135db10ef87ffa7264bf1656ccda4ce499e27c` | |
| `megahal_port/segment.py` | `a139b8c7426194ddcb00d02996285e540374fc32e9050cad4e03ec9d275e1644` | the only thing taken from the port `[L R8g]` |

  These hashes are of the source files as they stood on 2026-11-19 (recomputed that day).
  `scripts/vendor_copy.py` makes the copies and writes the manifest at step 0c. The
  manifest is `parta/vendor/VENDOR_MANIFEST.json`; its layout is in S19.8. Vendored files
  are never edited.
- **S20.4** **Oracles.** The executed oracles are `oracles/ref2.py` and
  `oracles/v3check_rederive3/core.py` and `walks.py`. They are fed the package's word tuples,
  never raw text, because their tokenisers differ from S4. `ref2.py` uses the sentinels `<s>`
  and `</s>`, so a sentinel map is applied; it is executed with its output captured. `walks.py`
  needs `sys.modules["core"]` set only while it loads. For the checker's `exact_prob` the
  heard table is empty and `beta = 0`. The code that loads the oracles is test code. It
  lives under `tests/`, never under `oracles/`, and it is not a module of the package. It
  checks each oracle file's sha256 against `oracles/ORACLE_MANIFEST.json` before it executes
  the file. `oracles/` is closed at the stage-1 freeze, like `corpus/`: no file is added to
  either folder afterwards, and `freeze.py check` reports one as extra. `[L T18, T19, G6]`
- **S20.5** Attestation and surface-coverage checks use an index that test code builds
  straight from the raw corpus lines with the vendored `segment()`. They never read the
  package's tables. A separate check compares the package's counts and source lists with the
  checker's `ClassTables` cell by cell. `[L T4]`
- **S20.6** X is checked against two exact test-side searches that never skip and both take
  open boundaries: enumeration of cut subsets, and a best-path minimum over (line, position)
  assignments. `[L T3]`
- **S20.7** Exhaustive enumeration of the walk in checks uses a guard of 3 words per
  direction on small corpora. Package results are compared with the checker's `exact_prob`
  only on replies no split of which reaches the guard (S10.15). `[L T2]`
- **S20.8** Every script under `scripts/` does its standard-library imports first. Then it
  inserts the folder root at the front of `sys.path`, if the root is not already on it. Only
  after that does it import anything from the folder (`parta`, `freeze`). The insert is
  needed because `-I` leaves the script's folder off `sys.path`. The order is needed because,
  once the folder root is first on `sys.path`, a file in the root with the name of a
  standard-library module would otherwise be imported in its place. The one exception is
  `scripts/copy_oracles_0a.py`: it was written and run at step 0a, imports only the standard
  library, makes no insert, and is not edited. Under pytest there is no script to make the
  insert: the line `pythonpath = .` of `pytest.ini` puts the folder root on `sys.path` for
  the tests (S20.9). `[L T21, G5, G9]`
- **S20.9** The first statement of `run_checks.py` and `child_determinism.py` records
  `sys.modules` (name and file). Both install a `sys.addaudithook`: a file opened for writing
  outside the folder and the local data folder, or any socket event, makes the run VOID.
  Child processes install the same hook and report their counts. The module audit applies
  only to modules loaded after that first record; the start-up set is written into the result
  and must equal the list frozen in the prereg.

  Pytest is for development only. It runs from the folder, under the pinned interpreter
  and its flags, with these settings:
  - the environment variable `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, set on the command line;
  - `--basetemp "<local data folder>/pytest_basetemp"`, on the command line;
  - in `pytest.ini`: `testpaths = tests`,
    `addopts = -p no:cacheprovider -p no:capture -p no:logging` and `pythonpath = .`.

  `-p no:cacheprovider` stops pytest writing a `.pytest_cache` folder into the folder.
  `-p no:capture` turns pytest's output capture off. With capture on, pytest 8.4.2 on this
  machine makes temporary files in `%TEMP%`, calls `socket.gethostname()` and starts
  `cmd.exe`; those are a write outside the two allowed folders, a socket event and an extra
  process. So test output is printed, not captured, and the fixtures `capsys` and `capfd`
  cannot be used: a test that asks for one fails at set-up with `AttributeError`.
  `-p no:logging` turns pytest's logging plugin off. That plugin opens
  the null device for writing once at start-up, which is an open for writing outside the
  two allowed folders. So the fixture `caplog` cannot be used either: reading its records
  raises `KeyError`. Pytest deletes its `--basetemp` folder at every start, so that folder
  must be the `pytest_basetemp` subfolder and never the local data folder itself. The
  pytest path skips the module audit and says so. `[L T1, T20, G5]`
- **S20.10** Results are byte-reproducible only on the pinned interpreter. `math.log` and
  `math.log2` come from the platform's maths library, and `str.lower`, `str.isalnum` and NFKC
  depend on the Unicode tables (14.0.0 here). Every result records `sys.version`,
  `sys.platform`, `sys.getwindowsversion()[:3]` and `unicodedata.unidata_version`.
  `platform.platform()` and `platform.uname()` must not be called: on this machine they
  call `socket.gethostname()` and start `cmd.exe`, which S20.9 counts as a socket event and
  an extra process. `[L T22]`
- **S20.11** Every check names its exact inputs in `PREREG.md`: corpus, row ranges of cue
  files, literal strings, sizes and seeds. `[L N13, T11]`

---

## S21 · Worked example: the four-reply corpus

- **S21.1** Every number below was recomputed on 2026-11-19 with the pinned interpreter by
  `C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/parta_0b_buildspec/spec_check.py`
  (output beside it in `spec_check_output.txt`). That script was written from this text. In
  the same run it agreed with `oracles/ref2.py` (stdout equal to `ref2_output.txt`; `P` and
  bits per word exactly equal on the tiny corpus) and with the checker's `ClassTables`
  (cell by cell on four small corpora), `G` and `exact_prob` (differences at most 6e-17). It
  is a reader's check, not the record (S0.5). A value marked † is printed in the proposal,
  as a decimal where a fraction is shown here. The others are added here.

**The corpus.** Four exchanges. The replies are class `seed` (the voice). The cues are class
`partner:human`.

```
line 1   cue: do you like dogs      reply: i love my dog
line 2   cue: do you like cats      reply: i love my cat
line 3   cue: what is your name     reply: my name is hal
line 4   cue: do you like tea       reply: i like green tea
```

In S21.2 to S21.6 only the four replies are learned; "line k" is reply k. Logged alone in
that order their ids are `E00000000` to `E00000003`.

- **S21.2** **Scoring estimator** (forward voice table): `V = 12`†, `n_0 = 20`†, `q_0 = 12`†,
  floor `1/13`†.

| Quantity | Exact | Decimal |
|---|---|---|
| `P(dog)` (empty context) | 25/416 | 0.060096† |
| `P(dog` given `my)` | 491/2496 | 0.196715† |
| `P(dog` given `love my)` | 1739/4992 | 0.348357† |
| `P(name` given `love my)` | 491/4992 | 0.098357† |
| `P(zebra` given `love my)` | 3/416 | 0.007212† |
| sum over the 12 types and the unknown bucket at `love my` | 1 | 1.000000† |

- **S21.3** **Bits per word** (S7.6):

| Words | Cut | `terms` | `bits` | `bits_per_word` |
|---|---|---|---|---|
| `i love my dog` | none | 5 | 3.698222 | 0.739644 (0.74†) |
| `i love my name is hal` | none | 7 | 6.295531 | 0.899362 (0.90†) |
| `my dog is green` | none | 5 | 20.428024 | 4.085605 (4.09†) |
| `i love my` | forward | 3 | 1.833974 | 0.611325 |
| `love my dog` | backward | 4 | 5.815893 | 1.453973 |
| `love my` | both | 2 | 3.951645 | 1.975822 |

  The last three rows only illustrate S7.7 on given cut flags. They are not outputs of a walk
  at `maxlen = 40`. In the row cut at the backward end, `love` is scored from the empty
  context and `my` from `(love)`.
- **S21.4** **Generation estimator** at the forward context `(love, my)`. Here `n1 = 3`
  (`my` is followed by `dog`, `cat`, `name`), `n2 = 2`, `q2 = 2`.

| `tau` | `T` | `cat` | `dog` | `name` |
|---|---|---|---|---|
| 0/1 | 6 | W 3 = 1/2† | W 3 = 1/2† | not a candidate (0†) |
| 1/2 | 18 | W 8 = 4/9 (0.4444†) | W 8 = 4/9 (0.4444†) | W 2 = 1/9 (0.1111†) |
| 1/1 | 12 | W 5 = 5/12 (0.4167†) | W 5 = 5/12 (0.4167†) | W 2 = 1/6 (0.1667†) |

  Sampler check (S11): the stream for run seed `dev-20261119`, turn 0, walk 0 has key
  `7ef969b61272a954c751937971dc2f133b43c867599f9253e01e0d52b94e0004`. Block 0 is
  `96caeba171251a90063f6de46502ff6bb9fee202de274cf616aa3cf03426211a`, so
  `u = 200437822490169100859089834050972745579` and `below(12) = 7`. With the weights
  `[cat 5, dog 5, name 2]` that draw gives index 1, `dog`.
- **S21.5** **Walk probabilities** of `i love my name is hal`:
  - From `START` at `tau = 1`: `3/4 · 2/3 · 1 · 1/6 · 1 · 1 · 1 = 1/12`† (0.0833†). At
    `tau = 0` the fourth step is 0, so the probability is 0†.
  - Seeded, `tau = 1`: seed `i` 1/9†, `love` 1/6†, `my` 1/9†, `name` 1/3†, `is` 1/3†,
    `hal` 1/3†. Seeded, `tau = 0`: 0 for every seed.
  - `i love my dog`, seeded: at `tau = 1`, `i` 5/18, `love` 5/12, `my` 5/18, `dog` 5/6; at
    `tau = 0`, 1/3, 1/2, 1/3, 1.
  - Enumerating every branch of a walk from `START` at `tau = 1` gives 7 replies with total
    probability 1.
- **S21.6** **The two ledgers** of `i love my name is hal` at `tau = 1`. `(Lk, p)` means
  line k, position p. The `p` column shows the row's `[W, T]` as `W/T`, not reduced. A † on
  a support cell means the proposal prints its line numbers; the positions are added here.

  Walk from `START` (S12.11: `START` has no row):

| `i` | `sym` | `dir` | `depth` | `ctx` | `support` | `p` | `draw` | `first_fwd` |
|---|---|---|---|---|---|---|---|---|
| 1 | `i` | fwd | 1† | `START` | (L1,1) (L2,1) (L4,1)† | 3/4 | 0 | true |
| 2 | `love` | fwd | 2† | `START i` | (L1,2) (L2,2)† | 10/15 | 1 | false |
| 3 | `my` | fwd | 2† | `i love` | (L1,3) (L2,3)† | 6/6 | 2 | false |
| 4 | `name` | fwd | 1† | `love my` | (L3,2)† | 2/12 | 3 | false |
| 5 | `is` | fwd | 2† | `my name` | (L3,3)† | 2/2 | 4 | false |
| 6 | `hal` | fwd | 2† | `name is` | (L3,4)† | 2/2 | 5 | false |
| 7 | `END` | fwd | 2† | `is hal` | (L3,5)† | 2/2 | 6 | false |

  `depth1_total = 2` (`i` and `name`). **`footprint = 1`**† (`name`; `i` is the first forward
  step). For `i love my dog` from `START`: `depth1_total = 1`, `footprint = 0`.

  Seeded walk, seed `name` (position 4). The `ctx` of a backward row is in backward reading
  order.

| `i` | `sym` | `dir` | `depth` | `ctx` | `support` | `p` | `draw` | `first_fwd` |
|---|---|---|---|---|---|---|---|---|
| 0 | `START` | bwd | 2† | `love i` | (L1,0) (L2,0)† | 9/9 | 7 | false |
| 1 | `i` | bwd | 2† | `my love` | (L1,1) (L2,1)† | 6/6 | 6 | false |
| 2 | `love` | bwd | 1† | `name my` | (L1,2) (L2,2)† | 2/6 | 5 | false |
| 3 | `my` | bwd | 2† | `is name` | (L3,1)† | 2/2 | 4 | false |
| 4 | `name` | seed | 0† | | (L3,2)† | null | 0 | false |
| 5 | `is` | fwd | 1† | `name` | (L3,3)† | 1/1 | 1 | true |
| 6 | `hal` | fwd | 2† | `name is` | (L3,4)† | 2/2 | 2 | false |
| 7 | `END` | fwd | 2† | `is hal` | (L3,5)† | 2/2 | 3 | false |

  `depth1_total = 2` (`love` and `is`). **`footprint = 1`** (`love`; `is` is the first forward
  step and is not counted). The first backward step, `my`, has a two-symbol context and is
  depth 2. The proposal's sentence "the first sampled word of a walk has one context symbol
  and is depth 1" does not fit this row. S12.6 does.

  With seed `my` (position 3): the seed row's support is (L1,3) (L2,3) (L3,1); `love` is
  depth 1 backward; `name` is depth 1 forward with `first_fwd` true. `footprint = 1`.
- **S21.7** **X** over the four seed lines:

| Words | Ends | X | Runs of the left-to-right pass, with holders `(line, start position)` |
|---|---|---|---|
| `i love my name is hal` | closed | 1† | `START i love my` (L1,0) (L2,0) / `name is hal END` (L3,2) |
| `i love my dog` | closed | 0† | `START i love my dog END` (L1,0) |
| `my name is hal` | closed | 0 | `START my name is hal END` (L3,0) |
| `i love my` | closed | 1 | `START i love my` (L1,0) (L2,0) / `END` (every line, position 5) |
| `i love my` | forward end open | 0 | `START i love my` (L1,0) (L2,0) |
| `i love zebra` | closed | undefined | reason `missing_symbols`, missing `[zebra]` |
| (no word) | closed | 1 | `START` / `END` |
| (no word) | both open | undefined | reason `empty_sequence` |

  Other fixtures, same script:
  - Overlapping pair, seed lines `a b c d e` and `x b c d y`: from `START` at `tau = 0` each
    of `a b c d e`, `a b c d y`, `x b c d e`, `x b c d y` has probability 1/4 (the proposal
    prints 0.25 for `a b c d y`).
    `X(a b c d y) = 1`†, runs `START a b c d` (line 1) / `y END` (line 2). Its footprint is 0.
  - Mixed example, voice `a b z`, heard `d b c`, words `a b c`: over the seed line alone X is
    undefined†, missing `[c]`. Over seed and heard lines together X = 1†, runs `START a b`
    (voice line) / `c END` (heard line). The seed row for `b` has the support (voice line, 2)†.
  - Guard cuts, one seed line `a b c d e f g`. From `START` with `maxlen = 4`: `a b c d`,
    probability 1, `cut_fwd`, X = 0 (it would be 1 with the end closed), H 0.479267 over 4
    terms, text `a b c d` with fallback `["sep", 4]`. Seed `d` with `maxlen = 2`:
    `b c d e f`, probability 1, both ends cut, X = 0 (2 with both ends closed), H 0.999906
    over 5 terms, fallbacks `["sep", 0]` and `["sep", 5]`.
  - One seed line `a b a`, `tau = 1`, `maxlen = 4`, from `START`: `a b a` 9/16 with X = 0;
    `a` 1/4 with X = 1; the cut reply `a b a b` 3/16 with X = 1 (2 with the end closed). The
    three sum to 1.
- **S21.8** **Seed rule.** Log the eight lines as cue 1, reply 1, cue 2, reply 2, … with
  `learn` `now`. Then `N = 8`, the cues are `E00000000`, `E00000002`, `E00000004`,
  `E00000006` and the replies `E00000001`, `E00000003`, `E00000005`, `E00000007`.

| Partner line | Candidates `(word, w_int, df)` | Result |
|---|---|---|
| `do you like birds` | `(like, 2524524503, 4)`; idf 0.587787 | reason `drawn`; at `tau = 0` the reply is `i like green tea` with probability 1 |
| `dogs` | none | reason `no_voice_word`; walk from `START`; at `tau = 0` each seed line has probability 1/4 |
| `my dog` | `(dog, 6459963230, 1)`, `(my, 3482918758, 3)`; idf 1.504077 and 0.810930 | `P(seed = dog) = 6459963230 / 9942881988 = 0.649707` |

  With seed `dog` the forward half is empty: `END` is drawn first (`first_fwd`, depth 1),
  `f_1 = END`, and the first backward row is `my` with context `(END, dog)` at depth 2.

  A single seed line `a b` with the partner line `a b`: both candidates have `w_int = 0`
  (`N = 1`, `df = 1`), so the draw is uniform, reason `uniform_all_zero`. Either seed gives
  the reply `a b`.
- **S21.9** **Canonical bytes.** One seed line `Yes.` logged as `E00000000`. Its canonical
  bytes are 1,068 bytes with sha256
  `e1bb762b16051bdec6854ea1862f8417063f45050c47fe62073c678b8856c8ea`:

  ```
  {"N":1,"case":[["seed","yes","Yes",1,"E00000000",1]],"cells":[["seed","bwd",0,[],"<START>",1,[["E00000000",0]]],["seed","bwd",0,[],"yes",1,[["E00000000",1]]],["seed","bwd",1,["<END>"],"yes",1,[["E00000000",1]]],["seed","bwd",1,["yes"],"<START>",1,[["E00000000",0]]],["seed","bwd",2,["<END>","yes"],"<START>",1,[["E00000000",0]]],["seed","fwd",0,[],"<END>",1,[["E00000000",2]]],["seed","fwd",0,[],"yes",1,[["E00000000",1]]],["seed","fwd",1,["<START>"],"yes",1,[["E00000000",1]]],["seed","fwd",1,["yes"],"<END>",1,[["E00000000",2]]],["seed","fwd",2,["<START>","yes"],"<END>",1,[["E00000000",2]]]],"df":[["yes",1]],"format":"parta-tables-v1","learned":[[0,"E00000000"]],"lines":[["seed","E00000000",["yes"]]],"said":[],"sep":[["seed","<START>","yes","",1,"E00000000",0],["seed","yes","<END>",".",1,"E00000000",1]],"totals":[["seed","bwd",0,[],2,2],["seed","bwd",1,["<END>"],1,1],["seed","bwd",1,["yes"],1,1],["seed","bwd",2,["<END>","yes"],1,1],["seed","fwd",0,[],2,2],["seed","fwd",1,["<START>"],1,1],["seed","fwd",1,["yes"],1,1],["seed","fwd",2,["<START>","yes"],1,1]]}
  ```

  (The block above is one line with no trailing newline.) The ten cells are those of S5.10.
  Every walk gives `yes`; restoration gives `Yes.`; X = 0.
- **S21.10** **Surface.** `CASE[hal] = {HAL: 3, Hal: 1}` restores `HAL`. A 1–1 tie between
  `Hal` (first seen in line `E00000000`) and `HAL` (`E00000001`) restores `Hal`. A voice
  entry wins over a more frequent heard entry: voice `hello there`, heard `Hello, there`
  three times, restores `hello there`. `intake("don't")` gives the words `don`, `t` and the
  separators `""`, `'`, `""`. `normalize("  Hello,  World!\n\t2nd ")` is `hello# world# #nd`,
  17 characters.

---

## S22 · Open issues resolved

Issue ids are those of `design/EXPLORE_3_SPEC_ISSUES_AND_PREREG_CONVENTIONS.md` (R = outside
review items, N = further gaps) and `design/DESIGN_PLANNER.md` (E1, E2).

| Id | Issue | Rule the core follows | Clause |
|---|---|---|---|
| R3 | "X is defined for every walked reply" contradicts the mixed example | X over a source set is defined only if the set is not empty, the sequence is not empty and every word is in a source line. This is checked before the pass. Otherwise the result is undefined with a reason and the missing words, never a count. | S13.4 |
| R4 | First-step depth is wrong for the backward half | Only the first forward step has one context symbol. The first backward step has two and is depth 2 when attested. The footprint leaves out only the first forward step. | S12.6, S12.7 |
| R8b | Guard-cut rules untested; pseudocode differs from prose | Cuts are recorded per direction. A cut end leaves its boundary symbol off the scored sequence, and X starts from every position holding the first symbol. An undefined step is an internal error, never a cut. | S10.8, S10.9, S13.5, S13.6 |
| R8d | "Ties by fixed order" is unnamed | Most frequent form or separator; a tie goes to the one first seen in log order. The first-seen place is stored with each count. | S4.9, S14.4 |
| R8g | Drift from the port's prereg | The core inherits nothing from the port except `segment()`, copied byte for byte. The port's results are not evidence for it. The port's D6 (empty model gives no text plus a status flag) is adopted on purpose. | S20.3, S10.2 |
| N3 | Fold function and word boundary unnamed | A word piece is a run of `str.isalnum()` characters. Fold is `str.lower()`, once per piece. Words are never re-segmented. | S4.1, S4.2, S4.6 |
| N4 | Random seed and sampler unspecified | A sha256 counter stream keyed by run seed, turn and walk index; exact integer draws by rejection; candidates sorted; fixed draw order; no `random`. | S11, S8.3, S8.4 |
| N5 | Line id and log order | Line id is the event id `"E%08d"` of the zero-based file position. Log order is file order. A log whose ids do not match positions is refused. | S3.5, S3.12 |
| N6 | Log record fields differ from `events.py` | The ten fields of the vendored event, with class in the payload and `observed_at` a logical clock. | S3.2, S3.3 |
| N7 | Class of seed lines from a non-dialogue seed | Every line of the 349-line seed is class `seed`. In the pool sample the class comes from the utterance index (T8). A test convention only. | S19.2, S19.4 |
| N8 | Empty line, empty voice | A wordless line is logged and adds nothing, not even to `N`. A wordless partner line gives a walk from `START`. An empty voice gives no text and status `no_voice`. | S3.13, S5.9, S9.6, S10.2 |
| N9 | When a partner line is learned | The `learn` field: `now`, `on_answer` or `never`. Replay needs no inference. | S3.6, S3.9 |
| N10 | "Byte-identical" undefined | One canonical JSON form with a sorted row list for every field and a format version. No floats in tables. | S6 |
| N11 | Length guard and the seed word | `maxlen` counts sampled words per direction; the seed, `START` and `END` are not counted; the test runs before each draw. | S10.7 |
| N12 | H for a cut reply | H is taken over the symbols the walk drew, with the scope recorded. | S7.7, S7.8 |
| N13 | 6.1 names no corpus or sizes; three rules had no check | Every check names its exact inputs in the prereg (T11). The seed rule, the `f_1 = END` rule and "X undefined" are stated here as rules a check can test. | S20.11, S9, S10.5, S13.4 |
| N14 | Surface checked only at `beta > 0`; no round-trip check | A surface property at `beta = 0` and a lossless rebuild property. | S14.7, S4.4 |
| N15 | Bits per character of what | Over normalised characters (28 symbols), stated as such. | S17.2 |
| N16 | Seeding against the no-echo rule | A switch: seed from an input word, or no seed. Both are built. No ruling on decision 6 is needed. | S9.8 |
| N17 | "Voice vocabulary" undefined | Words with a count in the forward table of class `seed`; `END` excluded. `V` for the floor includes `END`. | S5.14 |
| E1 | Seed weights are real numbers | `w_int = floor(idf · 2^32 + 0.5)`; if all are 0, each weight is 1. | S9.3, S9.5 |
| E2 (as amended by T9) | A permutation null on text with no conversations | None is made. For seed text against pool text only D is reported (mean over 10 subsample seeds), with no p-value, because the 349 seed lines are one source and no valid block permutation exists. | S17.11 |

---

## S23 · Whose rule is it

- **S23.1** **The lead's rulings** (not in the proposal, or different from it):

| Ruling | Clause | Id |
|---|---|---|
| Line id is the file position | S3.5 | N5 |
| The `learn` field and the learning schedule | S3.6, S3.9 | N9 |
| Log fields; class in the payload; logical clock | S3.2, S3.3 | N6 |
| Fold is `str.lower()`; words are alphanumeric runs | S4.1, S4.2 | N3 |
| Surface tie goes to the first seen in log order | S4.9, S14.4 | R8d |
| A wordless line is not counted in `N` | S5.7 | N8 |
| Canonical byte form covering every field | S6 | N10, T17 |
| Bits per word for cut replies, with scope | S7.7, S7.8 | N12, T13 |
| Exact-integer sampling; `tau` as a fraction | S8.2, S8.3, S11 | N4 |
| Seed-weight rounding at 2^-32 | S9.3 | E1 |
| Two seed modes | S9.8 | N16 |
| Length guard counts per direction, test before the draw | S10.7 | N11 |
| Cut flags per direction; undefined step is an error | S10.8 | R8b |
| `exact_prob` takes `maxlen` | S10.15 | T2 |
| Row index over the scored sequence | S12.2 | T13 |
| First-step rule corrected; footprint | S12.6, S12.7 | R4 |
| Whole-line flags on cut replies; an empty reply matches no line | S12.8 | T13 |
| X domain check | S13.4 | R3 |
| Tables hash may be cached | S15.3 | T13 |
| Driver is offline and scripted; `exclude` is a test helper | S16.1, S16.9 | T16 |
| Block bpc; `equalise` walks the whole order | S17.4, S17.6 | T5 |
| D on generated replies is out of scope | S1.5, S17.8 | T7 |
| No p-value for seed text against pool text | S17.11 | E2, T9 |
| The pool class convention | S19.4 | N7, T8 |
| Empty voice gives status `no_voice` (port's D6) | S10.2 | N8, R8g |
| Voice vocabulary is the words of the `seed` forward table, `END` left out | S5.14 | N17 |
| Bits per character are per normalised character (28 symbols) | S17.2 | N15 |
| Lossless rebuild property; a surface property at `beta = 0` in place of the 6.1 Surface row | S4.4, S14.7 | N14 |
| Every line of the 349-line seed is class `seed` | S19.2 | N7 |
| A cut boundary is not looked up in the surface tables; its separator is `""` and it is listed as a fallback (was drafter's choice D 2) | S14.6 | G2 |
| `tau` must be a fraction `a/b` in lowest terms with 0 ≤ a ≤ b; anything else is refused, and the package never reduces it (was drafter's choice D 1) | S8.2 | G3 |
| The actor of a class-`self` line stays `"system"` | S3.2 | G3 |
| Pytest settings: capture off, logging plugin off, `pythonpath = .`, the folder name `pytest_basetemp` | S20.8, S20.9 | G5 |
| The oracle loader lives under `tests/`; `oracles/` is closed at the stage-1 freeze | S20.4 | G6 |
| One subsample per fit is accepted (drafter's choice D 19, listed in S23.2) | S17.9, S17.11 | G8 |
| Rank order of the pool sample; exact byte form of the sample files; manifest layouts; the pool's `direction` field is not used for class; scripts import the standard library first | S19.3, S19.4 rule 6, S19.6, S19.8, S20.8 | G9 |

- **S23.2** **The drafter's choices.** Each fills a gap. The lead confirmed each on
  2026-11-19. The numbers D 1 and D 2 are not in this table: the lead ruled on both (G3 and
  G2), so they are rows of S23.1 and their clauses carry `[L …]` tags. The numbers are not
  reused. D 19 was added after the step-0b review and the lead has accepted it (G8).

| # | Choice | Clause | Why |
|---|---|---|---|
| D 3 | `restore` also returns `from_heard` | S14.3 | So a record shows when heard surface was used. It must be empty for walked replies. |
| D 4 | The seed row's `p` is null; `ledger_for_path` takes `tau` | S12.2, S12.10 | The seed weights are already in the record's `seed` field; the rows can then be rebuilt from the path alone. |
| D 5 | The X result has a `reason`; each holder carries its line's class | S13.7, S13.8 | Three different causes of "undefined" need telling apart. The proposal asks for "every line that holds it and that line's class". |
| D 6 | First-seen is the smallest `(lid, index)`, not the first learned | S4.9 | A line with `learn: on_answer` can be learned after a later line. Log order must not depend on that. |
| D 7 | One `Replayer` applies the schedule; `pending` is outside the tables; `said` comes from the logged reply text | S3.9, S3.10 | Makes the tables a pure function of the log, with one code path for live and replay. |
| D 8 | `H` holds `bits` and `terms` as well as `bits_per_word` and `scope` | S15.2 | The planner's `terms` was not defined. |
| D 9 | The permutation shuffles labels within the train blocks and within the test blocks | S17.10 | Keeps both group sizes in every permutation. With the check of S17.10 (no block without a character) both test groups stay non-empty. The planner did not say. |
| D 10 | `learned` leaves out wordless lines, so `N == len(learned)` | S5.8 | A wordless line must change no table. |
| D 11 | Stream labels; `shuffle` is Fisher–Yates on the stream | S11.1, S11.10 | The voice measure needs seeded orders and the package may not use `random`. |
| D 12 | Every `self` line must answer a partner line, and each partner line is answered once | S3.7, S3.8 | The core has no unprompted reply. |
| D 13 | Pool lines are built by utterance index; the sample file layout | S19.4 rule 2, S19.6 | Needed for T8. The layout and byte form are those `scripts/build_pool_sample.py` writes (S19.6). |
| D 14 | The stream's `turn` is the partner event's ordinal; the reply shares the partner line's `session` and `turn` | S16.3 | Gives every reply in a log its own stream. |
| D 15 | Order of seed reasons; reason `no_voice` | S9.9 | The planner listed the reasons without an order. |
| D 16 | A model remembers its training ids; overlap with either model raises | S17.8 | Enforces rule 2 in code. The proposal names the voice model only. |
| D 17 | `events_before` is the reply event's ordinal | S15.2, S15.3 | Makes `tables_sha256` checkable by replaying a prefix. |
| D 18 | Text that is not valid UTF-8 is refused | S3.15 | The vendored log cannot write it. |
| D 19 | The block statistic uses one subsample per fit; the mean over subsample seeds is kept only for the read-out | S17.9, S17.11 | The planner's C9 is written with one equalising per fit. The proposal's rule 1 asks for several seeds and the mean. |

- **S23.3** Everything tagged `[P …]` restates the proposal. Where a `[P …]` clause and the
  proposal's text seem to differ, the clause is the rule for the core and the difference
  should be reported as an error in this file.
