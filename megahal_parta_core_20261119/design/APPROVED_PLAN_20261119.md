# Plan: build Part A, the attribution core

## Context

Part A is the count-based generator with full provenance specified in sections 1–3.11 and
6.1 of `megahal_study_20261115/PROPOSAL_DETAILED_LOGIC_AND_FORMULAS_20261115.md`. Nothing
of it is built. The conversational part failed its acceptance rule on three independent
checks, so Part A as an attribution instrument is the only piece the evidence supports.

Roy's decisions for this plan (2026-11-19):

- **Scope: core only.** Log, word intake with case/separator channel, source-tagged counts,
  scoring estimator, the walk with its recombination dial, per-word ledger, the
  source-switch measure, bits per character. Borrowing and own-line learning are out.
- **Location:** a new folder at the repo root. The port in `megahal_study_20261115/` and
  its errata are not touched.
- **Text:** the 349-line seed for exact checks, plus a pinned sample of the human pool.

How this plan was made: three read-only explorers mapped the reusable code, the reference
scripts and the open spec issues; one planner drafted the design; two read-only critics
attacked it. Their 30 findings are folded in below. The full design and both critiques are
in `C:\Users\roypo\AppData\Local\Temp\claude\7781c27d8059ffa3\c14a4036-0e92-435e-a738-995438b52a45\tasks\whb7lkabb.output`
(a temp file; step 0a copies it into the new folder).

**What approving this plan authorises: steps 0a and 0b only** (copy the at-risk temp files;
draft the build spec, prereg and fixtures). The build and the one registered run need a
second go from Roy on those drafts, quoted in the prereg. This follows the house rule that
a go to write is not a go to run.

Standing rules that bind the build: no LLM in the internals or the checks; Claude runs no
git; frozen files are never edited (dated amendment beside them); failing runs are kept;
no network; fixes may not add data or hand-written special cases. The proposal file is
shared with Codex and is **not edited**.

---

## 1 · Where things go

- Code and documents: `c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_parta_core_20261119/`
- Logs and large intermediates (outside OneDrive, because the log syncs to disk on every
  append and OneDrive has caused file drift before):
  `C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119/`.
  This folder is not the Desktop shown in Explorer; the report will give the full path.

```
megahal_parta_core_20261119/
  BUILD_SPEC.md   PREREG.md   FIXTURES.json   freeze.py   pytest.ini
  FROZEN_SPEC.json (stage 1)   FROZEN_CODE.json (stage 2)
  design/         the planner's design and both critiques, copied from temp
  parta/          symbols, paths, rng, log, intake, tables, estimator, walk, ledger,
                  switches, surface, driver, voice, corpus, checks
    vendor/       verbatim copies with a hash manifest and a verifying loader
  oracles/        reference and checker scripts copied from temp, hash manifest, loader
    evidence/     the rest of the checkers' folders and outputs, kept whole
  corpus/         349-line seed (binary copy), pool sample, cue lines, voice-check sample
  scripts/        vendor_copy, build_pool_sample, fixtures_build, run_checks,
                  run_readouts, child_determinism
  tests/          conftest, brute (test-side exact oracles), one test file per module
  results/        timestamped only, never overwritten
  REVIEW_<date>.md   REPORT.md
```

---

## 2 · What is reused

| What | Source | How |
|---|---|---|
| Append-only log | `mercy_model_v5/src/mercy_v5/events.py` + `contracts.py` (it imports it) | verbatim copy as one sub-package |
| Letter model, alphabet | `mercy_model_v5/experiments/identity_prior_20261101/letter_prior.py`, `alphabet.py` | verbatim copy; loader aliases `alphabet` only while loading |
| Word/non-word split | `megahal_study_20261115/megahal/segment.py` | verbatim copy |
| 349-line seed | `megahal_study_20261115/fixtures/personality_default.txt` | binary copy (it has CRLF endings) |
| Printed numbers | `megahal_study_20261115/proposal_ref/ref2.py`, `ref2_output.txt` | oracle, run with output captured |
| Independent build | temp `scratchpad/v3check_rederive3/core.py`, `walks.py` | oracle, imported |
| Layer harness pattern | `megahal_study_20261115/megahal/layers.py`, `scripts/run_layers.py` | pattern for `checks.py`, `run_checks.py` |
| Freeze pattern | `mercy_searcher/fresh_prose_1_20261116/fp.py` | pattern for `freeze.py` |

Vendoring by copy (not import) is deliberate: one source is a separate git repo and two
are hash-pinned, and the instrument should not change when they do. Copies only read the
sources, so no existing pin breaks. Each copy's sha256 is checked on load.

Written fresh: everything in `parta/` outside `vendor/`. Oracles are only ever fed the
package's word tuples, never raw text, because their tokenisers differ.

---

## 3 · The build spec resolves these open issues

`BUILD_SPEC.md` restates only what the core needs and fixes each gap that touches it.

| Issue | Rule the core follows |
|---|---|
| X "defined for every walked reply" contradiction | X over a source set is defined only if every scored symbol is held by a line of that set, checked before the pass. Otherwise the result is "undefined" with the missing symbols, never a count. |
| First-step depth wrong for the backward half | Only the first forward step has one context symbol. The first backward step has two and is depth 2 when attested. The dial's footprint excludes only that first forward step. |
| Guard-cut rules untested | The walk records forward and backward cuts separately. A cut half leaves its boundary symbol off the scored sequence. An undefined step is an internal error, never a cut. |
| Surface tie-break unnamed | Most frequent form; a tie goes to the form first seen in log order. |
| Drift from the port's prereg | The core inherits nothing from the port except the split function. The port's results are not evidence for it. |
| Fold function, word boundary | Words are runs of letters and digits (`don't` gives `don`, `'`, `t`). Fold is `str.lower()` per piece. |
| Random seed, sampler | Per-walk key by sha256 of run seed, turn and walk index. Draws are exact integers over candidates sorted by symbol, so results do not depend on dictionary order. No `random` module in the package. |
| Line id, log order | Line id is the zero-based position in the log file. The log's clock field holds that ordinal, not wall time. |
| Class of seed lines | Every line of the 349-line seed is class `seed`. In the pool sample, class comes from the utterance index (the replying side is `seed`, the other `partner:human`). This is a test convention and does not settle whose voice seeds the system. |
| Empty line, empty voice | A wordless line is logged and adds nothing. An empty voice returns no text plus a status flag and is recorded as a generation failure. |
| When a partner line is learned | Each log line carries `learn`: `now` (corpus intake), `on_answer` (learned when its answering reply is logged), or `never` (own replies, LLM partners). Replay needs no inference. |
| "Byte-identical" undefined | One canonical JSON form with sorted row lists for every field of the tables (counts, source lists in append order, case, separators, line counts). No floats in tables. |
| Length guard | 40 sampled words per direction; the seed and boundary symbols are not counted. |
| Bits per word for a cut reply | Taken over the symbols actually drawn, with the scope recorded. |
| Bits per character | Over normalised characters (28 symbols), stated as such. |
| Seeding and the no-echo rule | A switch: seed from an input word (stock rule) or no seed at all. Both are built and checked. No ruling on decision 6 is needed to build. |

Out of scope, named in the spec with the reason: every Part B issue; anything needing
borrowing or own-line learning (including the capped-count source rule); the voice measure
on generated replies; more than one walk per turn; echo reasons.

---

## 4 · Modules

| Module | Does | Ported from | Pitfall to avoid |
|---|---|---|---|
| `rng` | sha256 counter stream; injected chooser so tests can enumerate every branch | new | no `random` anywhere |
| `log` | wraps the vendored log; ids, class and `learn` in the payload; learning schedule | wraps `events.py` | log reads whole file on open, no tail recovery: never reuse a run folder |
| `intake` | split, fold, surface pieces, lossless rebuild | vendored `segment.py` | folded symbols are never re-split |
| `tables` | per-class forward/backward counts with source lists; canonical bytes | checker `core.py` 13–60 | plain dicts only (the reference creates entries on read); backward table stores original positions |
| `estimator` | scoring probability with floor; bits per word | `ref2.py` 36–42, 75–77 | never called by the walk |
| `walk` | generation weights as exact integers; seed weights; seeded walk; exact probability | checker `core.py` 63–204, 325–358; `walks.py` 10–25 | checker conflates guard cut with undefined step; reference samples in dict order |
| `ledger` | per-word rows, footprint, whole-line flags, per-reply record | checker `core.py` 159–187 | every reference counts the first step in the depth-1 figure |
| `switches` | minimum source switches with domain check, open boundaries, recorded runs | checker `X_greedy` 228–248; `attack3.py` 10–21 | reference greedy returns a count where it should be undefined |
| `surface` | restore case and separators, boundary separators, fallback | checker `walks.py` 236–251 (counts only) | restore and boundaries are new |
| `driver` | feeds pre-written lines through log → walk → reply → learn | new | **no chat entry point**; scripted input only |
| `voice` | bits per character, voice difference, equal-size subsampling, block permutation test | vendored `letter_prior.py` | scoring text the model was trained on must raise |
| `corpus` | hash-verified loaders | new | hash raw bytes, then decode |
| `checks` | `c0()`…`c10()`, each returning pass plus evidence | pattern of `layers.py` | one implementation used by both the runner and pytest |

Scope note for Roy: `driver` is a scripted, offline loop. It exists so the
learn-after-reply rule and rebuild-from-log can be tested. It is not a conversation.

---

## 5 · The exact checks

Corpora: **S** = the 349-line seed; **Q** = 1,000 pool dialogues. Cue lines come from a
separate 200 dialogues and are never learned. Dial settings 0, ½, 1. Main walk set: 2
corpora × 3 dial settings × 2 seed modes × 1,000 replies = 12,000 walks.

| Check | What must hold | Independent backing |
|---|---|---|
| C0 intake | rebuild equals the original text for 23 hand cases, all seed lines and all pool-sample lines | port layer 0 cases |
| C1 estimator | tiny-corpus numbers to 1e-6; probabilities sum to 1 at 200 contexts each on S and Q | `ref2.py` and its saved output |
| C1b tables | counts and source lists equal the checker's tables cell by cell on tiny, 300 random corpora, S and Q | checker `ClassTables` |
| C2 generation | weights sum exactly; mass only on attested successors; tables unchanged after reads | checker and reference |
| C3 walk | sampler exact; full enumeration of the real walk gives total mass 1 and matches the oracle on uncut replies; every adjacent pair attested; at dial 0 every three-symbol window attested | pair and window index built by test code straight from the corpus lines |
| C4 ledger | fixtures exact; every supporting entry really holds the word and its context; footprint 0 at dial 0 | direct search in line text |
| C5 switches | fixtures exact; equals two exact test-side searches (cut subsets and a best-path search); undefined exactly when a symbol is missing; 0 iff a whole seed line; unattested three-symbol windows ≤ 2X | `tests/brute.py`, checker, reference |
| C6 replay | tables rebuilt from the log are byte-identical; two separate processes give identical logs, tables, ledgers and texts; LLM-class and wordless lines change nothing | two child processes with different hash seeds |
| C7 surface | every emitted word and pair has an entry; fallback only at cut boundaries; restoring then re-reading gives the same words | index built from raw lines |
| C8 degenerate | empty corpus, one line, one-word line, wordless input, no known word, loop corpus at a short guard, duplicate lines | spec text |
| C9 voice | proper distribution; planted difference detected; same-corpus split not flagged; null calibrated | vendored letter model |
| C10 isolation | no socket or out-of-folder write (audit hook, in child processes too); no module loaded after start-up outside stdlib and this folder | house rule |

Fixtures (all in `FIXTURES.json`, each generated from an oracle by `fixtures_build.py` or
carrying its hand derivation): the four-reply tiny corpus (probabilities, dial table,
bits per word, seeded probabilities, both ledgers, X values); the overlapping pair
`a b c d e` / `x b c d y`; X of the mixed example over two source sets; three guard-cut
cases; five edge cases; five seed-rule cases.

Rules the critics forced into the checks:

- **Random checks cannot be rerolled.** Development uses one seed. The registered run's
  seed is derived once from the first code freeze and reused in any re-run.
- **A chance failure stands.** C9's two statistical parts fail about 1% of the time with
  correct code. Such a FAIL with no located defect is reported as FAIL with that rate; no
  re-run clears it.
- **No check may fail for compute reasons.** Exhaustive walk enumeration uses a guard of 3;
  the switch searches are exact with no cap.
- **True-by-construction asserts are labelled** in the prereg and not counted as evidence.

Descriptive read-outs with **no pass rule**, taken only from the registered run: whole-line
replay rate, X distribution, footprint, cut rate and reply length by dial setting and seed
mode on S and Q.

---

## 6 · Prereg outline (`PREREG.md`)

1. Header with Roy's go quoted verbatim and its date.
2. Purpose: an instrument check. Does the code compute what the build spec says. No claim
   about reply quality.
3. Inputs table with sha256 of every vendored file, oracle, corpus file and the pool.
   Interpreter `C:/Users/roypo/miniconda3/envs/mercy311new/python.exe` (3.11.13), flags
   `-I -B -X utf8`.
4. Checks C0–C10 with inputs, sizes, seeds and pass rules; read-outs listed.
5. Failure protocol: dated amendment naming the build-spec clause the code broke, fix, new
   code freeze, whole suite re-run, failing result kept. Any change to a stage-1 file needs
   Roy's go.
6. VOID conditions: network attempt, write outside the two folders, hash mismatch,
   different interpreter, overwritten result, second registered run without an amendment.
7. Verdict words: `PASS` / `FAIL` per check; `INSTRUMENT_CHECKS_PASS`,
   `INSTRUMENT_CHECKS_FAIL` or `VOID` overall.
8. What it does not establish: reply quality; that X tracks anything a reader would call
   recombination; any dial setting; anything about borrowing, own-line learning, Part B,
   live conversation or the port; byte-identity on another interpreter.

Freeze is in two stages. Stage 1 (spec, prereg, fixtures, manifests, vendored files,
oracles, corpora, `freeze.py` and the prep scripts) before any package code exists. Stage 2
(package, scripts, tests) before the one registered run. `freeze.py check` runs at the
start and end of every run.

---

## 7 · Order of work

| Step | Work | Done when | Needs |
|---|---|---|---|
| 0a | Copy the temp checker folders, their outputs and the design output into the new folder, whole, with a hash manifest | hashes recorded | this plan's approval |
| 0b | Draft `BUILD_SPEC.md`, `PREREG.md`, `freeze.py`, `pytest.ini`, the three prep scripts; run `fixtures_build.py` to produce `FIXTURES.json` | Roy has the drafts | this plan's approval |
| — | **Stop. Roy reads the drafts.** | | **Roy's go, quoted in the prereg** |
| 0c | Run `vendor_copy.py` and `build_pool_sample.py`; stage-1 freeze | `freeze.py check` passes | the go |
| 1 | symbols, paths, vendor loader, corpus, test config | vendored hashes verify; seed gives 349 lines | |
| 2 | intake | C0 | |
| 3 | log, tables | C1b; canonical round trip; corpus-intake replay | |
| 4 | estimator | C1 | |
| 5 | rng, walk | C2, C3 | |
| 6 | ledger (rows, footprint) | C4 row checks | |
| 7 | switches, test-side exact searches | C5 | |
| 8 | surface | C7 | |
| 9 | driver, per-reply record | rest of C4, C8, C6 single-process | |
| 10 | voice | C9 | |
| 11 | checks, runners, child process | C6 two-process, C10, one full development run | |
| 12 | Independent adversarial review by fresh agents given only the spec and the code | every finding answered in `REVIEW_<date>.md` | |
| 13 | Stage-2 freeze; one registered run; `REPORT.md` | results timestamped | |

Each slice: tests pass under the pinned interpreter; pytest output saved with a timestamp,
failing runs included; nothing written outside the two folders. I build with workflow
agents and review each slice before the next. I run no git; committing is left to
Codex/Kimi as usual.

---

## 8 · Verification

- **Per slice:** `python -I -B -X utf8 -m pytest` in the new folder, with plugin autoload
  off and the temp dir under the local data folder.
- **Whole suite, development:** `python -I -B -X utf8 scripts/run_checks.py --dev`.
  Expected under 45 minutes; the voice check is about 20–25 of them.
- **Independence:** every check is backed by something other than the code under test
  (reference script, the checker's independent build, or an index built by test code from
  the raw lines). The step-12 review confirms this check by check.
- **Registered run:** once, after the stage-2 freeze, with the frozen seed. The report
  states each check's verdict, the read-outs, the hashes of the local logs, and every
  failing development run.

---

## 9 · Risks

- **The checker scripts live in a temp folder** and are the only copies. Step 0a copies
  them first.
- **OneDrive can alter the code folder mid-run.** The freeze check detects it; the run is
  then VOID and repeated.
- **Two rulings in the build spec are mine, not the proposal's:** bits per word for a cut
  reply, and exact-integer sampling (seed weights rounded at 2⁻³²). Either can be changed
  before the stage-1 freeze without touching other modules.
- **The pool-sample class convention** brushes against decision 4 without deciding it.
