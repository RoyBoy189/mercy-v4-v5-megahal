**MegaHAL successor, Part A: open specification issues and house prereg conventions (read-only report, 2026-11-19)**

Paths used below:
- PROP = c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/PROPOSAL_DETAILED_LOGIC_AND_FORMULAS_20261115.md (1,684 lines, last changed Nov 16 20:55)
- REV = C:/Users/roypo/Documents/Codex/2026-11-15/megahal-study-20261115-proposal-detailed-logic/outputs/PROPOSAL_REVIEW_V3_20261116.md

The line numbers REV cites still match the current PROP text. PROP §11 (lines 1366-1423) is Codex's addendum and says itself that the specification paragraphs were not changed (1421-1422). **None of the review items has been fixed in PROP.**

## A. Unresolved specification issues

### A1. Review items 1-8 and PROP §11

**R1 / §11 issue 2: the seed candidate set differs between §3.6 and §4.5.** STILL STANDS.
- Current text, line 308-310: "There is one weight per distinct word of the partner's line that is in the voice vocabulary. If every weight is 0, draw uniformly among those words. If there is no such word, there is no seed."
- Line 324-325: "If no word of the partner's line is in the voice vocabulary, there is no seed: the walk starts from `START` and runs forward only."
- Line 874: "seed weight(v) = max( L(v | b) − 1, 0 )  for v in the voice vocabulary".
- Line 826-827: the worked example gives positive weights to `cat` and `i`, which are not in the input.
- Line 877-880: fallback chain.
- Affects: Part B. Part A's rule is the one written at 308-310.
- Smallest fix: add "(Part A; Part B candidates are in §4.5)" after "voice vocabulary" at 308, and scope 324 the same way. In §4.5 at 874 add: "Part B candidates: every voice word with weight > 0, minus partner words if decision 6 applies; if none, the fallback below." Add a fixture: input `dogs` gives `dog` weight 1.25 (line 1409-1411).

**R2: no `src` is defined for the derived voice/heard tables, and the cap has no provenance.** STILL STANDS.
- Line 500: "c_V(x, w) = c_seed(x, w) + min( c_self(x, w), 1 + c_seed(x, w) )"
- Line 501: "c_H(x, w) = Σ over partner:human lines"
- Line 505: "`n` and `q` are recomputed from the capped counts."
- Line 334-335: support comes "from that same table".
- Line 336-337: the seed's support is "every voice `(line, position)` that holds it".
- No `src_V` or `src_H` exists anywhere in the text.
- Affects: Part A (§3.6, §3.8, §3.9, and the §6.1 Ledger row at line 1105). Off-path only while own-line learning is off.
- Smallest fix, after line 505: "`src_V(x,w)` = `src_seed(x,w)` followed by the first `min(c_self, 1 + c_seed)` entries of `src_self(x,w)` in log order. `src_H` = union of the `partner:human` src lists in log order. The ledger reports the capped list. With own-line learning off, `src_V = src_seed`."
- Alternative: cap by dropping whole lines.

**R3 / §11 issue 1: "X is defined for every walked reply" conflicts with §3.8.** STILL STANDS.
- Line 373-375: "`X` is defined only when every symbol of the reply is in a source line. That holds for every walked reply and every stored reply on the menu. For other text it is reported as undefined."
- This contradicts line 570-571: "Over the seed line alone `X` is undefined, because `c` is in no seed line."
- Affects: Part A (§3.6, §3.8, §6.1 rows at 1106-1107).
- Smallest fix: replace the second sentence with REV's wording (REV line 88-90): X is defined over the source set that includes the table each word was drawn from; the seed-only value is undefined when a borrowed word is in no seed line.
- Also (§11 line 1396-1401): the computation must check vocabulary coverage per source set before running the greedy pass. ref2.py's greedy returns 2 where its DP returns None.
- Add the mixed fixture: seed-only undefined, seed+heard = 1.
- See also N1 below: own-line learning breaks this at β = 0 too.

**R4: the depth-rule justification is wrong for the backward half.** STILL STANDS.
- Line 332-333: "The first sampled word of a walk has one context symbol and is depth 1."
- Line 410-412: "The first step of every walk is depth 1 by construction, so it is not counted, and the footprint is 0 at `τ = 0` while `β = 0`."
- The text's own ledger contradicts this at line 452: "my    depth 2   backward, after (is, name)".
- Line 286-287 says only "The first step of a walk, from `START` or from a seed word, has one context symbol and uses `G_1`". That is correct for the forward half only. The backward first step uses context `(f_1, v)` (line 316-317).
- Affects: Part A (the footprint figure in §3.9).
- Smallest fix: at 332 and 410 change "first sampled word of a walk" to "first forward step (from `START` or the seed)". State that the backward first step has a two-symbol context `(f_1, v)` and is depth 2 whenever `v f_1` is attested. Exclude only the first forward step from the footprint.

**R5: claim that an unseen reply word scores like a known non-following word.** STILL STANDS.
- Line 770-771: "A candidate word never seen in a reply gets `L < 1`, the same as a known word that never followed these cue words."
- Line 796 contradicts it: zebra 0.807 against name/hal 0.642.
- Affects: Part B only.
- Fix: "An unseen reply word gets L between a non-following word's and 1, and tends to 1 as T grows (treated as neutral)." Or change the bucket.

**R6: §6.3 blinding is broken.** STILL STANDS.
- Line 1166-1168: "A named reader marks (i) the top line by `S`, … (ii) the top five by `S`, and (iii) five lines drawn at random from the menu, without being told which set a line came from."
- Affects: Part B only.
- Fix: one shuffled, de-duplicated list per cue; the reader marks each line once; report the reader's guess of set membership as a diagnostic.

**R7: §6.2's target is off-menu.** STILL STANDS.
- No sentence in §6.2 (lines 1110-1157) says the real reply is not on the menu.
- Affects: Part B only.
- Fix: add after line 1123: "The real reply is not on the shipped menu; §6.2 tests the reading only; the menu claim rests on §6.3." Optionally add a masked-target or human-fit arm.

**R8 bullets:**

a. **§4.2 β qualifier.** STILL STANDS. Line 684-686: "Replies of class `partner:human` feed `T` and never go on the menu while `β = 0`". This conflicts with 681-682: "Only exchanges whose reply class is `seed` are eligible". Part B only. Fix: delete "while `β = 0`".

b. **Guard-cut rules untested; pseudocode differs from prose.** STILL STANDS.
- Line 357: "active = every (l, 0)". The prose at 371-372 says "`active` begins as every `(l, p)` holding `y_1`", but the pseudocode has no branch for that.
- Line 1107 requires "a guard-cut stretch of one line gives `X = 0`".
- Line 1244: ref2.py "has no … length-guard case".
- Affects: Part A.
- Fix: add to the pseudocode "if the backward half was cut: active = every (l, p) holding y_1, and iterate from y_2"; "if the forward half was cut: omit END from the iterated symbols". Add guard-cut fixtures.

c. **"verbatim flag set" (§3.9).** STILL STANDS. Line 585: "key value, verbatim flag set; no depth". Affects the per-stored-reply row, which is Part B only. Fix: "verbatim: true" (the field), or "flags: verbatim".

d. **"ties by fixed order" (§3.2).** STILL STANDS. Line 149: "At output the most frequent cased form and separator are restored (ties by fixed order)." Affects Part A. Fix: name it, e.g. "ties go to the form first seen in log order" (deterministic under replay), or "lowest Unicode code-point sequence".

e. **"Heard span" and "borrowed share" overstated (§3.8).** STILL STANDS.
- Line 545-547: "The share of borrowed words is a direct reading of how much of a reply is the system's own. With `β > 0`, two borrowed words in a row are a heard span".
- Affects: Part A.
- Fix: "a chain of heard bigrams (the trigram need not be in a heard line)". For the share: "borrowed share = share of words drawn from the heard table; such a word may also be a voice word".

f. **§4.6 "ties are broken by a seeded hash".** STILL STANDS. Line 902-903. Part B only. Fix: name what is hashed and the seed, e.g. sha256(run seed ‖ turn id ‖ candidate text).

g. **Cross-document drift.** STILL STANDS in PROP, partly answered elsewhere.
- Line 185: "There is no short-line rule." This departs silently from PREREG_CORE D4 (lines 46-49).
- Line 192-193: D5 "does not sum to 1". PREREG_CORE line 50-53 calls D5 "a normalised estimator".
- Since the review, megahal_study_20261115/PORT_ERRATA_20261119.md item 2 (line 6) confirms the port's D5 does not normalise (37/21 ≈ 1.76 on the fixture). The prereg-side error is now acknowledged in an erratum; PROP is right on D5.
- PROP still never says it does not inherit D4, D1 (case-sensitive symbols), D7 (keyword lists) or the symbol-level layer 2.
- Affects: Part A (whether the port's layer results can be cited).
- Fix: one sentence after line 185: "Part A does not inherit the port's D1, D4, D5 or D7, or its symbol-level layers 1-2; the port's layer results are not evidence for Part A."

### A2. Further contradictions and undefined cases in §3.1-3.11 and §6.1 that a builder would hit

**N1. X with own-line learning on, at β = 0.**
- Line 366-369 says X is always taken over seed lines, and own replies are never source lines.
- But with own-line learning on, c_V includes self counts (line 500, 510-512): a cell the seed never had can reach 1. A β = 0 walk can then draw a word, or a pair outside any seed line, that only a self line supports.
- So "defined for every walked reply" fails even at β = 0, and the §6.1 Ledger row (1105), Pair attestation (1102) and Dial (1103) rows are unclear about whether "voice tables" includes self.
- Fix: state that X_seed is undefined in that case, or report X over seed + self as well, labelled.

**N2. Surface tables with own-line learning.**
- Line 138: CASE and SEP are "kept per class like the counts".
- Line 150: lookup is "in the voice tables first, then in the heard tables".
- What voice CASE/SEP means (seed only, or seed + self, and whether capped) is not stated.
- Line 152-153 ("Every word and pair a walk can emit has an entry") then fails for a self-only pair if voice means seed only.

**N3. Case-fold function unnamed.**
- Line 137: "Case-fold each word piece." Python `str.lower` and `str.casefold` differ, e.g. "ß" becomes "ss".
- Word boundaries come from the port's `segment()`. megahal/segment.py line 20/23 uses `str.isalnum()`, so "don't" splits into don / ' / t. That is a fact a builder inherits.

**N4. Random seed and sampling procedure unspecified.**
- Line 307 ("using the recorded random seed"), line 327 ("Sampling uses a recorded seed … No wall clock") and line 594 (ledger records the "random seed") never say:
  - where the seed comes from (per run, per turn, or derived from turn id);
  - which PRNG;
  - the draw order (seed word, forward words, backward words; and, with β > 0, table before word, line 544);
  - the iteration order of the candidate words in inverse-CDF sampling.
- Without these, "same-seed rerun byte-identical" cannot be implemented portably.

**N5. Line id and log order.**
- Line 182: "A line id is the log's event id, unique across classes."
- In mercy_model_v5/src/mercy_v5/events.py, `event_id` is a free `str` (line 41), not an ordinal. Nothing says how ids are minted, or that "log order" means file order. Log order is needed for the src append order (line 173) and for any capped-src rule.

**N6. Log record fields differ from events.py.**
- Line 114 lists "event_id, session, turn, actor, observed_at, payload".
- events.py `_EVENT_FIELDS` (lines 17-28) also has schema_version, kind, provenance and authorization. `observed_at` is a required finite float (lines 46, 62-65), i.e. a wall-clock value in the log.
- PROP does not say where `class` lives (a payload key or a new field; events.py SCHEMA_VERSION = 1, line 16). It also does not say what `session` and `turn` are for seed lines.

**N7. Class of a seed line from a non-dialogue seed.**
- Line 120-123 defines class only for "seed dialogues".
- The 349-line seed is "standalone statements" (line 95), yet §7 (line 1204) and the dial table (line 470) use it. Its class (presumably `seed`) and its turn and session are unstated.
- Decision 4 (line 1229) leaves open which speaker is the system.

**N8. Empty line.**
- Line 182-183: "A line with no word is logged but adds nothing to any table."
- Unstated:
  - whether it counts in `N` (line 86: "number of learned lines");
  - whether its SEP piece (the whole line is a separator) is stored;
  - what Part A emits for a wordless partner line. It goes to the line 324 START walk, which is fine.
- What Part A emits when the voice is empty is also not stated. The port's D6 (PREREG_CORE line 54-56) returns no text plus a status flag; PROP has no equivalent.

**N9. When the partner line is "learned", and replay.**
- Line 127-129: "a pure function of the log up to the last learned line … replay the log, and the tables must come back byte-identical."
- The log has no "learned" marker. A partner line sits in the log from step 1 (line 50-51), and the own reply is appended at step 4 before `b` is learned at step 5. A replay therefore has to infer that a trailing partner line with no following `self` line is unlearned.
- With own-line learning on, the order in which `b` and `y` are learned at step 5 (line 64) is unstated, and it fixes src order.

**N10. "Byte-identical" is undefined for dictionaries.**
- Line 129 and the §6.1 Replay row (line 1104) give no canonical serialisation: key order, encoding of tuple and START/END keys, float format, src list order, CASE/SEP ties.
- Repo precedent: identity_prior_20261101/letter_prior.py lines 15-16: "`to_json` (sorted keys, fixed separators) is byte-identical". There, counts are order-free; src lists are not.

**N11. Length guard and the seed word.**
- Line 312-313: "`maxlen` words per direction (40, *guess*; `START` and `END` are not counted)". It does not say whether the seed word counts toward either direction's 40.
- §3.9 (line 592) and §3.4 do not say how a cut reply is flagged per direction.

**N12. H(y) for a cut reply.**
- Line 220-222: `H(y) = −(1/(m+1)) Σ_{i=1..m+1} …` assumes both START and END. For a guard-cut reply END was never drawn, and for a backward cut START was never drawn. H is undefined; the X rule (line 370-372) has no analogue for H.

**N13. §6.1 has no named corpus or sizes.**
- Rows "200 random contexts" (1099), "1,000 seeded walks" (1101), "1,000 replies" (1102, 1108) and "small random corpora" (1107) name no corpus, seed or class mix. Layer 2 in PREREG_CORE named its corpus; §6.1 does not.
- No §6.1 row checks the seed/no-seed/uniform-fallback rule (308-310), the `f_1 = END` rule (315-316), or the X undefined rule.

**N14. Surface row only at β > 0.**
- §6.1 Surface row (line 1108) is only "with `β > 0`". There is no check at β = 0, and no lossless round-trip check (the analogue of port layer 0) for the intake channel of §3.2.

**N15. §3.10 measures normalised characters, not raw ones.**
- §3.10 (line 604, 609-611) relies on `LetterPrior`. letter_prior.py line 3 runs "orders 0..5 over the 28-symbol alphabet", via `alphabet.normalize` (a-z, space, `#`). So "chars" in bpc means normalised characters; case and punctuation collapse.
- "up to 5 preceding chars" (line 604) matches max_order 5. PROP should say "normalised".

**N16. Part A seeding vs the house no-echo rule.**
- Line 488-491: "This rule puts a partner word in every seeded reply … Whether the ruling applies here is decision 6."
- c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/AGENTS.md ("No echo, period" paragraph) quotes Roy, 2026-11-08: "Any partner word, ever", "Hard rule".
- Part A's default seed rule cannot ship under that rule unless decision 6 exempts it. The fallback ("Part A walks start from `START` with no seed") is one sentence.

**N17. "Voice vocabulary" undefined.**
- Lines 309 and 481 use it without saying whether it means c_0 > 0 in c_V (and so includes self-only words when own-line learning is on), or whether END is excluded.

**N18. Seed weights when N is tiny.**
- Line 482: `idf(v) = ln((N+1)/(df(v)+1))` uses `N` and `df` (line 86) over seed and partner:human lines.
- With no partner:human lines and a seed word present in every seed line, all weights are 0. The uniform fallback (309) covers this, so it is defined. No issue.

## B. Prereg and report conventions

### B1. MegaHAL core prereg

File: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/PREREG_CORE_20261115.md (196 lines).

**Sections:**
- Header (scope, Authority quote, line 7: Roy, "ok lets do this first: Port + layers 0–3. If layer 2 fails, stop — there is no instrument.")
- §1 Purpose
- §2 Inputs (table with sha256 per fixture)
- §3 Declared deviations
- §4 Layer definitions and acceptance criteria
- §5 Estimator stated exactly
- §6 Failure protocol
- §7 What this does not establish
- §8 Amendments

**Layers defined in the prereg: 0-3 only.**
- **L0** (line 75-84): lossless segmentation, 12 hand cases plus 351 personality lines. Pass: 12/12 and 351/351.
- **L1** (86-98): exact conditional probabilities on fixture `a b. a b. a c.`. P(b|a,␠) = 2/3, P(c|a,␠) = 1/3, P(␠|a) = 1, floor 1/22, back-off, D4 short line. Pass: exact to 1e-12.
- **L2** (100-117): trained on the personality, K = 50, 200 generations. Pass: pair attestation 100.00%, 0 END leaks, 0 out-of-vocabulary symbols. Trigram and 4-gram rates are diagnostics. On failure the build stops.
- **L3** (119-133): 1,000 inputs (950 from the personality, 50 out-of-vocabulary). Pass needs all five: 100% non-empty, 0% identical to input, END reached ≥ 99%, truncated at the 500-symbol guard ≤ 1%, character-bearing ends. Also 10 same-seed rerun pairs byte-identical.

**Layers 4-8 are not defined in any prereg.** They appear only as one-line names:
- REPORT_LAYERS_0_3.md:
  - lines 108-114: L4 estimator sensitivity; "Attribution, totality, and tie-breaking are layers 5 and 6"; L7 permutation null.
  - lines 118-123: L4 "planted-difference sensitivity, then a same-corpus split that must return zero"; L5-7 "ledger totality, determinism across processes, null calibration"; L8 "degenerate inputs (empty corpus, one line, corpus shorter than the order)".
- PREREG_CORE line 131: "the cross-process determinism test (layer 6, out of scope here)".
- PROPOSAL_SUCCESSOR_ARCHITECTURE_20261115.md line 185: "Build Part A with layers 4–8 on top."
- The report is internally inconsistent: line 110 groups tie-breaking into layers 5 and 6, line 121 maps layers 5-7 to totality, determinism and null.

**Deviations D1-D7** (lines 36-60):
- D1: case preserved in symbols.
- D2: fixed K = 50 instead of a 1-second clock.
- D3: one END sentinel, id 0, never emitted.
- D4: lines shorter than the order are not learned.
- D5: back off to the longest observed context, then add-1 unigram with an unknown bucket. Claimed "normalised"; PORT_ERRATA item 2 says it is not.
- D6: an empty model returns no text plus a status flag.
- D7: Ruby `extract` keyword rule with the auxiliary rule; case-insensitive lookup.
- Order 4 (line 66).

**Amendments** (§8, line 168-195):
- A1, before any run: floor constant 1/20 corrected to 1/22; no criterion changed.
- A2, after run 1 failed: harness bug fixed; 5-gram rate added as a diagnostic; the wrong trigram prediction "left standing".
- Errata, added later in a separate file: megahal_study_20261115/PORT_ERRATA_20261119.md.
  - Item 1: Layer 0 tested 349/349 but the prereg says 351/351.
  - Item 2: D5 does not normalise.
  - Item 3: Layers 2 and 3 scope.
  - Item 4: the 47% probe.
  - The report carries an errata banner at line 3.

**Pass and fail rules** (§6, lines 150-157):
- L2 failure: stop; report the unattested pairs; do not adjust the generator to pass.
- L0, L1 or L3 failure: fix and re-run the whole suite from the top.
- A fix after freeze is a dated amendment beside the file; the failing run is kept.
- Any pass obtained by changing a criterion after seeing results is void.
- Report verdicts are PASS per layer, plus "fit to be tested" (report line 16).

**Frozen how:**
- The report cites prereg sha256 `86cda572…` (line 5). The full hash is in results/LAYERS_0_3.json line 6: `86cda5729b447adb5a1b9f2b6d8f1deead8bddb872da071a7ff3d9ee6fef7d6b`.
- No separate PREREG_HASH file exists in that folder.
- Code hashes are in results/LAYERS_0_3.json. The runner is `scripts/run_layers.py` and writes timestamped copies (report §4, after runs 1-2 were overwritten).

**How layers 4-8 map to PROP §6.1:**
- **L5, ledger totality/attribution:** maps to the §6.1 "Ledger" row (1105) and the "Source switches" rows (1106-1107).
- **L6, cross-process determinism and tie-breaking:** maps partly to the "Replay" row (1104, rebuild from log). §6.1 has no same-seed cross-process rerun and no tie-break check (see A2 d and N4).
- **L4, bpc sensitivity:** no §6.1 row. §3.10 has rules but no exact check.
- **L7, null calibration:** no §6.1 row. §3.10 rule 3 names the permutation null only.
- **L8, degenerate inputs:** no §6.1 row. See N8.
- §6.1 rows that echo port layers 1-2: Estimator fixture and Normalisation (≈ L1); Pair attestation (≈ L2).
- No §6.1 row covers L0 (lossless round trip) or L3 (coverage).

### B2. Identity prior conventions

Folder: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/experiments/identity_prior_20261101/

**Prereg structure** (PREREG_IDENTITY_PRIOR_STEP1_20261101.md):
- Header line 3: "Frozen 2026-11-01 by Fable before any code in `identity_prior_20261101/` exists. Hash in `PREREG_HASH.json`." It points to the plan and the evidence base.
- Sections: Thesis under test (with "NO go/no-go" stated), Alphabet, Predictions step 1 (P1-P9, each with a probability), Predictions frozen for later tests (T1-T5), VOID conditions, Analysis rules.

**Freeze:**
- `hash_prereg.py` (lines 1-18) writes PREREG_HASH.json with fields `{file, sha256, frozen_utc, by:"fable"}`.
- Recorded value: sha256 `ac2190b9f3103fc48be64f6ff5304f7ae940ed79707e345bf865106573a125b4`, frozen_utc 2026-11-02T01:12:05Z.
- Command: `python hash_prereg.py`, run in that folder (the script states no other invocation).

**VOID vs FAIL** (prereg line 41-43): VOID if the derivation edits named files, reads another store, yields fewer than 300 lines, makes any network call, or is non-deterministic.

**Report** (REPORT_IDENTITY_PRIOR_STEP1_20261101.md):
- Header table: Plan, Prereg with hash "still matches … was not edited or appended", Roy's go quote ("lets give it a shot").
- Run conditions (lines 17-20): "No live model call, no network, no git"; no edits outside the folder.
- Then: Bottom line; Seed counts; VOID check table (line 50-58; network blocked by making `socket.socket.connect` raise, line 57); predictions table with true/false per prediction; "true by construction" notes; measures; what was built (file:line); left out or different from plan; HANDOFF; "Fable's reading".
- Errata and review response are appended to the report itself (lines 175-197), dated, with the reviewer's file cited and "Harness correction v2" hashed via FOLDER_HASHES_BEFORE_v2.json and FOLDER_HASHES_AFTER_v2.json.
- Labels used: STAND-IN; "post-hoc diagnostic, labelled and not a prediction".

**Plan** (PLAN_IDENTITY_PRIOR_STEP1_20261101.md):
- line 4: "no network, no git. `…/ROY_GO.json` stays absent"
- line 107-108: "No network. No live model. No git … Do not append to any hash-pinned file"
- line 111: "Step 2 … and step 3 … each need their own prereg and his go."

### B3. Searcher studies

No study folder under mercy_searcher/ has a file named PREREG*/FREEZE* except these three:
- fresh2_20261113: PREREG_FRESH_2.md, FROZEN_BEFORE_FRESH_2.json
- learner_on_20261113: PREREG_LEARNER_ON_1.md, PREREG_DEVIATION_1_TEACHER.md
- fresh_prose_1_20261116: PREREG.md, FROZEN.json

The newest studies use PLAN.md as the prereg:
- prose_t_replication_20261119/PLAN.md, titled "PROSE-T-REPLICATION-1: preregistration (written before any question, search or pick)"
- prose_maxsim_holdout_20261118/PLAN.md

**fresh_prose_1_20261116** (most recent folder with a file named PREREG):

PREREG.md structure:
- Title "preregistration, 2026-11-16 (go 2026-11-17)".
- Roy's go quoted verbatim (line 3-4).
- Freeze rule (line 4-5): "hashed into `FROZEN.json` before the first search, and are not edited afterwards; any change is a dated amendment beside it".
- A list "Changes from the draft, made after the go and before freezing".
- Sections: 1 Question; 2 Questions; 3 Menus (with pinned builder, interpreter and caps); 4 Predictions frozen before any pick; 5 Picks; 6 Analysis (primary family with test and Holm correction, verdict words, secondary descriptive, expected size); 7 Guards; 8 Order of work after Roy's go.

Freeze:
- fp.py line 3: `python -I -B -X utf8 fp.py freeze` hashes PREREG.md, THEORY.md, scripts and tests into FROZEN.json, once.
- `fp.py check` verifies it.
- Each step's output hash is appended to out/RUN_HASHES.json (PREREG line 111-113).
- FROZEN.json format: `{at, files:{name: sha256}}`.

Amendment and errata naming:
- AMENDMENT_20261117.md ("written before any prediction, packet or pick"), with AMENDMENT.json hashing it and the new script before it runs.
- ERRATA_20261118.md ("Beside `AMENDMENT_20261117.md` and `READOUT.md`; neither is edited").
- Other names seen elsewhere: amendment_T_20261119/AMENDMENT.md with LEDGER.json; PREREG_DEVIATION_1_TEACHER.md; *_ERRATA.md beside reports; OPERATION_AND_COMPLETENESS_INVESTIGATION_20261114_ERRATA.md.

**prose_t_replication_20261119** (newest):
- PLAN.md as prereg, with Roy's quote at the top.
- Freeze: `run_t.py freeze` (run_t.py lines 6, 45-52, 68-73) hashes the plan, code, questions and every dependency into out/MANIFEST.json, verified on each stage (`verify_manifest`: "A frozen input changed").
- Interpreter line: `<mercy311new python> -I -B -X utf8 run_t.py STAGE`.

**Verdict vocabulary seen:**
- PASS/FAIL per layer; VOID; "not VOID"; per-prediction true/false.
- BETTER / WORSE / NO_DEMONSTRATED_DIFFERENCE (fresh_prose_1 PREREG line 88).
- B_HOLDS / NO_DEMONSTRATED_ADVANTAGE / INSUFFICIENT_JUDGED_COVERAGE.
- T_OVER_B_HOLDS / NO_DEMONSTRATED_GAIN_OVER_B; T_HOLDS.
- REPLICATED / PARTIAL_T_VS_FIXED / PARTIAL_T_VS_B / NOT_REPLICATED (prose_t_replication PLAN line 34-37).
- NO_RESPONSE; MIXED_TEACHER; STAND-IN.
- "Registered verdict" (prose_maxsim_holdout_20261118/out/READOUT.md line 31).
- A null is phrased as "not demonstrated", not "no effect".

### B4. House rules required before code runs

1. **Roy's go**, quoted verbatim in the prereg or plan.
   - PROP line 9-10: "Every experiment named needs its own prereg and Roy's go."
   - mercy_searcher/ROY_RULINGS_20261113.json line 245: "Read as a go to write, not to run". Line 167: a go on writing a proposal is not a go to run it.
2. **Freeze before any run.** Prereg and code are sha256-hashed (PREREG_HASH.json, FROZEN.json or MANIFEST.json). Inputs are pinned with sha256 (PREREG_CORE §2 table; MANIFEST lists every dependency).
3. **Changes after freeze go in dated amendment files**, written before outcomes. Errata go in separate dated files. Frozen files and read-outs are never edited.
4. **Failing runs are kept**; no criterion changes after results (PREREG_CORE §6). Score once; no new arms after picks (fresh_prose_1 line 99).
5. **No network, no live model, no git** for offline steps. Identity prior enforced this by making sockets raise (REPORT line 57); a network call makes the step VOID.
   - For Part A: PROP line 9-11 quotes Roy, "no llms involvement with the internal workings of the architecture".
6. **Interpreter flags:** `-I -B -X utf8`; mercy311new for searcher studies.
7. **One-command reproducibility**, with results written to files (PREREG_CORE §4 line 72-73).
8. **No-echo hard rule** (mercy_model_v5/AGENTS.md) applies to conversational lines. It bears on Part A §3.7 (decision 6).

### Could not find

- Any prereg text defining layers 4-8 beyond the one-line names above.
- A PREREG_HASH-style file for PREREG_CORE; its hash is recorded only inside results/LAYERS_0_3.json.
- An explicit rule on where a run's random seed comes from in any of these files.
