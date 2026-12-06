# Evidence critique of the three designs

I ran two throwaway checks on the pinned human pool (one split, 1,000 held-out pairs, not preregistered, no repo file changed):

- `C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/critic_evidence/fit_check2.py` scores real against shuffled human replies with each design's fit reading.
- `C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/critic_evidence/unit_check.py` applies the structure design's boundary rule to pool replies.

Both are my reading of the formulas, not the designers' code. Numbers marked "check" come from them.

## 1. Defects per design

**Conservative**

1. **The scorer brings back the rarity reward (A11).** Each word adds `ln(1-mu + mu*P_T/P_2)`, so a word the voice finds improbable scores highest. With P_T = 0.01 the term is -0.348 at P_2 = 0.5 and +1.308 at P_2 = 0.001 (check). Low P_2 is where back-off joins sit, and back-off already cut word-trigram attestation to .608; LEARNED-TEMPLATE died at malformedness 0.46.
2. **The seed draw carries no input information.** At 40,000 pool rows, P_T puts 0.495 of its mass on the 30 commonest reply tokens, against their unigram share of 0.49 (check). For "what movie are you watching ?" the top draws are `i . ? you , a to my am the`. The "A12, N2 answered" row is unsupported.
3. **"Seed mass stays at least 0.5" holds only in total.** In any context the seed never saw, earlier-session HEARD supplies all the mass. With a 349-line seed, 95.1% of pool replies contain a token the personality lacks (structure designer's probe), so that is the usual case.

**Structure**

1. **The boundary rule does not produce frames.** At 1,000 / 10,000 / 100,000 lines it cuts 53% / 66% / 72% of gaps, and mean unit length is 1.77 / 1.45 / 1.35 tokens (check). At 100,000 lines 72% of units are single tokens and 75% of unit types occur once. Hutchens and Alder reported the same: most chunks were single words, and 66,821 of 70,171 were discarded. Kill test 1's 0.298 reference used spans of up to 8 tokens, so it does not describe these units.
2. **The slot rule goes far past its evidence.** "Two or more fillers" marks 80% of tokens as slots at 100,000 lines (designer's own probe). St. Clair's .93 accuracy covers only the 45 commonest frames and 6.3% of tokens. Goodman called classes from 100,000 words "very poor". This is the line already killed at 0.46 malformed, and PICK-FRAME-1 misfired 9/52.
3. **Relevance is PAIR-FIT again, on sparser units.** LINK is nPMI with shared tokens dropped, moved from words to frames. Its kill bar is 0.62 against a measured 0.610 that changed no picks (149 against 140).

**Memory**

1. **`fit` is the weakest reading of the three.** With exact vectors, which is an upper bound on the random projection, AUC is 0.53 at 1,000, 10,000 and 40,000 rows (check). It does not grow with data and sits below plain IDF word overlap at 0.61. Its own kill test 2 (0.65) fails.
2. **The outcome table cannot fill.** A session yields one negative bit, at its end. CHAT-PICK needed about 195 decisive picks and had 49 and 40. At prior strength 30 the learner matched the fixed chooser on 159 of 160 cards. Singh's result needed 62 hand-built states and still gave p = 0.059; here the states are clusters over vectors Sahlgren and Lenci call substandard.
3. **The voice split is nominal and the re-wording is unsupported.** VOICE starts as 349 lines that hold no exchanges, so nearly every step escapes into HEARD. `sim` is earned by the plan's context, then credited to a walk that keeps only one word pair of the plan. The one measured retrieval gain (116 against 83) was MiniLM, not own-exposure vectors.

## 2. Ranking

1. **Conservative.** It is the smallest build, and a stripped form of its reading (unigram in place of P_2) is the only one that cleared 0.65: 0.67 at 10,000 rows and 0.72 at 40,000 (check).
2. **Memory.** Its floor is whole-line retrieval, which is a measured thing, but both of its learned parts fail or cannot be powered.
3. **Structure.** Its core mechanism fails a direct test, and it repeats two lines the record already killed.

## 3. Ideas worth taking

- **Conservative:**
  - Source-tagged counts rebuilt from the log, with a ledger entry per emitted word.
  - Learning after the reply.
  - The one-word back-off floor (0 of 749,972 adjacent pairs unattested).
  - The cross-turn conditional-lift reading, always reported beside its shared-word-masked form (0.67 at 40,000 rows).
  - A separate case and separator channel.
- **Structure:**
  - The reach curve as a seed-size requirement: 349 lines reach 0.4% of replies, 100,000 reach 29.8%.
  - The attested-join check, kept as a receipt.
  - The own-count cap `min(self, 1 + seed)`.
  - The card-normalised pick learner, off by default.
- **Memory:**
  - The exchange (previous line, cue, reply, speaker) as the stored unit.
  - Own previous line in the key.
  - Distinct-speaker counts for the heard model.
  - A random-feedback arm in any learner test.
  - A "plan verbatim" arm as the retrieval baseline.

## 4. Defects shared by all three

- **The fit thresholds do not connect to picks.** All three stop at an AUC of 0.62 to 0.65 on real against shuffled human replies. IDF word overlap alone scores 0.61 (check), the same as PAIR-FIT, and PAIR-FIT changed no picks. Shuffled human replies are easy negatives; no design tests fit among its own generated candidates.
- **No design names a usable voice seed.** The 349 lines are too small, 151,000 of the 198,740 pool rows are PersonaChat with its non-sequitur replies, and the record found no own voice on disk.
- **Supply is untested.** About 36% of old menus held a fitting line. No design measures whether 50 generated candidates contain one.
- **Evaluation is single-turn.** Outside readers agree 65 times in 100, and none of the designs has a multi-turn measure.
- **Own-output learning is untested.** Caps are guesses, Goodman's lock-in warning applies, and unbounded memory is unaddressed.
- **Small-corpus constants come from LLM-written stand-in text.** The .47 to .06 copy figures were not measured on human chat.
- **Conservative's "110 of 200" bar is weak.** It passes 9% of the time with no real difference and only 53% of the time at a true 55% (check).

## 5. The one experiment to run first

Run a supply-and-rank test on parts that already exist, preregistered and with the owner's go.

- **Setup:** train the junction-fixed count walk, with the one-word back-off floor, on the pool minus held-out dialogues. For 300 held-out human contexts, make 50 candidates. Build a second menu from sparse whole-line retrieval with no MiniLM.
- **Supply:** two outside readers mark each menu for whether any line is both well-formed and fitting. The bar is the old 36% (interval 0.26 to 0.47).
- **Rank:** check whether the shared-word-masked lift reading ranks a fitting line above the menu median more often than IDF overlap does.
- **Decision:**
  - If supply fails, all three designs fail.
  - If supply passes and rank fails, only verbatim retrieval survives.
  - If both pass, build the conservative core with the memory design's exchange store.