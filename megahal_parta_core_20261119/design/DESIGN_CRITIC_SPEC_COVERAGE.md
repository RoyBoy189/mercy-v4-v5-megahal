# Review of the Part A core build plan: specification coverage and testability

## Problems, most serious first

**1. C10 fails on a correct run, so the registered run would be VOID.**
- **Where:** section 4, C10 rule "at the end every loaded module is a builtin, a stdlib file outside site-packages, or a file in this folder". Also section 5, VOID conditions.
- **Problem:** the mercy311new environment has three `.pth` files in site-packages. `-I` does not skip system `.pth` files; it only drops the user site folder and PYTHON* variables.
- **Evidence:** I ran `python -I -B -X utf8 -c "..."` with nothing imported. Two modules were already loaded from site-packages:
  - `_distutils_hack`, from `distutils-precedence.pth`
  - `pywin32_bootstrap`, from `pywin32.pth`
  - `coloredlogs.pth` also runs `import os` and a guarded import.
- **Change:**
  - The first lines of `run_checks.py` and `child_determinism.py` record `sys.modules` (name and `__file__`) before any other import.
  - Write that set into the result as "interpreter startup modules".
  - The C10 rule then applies only to modules loaded after the snapshot, plus a check that the startup set equals a list frozen in the prereg.
  - Do not "fix" this by adding `-S` without an amendment; the house flags are fixed.

**2. C3(b) compares two things that differ once the guard bites, and its cost has no bound.**
- **Where:** C3(b): enumerate the real walk (maxlen 6) and compare with `R3 exact_prob` to 1e-12. Section 3.6: `exact_prob(tables, words, seed_word, tau)` takes no maxlen.
- **Problem:** `core.py` lines 325-358 (`exact_prob`) have no guard. They sum over every position of the seed word. Under N11, a split where either half reaches maxlen words is a cut walk, not a complete one.
  - On loop corpora, a seed word that occurs twice gives one split that completes and one that is cut. The enumerated mass and `exact_prob` then differ, and correct code FAILs.
- **Cost:** the tape enumerator walks the whole tree. The backward half depends only on `f_1`, but the tape cannot share that work. With 3 to 5 branches per step and 6 steps each way, the tree can reach about 10^5 to 10^8 leaves per (corpus, seed).
- **Change:**
  - Give `exact_prob` a `maxlen` argument that drops any split with `len(fwd) >= maxlen` or `len(bwd) >= maxlen`.
  - Compare with R3 only on replies where no split reaches the guard. Record how many replies were excluded.
  - Bound the tree before the freeze: either maxlen 4 for seeded runs, or a fixed corpus generator whose largest tree size is measured in development and written into the prereg.

**3. C5's "cap 20,000 assignments; at least 90% not skipped" can fail for reasons of compute, not correctness.**
- **Where:** C5 pass rule. Section 1, `tests/brute.py`.
- **Problem:** the registered run draws fresh corpora (seeds come from the code-freeze hash). The skip rate on those corpora is unknown and outside the code's control.
- **Evidence:**
  - `core.py` line 273 `X_brute_assign` returns `'skip'` above its cap.
  - `attack_output.txt` section 8 records 702 skipped strings.
  - An exact search with no cap is cheap. `X_brute_cuts` (core.py 295-322) enumerates cut subsets: at most 2^14 masks for a 15-symbol reply.
- **Change:** replace the capped search with two exact test-side oracles, each supporting open START or END:
  - (i) a cut-subset enumeration;
  - (ii) a Viterbi minimum over (line, position) assignments. This is the "exhaustive over every assignment" minimum of section 6.1 without listing every assignment.
  - Drop the 90% rule. Keep a skip rate only as a read-out, if at all.

**4. Several attestation and coverage checks test the package against its own tables, so they pass by construction.**
- **Where:**
  - C3(c): pairs "attested in voice `c_1`", windows "attested in voice `c_2`", "every word in the voice vocabulary";
  - C7: "every word has a voice CASE entry";
  - C2: comparisons only on tiny and random corpora.
- **Problem:** if `learn_line` miscounts (wrong backward positions, pairs across lines, an off-by-one window), the walk and the check share the fault.
- **Change:**
  - **(a) A new table-equality check.** On the tiny corpus, 300 random corpora, S and Q, feed the package's intake words into R3 `ClassTables` (`core.py` 44-60), which takes word lists. Require cell-by-cell equality of fwd and bwd counts and src lists, with positions as `(lid, pos)`, and of `holds`.
  - **(b) Attestation against raw lines.** Run the C3(c) and C7 checks against a pair, triple and CASE/SEP index that test code builds directly from the corpus lines with `segment()`, not from `Tables`.

**5. C9f's "within 2%" rule and the scoring of a block are undefined, so 9f can fail with correct code.**
- **Where:** section 3.10, `equalise`: "whole lines in seeded order while the running total stays at or under the smaller set's total". C9f: training sets within 2% for every fit.
- **Evidence (from the pool, read-only):**
  - A pool line has median 52 characters, 99th percentile 172, maximum 613.
  - A dialogue has a median of 329 characters.
  - In 9e a training side is about 20 blocks, roughly 6,600 to 8,000 characters, so 2% is about 130 to 160 characters.
  - If filling stops at the first line that would overflow, the gap is up to one line. Across about 6,000 fits in 9e alone, some fit will exceed 2%.
- **A second gap:** `bpc` of a block is not defined. `alphabet.normalize` turns newlines into spaces, so joined lines would be scored across line boundaries. Training resets the context at every line (`LetterPrior.update`).
- **Change:**
  - Equalise as "skip a line that would overflow and continue through the whole seeded order".
  - Then set 9f to "the gap is at most the length of the longest line not taken", or measure the threshold in development and freeze it.
  - Define block bpc as total bits over total normalised characters, scoring each line separately from an empty context.

**6. The failure protocol has no rule for a chance failure of a statistical check.**
- **Where:** section 5, item 7. C9c, C9d and C9e state rates of about 1% and 0.8%.
- **Problem:** "Fix, new code freeze, re-run the whole suite" gives new seeds when there is no defect to fix. That is seed shopping.
- **Change:** add to the prereg:
  - "A FAIL of C9c, C9d or C9e with no code defect identified in writing stands as FAIL, with its stated false-fail rate. A re-run needs an amendment naming the defect."
  - Or pre-declare exactly one replicate, with a fixed derived seed, and how the two results combine.

**7. Section 3.10 rule 2 for generated replies is neither built nor listed as out of scope.**
- **Where:** section 3.10 (`voice.py`); the out-of-scope table.
- **Proposal text:** "For a generated reply, either rebuild the voice model without that reply's supporting lines … or report the borrowed share instead." Borrowed share is out of scope (beta = 0), which leaves only the rebuild.
- **Change:** do one of these:
  - add `D_generated(record, tables)`. It trains the voice `LetterPrior` on seed lines minus every line id in the record's row supports, then equalises. Add a test that a training line id equal to a support line id raises.
  - list "D of generated replies" under out of scope, with this reason.

**8. N7's speaker rule by position parity is wrong for some EmpatheticDialogues dialogues.**
- **Where:** N7 ("odd j (the replier) is seed") and the pool selection rule.
- **Evidence (pool, read-only):** 28 EmpatheticDialogues dialogues start at an even `turn_idx` (21 at 2, 6 at 4, 1 at 6). There, the first emitted line (the context, utterance `turn_idx - 1`) is the listener's. All EmpatheticDialogues rows are `speaker->listener`, and steps within a dialogue are always 2. PersonaChat always starts at 0 with step 1.
- **Change:** set the class from the utterance index, not from j:
  - context utterance = `turn_idx - 1`, response utterance = `turn_idx`;
  - EmpatheticDialogues: odd utterance index = listener = `seed`;
  - PersonaChat: odd index = `seed`.
  - Or exclude dialogues whose first `turn_idx` is not 1 (EmpatheticDialogues) or 0 (PersonaChat), and record the count in `CORPUS_MANIFEST.json`.

**9. E2 breaks proposal rule 3.**
- **Where:** E2: "Its permutation block is the line".
- **Proposal text, section 3.10 rule 3:** "The null is a permutation of class labels in whole-conversation blocks, never line by line."
- **Problem:** the 349 seed lines come from one source, so the seed class is in effect one block, and no valid label permutation exists.
- **Change:** for seed against pool, report D only (mean over the 10 subsample seeds), with no p-value, and say why in BUILD_SPEC.

**10. Some FIXTURES.json values have no source file to cite.**
- **Where:** section 4 fixtures. Section 1 says every value in FIXTURES.json gets "its source file and line".
- **Values with no source on disk:**
  - the seed-rule block: `like` idf 0.587787, P = 1; `dogs` gives no seed; `my dog` weights 0.810930 and 1.504077 with P(dog) = 0.649707; `a b` uniform; seed `dog` gives backward context `(END, dog)` at depth 2;
  - every footprint figure;
  - the run and holder lists.
  - ref2 prints `like` only as 0.588.
- **Checked by hand:** all of them are correct, with N = 8: ln(9/5), ln(9/4), ln(9/2), and 1.504077 / 2.315007.
- **Change:** in slice 0b, generate these values with a stage-1 script that calls the oracles: `walks.seed_weights`, `core.ClassTables` and `core.X_greedy` with runs. Store its output and hash as the source of each value.

**11. Some checks still name no corpus or cue source (N13 is only partly met).**
- **Where:** C6(a), the 225-turn session (200 `partner:human`, 20 `partner:llm`, 5 wordless); C6(c), 500 turns per tau. C8's "no voice word" input is also not named.
- **Change:** name the exact source of each:
  - row ranges of `pool_cues_v1` for the human and llm lines;
  - the literal wordless strings;
  - the literal no-voice-word input.
- Put all of them in FIXTURES.json.

**12. Section 6.1 rows covered only in part are not named as such.**
- **Where:** the out-of-scope table.
- **Problem:** the beta > 0 parts of the "Pair attestation" row ("voice or heard at β > 0"), the "Ledger" row ("with β > 0 as well") and the "Surface" row (defined only at β > 0) are not listed as out of scope. C7 replaces Surface at beta = 0, and that replacement is not stated as one.
- **Proposal section 3.1:** a seed dialogue "may instead name no speaker as the system; then all its lines are class `partner:human`". This is neither built nor excluded.
- **Change:** add these four items to the out-of-scope table, or as "replaced by" rows.

**13. A builder will still hit these undefined cases.**
- **N12:** for `cut_bwd`, say explicitly that `y_1` is predicted with the empty context (`P_0`) and is counted in the denominator.
- **Ledger row `"i"`:** this indexes into `START, y_1..y_n, END`, but START or END is missing in cut replies. Define the index over the scored sequence.
- **whole_line flags:**
  - for cut replies: computed, or null?
  - for `no_voice`: what does `said` store for the empty reply, and does an empty reply match anything?
- **Ledger record:** `tables_sha256` is computed for every record. Over the 12,000 records of W on Q this can be slow. Allow caching while the tables are unchanged, and state that this is allowed.

**14. Some C0 conditions are true by construction and should not count as evidence.**
- **Evidence:** I checked every code point under Unicode 14.0.0 (mercy311new): `str.lower` is idempotent everywhere. The sentinels contain `<` and `>`, so "no word equals a sentinel" cannot fail.
- **Detail:** U+0130 ('İ') is the only alphanumeric character whose `.lower()` contains a non-alphanumeric character.
- **Change:** keep both as asserts, but mark them "true by construction" in the prereg, as the identity-prior report does. Add a C0 or C7 case for the `İ` round trip through `restore` when the CASE fallback is forced.

**15. A cut-reply detail in the walk read-outs needs stating.**
- **Where:** N11 and the read-outs.
- **Problem:** a reply half with exactly `maxlen` words is cut even when END has probability 1. This matches `attack.py` (`if n >= maxlen` before the draw), so it is consistent. But S or Q lines of 40 or more words can never read `whole_line` true or reach `X = 0` while uncut.
- **Change:** in the read-outs, report the number of voice lines of maxlen words or more beside the whole-line replay rate.

## What I checked and found sound

**Vendoring and environment**
- `events.py` imports `contracts.py` (stdlib only).
- `letter_prior.py` has `from alphabet import` at line 24; `alphabet` uses only `math` and `unicodedata`.
- `-I` turns hash randomisation on, as C6 needs.
- The seed file arithmetic holds: 20,435 bytes = 19,737 characters + 349 CRLF.

**Fixture values: all match the reference outputs**
- The tiny-corpus P values, V = 12 and floor 1/13 match `ref2_output.txt` lines 1-13.
- G as exact fractions: 4/9, 1/9, 5/12, 1/6.
- H to 5e-4.
- From START at tau 1: 1/12 with the stated steps.
- Seeded `i love my name is hal` and `i love my dog`: tau 1 per seed, and tau 0 values 1/3, 1/2, 1/3, 1.
- Every ledger row, and footprints 1/0/1/1 under the first-forward-step rule.
- X values; overlap, with four replies at 1/4 each.
- Guard cuts: 9/16, 1/4 and 3/16 with open X of 0/0/1. These match `attack3_output.txt`.
- Edge cases: I recomputed 1/48 (lines `b x`, `y c`, `a b c d`), 1/4 (line `a b a c`) and 1/8 (voice `a b c`, `x c e`; heard `a b c e`), all at tau 1. This matches `attack.py` lines 166 and 169.
- The mixed example's runs and holders.

**Consistency of the resolved rules with the proposal's worked examples**
- R4 matches the ledger at proposal lines 449-456 and "footprint 0 at τ = 0".
- At tau 0, every two-word context reached is seen, both directions. So C4's "depth-1 total = 1" and "footprint 0" hold for seeded and START walks.
- R8b and N11 match `attack.py` and `attack3.py`.
- R3 gives undefined for `i love zebra` and for the mixed example over seed lines only.
- An undefined step cannot occur at beta = 0: the backward context `(f_1, v)` is always seen. So `WalkInvariantError` is a sound internal error.

**Exact sampling**
- The integer form of G is algebraically right: the sum of W is `n1*(b*n2 + a*q2)`.
- The rejection rule in `below()` is unbiased.

**Coverage**
- Every in-scope rule of sections 3.1-3.7, 3.9 and 3.11 has a module and a check, except the gaps in items 7 and 12.
- The out-of-scope list is otherwise complete: R1, R2, R5-R7, R8a, R8c, R8e, R8f, N1 and N2.

**Oracle independence**
- The ref2 and attack fixtures are independent of the package.
- The C4 support check against line text is independent.
- So are the C5 run and holder verification by direct search, and the C6 two-process comparison.

**C9e arithmetic**
- With B = 99 the p-values are uniform on k/100. Binomial(60, 0.1) above 12 is about 0.7%; Binomial(60, 0.5) outside 18 to 42 is about 0.1%. The stated rates are consistent.

**Relevant paths**
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/PROPOSAL_DETAILED_LOGIC_AND_FORMULAS_20261115.md (sections 3.1-3.11 at lines 110-631; section 6.1 at lines 1094-1108)
- C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/v3check_rederive3/core.py (`exact_prob` 325-358, `X_brute_assign` 273-292, `X_brute_cuts` 295-322)
- C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/v3check_adversarial3/attack.py (guard at lines 47 and 59; section 4 at tau 1, lines 166 and 169)
- C:/Users/roypo/miniconda3/envs/mercy311new/Lib/site-packages/distutils-precedence.pth
- C:/Users/roypo/miniconda3/envs/mercy311new/Lib/site-packages/pywin32.pth
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v4/experiments/ctp/pool/pool.jsonl
