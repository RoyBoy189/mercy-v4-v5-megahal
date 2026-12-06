Part A mapped against the reference and checker scripts (read-only)

Folders and short names:
- REF = c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/proposal_ref/ref2.py. Its output is ref2_output.txt in the same folder.
- S = C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad
- R3 = S/v3check_rederive3, AD = S/v3check_adversarial3, R2 = S/v2check_rederive2, LN = S/rederive_lens

Outputs saved on disk:
- REF: ref2_output.txt. AD/rerun.txt is byte-identical to it (checked with diff).
- AD: attack_output.txt, attack2_output.txt, attack3_output.txt, d6_output.txt. No listed script prints d6_output.txt.
- R3: pool_out.txt (from walks.py on the pool) and small_walks_out.txt (walks.py small).
- Not saved anywhere: the output of R3 fixtures.py, small.py, small2.py, extra.py; R2 pool_mix.py, extra.py; LN e_voice.py, big.py. I did not run any code, so the values those scripts print are not available here.

Spec details are from PROPOSAL_DETAILED_LOGIC_AND_FORMULAS_20261115.md: walk 261-477, 3.7-3.11 at 478-631, 6.1 table at 1094-1108, Codex follow-up 1366-1423.

======================================================================
(1) Word-level count tables, forward and backward, k = 0..2, src lists, class tag

Most complete: R3/core.py.
- Tab (13-41): c, src and a cached _n for k = 0, 1, 2. add(seq, lid, posmap) at 21-30.
- ClassTables (44-60): holds `cls`, `lines`, a fwd Tab and a bwd Tab.
  - Backward reads s[::-1] and stores ORIGINAL positions via posmap L - i (line 57).
  - vocab excludes START and END.
  - holds[w] lists (lid, j) for j = 1..m (lines 58-60).
- Class tagging is one ClassTables object per class. SrcIndex makes ids (cls, lid) (make_sources 208-214).

How the others differ:
- REF Tab (9-58).
  - Backward builds END wm..w1 START and stores original positions with pos = m+1-i (21-23).
  - vocab includes END in forward (START in backward), so V = 12 on the tiny corpus.
  - Classes are separate Tab objects; line ids are tagged by hand ("v1", "h1") at 316-321.
  - Uses defaultdicts. depth_src (55-58) indexes self.src[1][...][w], which creates entries on read. That mutates the tables, which matters for the byte-identical replay check.
- R2/core.py Tables (13-50).
  - Same backward convention, plus a second list src_literal holding s' positions (21, 37).
  - V counts c_0 types including END.
  - No class field.
- LN/core.py Tables (13-55) and build (94-101).
  - DIFFERENT backward convention: b.learn(reversed(ws)) gives START wm..w1 END. START and END are not swapped, and src positions are positions in the reversed line, not the original.
  - The walk carries a workaround switch, end_ctx "mapped" or "literal" (115-161).
  - The count cells are floats.

Tokenizers disagree:
- R3: [^\W_]+ (Unicode letters and digits, line 6)
- R2: [a-z0-9]+ (ASCII only, line 6)
- LN: [a-z0-9']+ (keeps apostrophes, line 6)

Not implemented anywhere:
- The append-only log with event ids and the classes seed / self / partner:human / partner:llm.
- Rebuild from the log, and the byte-identical replay test.
- Retracting a source.
- Rule that an empty line is logged but adds nothing (only implicit).

======================================================================
(2) PPM-C scoring estimator with the 1/(V+1) floor, and bits per word

- REF Tab.P (36-42): iterative; a level is skipped when its context is unseen. bits_per_word (75-77) is H(y).
- R2 Tables._P (57-65): recursive, same result. Tables.H (67-73) is bits per word.
- LN Tables.P (58-69): recursive. The n and q caches come from freeze() (30-33).
- R3: NO scoring estimator, no H.

The three agree on the tiny corpus: V = 12 including END, floor 1/13 (REF output, line 1).

Checks:
- LN/big.py (a), lines 23-55: sum to 1 at 200 contexts of 5 kinds plus short contexts, and shows the sum falls short without the unknown bucket.
- R2/tiny.py 25-31: worst |sum - 1| over every seen context.

Not implemented: bits per character, D(text), equal-size subsampling, the class-label permutation null (spec 3.10). No listed script touches LetterPrior.

======================================================================
(3) Generation estimator G with dial tau

All four give the same distributions on the fixtures.
- REF Tab.G (44-53): domain is the c_1 keys; zeros dropped; returns None if x1 was never a context.
- R3 core.G (63-78): keys are d2, plus d1 when tau > 0; returns None if x1 unseen.
- R2 Tables.G1/G (76-99): same, filters v > 0.
- LN Tables.G1/G/Gdist (72-91): per word. G1 raises ZeroDivisionError for an unseen x1 (line 74). Gdist indexes c[1][...] and so auto-creates entries.

Checks:
- LN/big.py (b), 57-76: sum to 1 and mass only on attested successors, at tau 0 / 0.5 / 1.
- LN/e_voice.py 49-70: the same on capped tables, plus the check that c2 > 0 implies c1 > 0.

======================================================================
(4) Full seeded walk

Most complete: R3/core.py walk (133-204).
- Forward from (seed), or from (START) when there is no seed.
- Context slides as (ctx[-1], w).
- maxlen per direction; START and END are not counted.
- Backward context is (f1, seed), with f1 = END if the forward half is empty (188-189). It stops at START.
- R.cut is set by the guard, BUT also when a step is undefined (lines 177-178, 195-196). The two causes are conflated.
- After a forward cut, the backward half still runs.
- The reply is assembled at line 202. R.nb is the backward length.

Seed draw: R3/walks.py
- seed_weights (10-15) and draw_seed (18-25).
- Candidates are the distinct partner words in voice.vocab.
- idf = ln((N+1)/(df+1)), with N and df over voice plus heard lines (run 39-44). This matches spec section 2.
- All weights 0: uniform draw. No candidate: None, which means the walk starts at START.

Other implementations:
- REF has no sampler for the seeded walk.
  - p_seeded (99-110) is the exact probability for a given seed position.
  - p_fwd_from_start (84-92).
  - The random walk at 360-372 is forward from START only, cap 30.
- R3 core.exact_prob (325-358): exact probability, summed over every position of the seed word, both halves, with the mix.
- AD/attack.py:
  - enum_walks (40-78): exhaustive enumeration of seeded or START walks with a guard, tracking which table each word came from.
  - sample_walk (195-231): sampler for both halves.
- LN/core.py walk (115-161): wrong backward convention (see 1). big.py pick_seed (88-100) takes N and df from voice lines only, which disagrees with the spec.
- R2/tiny.py:
  - seeded_prob (59-77).
  - enum_forward/enum_backward (84-120): check that the per-seed totals sum to 1.

Not implemented: K walks with identical walks kept once; step 4 surface restoration inside the walk.

======================================================================
(5) Three-case borrowing mix and unsure_V in both halves

Most complete: R3/core.py.
- mix_of (81-96): cases both / voice_only / heard_only / undef. unsure_V is taken at the 2-word context if the voice has seen it, else at x1.
- step_dist (99-112).
- walk.do_step (144-168): draws the table first, then the word; uses the backward tables in the backward half.

Other implementations:
- AD/attack.py mixdist (20-37): independent, gives (word, table, p) triples. Used by enum_walks and sample_walk in both halves.
- REF unsure (324-328) and mix_parts (331-335): only for the hand-wired fixture product (342-343). No general sampler.
- R2/pool_mix.py unsure_V/step (39-56): forward-only walks from START. Also an exhaustive sum check over every context (136-146), and the v1 naive-mix failure count (149-157).
- LN/e_voice.py eV/mix (84-107) is the OLD v1 two-way mix with no cases. Its mass does not sum to 1, by design, to show the fault. Do not reuse.

======================================================================
(6) Capped own-line count c_V = c_seed + min(c_self, 1 + c_seed)

- LN/e_voice.py cap_merge (26-40): merges count cells per (k, ctx, w), asserts v <= 2*c_seed + 1, and rebuilds n and q via freeze(). It does NOT build src lists: the merged t.src stays empty.
- R2/pool_mix.py 159-175: checks the formula alone on 200,000 synthetic cells and a 0..3 x 0..5 grid.
- AD/attack.py section 5 (172-176): adding a self line drops X from 1 to 0, which is why own lines are excluded from the source set.

Not implemented anywhere: a rule for which source lines back a capped cell. This is the gap Codex flagged.

======================================================================
(7) Per-word ledger

Most complete: R3/core.py walk.
- Per sampled word (164-165): word, table (voice/heard), direction, depth, ctx, the full (lid, pos) support list, case, mix.
- Depth is 2 iff c_2 > 0 in the drawn table (159-163).
- Seed row (186-187): depth 0, support = voice.holds[seed].
- Row order is the forward rows, then the seed row, then the backward rows.
- R.borrowed counts heard draws.

Checks of ledger properties: R3/walks.py 96-122.
- Support is non-empty.
- Each support entry holds the pair, or the window at depth 2, in its table.
- The seed's support holds the seed.
- Borrowed words.
- These counters do not appear in pool_out.txt or small_walks_out.txt; walks.py only creates a counter when it increments it, so the absence means 0 failures.

Other implementations:
- REF ledger_fwd (120-130) and ledger_seeded (137-152): rows reduced to (word, depth, direction, sorted line ids). Voice only, no table field.
- R2/tiny.py ledger_seeded (146-188) and LN/core.py ledger_forward/switch_points (176-207) include the superseded v1/v2 switch-point readings. Do not reuse.

Not implemented:
- The depth-1 footprint excluding the first step. Every script counts the first step.
- Per-table footprint at beta > 0.
- Per-class whole-line flags as a ledger field. walks.py 127-131 and small.py 65 compute them ad hoc.
- H receipt per reply; recorded random seed, tau, beta, K; stored-reply rows; echo reasons.
- Persisting the ledger.

======================================================================
(8) Minimum source switches X

Most complete: R3/core.py.
- SrcIndex (217-225): hold, starts, wholes.
- X_greedy (228-248): with_runs gives a list of (run symbols, active set at the run's end). Ids are (cls, lid), so each run's lines and their classes can be recovered.
- X_greedy_rtl (251-270): mirror pass, used to show cuttings are not unique.
- X_brute_assign (273-292): exhaustive over (line, pos) assignments. Returns None if a symbol is missing, 'skip' above cap.
- X_brute_cuts (295-322): exhaustive over cut subsets.

REF:
- occ_index (257-264).
- min_switches (267-281): returns (X, list of cut symbols).
- min_switches_dp (284-296): returns None if a symbol is missing.

AD:
- all_min_covers (attack.py 86-110): every minimal covering with its line sets.
- cuts_lr/cuts_rl (attack.py 249-269).
- greedy_runs (attack2.py 13-27).

Guard-cut handling, per spec 370-372 (END left off, or START left off with active = every position holding y_1). Only two scripts implement it:
- AD/attack3.py X_open (10-21)
- R3/extra.py X_free (22-30)

Both main greedy passes (REF min_switches, R3 X_greedy) always add START and END.

Undefined when a symbol is missing: no greedy implementation returns undefined.
- REF min_switches gives 2 for "i love zebra" while the DP gives None (attack_output.txt line 84).
- R3/small.py 96-99 prints the same comparison on "a q b"; that output is not on disk.

Not implemented:
- The guarded greedy (domain check per source set: seed only, then seed + heard).
- Reporting X_seed and X_seed+heard side by side.

======================================================================
(9) Surface channel (CASE and SEP)

Only R3/walks.py, inside __main__.
- PIECES regex (line 7).
- surf() (236-251): builds CASE[folded word] -> Counter of cased forms and SEP[(w, next)] -> Counter of separators. It only counts how many lines have a non-word piece before the first or after the last word (lead/trail).
- Coverage check (174-185): each word, then each inner pair, is looked up in voice first, then heard.

Not implemented:
- SEP entries for (START, first) and (last, END).
- Restoring output: most frequent form, fixed tie order.
- The fallback: lower case, one space, nothing at a boundary.
- Per-class storage tied to the log.

======================================================================
(10) Seed weights by idf

- R3/walks.py 10-25 matches the spec (N and df over voice plus heard lines). It has no `dogs` fixture.
- LN/big.py pick_seed 88-100: N and df over voice lines only, and returns the sentinel "ALLZERO" instead of drawing uniformly.
- REF Rel.idf (187-188) belongs to Part B relevance, not the Part A seed.

Not implemented: the Codex mode split for Part A vs Part B seed candidates; no `dogs` fixture.

======================================================================
(11) Deterministic sampling from a recorded random seed

- Every script uses random.Random(fixed integer).
- R3 core.sample (115-126) walks sorted(d), so it does not depend on dict order. If no draw lands it returns the last positive word.
- LN core.sample (104-112) also sorts.
- REF (366) and AD sample_walk (203) use rng.choices on dict insertion order, so they depend on learning order.

Not implemented: recording the seed, tau, beta and K in a ledger; replay-from-seed tests.

======================================================================
Fixtures and properties that should become unit tests

A. Tiny corpus (REF 5-6; also R3/fixtures.py 4-7; R2/tiny.py 5-8). Voice lines 1-4: "i love my dog", "i love my cat", "my name is hal", "i like green tea". Expected values from ref2_output.txt:

Counts and scoring estimator:
- V = 12, n0 = 20, q0 = 12, floor = 1/13 = 0.0769230769.
- P(dog|-) = 0.060096
- P(dog|my) = 0.196715
- P(dog|love my) = 0.348357
- P(name|love my) = 0.098357
- P(zebra|love my) = 0.007212
- Sum over the 12 types plus the unknown bucket at "love my" = 1.0.

G at "love my":
- tau 0: dog 0.5, cat 0.5
- tau 0.5: dog 0.4444, cat 0.4444, name 0.1111
- tau 1: dog 0.4167, cat 0.4167, name 0.1667

Bits per word:
- "i love my dog" 0.74
- "i love my name is hal" 0.899
- "my dog is green" 4.086

Forward walk from START, P("i love my name is hal"):
- tau 0: 0, steps [0.75, 0.6667, 1, 0, 1, 1, 1]
- tau 1: 0.0833, steps [.., 0.1667, ..]

Seeded P("i love my name is hal"):
- tau 0: 0 for every seed.
- tau 1: i 0.1111, love 0.1667, my 0.1111, name / is / hal 0.3333.

Seeded P("i love my dog") at tau 1: i 0.2778, love 0.4167, my 0.2778, dog 0.8333.

Ledgers, rows as (word, depth, line ids):
- Forward "i love my name is hal": i (1, [1,2,4]); love (2, [1,2]); my (2, [1,2]); name (1, [3]); is (2, [3]); hal (2, [3]); END (2, [3]).
- Seeded, seed = name: START (2, bwd, [1,2]); i (2, bwd, [1,2]); love (1, bwd, [1,2]); my (2, bwd, [3]); name (0, seed, [3]); is (1, fwd, [3]); hal (2, fwd, [3]); END (2, fwd, [3]).
- Seeded, seed = my: the seed row is [1,2,3]; love is depth 1 bwd; name is depth 1 fwd.

X:
- "i love my name is hal" X = 1, cut at name.
- "i love my dog" X = 0.
- "my name is hal" X = 0.
- "i love my" X = 1, cut at END.

attack.py section 7 (tau 0, "i love my dog"): seeded P is 1/3, 0.5, 1/3, 1.0 for seeds i, love, my, dog. Each walk has one depth-1 word, the forced first step.

Minimal coverings (attack_output.txt 11-13):
- "i love my name is hal": two coverings, "<s> i love" | "my name is hal </s>" and "<s> i love my" | "name is hal </s>".

B. Overlapping pair: lines "a b c d e" and "x b c d y".
- P("a b c d y") from START at tau 0 = 0.25. X = 1, cut at y.
- Enumeration from START at tau 0: the four replies "a b c d e", "a b c d y", "x b c d e", "x b c d y" each have P 0.25.
- Four minimal coverings.

C. Mixed example: voice "a b z", heard "d b c", seed b, tau 0, beta 1.
- P("a b c") = 0.25. Step "borrow c" = 0.5, step "prepend a" = 0.5.
- X over voice + heard = 1, cut at c. Two coverings.
- Seed's voice positions: [("v1", 2)].
- Enumeration: "a b c", "a b z", "d b c", "d b z" each 0.25, total 1.0, with the table of every word (attack_output.txt 2-6).
- Codex's added expectations: X over seed lines only is undefined; the guarded greedy and the DP agree on both source sets.
- d6_output.txt: after d is borrowed, the voice context n_1(d) = 0 and G_V is None, so the mix is 1 (the heard-only case).
- R3/fixtures.py 73-74 computes P("a b c") at tau 0 / 0.5 / 1 and a 40,000-walk empirical check; the values are not on disk.

D. Guard-cut fixtures (attack.py section 3; attack3_output.txt). One line "a b c d e f g":

| case | text definition (END/START always added) | repaired X |
|---|---|---|
| guard 4, forward cut, reply "a b c d" | 1 | 0 |
| seed d, guard 2 per direction, both halves cut, reply "b c d e f" | 2 | 0 |
| line "a b a", tau 1, guard 4, cut reply "a b a b" (P 0.1875) | 2 | 1 |

- Line "a b a", tau 1, guard 4, completed walks: "a b a" (P 0.5625, X 0) and "a" (P 0.25, X 1).

E. Edge cases, attack.py sections 2, 4, 6:
- 4a: lines "b x", "y c", "a b c d"; reply "b c" has X = 1.
- 4b: line "a b a c"; reply "a c" has X = 1 (a jump within the same line).
- Empty reply: X = 1.
- "i love zebra": greedy 2, DP None, so it must be undefined.
- 2c: voice "a b c", "x c e"; heard "a b c e". At beta 0 the reply "a b c e" has P 0.125 and X over voice = 1 while equalling a heard line (the whole-line flag case). At beta 1, X over voice + heard = 0.
- 2d: the same line in voice and heard gives one run held by both.
- 2a/2b: a run's class is not the table a word was drawn from.

F. Random-corpus properties:
- Greedy equals the DP: REF 349-380 (11,998 walks, 0 mismatches, 5,590 with X = 0).
- Greedy equals both exhaustive searches: R3/small.py (seeded and borrowed walks plus arbitrary strings; stored lines read X = 0); R3/small2.py (heavy overlap, cut-set search).
- X = 0 iff the reply is a whole source line: REF, small.py, small2.py, attack.py section 8.
- Unattested three-symbol windows <= 2X: attack.py 288-312, 0 failures at beta 0 and beta > 0.
- tau 0, beta 0: no unattested three-symbol window (attack.py 313-316; walks.py small and pool give windows3_not_in_voice 0).
- Cut positions not unique: attack.py 297-298 and 318-325.
- Run class vs drawn table: attack2_output.txt and walks.py 143-172.
- G sums to 1 in both halves, no undefined step, every pair attested: walks.py; pool_out.txt shows 0 undefined steps and max sum error about 2e-16.
- Surface coverage: walks.py 174-185.
- Cap bound: e_voice.py 36 and pool_mix.py 159-175.

======================================================================
Where scripts disagree

1. Depth-1 count.
   - REF ledger_fwd counts the forced first step: 2 for "i love my name is hal", 1 for "i love my dog".
   - Spec 410-413 and 443: footprint 1 and 0 (first step excluded).
   - R3/walks.py depth1_words also includes the first step: depth1_hist_1 = 6000 of 6000 walks at tau 0, beta 0.
2. X when a symbol is missing: the greedy passes (REF min_switches, R3 X_greedy) return a count; the DP and brute-force return None. Spec and Codex: it must be undefined.
3. Guard-cut X: REF and R3 X_greedy always add START and END. attack3 X_open and R3 extra X_free leave out the undrawn boundary, which is what the spec now says (values in D).
4. Backward-table convention: LN builds reversed lines without swapping START and END and stores reversed positions. REF, R2 and R3 swap them and store original positions. R2 also keeps src_literal to show the two differ.
5. Seed N and df: R3/walks.py uses voice + heard lines (spec). LN/big.py uses voice only and returns "ALLZERO" instead of drawing uniformly.
6. Mix: LN/e_voice.py is the v1 form without cases (it does not sum to 1). R3, AD, R2 and REF use the three-case form.
7. Word tokenizers differ (see 1), so pool counts are not comparable across checkers.
8. R3 walk sets cut = True on an undefined step as well as on the guard, while the spec flags only the guard. No undefined steps occurred in the runs, so this did not change any result.

======================================================================
Not found anywhere in these scripts

- The log, class values, event ids, and the rebuild/replay test.
- Retracting a source.
- Source lists for capped counts.
- Surface restoration and fallback; boundary SEP.
- Guarded X per source set, reported as a pair.
- Footprint excluding the first step; per-table footprint.
- A persisted ledger record (random seed, tau, beta, K, H, whole-line flags per class).
- Bits per character and D.
- A `dogs` seed fixture.
- partner:llm exclusion.
- K-walk deduplication.
