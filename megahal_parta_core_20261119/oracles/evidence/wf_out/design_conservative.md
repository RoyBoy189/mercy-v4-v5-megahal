# Conservative continuation: source-tagged counts, a blend, and a learned trigger table

## 1. Core idea
Keep MegaHAL's engine (integer counts from one exposure, forward and backward walks from a seed, many candidates) but hold the counts in source-tagged stores, so heard text and spoken-from text never merge silently. Replace deepest-context raw counts with a PPM-C blend over 0-2 words of context that never samples below one word, so every adjacent word pair stays attested and every join is recorded. Replace the hand lists and max-surprise with one counted table of cross-turn word pairs (trigger pairs) read through a small conversation cache, used to seed a reply and to score it against the partner's line.

## 2. Components and data structures
| Store | One entry holds |
|---|---|
| LOG (append-only JSONL) | event id, session, turn, speaker class (`seed`, `partner:<id>`, `self`), byte-exact text, time |
| COUNTS[class][dir][k], k = 0..2 | (k case-folded context words, next word) -> integer; dir = forward or backward; class = SEED, HEARD or SAID |
| POST | word bigram -> list of (line id, position); deeper edges are confirmed by reading the line |
| TRIG | (word u in a line, word v in the other speaker's next line) -> count, with row totals |
| DF | word -> number of lines containing it |
| SURFACE | (previous word, folded word) -> cased-form counts; (word, next word) -> separator counts |
| LEDGER (one per reply) | per emitted word: table, depth used, supporting line ids; switch points; all K candidates with scores; RNG seed |

Everything except LOG is rebuilt by replaying LOG.

## 3. Learning rules
**Any line logged** (any length). For each position i and k = 0..2:
`COUNTS[class][fwd][k][(w[i-k..i-1]), w[i]] += 1`; the same on the reversed line for `bwd`; `POST` append; `DF[w] += 1` once per line; `SURFACE += 1`.

**A line that answers the other speaker's line** (partner after self, or a seed dialogue's response after its context). For every u in the earlier line and v in the later one:
`TRIG[u,v] += 1 / (len(earlier) * len(later))`, so one exchange adds one unit. Self-after-partner pairs are not counted; that would teach the system its own choices.

**Timing.** The partner's line enters HEARD and TRIG after the reply is emitted.

**Voice count at reply time:**
`c_V(x,s) = c_SEED + a*c_HEARD(earlier sessions) + b*c_SAID`
`a = alpha * min(1, N_SEED/N_HEARD)`, `b = beta * min(1, N_SEED/N_SAID)`, N = token totals.
alpha = beta = 0.5 are guesses. Seed mass stays at least 1/(1+alpha+beta) = 0.5 of the voice. This session's HEARD has weight 0.

It learns from partner lines (HEARD, TRIG), its own lines (SAID), and outcomes only as the literal next partner line (TRIG). No reward, pick or inferred label.

## 4. Reply procedure
1. Segment the partner line losslessly; fold case for lookup only.
2. Cache h: partner line (weight 1), own previous line (0.5), partner's previous line (0.25); guessed weights.
3. Word weight `a(u) = ln((N_lines+1)/(DF[u]+1))` times cache weight, normalised to sum 1.
4. `P_T(v|h) = sum_u a(u) * TRIG[u,v]/TRIG[u,.]`, over the voice vocabulary.
5. Voice model: `P_0(s) = (c_V(s) + q_0/(V+1)) / (n + q_0)`; `P_k(s|x) = (c_V(x,s) + q_k(x)*P_{k-1}(s|x')) / (n_k(x) + q_k(x))`, `q_k(x) = sum_s min(1, c_V(x,s))`. For generation the recursion stops at `P_1 = c/n`.
6. For each of K = 50 candidates: seed `v ~ P_T(.|h)`; if h has no known word, `v ~ P_1(.|START)`. Forward walk from v: sample s in proportion to `P_2(s|x) * (1 + gamma*P_T(s|h)/P_0(s))`, gamma = 1 (guess), until END. Backward walk: its context is the first two words of the forward part (the C junction), same rule on `bwd`.
7. Score `S(r) = (1/|r|) * sum_i [ ln((1-mu)*P_2(r_i|x_i) + mu*P_T(r_i|h)) - ln P_2(r_i|x_i) ]`, mu = 0.3 (guess), full blend. Emit the argmax; ties by seeded hash.
8. Restore case and separators from SURFACE. Write LEDGER, log the reply to SAID, then log the partner line.

Logged as receipts, never filters: `repetition.py` reason codes, verbatim-training-line flag, switch count.

## 5. Own versus other
The voice is `c_V`. Three properties keep it distinct: every count carries a class and line id, so any source can be reweighted or retracted by replay; this session's partner text cannot be sampled as a span, it only steers through `P_T`; the seed keeps a fixed minimum share. The measure: bits/char of emitted lines under `LetterPrior(SEED+SAID)` against `LetterPrior(HEARD)`.

## 6. Mistakes answered
| Mistake | Mechanism |
|---|---|
| A1, A20 learn-before-reply, echo | learn after reply; this-session HEARD weight 0 |
| A2 own output never learned | SAID, capped by b |
| A3 no forgetting | no decay; per-source weights, retraction by replay |
| A4 short-line drop | removed |
| A5-A7 fixed order, no smoothing | PPM-C blend, 0-2 words |
| A8, P2 junction | C junction; recombination read at word trigrams |
| A9-A11 scorer | S(r): proper probabilities, per-word mean, reads the input |
| A12, N2 no keyword | sentence-opening seed; S still uses h |
| A13 wall clock | K recorded |
| A14 bag of keywords | not addressed: h is a weighted bag |
| A15, A16 hand lists, swap | DF weights; TRIG learns I/you across speakers |
| A17 no speaker | class on every count |
| A18 single turn | two previous lines in h |
| A19 no outcome learning | not addressed beyond TRIG |
| A21, N1, P9 case | folded lookup, separate surface channel |
| A22 unbounded memory | not addressed; growth is linear |

## 7. Builds on, and risks
This is a conversational successor; its ledger also serves the study's attribution aim.

Builds on: `LetterPrior` (a proper PPM-C blend; the port's D5 estimator sums to 1.7-4.1); the per-speaker rows of v4 `keyprob.py`; `events.py`; `repetition.py` as receipts; the probe on stand-in corpora, where back-off with a depth-1 floor kept every adjacent pair attested (0 of 749,972 unattested) while verbatim copying at 350 lines fell from .47 to .06.

Risks repeated: TRIG is PAIR-FIT again (real against shuffled 0.595 and 0.610; 149 against 140 picks, no gain). It is a recombiner: new content can only come from the seed. LEARNED-TEMPLATE died at malformedness 0.46, and the probe's back-off lowered 5-gram attestation to .72. Single-turn pickers cannot show coherence.

## 8. Lifted rules
| Former rule | Broken? | If put back |
|---|---|---|
| No partner word, ever | Yes: TRIG[u,u], older heard spans | Runs with the TRIG diagonal dropped, a = 0 and session words masked. Guess: large loss |
| No own-reply resemblance | Yes when beta > 0 | Works with beta = 0 |
| Compose only through ENA pointers | Yes: free generator | Does not work; the ledger is the substitute |
| No more data | Yes: seed and dialogue pairs | Runs; TRIG stays empty until live exchanges arrive |
| No hand lists, gates, reactions, pass-learning, gold | No | - |

## 9. LLM-free audit
Segmenter (character-class rule), LOG, COUNTS, POST, TRIG, DF, SURFACE, blend, sampler (`random.Random`), scorer, LEDGER, receipts: standard library, nothing pretrained. Optional plug-in: frozen MiniLM to choose which past exchanges feed `P_T`; without it only word-level triggers remain, and the one measured retrieval gain (116 against 83) is given up. Data leak paths: the seed must be human-written (v2 logs are LLM text), and an LLM partner's lines enter HEARD and TRIG, so they get class `partner:llm` with a = 0.

## 10. Cost (estimates, not measured; 10 words per line)
| Lines | Memory | Learn per line | Reply |
|---|---|---|---|
| 1e3 | under 20 MB | under 1 ms | about 10 ms |
| 1e5 | 1-2 GB in Python dicts; TRIG is largest | about 1 ms | about 0.1 s |
| 1e6 | needs SQLite, TRIG rows cut to their top 50 words | several ms | 1 s or more without cached cumulative tables |

## 11. First three kill tests
1. **Selector.** S(true reply) against S(shuffled reply) on held-out pool dialogues. AUC below 0.65 ends the selector; PAIR-FIT's 0.60 gave no gain.
2. **Against stock.** A reader outside the system compares this design with the junction-fixed port on the same inputs. Fewer than 110 wins in 200 decisive pairs ends the design.
3. **Self-feedback.** 2,000 replayed-partner turns with beta = 0.5 against beta = 0. If distinct replies per 500 fall by more than 30%, own-line learning is removed.

## 12. Weakest point
Relevance rests on word-pair counts across turns. The closest measured thing, PAIR-FIT, separated real from shuffled pairs at 0.60 and changed no picks, and Rosenfeld found plain caches beat triggers at one million words. If test 1 fails, this design is a better-instrumented MegaHAL that still answers by coincidence.

---
Designer notes (outside the 12 sections):
- Nothing was run for this design; no repo file was changed. I opened two repo files read-only to check formulas: `c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/experiments/identity_prior_20261101/letter_prior.py` (the PPM-C blend in section 4 step 5 is its formula moved to word level, with fractional type counts added by me) and `c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/model.py`.
- All parameter values (alpha, beta, gamma, mu, cache weights, K, the 0.65 / 110-of-200 / 30% kill thresholds) and all section 10 costs are my guesses, not measurements. Every result figure quoted comes from the research digest, not from my own run; the .47 -> .06 and .72 figures are from the probe's LLM-written stand-in corpora at 350 lines, order 4 over alternating symbols, not from this word-level design.
- Draft saved at C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/designer_conservative/design.md (about 1,290 words excluding table punctuation).