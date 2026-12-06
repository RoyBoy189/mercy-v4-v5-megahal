# Critic report: build, test and compliance

Two throwaway checks were run (one split, not preregistered, my reading of each formula, unreviewed). Scripts:
- `C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/critic_build/fit_check.py`
- `C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/critic_build/frames_check.py`

`fit_check.py` uses the pinned pool, held out by dialogue, with 2,000 real-versus-shuffled reply pairs and training sizes of 349 / 1k / 10k / 100k rows. Nothing in the repo was changed.

## 1. Defects per design

### Conservative
1. **The selector fails its own kill test 1 and brings max-surprise back.**
   - S(r) AUC was 0.549 / 0.559 / 0.564 / 0.564 across the four sizes, against a bar of 0.65. With the TRIG diagonal dropped it was 0.540–0.550.
   - S = mean ln(1−μ+μ·P_T/P_2) pays for low P_2. Spearman between S and the reply's mean surprisal rose from 0.16 to 0.73 at 100k rows.
   - About 0.40 of P_T mass sits on the 25 commonest words. Top seeds for "i feel horrible i did something bad" were i, you, to, that.
2. **On the study's 349 lines it has no input path.**
   - The personality file is standalone statements (opened: "Hello there, it is indeed a great pleasure to meet you."), so it holds no exchanges and TRIG is empty.
   - S is then the constant ln(0.7) and the hash tie-break chooses, which is A12 on every turn.
   - The pool's class is never stated. As SEED, the "seed ≥ 0.5" guarantee protects a crowdworker voice. As HEARD, a ≈ 0.5 × 3.6k/2.4M ≈ 0.001 (token total extrapolated from the structure probe).
3. **Kill tests 2 and 3 cannot decide.**
   - At 110 of 200, P(pass | no difference) = 0.090 and P(fail | true 55/45) = 0.47 (exact binomial).
   - Test 3: SAID mass is capped at β·N_SEED. With the pool as seed, 2,000 turns add under 1% of voice counts, so a 30% fall cannot occur (arithmetic, not run).
   - Compliance: `partner:llm` gets a = 0, but TRIG is not zeroed, so an LLM partner still writes P_T.

### Structure
1. **Induced frames are function-word bigrams, and they shrink with data.**
   - On the personality, mean unit length was 2.08 tokens. Top units: "is a" ×61, "is the" ×34, "was an" ×13.
   - 673 of 789 distinct multiword units occur once.
   - At 10k pool lines the mean unit is 1.45 tokens and 46% of tokens are single-token units.
   - PLAN over three frames is therefore a 3–6-word n-gram model. "Two to five frames" caps replies near 4–10 tokens.
2. **Slots are nearly empty at 349 lines.**
   - There are 240 two-sided contexts with two or more fillers; 5 have content words on both sides.
   - 6.2% of filler pairs share two or more contexts, so the λ·sh term is zero for about 94%.
3. **It cannot be falsified in a week.**
   - Seven stores must exist before test 3 produces output.
   - Frame ids change at every between-session rebuild, which invalidates PLAN, LINK, self counts and ledger references. The design does not address this.
   - Test 1's reach is bounded by the designer's own 0.298 (frames are a subset of attested spans), so it measures corpus coverage, and only at 1e5 lines.
   - Test 2's bar of 0.62 against the measured 0.610 has no interval.
   - The join rule checks one token pair, weaker than MegaHAL's two-word context. The digest gives .52 word-trigram attestation at one word of context, against a 0.30 malformed bar after the 0.46 kill.

### Memory
1. **Both load-bearing readings are at chance.**
   - `fit` AUC was 0.544 / 0.542 / 0.538 / 0.537.
   - Recall@1 of 20 (chance 0.05): `fit` 0.05–0.06, `v` 0.06–0.07, plain word overlap 0.19–0.27.
   - By its own test 1 the learned vectors end. `fit` is the conservative TRIG pushed through a 1024-d random projection.
2. **Its kill tests are undefined or cannot bite.**
   - Test 1: a held-out dialogue's true exchange is not in X, so a context key cannot rank "true reply among 20". My figures score the candidate directly against the context, as a proxy.
   - Test 3 is a planted simulation. SIM-PICK-2 passed the same kind, yet per the digest "with real picks replayed, P(TAUGHT) stays at or below about 0.09".
   - Q's bit ("partner sent another line") is 1 on every turn but the last with a replayed or scripted partner, whatever the reply.
3. **It has the widest LLM leak.**
   - Step 2 stores (cue = own line, reply = partner line), and step 5 adds "each plan verbatim". An LLM partner's lines become emittable replies.
   - Those lines also feed df, C_w, N_w, HEARD and Q, while the audit says "LLMs appear only outside".
   - With a 349-line VOICE most contexts have c_V(h) = 0, so the wording comes from HEARD (read from the formula, not run).

## 2. Ranking
1. **Conservative.** Counts, blend and ledger are a few days of stdlib work, each part is testable alone, and the failure is confined to a replaceable selector.
2. **Memory.** Its first test costs a day and fails cleanly, but what survives is word-overlap retrieval plus a re-wording step that can only reduce fit.
3. **Structure.** It needs the most machinery before any falsifiable output, and its units collapse to n-grams.

## 3. Ideas worth taking
- **Conservative:**
  - LOG as the only truth, with class-tagged counts rebuilt by replay.
  - Learn after reply.
  - Back-off floored at one word, with a per-word ledger.
  - C junction.
  - SURFACE channel.
  - The `partner:llm` class, extended to every table.
- **Structure:**
  - The span-cover probe as a cheap supply measure (0.4% at 349 lines).
  - Outcome learning off until ruled on.
  - Stating plainly which lifted rules it cannot run without.
- **Memory:**
  - The exchange record (prev, cue, reply, speaker) in the log.
  - Own previous line in the key.
  - The 1-of-20 format with a word-match baseline and a random-feedback arm.
  - A status flag in place of canned text.

## 4. Defects shared by all three
- **Relevance rests on cross-turn co-occurrence counts.** These measured 0.54–0.56 in my run and 0.595–0.610 in PAIR-FIT, and none has a fallback. The only strong LLM-free signal I saw was shared words, which is echo.
- **None conditions on input at 349 lines.** All need the 198,740-row pool, and none says whose voice that makes.
- **MiniLM is "optional" in all three.** It is a pretrained transformer encoder, the ruling is open, and no design shows results without it.
- **Every live learning path takes partner text.** The digest records every partner and reader on this PC as an LLM ("No human tap is on this PC"). Only human-pool replay is clean, and no design enforces that structurally.
- **The "outside reader" is unnamed.** Thresholds carry no intervals or power.
- **Constants are hand-set** (α, β, γ, μ, d, B, 0.5, a = 30). Only memory's λ has a fitting procedure.
- **Single-turn tests cannot show multi-turn coherence.**

## 5. The one experiment first
Run a preregistered, zero-LLM selection bake-off on held-out human pool dialogues.

- **Readings:** S(r), P_T alone, frame/word nPMI LINK, random-index `fit` and `v`, context match to stored exchanges, and word overlap as baseline, each with and without shared words.
- **Measures:** real-versus-shuffled AUC and recall@1 of 20.
- **Sizes:** 349 / 1k / 10k / 100k rows, with bootstrap intervals and a random-score control.
- **Cost:** my rough version ran in under four minutes on CPU.
- **Decision rule:** if no reading beats word overlap, or clears a fixed bar with shared words removed, build only the ledgered count core as an attribution instrument. No conversational successor is justified.

My preliminary numbers point that way, but they are unreviewed and come from a single split.