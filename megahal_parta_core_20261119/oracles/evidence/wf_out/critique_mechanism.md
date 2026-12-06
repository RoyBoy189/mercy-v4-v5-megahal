## 1. Defects per design

Numbers come from my own throwaway scripts (one split, not preregistered) unless marked "hand", which is arithmetic only.

**Conservative**
1. **The score S rewards misplaced trigger words.** Each term is `ln(0.7 + 0.3·P_T/P_2)`, which rises as the voice probability falls. On a six-line corpus with input "do you like dogs": S("i love my dog") = −0.196, S("my dog") = +0.027, S("dog") = +0.470. This is max-surprise again, so A10 and A11 are not fixed.
2. **One exposure gives a fully confident row, and unknown words give 0/0.** `TRIG[dogs]` after one exchange normalises to 0.25 per reply word. For "do you like zebras" the unseen word takes the largest weight (0.434) and has no row, so P_T sums to 0.566.
3. **Weights a and b do not bound what section 5 claims.** In a context seen only in HEARD, `P_2 = (c/n + P_1)/2` for any a < 1, because the fractional q scales with a (hand). In contexts shared with a 349-line seed, 1e5 heard lines give a ≈ 0.002, so about 550 exposures equal one seed count. The b cap is global: a seed-singleton transition said 50 times at b = 0.09 is 82% own.

**Structure**
1. **The boundary rule does not produce phrases.** At word level on 299 personality lines, then 1,000 and 10,000 pool replies, it cuts 44% / 54% / 66% of gaps; mean unit is 2.05 / 1.75 / 1.45 tokens. Adding 1% more lines re-segments 2.6% of old lines (17% more: 28%). Unit ids, PLAN counts and the "composed" test behind self counts therefore change at each rebuild, and old ledgers name frames that no longer exist.
2. **Fill is undefined and breaks attestation.** `Σ_z sh(z,t)` is zero for 98% / 88% / 72% of word types, so the similarity term is 0/0 and the fill probability sums to 1 − lam. At 10,000 lines 76% of slots touch another slot; filling two neighbours independently gives an unattested word pair 62% of the time (89% on the personality). The join test does not cover fills.
3. **Link cannot steer, and argmax plus self counts locks in.** nPMI of a pair seen once between once-seen frames is exactly 1.0, the maximum. `B·L` swings at most 2 bits between two frames. Two own uses of a count-1 transition against a count-1 rival move the discounted ratio from 1:1 to 9:1 (3.2 bits), and emission is a deterministic argmax (hand).

**Memory**
1. **The learned vectors collapse to one direction.** Built as written on 20,000 pool pairs, mean cosine between unrelated held-out lines is 0.989 for `v` and 0.988 for `p` (0.027 for `b`). Leader clustering at 0.5 gives one kind for 2,000 lines, so Q is one cell and `out` is constant. `fit` scores AUROC 0.546 and recall@1-of-20 0.072; word overlap alone scores 0.655 and 0.251. One reply ranked first for 310 of 500 cues. Subtracting the mean vector (not in the design) gives 0.748 and 0.192, part of which is shared words.
2. **Self-replay has three reinforcing paths and no cap.** An own line becomes an X entry, `sim` is summed over entries sharing a reply, and `voice` rewards low bits under a VOICE that has learned it.
3. **Several quantities are undefined.** Step 2 learns the partner line before replying, so A1 returns for df, C, N and X. `P_H(w|h)` is 0/0 for an unheard h and excludes the session, so a verbatim plan from this session scores infinite bits and `z(voice)` breaks. θ has no value. The outcome bit fails only on a session's last turn, so it charges farewells.

## 2. Ranking
1. **Conservative:** its formulas are mostly defined and normalised, and each defect has a local repair.
2. **Memory:** word-match retrieval of exchanges works, but its two learned parts are degenerate as written.
3. **Structure:** its own rule does not deliver its core unit, and its ids are unstable under replay.

## 3. Ideas to take
- **Conservative:** source-tagged counts rebuilt from LOG; learn after reply; the depth-1 floor; the PPM-C blend.
- **Structure:**
  - the per-item self cap `min(self, 1 + seed)`, the only per-item bound in the three;
  - the attested-pair join test, kept as a ledger receipt;
  - arbitrary attested spans (its probe: 29.8% reach) instead of induced frames;
  - dropping shared-token pairs so relevance is not echo.
- **Memory:** the exchange as stored unit with a two-line key; plan-verbatim candidates beside rewordings; distinct-speaker counts; a mean-centred next-turn vector as one reading; the random-feedback control.

## 4. Shared defects
- **Live association is written under own words and read under partner words.** All three count only own-line → partner-reply pairs (TRIG, LINK, N_w). A word a live partner introduces never gains a row until the system says it.
- **No shrinkage on single exposures.** The repo's count version needed `MIN_DF = 200` and `MIN_JOINT = 20` (`pair_fit.py:31-32`) to reach 0.60.
- **Own-output learning feeds a deterministic argmax.** The caps are global, per-item or absent.
- **The voice-versus-heard bits/char receipt tracks training size.** With 299 voice lines, held-out own lines score 2.775 bpc under VOICE. Under HEARD of 300 / 3,000 / 30,000 pool lines they score 3.44 / 3.21 / 2.66, and VOICE wins on 43 / 38 / 21 of 50. Scored after the own-line update, 2.775 becomes 0.919.
- **Conservative and structure read the own previous line through a table that predicts the partner's answer to it.** That answer is the line just received.
- **All three need a dialogue seed.** The 349-line personality holds no exchanges.

## 5. The one experiment
Run next-line ranking on held-out pool dialogues, true reply among 20, at 1e3, 1e4 and 1e5 pairs. Score with each design's exact relevance formula (S, LINK, `fit`) beside word overlap alone and a null trained on shuffled pairs. Run each formula twice: with all pairs, and with only the pairs the live rule would count. The bar is beating word overlap at recall@1, not an AUROC of 0.65; my check already puts `fit` at 0.072 against 0.251.

Scripts are in `C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/critic_mech/` (`c1_conservative.py`, `c2_structure.py`, `c3_memory.py`, `c4_bpc.py`). Nothing in the repo was changed.