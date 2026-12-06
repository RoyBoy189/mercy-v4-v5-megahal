# Design B: Exchange memory first

## 1. Core idea
The unit of memory is the exchange (the line before, the line answered, the reply), not the n-gram. A reply is chosen by matching the present two-line state against stored exchanges, using keys built from word vectors the system accumulates itself, and then reading each candidate against the partner's line. A word-level Markov model only re-words the chosen reply in the system's own voice.

## 2. Components and data structures
- **Event log** (append-only; lift `mercy_v5/events.py`). Entry: id, session, turn, speaker, raw text, time, ledger for own lines. Other stores rebuild from it by replay.
- **Exchange store X.** Entry: `(prev_id, cue_id, reply_id, reply_speaker, merge_count, kind)`. `cue` is the line answered; `prev` is the replier's own line before it.
- **Word table W.** Per case-folded word: line count `df`; fixed sparse index vector `r_w` (D = 1024, 8 non-zeros of ±1, seeded by a hash of the word); learned vectors `C_w` (same line) and `N_w` (next turn).
- **Line vectors L.** `v(x) = Σ g(w)·C_w`, `b(x) = Σ g(w)·r_w`, `p(x) = Σ g(w)·N_w` over the words of x, unit-normalised; `g(w) = ln(N_lines/df_w)`.
- **Count models HEARD and VOICE.** Word trigrams, with separate punctuation and case channels as in the Ruby rewrite. Edge entry: count per speaker, ids of contributing lines.
- **Outcome table Q.** Per (context kind k, reply kind j): successes `s`, trials `n`. Kinds are leader clusters over `v` (new centroid when the best cosine < 0.5; a guess).
- **Turn state.** Own previous line `a`, partner line `b`, session vector `c ← 0.5·c + v(line)`.

## 3. Learning rules
Trigger: any line heard or read from the seed corpus (any length).
- `df_w += 1` per distinct word; `C_w += Σ r_u` over the line's other words u.
- For the line x it answers: `N_w += Σ_{u∈line} g(u)·r_u` for each `w ∈ x`. Store one X entry.
- HEARD: `count[speaker][h,w] += 1` per trigram; append the line id.

Trigger: own line emitted. The same trigram update into VOICE only; one X entry with `reply_speaker = SELF`.

Trigger: the partner's next event after an own line (kinds k, j). `n_kj += 1`; `s_kj += 1` if the partner sent another line, 0 if the session ended. Read with back-off:
`q_j = (s_j + a·q_0)/(n_j + a)`, `q_kj = (s_kj + a·q_j)/(n_kj + a)`, `a = 30`, `q_0` = overall continuation rate.

The weights λ are refitted offline by grid search on held-out next-line rank. It learns mostly from partner lines, then from its own lines, and weakly from outcomes (one literal bit per turn).

## 4. Reply procedure
1. Log partner line `b` unchanged; look words up case-folded.
2. Close the last turn: update Q; store the X entry (cue = `a`, reply = `b`); apply section 3.
3. Score every X entry e: `sim = λ1·cos(v(b), v(e.cue)) + λ2·cos(v(a), v(e.prev)) + λ3·cos(c, v(e.cue)) + λ4·cos(b(b), b(e.cue))`. Keep the top 50.
4. The 10 distinct reply lines with the highest summed sim become plans.
5. For each plan make 5 wordings. Seed with the plan's highest-`g` adjacent word pair; walk forward; walk backward conditioned on the forward part (C's junction). Each step samples from the VOICE row; escape mass goes to HEARD limited to the plan's words, then all of HEARD. Back-off stops at one word of context, so every adjacent pair stays attested. K = 50, plus each plan verbatim.
6. Read each candidate y: `fit = cos(p(b), b(y))`; `voice = −bits per word under VOICE`; `out = ln(q_kj/(1 − q_kj))`.
7. Choose `argmax z(fit) + z(sim) + z(voice) + out`, z-scored within the turn. Equal weights are a guess.
8. Emit; log the ledger (per word: row used, depth, source line ids); apply the own-line update.

An empty store returns a status flag; otherwise it always answers.

## 5. Own versus other
VOICE holds only the seed voice corpus and lines the system has said. HEARD holds everything else, one row per speaker. Generation uses the per-speaker-over-global form already in `mercy_v4/keyprob.py`:

`P(w|h) = max(c_V(h,w) − d, 0)/(c_V(h) + θ) + ((θ + d·t_V(h))/(c_V(h) + θ))·P_H(w|h)`

`t_V(h)` = distinct continuations of h in VOICE. `P_H` counts distinct speakers who produced `(h,w)`, so one partner counts once. A heard span crosses only by being spoken through the escape branch, and the ledger marks it borrowed. The current session's partner lines are left out of `P_H`. Voice counts accumulate and are never replaced. Receipt per reply: bits/char under VOICE minus bits/char under HEARD (existing `LetterPrior`).

## 6. Answers to MegaHAL's mistakes
| Mistake | Mechanism |
|---|---|
| A1, A17, A20 shared model | VOICE/HEARD split; session exclusion |
| A2 no own output | Own lines into VOICE and X |
| A3, A22 no forgetting | Distinct-speaker counts; X merges near-duplicates |
| A4 short-line drop | Any non-empty line stored |
| A5–A7, A9 raw counts | Discounted interpolation scores any text |
| A8 recombination measure | Ledger records switch points |
| A10–A12 surprise selection | `fit`, `sim`, `out` |
| A13 wall clock | Fixed K |
| A14, A18 keyword bag, one turn | Two-line key, session vector |
| A15, A16, N1 hand lists, swap, case | `g(w)`, `N_w`, stored speaker, folded lookup |
| A19 no outcome learning | Q |
| A21, N2 keyword grab, uniform seed | Weighted escape; seed from plan |
| P1–P9 port faults | Not addressed |

## 7. Earlier results used, failures risked
Builds on: context match was the only retrieval change with a measured gain (116 vs 83, with MiniLM, Gemma sole judge); nothing read a reply against the partner's turn; "learning per line can never work", hence kinds; literal signals held where interpreted ones failed; prior strength 30 fixed restraint in simulation.

Risks repeating: PAIR-FIT-1, the same family as `fit` (AUROC 0.595–0.610; picks 149 vs 140); CHAT-PICK-1/2, where slow feedback taught nothing (about 195 decisive picks needed); PersonaChat replies that ignore their context; a self-resemblance loop.

## 8. Lifted rules
| Former rule | Broken? | If put back |
|---|---|---|
| No echoes | Yes: plans and escapes may reuse partner words | Works with fewer candidates; the rule rejected 171 of 200 stock port replies |
| No own-speech resemblance | Yes: VOICE learns own output | Works; freeze VOICE at the seed |
| No more data | Yes: needs the 198,740-row dialogue pool | Fails at start; the 349-line personality holds no exchanges |
| No reaction channel | Arguably: the continuation bit | Works; drop `out` |
| ENA-only composition | Yes: free generator | Works as retrieval; emit plans verbatim |

Hand lists, gold and human pickers are not used.

## 9. LLM-free audit
Event log, X, W, L, HEARD, VOICE, Q, clustering, grid search: counts, hashed random vectors and arithmetic. Nothing pretrained. The segmenter is a hand rule. The seed corpus must be human-written; the pool manifest names EmpatheticDialogues and PersonaChat. LLMs appear only outside, as partner or reader. Optional plug-in: frozen MiniLM in place of `v`. Without it the design gives up the only encoder with a measured gain here; own-exposure vectors at a million words were called "substandard" by Sahlgren & Lenci.

## 10. Cost (estimates, not measured)
| Lines | Line vectors (3 × 1024, float16) | Word table (2 × 1024, float32) | Reply time, brute force |
|---|---|---|---|
| 1e3 | 6 MB | about 2k types, 16 MB | milliseconds |
| 1e5 | 0.6 GB | guess 30k types, 0.24 GB | guess under 1 s |
| 1e6 | 6 GB; needs D = 256 or disk | guess 100k types, 0.8 GB | guess seconds; needs a word-index prefilter |

Trigram edges need an on-disk table at 1e6.

## 11. First three kill tests
1. **Context key.** Held-out human dialogues, true reply among 20 (chance 0.05). End the learned vectors if recall@1 with `v` is not above word match alone. End multi-turn state if adding `v(a)` gains less than 0.02.
2. **Reply fit.** Real versus shuffled pairs. End the design if the AUROC of `fit` is below 0.65; PAIR-FIT already reached 0.61.
3. **Outcome learner.** Planted-taste simulation with a random-feedback arm. End Q if the off-default share under random feedback exceeds 0.10, or a planted 70/30 taste is recovered in under 80% of runs at 1,600 turns.

## 12. Weakest point
Everything rests on `fit` and `v`, both learned from roughly a million words (my guess for 1e5 lines). The digest says such vectors sit near chance at that size, the count version of `fit` barely beat shuffling, and history matching is reported only at millions of lines. If tests 1 and 2 fail, what remains is word-match retrieval with a re-wording step, close to where chat Mercy was parked.