# Structure-first successor: phrase frames with slots

New numbers marked "probe" come from two read-only count scripts I ran on the pinned 198,740-row human pool (2,000 held-out replies, one split, lower-cased, not preregistered): `C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/design_structure/slot_probe.py` and `C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/design_structure/span_probe.py`. Nothing in the repo was changed.

## 1. Core idea
MegaHAL walks over symbols; this design walks over **phrase frames**: variable-length chunks cut where its own counts show a boundary, with slots where its own counts show substitution. A reply is a plan of two to five frames from START to END, found by beam search, then filled. Whole-line frames are rejected on the probe: at 184,824 lines only 88 of 2,000 held-out replies (4.4%) were a stored line with one or two tokens swapped, while at 100,000 lines 29.8% were three or fewer attested spans.

## 2. Components and data structures
| Store | One entry holds |
|---|---|
| LOG | event id, speaker, session, turn, time, raw text; append-only, everything else rebuilds from it |
| LEX | case-folded token, its case forms, counts |
| TRI | token triple (a, x, b), count per speaker, up to 8 line ids |
| UNIT | chunk id, token sequence, count per speaker |
| SLOT | context (a, b), filler set F(a,b) with counts |
| FRAME | unit id, slot positions, seed count, self count, heard count |
| PLAN | (f[i-2], f[i-1], f[i]) within a line, same three counts; START and END are frames |
| LINK | (frame g in a line, frame f in the next line), count |
| LEDGER | per reply: frames, fills, joins, source line ids, scores |

## 3. Learning rules
Learning runs after the reply is emitted. Each event adds 1.

- **Boundary** (entropy rise, as in the repo's `segment.py`, moved to word level; Hutchens and Alder thresholded the same quantity): H_f(i) = -SUM_x p(x | t[i-1] t[i]) log2 p(x | t[i-1] t[i]); H_b likewise backward. Cut between t[i] and t[i+1] when H_f(i) > H_f(i-1) or H_b(i+1) > H_b(i+2). Units are recomputed by replaying LOG between sessions.
- **Slot:** position i of a unit is a slot when |F(a,b)| >= 2, with a = t[i-1], b = t[i+1], F(a,b) = {x : c(a,x,b) >= 1}.
- **Fill:** P(x | a,b,t) = max(c(a,x,b) - d, 0)/c(a,.,b) + lam * sh(x,t)/SUM_z sh(z,t); sh(x,t) = number of contexts x and t share (0 if under 2); d = 0.75; lam = d*|F(a,b)|/c(a,.,b).
- **Plan:** P(f | h) = max(c(h,f) - d, 0)/c(h) + d*N1(h)/c(h) * P(f | shorter h), down to unigram; N1(h) = distinct followers of h.
- **Link:** L(g,f) = log[p(g,f)/(p(g)p(f))] / (-log p(g,f)) over adjacent line pairs; pairs sharing a token are dropped.

What triggers what:
- **Partner line:** TRI, UNIT, SLOT, and heard counts in FRAME and PLAN. LINK(g->f) for (own previous line -> this line), because a human wrote the second line.
- **Own line:** a said-tally. If composed (one or more joins or swaps), its FRAME and PLAN entries get self +1; voice count = seed + min(self, 1 + seed). Own lines never raise LINK.
- **Outcomes:** off by default. If picks exist, the card-normalised take-the-best learner with fixed-order prior a = 30 orders five readings: plan, link, fill, frame count, borrowed-fill count. Untaught, it equals the fixed score.

## 4. Reply procedure
1. Segment the partner line losslessly; fold case for keys.
2. Parse into frames G: longest known units first, then single tokens.
3. Beam search, width 8, from START over voice frames. Step score = log2 P(f | f[i-2], f[i-1]) + B*max over g in G of L(g,f); B = 1 (guess). The own previous line joins G at weight 0.5.
4. A join is allowed only if the token pair across it is attested in TRI.
5. Keep the 50 best plans reaching END. Fill each slot with argmax of log2 P(x | a,b,t) + max over partner tokens y of L(y,x).
6. S = mean plan term + mean fill term + B*mean link term, per frame.
7. Emit the top plan, restore case from LEX, write LEDGER, then learn.
8. If G is empty, the plan comes from the voice prior at START.

## 5. Own versus other
Speakable frames and plans are those with seed or self count above zero. Partner text supplies boundary, slot and link evidence and, optionally, fillers marked "borrowed" in the LEDGER. A partner's frame never becomes speakable.

## 6. Answers to MegaHAL's mistakes
| Mistake | Mechanism |
|---|---|
| A1, R3 learns partner before replying | learn after emit; frames never cross |
| A2 never learns own output | capped self counts |
| A3 no forgetting | rebuild from LOG minus a source; decay not addressed |
| A4 short-line drop | no order gate |
| A5-A7 fixed order, raw counts | variable units, discounted interpolation |
| A8, A9 scorer reads only own output | smoothed, defined for any line |
| A10, R5 stepped surprise | per-frame mean |
| A11, A12, N2 rarity; vacuous or random start | link term; START |
| A13 wall clock | fixed beam and K |
| A14 keyword bag | ordered frame parse |
| A15, A16, R7 hand lists | none; directed LINK (learning my->your is a guess) |
| A17, A18 no speaker, one turn | speaker on counts; own previous line in G |
| A19 no outcome | optional pick learner |
| A20 echo | voice counts; borrowed fills logged |
| A21, N1, P9 case | folded keys, separate case |
| A22 unbounded | capped line ids; eviction not addressed |
| P1-P8 port and prereg faults | not addressed |

## 7. Earlier results
Builds on: "learning has to happen over kinds of replies" (frames are kinds); the heard/voice split in the letter-prior report; `events.py`, `segment.py`, the PPM-C and Pitman-Yor smoothers, pair-fit nPMI, TTBCardShare.
Risks repeating: EMPTY's 3.6% buildable (the probe's 4.4% is the same order); the learned-template line killed at malformedness 0.46; PICK-FRAME-1 misfires 9/52; pair fit at 0.595-0.610 with no gain on picks; pick runs of 49 and 40 decisive picks against 195 needed.

## 8. Lifted rules
- **No more data:** broken. A 349-line voice reached 0.4% of held-out pool replies in three spans (probe). Put back, the design fails.
- **No echo:** broken only by borrowed fills. Switched off, it still works; the lost topicality is a guess.
- **No free generator:** broken, cannot be restored; the LEDGER replaces pointers.
- **No gates:** the join test is a gate. As a receipt, malformed output rises (guess).
- **No own-resemblance:** self counts break it; removable.
- **No hand lists:** kept.

## 9. LLM-free audit
Every store holds integer counts; standard library only; nothing pretrained. Hand-set: the token rule, d, B, beam 8, K 50. The seed must be human-written. LLM picks that update counts would put an LLM inside the loop, so outcomes stay off without a ruling. Optional MiniLM plug-in: nearest stored line when step 2 finds no known frame; without it those turns get the voice prior only.

## 10. Cost
| Lines | Tokens (probe) | Contexts (probe) | Memory (guess) | Reply (guess) |
|---|---|---|---|---|
| 1e3 | 12,372 | 7,862 | under 20 MB | under 20 ms |
| 1e5 | 1,209,675 | 265,393 | 0.5-1 GB in Python | under 100 ms, followers capped at 200 |
| 1e6 | about 12 million (extrapolated) | not measured | disk store needed | same cap |

Learning is linear in tokens.

## 11. Kill tests
1. **Reach.** At 1e5 lines, share of held-out human replies expressible as three or fewer induced frames. Free spans reach 0.298 (probe). Below 0.20 ends it.
2. **Fit.** AUROC of LINK on real against shuffled reply pairs. Pair fit scored 0.610. At or below 0.62 ends it.
3. **Form.** Outside readers mark 200 composed replies. Malformed above 0.30, or replies with no join above 0.50, ends it.

## 12. Weakest point
Frames give form, not something to say. Reach comes from corpus size, which is the "more data" circle. Reachable is not fitting: the only fit signal is co-occurrence counts already measured weak here. Slot classes at this scale are sparse or noisy by the published frame results.

---
Probe detail (for checking; pool responses, held-out dialogues excluded from training, spans capped at 8 tokens, boundary markers included):
- Whole-line frames, held-out replies that are verbatim / one-slot / two-slot: 1,000 lines 7 / 2 / 0; 10,000 lines 26 / 11 / 9; 100,000 lines 61 / 38 / 41; 184,824 lines 76 / 46 / 42 (each of 2,000).
- Attested-span cover, share of held-out replies in <=2 / <=3 / <=4 / <=5 spans: personality (349 lines) 0.001 / 0.004 / 0.009 / 0.017 with 95.1% containing an unseen token; pool 1,000 lines 0.017 / 0.054 / 0.104 / 0.154; 10,000 lines 0.061 / 0.154 / 0.274 / 0.389; 100,000 lines 0.131 / 0.298 / 0.465 / 0.607.
- Share of training tokens sitting in a two-sided context with two or more fillers: 0.22 (349 lines), 0.40 (1e3), 0.63 (1e4), 0.80 (1e5). This counts every context, so it is not comparable with the published 6.3% figure, which used the 45 most frequent frames.
- The span cover measures reach by arbitrary attested spans without slots; the induced-boundary, slotted version in the design was not built or run.
Design copy on disk: `C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/design_structure/design.md`