# MegaHAL successor — detailed logic and formulas

2026-11-15, version 3 (corrected after two independent checks and one outside review; §10
lists what changed).
Author: Claude (Fable 5.2). Companion to `PROPOSAL_SUCCESSOR_ARCHITECTURE_20261115.md`, which
holds the evidence and the list of MegaHAL's mistakes. This file says **how the proposed
system works, step by step, and which formulas it uses.**

Status: proposal only. Nothing here is built. Every experiment named needs its own prereg and
Roy's go. The one binding rule assumed, in Roy's words: "no llms involvement with the internal
workings of the architecture".

How to read the labels:

- **[tested code]** the formula already exists in the repo with passing tests.
- **[checked]** I ran it today, on the tiny example or on the pool. Exploratory, one split,
  not preregistered.
- **[checker's run]** a number one of the four checkers produced and I did not re-run.
- **[untested]** my design choice. No run supports it yet.

All constants marked *(guess)* are placeholders to be fixed in a prereg, not tuned values.

---

## 1 · The system in one page

Two parts. Part A is a count-based generator with full provenance. Part B adds conversation.

```
LOG (append-only, the only truth): id, session, turn, class, exact text, time
  │ appended at steps 1 and 4 of every turn; replayed to build every table
  ├─► VOICE counts     seed lines (+ own lines when switched on)  ─► the walks (§3.6); seed words in Part A (§3.7)
  ├─► HEARD counts     partner:human lines                        ─► the walks only when β > 0 (§3.8); never at β = 0
  ├─► TURN-PAIR T      Part B                                     ─► seed words (§4.5) and the reading S (§4.4)
  └─► EXCHANGE store   Part B                                     ─► stored replies on the menu (§4.2)

partner line ─► seed words ─► K walks ─► MENU ◄─ R stored replies (Part B)
                                          │
                   relevance reading S(reply | partner line)  ◄─ T (Part B)
                                          │
                                    chosen reply ─► appended to LOG as class self
                                          │
                   LEDGER: every word → table, depth, source lines
                                          │
                   step 5: the partner's line is learned
```

One turn, in order:

1. The partner's line `b` arrives. It is appended to the log with its class. Nothing is
   learned yet.
2. A menu is built: `K` walks through the voice counts, each from its own seed word, plus
   (Part B) the replies of the top `R` stored exchanges.
3. (Part B) Each candidate gets a relevance reading `S` against the partner's line. Part A
   alone has no reading: it makes one walk and emits it (§3.11).
4. The top candidate `y` is emitted, appended to the log as class `self`, and its ledger is
   written.
5. Only now is the partner's line learned. What is written depends on its class:

| line | what changes |
|---|---|
| `b`, class `partner:human` | heard counts and their source lists (§3.3); the line count `N` and `df` (§3.7); Part B: the pair (system's previous line `a` → `b`) in `T` (§4.3); Part B: one exchange record (§4.1) |
| `b`, class `partner:llm` | the log record only. No table changes. |
| own reply `y` | nothing, unless own-line learning is switched on (§3.8). The pair (`b` → `y`) never enters `T`. |

Step 5 after step 4 is the fix for MegaHAL's learn-before-reply fault: the system can never
speak from the line it was just given.

---

## 2 · Notation

| symbol | meaning |
|---|---|
| line | one utterance, stored byte-exact |
| `w_1 … w_m` | the line's words after case-folding; separators and case are kept in a side channel (§3.2) |
| `START`, `END` | boundary markers. In the forward tables `START` is context only and `END` is predicted. In the backward tables the roles swap. |
| class | who produced a line: `seed`, `self`, `partner:human`, `partner:llm` |
| `c_k(x, w)` | count of word `w` after the `k`-word context `x` (k = 0, 1, 2) |
| `n_k(x)` | total count after `x`: `Σ_w c_k(x, w)` |
| `q_k(x)` | number of **distinct** words seen after `x` |
| `V` | number of word types in a count table, `END` included |
| cue, reply | a line and the next speaker's answer to it |
| `b`, `a` | the partner's current line; the system's own previous line |
| `K`, `R` | number of walks per turn; number of stored replies added to the menu |
| `N`, `df(v)` | number of learned lines (classes `seed` and `partner:human`, cues and replies alike); how many of them contain `v` |
| `V_r` | number of distinct words seen on the reply side of `T` |

### 2.1 Terms used below

- **the pool**: 198,740 human cue→reply rows from EmpatheticDialogues and PersonaChat, at
  `mercy_model_v4/experiments/ctp/pool/pool.jsonl`. Used for every pool check here.
- **the port**: the Python re-implementation of MegaHAL in `megahal_study_20261115/megahal/`.
  **D5** is the port's declared replacement for MegaHAL's raw-count estimator.
- **the 349-line seed**: MegaHAL's stock personality file, 349 standalone statements.
- **first proposal / first workflow**: the companion file and the research run behind it
  (three candidate designs and three critiques, kept in `wf_out\`, §9).
- **checker**: one of four independent agents that checked version 1 of this file (§10).
- **paired win rate**: over held-out (cue, real reply) pairs, the share in which the real
  reply reads higher than one shuffled reply; ties count half. 0.5 is chance.
- **recall@1 of 20**: the real reply is ranked first among itself and 19 other replies.
  Chance is 0.05.
- **bake-off**: the comparison of relevance readings in §6.2.
- **card**: the candidates shown for one pick. **Restraint**: the pick learner leaving the
  default order alone when picks carry no signal.
- **PAIR-FIT-1, SIM-PICK-2**: earlier Mercy studies (`mercy_model_v5`), cited where used.

---

## 3 · Part A — the core

### 3.1 The log **[append-only storage is tested code: `mercy_v5/events.py`; the class field and the rebuild rule are untested]**

One append-only file. Each record is `event_id, session, turn, actor, observed_at, payload`
as in `events.py`, with the exact text in the payload and a new **class** value (`seed`,
`self`, `partner:human`, `partner:llm`) that does not exist in that code yet.

Who sets the class:

- **Seed dialogues.** Each seed dialogue names one speaker as the system. That speaker's
  lines are class `seed` and form the voice. The other speaker's lines are class
  `partner:human` and form the heard counts. Which speaker is decision 4. A seed dialogue
  may instead name no speaker as the system; then all its lines are class `partner:human`.
- **Live partners.** The operator states the partner's class at session start. It is
  recorded in the log.

Every table below is a pure function of the log up to the last learned line (a partner line
sits in the log from step 1 but is learned at step 5). Rule: delete all tables, replay the
log, and the tables must come back byte-identical. This makes three things possible that stock MegaHAL
cannot do: attribute any count to its source lines, give a class a different weight, and
retract a source.

### 3.2 Intake: words and the surface channel **[untested as a whole]**

1. Split the line into alternating word and non-word pieces. The port's `segment()` already
   does this losslessly (a word is a run of letters and digits).
2. Case-fold each word piece. The folded words are the model's symbols.
3. Keep what was folded away in two small side tables, kept per class like the counts:

```
CASE[(folded word)]            → counts of each cased form        e.g. hal → {HAL: 3, Hal: 1}
SEP[(word, next word)]         → counts of each separator string  e.g. (hello, there) → {" ": 5, ", ": 1}
```

`SEP` is also kept for `(START, first word)` and `(last word, END)`, so the pieces before
the first word and after the last word (final punctuation, mostly) are restored by the same
rule.

At output the most frequent cased form and separator are restored (ties by fixed order).
Each word and each adjacent pair is looked up in the voice tables first, then in the heard
tables. A word or pair that reached the reply only through borrowing (§3.8) is found there.
Every word and pair a walk can emit has an entry in one of the two. The last fallback (lower
case, one space between words, nothing at a boundary) is reached only at a boundary the
length guard cut. A checker ran this on pool text with borrowing on: all 396,132 emitted
words and 378,132 inner pairs had an entry.

Why: in stock MegaHAL words and separators alternate in one stream, so "order 4" really means
two words, and odd orders add only separator context. It also means `Hello` and `hello` split
their counts. Hutchens made the same separation in his Ruby rewrite.

### 3.3 Learning a line: the count tables **[checked on the tiny example]**

For a line of class `C` with words `w_1 … w_m`, form the sequence

```
s = START, w_1, …, w_m, END          (positions 0 … m+1)
```

For every position `i = 1 … m+1` and every context length `k = 0, 1, 2` with `k ≤ i`:

```
c_k^C[ (s_{i-k} … s_{i-1}),  s_i ]  += 1
src_k^C[ (s_{i-k} … s_{i-1}),  s_i ]  append (line id, i)
```

The backward tables apply the same rule to `s` read right to left:
`s' = END, w_m, …, w_1, START`. There `END` is context only and `START` is the predicted
symbol that stops a backward walk. The `src` entries of the backward tables store the
position of the predicted symbol in the original sequence `s` (so `START` is position 0 and
`w_j` is position `j`), not its position in `s'`.

A line id is the log's event id, unique across classes. A line with no word is logged but
adds nothing to any table.

There is no short-line rule. A one-word line "yes" adds `c_0[(), yes]`, `c_1[(START), yes]`,
`c_1[(yes), END]` and so on. Stock MegaHAL would discard it.

`src` is what makes the ledger possible: each count knows the lines that produced it.

### 3.4 The scoring estimator: a real probability **[the recursion is tested code: `LetterPrior`; the open-vocabulary floor, START and END are new and checked on the tiny example and, by a checker, on 2,000 pool lines]**

Stock MegaHAL uses raw counts from one context depth. The port's replacement (D5) does not
sum to 1 (its values sum to 1.67–4.14). The proposal uses the blended PPM-C form that
`letter_prior.py` already implements and tests at letter level:

```
P_{-1}(w)   = 1 / (V + 1)                                  uniform floor; the +1 is one bucket for
                                                           any word never seen

P_k(w | x)  = ( c_k(x, w) + q_k(x) · P_{k-1}(w | x') )     if context x has been seen
              ───────────────────────────────────────
                      n_k(x) + q_k(x)

            = P_{k-1}(w | x')                              otherwise

x' = x with its oldest word dropped.     Final answer: P(w | x) = P_2(w | x).
```

In words: trust the counts at this depth in proportion to how much was seen (`n`), and pass
the rest down to the shorter context in proportion to how varied the continuations were
(`q`). A context followed by many different words is treated as unpredictable, so more
weight goes down.

Why it sums to 1: `Σ_w c_k(x, w) = n_k(x)`, and the lower level sums to 1 by induction, so the
numerator sums to `n + q`. The floor sums to 1 over the `V` types plus the one unknown bucket.

**Where it runs.** This estimator scores text. It is never used to choose a word or a reply.

- Per candidate, as a receipt in the ledger:
  `H(y) = −(1/(m+1)) · Σ_{i=1..m+1} log2 P_2(s_i | s_{i−2} s_{i−1})` bits per word under the
  voice tables. For `i = 1` the context is `(START)` alone and the term is
  `P_1(s_1 | START)`.
- Offline, to score any text under any class's counts. This is the attribution-instrument
  use, and it is what replaces the port's D5.

The walk uses a different estimator, `G` (§3.6). The reason is in §3.6.

### 3.5 Worked example **[checked: `proposal_ref/ref2.py`; reproduced independently by a checker]**

Seed corpus of four exchanges. The replying speaker is the system, so the four replies are
class `seed` (the voice) and the four cues are class `partner:human`.

```
line 1   cue: do you like dogs      reply: i love my dog
line 2   cue: do you like cats      reply: i love my cat
line 3   cue: what is your name     reply: my name is hal
line 4   cue: do you like tea       reply: i like green tea
```

Voice table: 20 predicted tokens (`n_0 = 20`), 12 types including `END` (`V = q_0 = 12`),
floor `1/13`.

```
P_0(dog)           = (1 + 12 · 1/13) / (20 + 12)          = 0.060096
P_1(dog | my)      = (1 + 3 · 0.060096) / (3 + 3)          = 0.196715     "my" → dog, cat, name
P_2(dog | love my) = (1 + 2 · 0.196715) / (2 + 2)          = 0.348357     "love my" → dog, cat

P_2(name  | love my) = (0 + 2 · P_1(name | my)) / 4        = 0.098357     never seen here, still > 0
P_2(zebra | love my)                                       = 0.007212     unknown word, still > 0
Sum over the 12 types + the unknown bucket at "love my"    = 1.000000
```

The receipt `H` on three lines:

```
i love my dog            0.74 bits per word      a stored line
i love my name is hal    0.90                    a splice of lines 1–2 and 3
my dog is green          4.09                    known words, pairs never seen together
```

### 3.6 Generating: the walk, with one dial **[checked on the tiny example; a checker ran it on 2,000 pool lines]**

Scoring may give mass to anything. **Generation must not**, or the provenance guarantee is
lost. So the walk uses a second estimator that stops at one word of context. `x_1` is the
word just before `w`, `x_2` the one before that:

```
G_1(w | x_1)       = c_1(x_1, w) / n_1(x_1)                       raw, one word of context

G_2(w | x_2 x_1)   = ( c_2(x_2 x_1, w) + τ · q_2 · G_1(w | x_1) )
                     ─────────────────────────────────────────    if the two-word context was seen
                              n_2 + τ · q_2

                   = G_1(w | x_1)                                  otherwise
```

`τ` is the **recombination dial**:

- `τ = 0` uses the deepest context only, as stock MegaHAL does. While `β = 0`, every window
  of up to three symbols in a walk not cut by the length guard is then attested in the voice
  tables (`START` and `END` counted as symbols). For a cut walk the guarantee covers every
  window that does not include the missing boundary symbol. With borrowing on it does not
  hold (§3.8).
- `τ = 1` gives the PPM-C amount of back-off to one word.

The first step of a walk, from `START` or from a seed word, has one context symbol and uses
`G_1`.

`G` only gives mass to words that have followed the previous word somewhere in the table.
Therefore **every adjacent word pair in every output is attested in the voice tables, at any
`τ`, while `β = 0`.** With the borrowing dial on (`β > 0`, §3.8) every pair is attested in
the voice tables or the heard tables, and the ledger says which. A checker
confirmed this on walks over 2,000 pool lines: 0 unattested pairs in 17,631 / 18,457 / 18,800
at `τ = 0 / 0.5 / 1`, with 0%, 22% and 33% of three-word windows unattested.

Same example, context "love my":

```
τ = 0     dog 0.5000   cat 0.5000   name 0             only lines 1 and 2 can continue
τ = 0.5   dog 0.4444   cat 0.4444   name 0.1111
τ = 1     dog 0.4167   cat 0.4167   name 0.1667        "my name" from line 3 becomes reachable
```

**The walk procedure**

1. For each of the `K` walks, draw one seed word `v` with probability
   `weight(v) / Σ weight`, using the recorded random seed (weights from §3.7; from §4.5 in
   Part B). There is one weight per distinct word of the partner's line that is in the
   voice vocabulary. If every weight is 0, draw uniformly among those words. If there is no
   such word, there is no seed. Identical walks are kept once.
2. Forward: start with context `(v)`. Sample the next word from `G` on the forward tables.
   Slide the context. Stop at `END`, or at a length guard of `maxlen` words per direction
   (40, *guess*; `START` and `END` are not counted). A reply cut by the guard is flagged in
   the ledger.
3. Backward: take the seed and the symbol after it, `v f_1`, where `f_1` is `END` if the
   forward half is empty. Sample the word before `v` from `G` on the backward tables with
   context `(f_1, v)`. Slide. Stop at `START` or at the length guard.
4. Restore case and separators from the surface channel.

Step 3 conditions the backward half on the forward half. This is what the C original does,
and what the port does not do (both of its walks start from the seed alone,
`megahal/generate.py:95-99`).

If no word of the partner's line is in the voice vocabulary, there is no seed: the walk
starts from `START` and runs forward only.

Sampling uses a recorded seed, and `K` is a fixed, recorded parameter. No wall clock.

**The per-word ledger: depth and supporting entries**

- **Depth** of a sampled word `w`: 2 if `c_2(x_2 x_1, w) > 0` in the table the word was
  drawn from (voice or heard, forward or backward), otherwise 1. The first sampled word of a
  walk has one context symbol and is depth 1.
- **Supporting entries** of `w`: the `(line id, position)` list `src_2(x_2 x_1, w)` at depth
  2, or `src_1(x_1, w)` at depth 1, from that same table.
- The **seed word** is not sampled from a context. Its entry is depth 0, and its supporting
  entries are every voice `(line, position)` that holds it. That list is never empty: a seed
  is always a voice word.

The ledger says where each step's evidence came from. It does not by itself say how many
source lines a reply was cut from. That is a separate measure.

**The recombination measure: minimum source switches** **[checked: `ref2.py`, after an outside review]**

Take the reply as the sequence `START, y_1, …, y_n, END`, words case-folded. Each source line
`l` is the sequence `START, w_1, …, w_m, END` at positions `0 … m+1`. A **run** is a stretch of
the reply that is a contiguous stretch of one source line. The measure is the fewest switches
between runs over every way of cutting the reply into runs:

```
X(y) = (fewest runs that cover START, y_1, …, y_n, END)  −  1
```

How it is computed, left to right:

```
active = every (l, 0)                                    all line starts; this matches START
for each symbol s of y_1, …, y_n, END:
    next = { (l, p) holding s  with  (l, p − 1) in active }
    if next is empty:   X += 1;   next = every (l, p) holding s
    active = next
```

Three rules that pin it down:

- **Which lines are source lines.** `X` is always taken over the seed lines. With borrowing
  on, a second value is taken over seed and heard lines together and reported beside it.
  The system's own earlier replies are never source lines: otherwise a splice it has said
  once would read 0 the next time.
- **A reply cut by the length guard** is scored only on the symbols the walk drew. If the
  forward half was cut, `END` is left off. If the backward half was cut, `START` is left off
  and `active` begins as every `(l, p)` holding `y_1`.
- **`X` is defined only when every symbol of the reply is in a source line.** That holds for
  every walked reply and every stored reply on the menu. For other text it is reported as
  undefined.

Carrying the compatible positions forward is what makes this a property of the whole reply
and not of neighbouring words. The greedy pass gives the true minimum: any part of a run is
itself a run, so extending the current run as far as it will go never costs a switch.

- In `ref2.py` it matched a dynamic program on 11,998 forward walks from `START` over 300
  random small corpora.
- A checker, working from this text alone, compared it with an exhaustive search over every
  assignment of (line, position) to the reply's symbols: 0 mismatches on 9,008 walked
  replies (seeded walks included) and 9,173 arbitrary word strings.

Properties:

- For a reply that reached both ends, `X = 0` exactly when its folded word sequence is the
  whole word sequence of one source line. Case and separators are not compared. A cut reply
  with `X = 0` is one contiguous stretch of a line, not a whole line.
- A reply can equal a learned line that is not a source line (a heard line, while `β = 0`)
  and read `X ≥ 1`. The whole-line flags of §3.9 catch that case.
- A three-symbol window that is in no source line must straddle a cut, and each cut is
  straddled by at most two such windows. So the number of unattested three-symbol windows is
  at most `2X`.
- `X` depends only on the reply and the source lines. It does not depend on the seed word,
  on the order of sampling, or on the depth at which a word was drawn.

What `X` does not say:

- **Where the walk changed lines.** Several cuttings can reach the minimum. The ledger
  records the one the left-to-right pass yields (each run extended as far right as it will
  go) and, for each run, every line that holds it. Those runs say where the text can be
  found. Where the walk actually changed its evidence is in the per-word rows.
- **Which table a word was drawn from.** A run can be held by a seed line, a heard line, or
  both. That is not the same fact as the per-word `table` field. The borrowed share is
  counted from the `table` field only.

The number of words drawn at depth 1 **after the first step** is reported beside `X` as the
dial's footprint. The first step of every walk is depth 1 by construction, so it is not
counted, and the footprint is 0 at `τ = 0` while `β = 0`. With `β > 0` it is given per
table, because a draw after a borrowed word can be depth 1 at `τ = 0`. `X` replaces n-gram
attestation rates, which in stock MegaHAL are 1.0 by construction up to `order + 1`.

Two earlier definitions in this file were wrong, and the way they failed is worth keeping:

- Version 1 counted only words drawn at depth 1. Apart from the forced first step, that
  reads zero at `τ = 0` by construction.
- Version 2 compared each word's supporting entries with its neighbour's. An outside review
  showed it can read zero for a spliced reply. Voice lines `a b c d e` and `x b c d y`, at
  `τ = 0`: a forward walk produces `a b c d y` with probability 0.25. It is not a stored
  line. Every neighbouring pair of support lists is compatible (`d` is supported by both
  lines), so the local count is 0. `X = 1`: `START a b c d` from line 1, then `y END` from
  line 2.

**Ledger of a forward walk from `START`.** At `τ = 1` such a walk produces
`i love my name is hal` with probability `3/4 · 2/3 · 1 · 1/6 · 1 · 1 · 1 = 0.0833`. It is not
a stored line. At `τ = 0` its probability is 0.

```
i     depth 1   after START     lines 1, 2, 4
love  depth 2   START i         lines 1, 2
my    depth 2   i love          lines 1, 2
name  depth 1   my              line 3
is    depth 2   my name         line 3
hal   depth 2   name is         line 3
END   depth 2   is hal          line 3
```

`X = 1`. The left-to-right cutting is `START i love my` from line 1 or 2, then
`name is hal END` from line 3. `START i love` + `my name is hal END` is the other cutting
with one switch. Two words were drawn at depth 1: `i`, the first step, and `name`. The
footprint is 1. `i love my dog` has `X = 0`.

**Ledger of a seeded walk**, seed `name`, same reply:

```
START depth 2   backward, after (love, i)     lines 1, 2
i     depth 2   backward, after (my, love)    lines 1, 2
love  depth 1   backward, after (my)          lines 1, 2
my    depth 2   backward, after (is, name)    line 3
name  depth 0   seed                          line 3
is    depth 1   forward, after (name)         line 3
hal   depth 2   forward, after (name, is)     line 3
END   depth 2   forward, after (is, hal)      line 3
```

`X = 1` again, and for every seed, because `X` reads only the finished reply. The per-word
rows carry what `X` leaves out: here they put `my` with line 3 and the change of evidence at
`love`, while the left-to-right cutting puts `my` in the first run. With a seed
the probability of this reply at `τ = 1` is 0.111 for the seeds `i` and `my`, 0.167 for
`love`, and 0.333 for `name`, `is` and `hal`.

**How much the dial changes replay.** No preregistered measurement exists. Three exploratory
runs, none comparable with another:

| run | whole-line replay at `τ = 0` | at `τ = 1` |
|---|---|---|
| `G` on the 349-line seed, forward walks **[checker's run]** | about 14% | about 3% |
| `G` on 350 / 2,000 pool lines, seeded walks **[checker's run]** | 14% / 8% | not reported |
| `G` on two LLM-written stand-in corpora, ~350 lines **[checker's run]** | about 40%, 30–37% | 7–9%, 9–10% |

Version 1 quoted "47% to about 6%". That came from the first report's probe, which backed off
below one word of context (13% of its adjacent pairs were unattested) on LLM-written text. It
does not describe `G`.

### 3.7 The seed word in Part A **[untested]**

```
weight(v) = idf(v)       for each word v of the partner's line that is in the voice vocabulary
idf(v)    = ln( (N + 1) / (df(v) + 1) )           N and df as in §2; df = 0 for an unknown word
```

A rare word in the partner's line is a likelier seed than a common one. This replaces the
384-word ban list and the auxiliary list with a weight the system counts for itself.

**This rule puts a partner word in every seeded reply.** That is MegaHAL's design. Roy's
no-echo ruling for chat Mercy forbids it. Whether the ruling applies here is decision 6. If
it does, Part A walks start from `START` with no seed, and Part B seeds (§4.5) exclude the
partner's words.

Part B replaces this rule with one that uses the turn-pair table (§4.5).

### 3.8 Voice and heard **[untested; the cap comes from one of the three designs]**

Two count sets, never merged:

```
c_V(x, w) = c_seed(x, w) + min( c_self(x, w), 1 + c_seed(x, w) )        the voice
c_H(x, w) = Σ over partner:human lines                                   the heard
partner:llm lines                                                        kept in the log; counted in no table
```

`n` and `q` are recomputed from the capped counts.

- At the default settings the walk samples from the **voice** tables only. Heard text is
  never sampled as spans while `β = 0`.
- Heard text feeds the turn-pair table (§4.3), `N` and `df`.
- **Own-line learning starts switched off** (`c_self` ignored). When it is on, the cap means
  `c_V ≤ 2 · c_seed + 1` in every cell. A cell the seed never had (`c_seed = 0`) can reach
  1: a splice the system has said becomes a three-word window it may say again.
- **What the cap does and does not do.** It bounds a count, so it limits how much likelier a
  said line becomes inside one walk. It does not limit repetition. With `K = 50` walks and a
  highest-reading choice, the same partner line tends to get the same reply whether own-line
  learning is on or off. Repetition is set by the selector, and by whether own replies are
  offered from the exchange store (§4.2).
- `partner:llm` counted nowhere is my recommendation for the single rule. If an LLM
  partner's lines enter the counts, an LLM shapes the internals through the data. This is
  Roy's decision 3.

A second dial, also off at first, lets the walk borrow from heard text when the voice has
little to say. `G_V` and `G_H` are `G` of §3.6 computed on the voice and heard tables.

```
unsure_V(x) = q_V(x) / ( n_V(x) + q_V(x) )      taken at the two-word context if the voice has seen it,
                                                otherwise at the last word x_1
                                                (the first step of a walk has only x_1)

mix(x)      = β · unsure_V(x)        if x_1 has been seen as a context in both tables
            = 0                      if x_1 has never been seen in heard
            = 1                      if x_1 has never been seen in voice (only after a borrowed word)

G(w | x)    = (1 − mix(x)) · G_V(w | x)  +  mix(x) · G_H(w | x)          β in [0, 1], default 0
```

"Seen as a context" means `n_1(x_1) > 0` in that table. A walk cannot reach a word seen in
neither table, because every sampled word is a context in the table it was drawn from. In
the backward half of a seeded walk, `unsure_V`, `G_V` and `G_H` are computed on the backward
tables with the backward context. Two checkers ran this on pool text at `β = 0.3` and
`β = 1`. `G` summed to 1 at every step and no step was undefined: first on 1,000 forward
walks, then on seeded walks with both halves (413,214 steps, 217,098 of them backward).

To sample: draw the table first (heard with probability `mix(x)`), then the word. A word
drawn from heard is marked `borrowed` in the ledger. The share of borrowed words is a direct
reading of how much of a reply is the system's own. With `β > 0`, two borrowed words in a row
are a heard span; the ledger shows it.

Version 1 wrote the mix without the three cases. A checker showed that form did not sum to 1
on 8.2% of walk steps at `β = 0.3`.

**What borrowing gives up.** An example from the outside review, checked in `ref2.py`: voice
line `a b z`, heard line `d b c`, seed `b`, `τ = 0`, `β = 1`.

```
forward from b:     unsure_V = 1/2, so c is borrowed from heard with probability 0.5; then END
backward, (c, b):   the voice has never seen "b c", so it falls to the last word; a is drawn
                    from voice with probability 0.5; then START
reply:              a b c        probability 0.25
```

- Both pairs are attested (`a b` in voice, `b c` in heard). The three-word window `a b c` is
  in neither line. So the `τ = 0` window guarantee of §3.6 holds only while `β = 0`. The pair
  guarantee survives.
- The seed's ledger entry is its voice positions, here `(voice line, 2)`. The step that
  follows it is a separate row with table = heard. A word being in the voice and a step
  being supported by heard text are two facts, and the ledger keeps both.
- `X = 1` over the two lines. The left-to-right cutting is `START a b` (held by the voice
  line) then `c END` (held by the heard line); `START a` / `b c END` is the other cutting
  with one switch. Over the seed line alone `X` is undefined, because `c` is in no seed
  line.

How often the window guarantee fails with borrowing on, at `τ = 0`, on seeded walks over
pool text **[checker's run]**: at `β = 0.3`, 18% of three-symbol windows were not in the
voice tables and 11% were in neither table; at `β = 1`, 53% and 24%.

Version 2 narrowed the seed's entries by the next word's support. In this example that left
the seed with no supporting line at all. The narrowing rule is removed; `X` does its job.

### 3.9 The ledger **[untested; no span-level ledger exists anywhere in the repo]**

```
per walked word:    table (voice / heard), direction, depth, supporting (line id, position) list
per stored reply:   one row: table = exchange store, exchange id, source line id, class,
                    key value, verbatim flag set; no depth
per reply:          seed word; minimum source switches X over seed lines (and over seed +
                    heard lines when β > 0), with the runs of the left-to-right cutting and,
                    for each run, every line that holds it and that line's class;
                    number of words drawn at depth 1 after the first step; borrowed share;
                    whole-line flags, one per class (the folded reply equals a seed line /
                    an own earlier line / a heard line), computed at every β;
                    length-guard flag, bits per word H (§3.4),
                    echo reasons from repetition.py, all candidates with their readings,
                    random seed, τ, β, K, R
```

The echo reasons are logged only. In the repo `repetition.py` is used to exclude candidates;
here that would be a change of use, and whether an echo may block a reply is part of
decision 6.

### 3.10 Measuring voice: bits per character **[tested code: `LetterPrior.bits`; the rules on what may be scored are new]**

```
bpc(text | M) = − (1 / chars) · Σ_i log2 P_M( char_i | up to 5 preceding chars )

D(text) = bpc(text | heard model) − bpc(text | voice model)        D > 0: closer to its own voice
```

This is an offline evaluation over a batch of text. It is not computed inside a turn. Use
the character-level `LetterPrior`, not the word model: it is already a proper distribution
over any string, including words never seen.

Three rules, each from a fault a checker found:

1. **Equal sizes.** A bigger training set gives lower bits on everything, so `D` tracks size,
   not voice. Train the two models on equal character counts: subsample the larger set to the
   smaller, repeat with several seeds, report the mean.
2. **Never score text the voice model was built from, or text the system generated from
   it.** A generated reply is made of voice word pairs, so `D > 0` by construction and says
   nothing. `D` is reported for held-out seed lines and for partner lines. For a generated
   reply, either rebuild the voice model without that reply's supporting lines (the `src`
   lists make this possible), or report the borrowed share instead.
3. **The null** is a permutation of class labels in whole-conversation blocks, never line by
   line.

With no `partner:human` text the heard model is empty and `D` is not defined.

### 3.11 Choosing in Part A alone **[untested]**

Part A has no turn-pair table, so the reading `S` does not exist. Part A makes one walk
(`K = 1`) and emits it. Steps 2–4 of §1 with `K > 1` apply only once Part B exists.

---

## 4 · Part B — conversation

Part B is built only if the bake-off in §6.2 and the supply test in §6.3 pass.

### 4.1 The exchange store **[untested]**

```
exchange = ( prev, cue, reply, reply class )
           cue   = the line that was answered
           reply = the answer
           prev  = the replier's own line before the cue (may be empty)
```

What is stored:

- Seed dialogues: one exchange per adjacent pair of lines.
- Live: the exchange (cue = the system's line `a`, reply = the partner's line `b`) when the
  partner is `partner:human`.
- `partner:llm` exchanges are not stored (the lines stay in the log).
- Own replies (reply class `self`) are stored only when own-line learning is switched on.
  Storing them does not put them on the menu (§4.2).

### 4.2 Finding similar exchanges: the two-line key **[BM25 is tested code; the two-line sum is untested]**

```
key(x) = BM25(b, x.cue) + ω · BM25(a, x.prev)            x = a stored exchange, ω = 0.5 (guess)

BM25(query, doc) = Σ over distinct query words t found in doc:

      idf_bm(t) · f(t, doc) · 2.5
      ──────────────────────────────────────────────────
      f(t, doc) + 1.5 · (0.25 + 0.75 · len(doc) / avglen)

idf_bm(t) = ln( 1 + (N_x − df_x(t) + 0.5) / (df_x(t) + 0.5) )
```

`f(t, doc)` = times `t` occurs in `doc`. `len(doc)` = words in `doc`. `avglen` = mean length
of that field over the store. `N_x` = number of stored exchanges. `df_x(t)` = how many of
them hold `t` in that field. These are not the `N` and `df` of §3.7. The constants are the
ones already in `mercy_v5/retrieval.py`.

The `a`/`x.prev` term gives the system memory of its own previous line. Roy's open
architecture question from 11-09 is whether that line tells an answer from a correction from
a new request.

**What goes on the menu.** The replies of the top `R` exchanges by `key(x)` go on the menu
verbatim, beside the walks (`R` = 10, *guess*). Only exchanges whose reply class is `seed`
are eligible. Replies of class `self` become eligible only under a second switch, own-reply
offering. It is off at first and can be on only while own-line learning is on; §6.4 tests
the two apart. Replies of class `partner:human`
feed `T` and never go on the menu while `β = 0`: offering them verbatim would be speaking
heard text whole.

At the default settings the menu's stored replies therefore all come from the seed dialogues.

### 4.3 The turn-pair table **[update formula checked on the pool, counting every pool row; the rule on which live pairs are counted is untested]**

This is the one learned link between what was said and what answers it.

For every counted (cue, reply) pair:

```
T[u, v] += 1 / ( |cue| · |reply| )        for every word u in the cue and every word v in the reply
```

Words are counted by occurrence: a word that occurs twice is counted twice, and `|cue|` and
`|reply|` are numbers of occurrences. One exchange then adds exactly one unit in total,
however long its lines are. A pair in which either line has no words is skipped.

```
T[u, ·] = Σ_v T[u, v]              how much has been seen after cue word u
T[·, v] = Σ_u T[u, v]              how much reply word v has been seen after anything
T[·, ·] = Σ_u Σ_v T[u, v]          = number of pairs counted

P_r(v)  = ( T[·, v] + 1/(V_r + 1) ) / ( T[·, ·] + 1 )        how common v is in replies overall
```

The `+1` in `V_r + 1` is one bucket for a word never seen in a reply, as in §3.4. `P_r` sums
to 1 over the `V_r` reply words plus that bucket. With `T` empty, `P_r = 1` for the bucket and
nothing divides by zero.

**Which pairs are counted**

1. Seed dialogues: every adjacent (line → next speaker's line) pair, both lines human.
2. Live: the pair (own line `a` → partner's answer `b`), only when the partner is
   `partner:human`.
3. The pair (partner line → own reply) is **never** counted: that would teach the system its
   own choices as if they were evidence.

Two consequences, stated plainly:

- Live rows are written under the system's own words and read under the partner's words. A
  word a live partner introduces gains a row only after the system has said it.
- With a `partner:llm` partner, `T` does not change after the seed.

### 4.4 The relevance reading **[checked on the pool: `fit_check4.py`]**

How much more likely is reply word `v` after this particular line than in replies in general?

```
weight of each cue word:

    α(u) = idf(u) / Σ_{u' in b} idf(u')        if that sum is > 0;  otherwise 1 / |b|

lift of v given the whole line b:

    L(v | b) = Σ_{u in b}  α(u) · ( T[u, v] + λ ) / ( T[u, ·] · P_r(v) + λ )        λ = 0.02 (guess)

    L(v | b) = 1 for every v when b has no words

reading for a candidate reply y:

    S(y | b) = (1 / |y'|) · Σ_{v in y'}  ln( 1 − μ + μ · L(v | b) )        μ = 0.3 (guess)

    y' = the words of y, minus any word that also appears in b      ("masked" form)
    S  = ln(1 − μ) when y' is empty
```

In every sum and length above (`Σ_{u in b}`, `|b|`, `Σ_{v in y'}`, `|y'|`) a repeated word
is counted once per occurrence. The weights `α` of a line therefore always sum to 1.

What each piece is for:

- **The ratio.** `T[u, v]` is what was seen. `T[u, ·] · P_r(v)` is what would be seen if `v`
  did not care about `u`. Above 1 means `v` is more expected after `u` than usual.
- **Dividing by how common `v` is.** Without it the reading rewards common words. A critic
  found the raw conditional puts about half its mass on the 30 commonest words whatever the
  input.
- **`λ`, the shrinkage.** It is a fixed pseudo-count added to both sides, in `T`'s units
  (one exchange = 1).
  - A cue word with no row contributes exactly 1: it says nothing, which is the truth. A
    line of only unknown words gives `L = 1`, and `S = 0` for any candidate with a word
    outside the line.
  - One chance co-occurrence of a rare reply word can lift it only to about
    `(T[u, v] + λ) / λ`, not into the hundreds.
  - This does not hold on the reply side. A candidate word never seen in a reply gets
    `L < 1`, the same as a known word that never followed these cue words.
- **Masking.** A reply word that repeats the partner's word earns nothing. This keeps the
  reading from being an echo detector. Both forms are always reported side by side.
- **Empty `y'` scores `ln(1 − μ)`.** A reply made only of the partner's words scores as a
  reply of zero-lift words. It cannot outrank a reply with evidence. Version 1 gave it 0,
  which put a pure echo above every candidate with a negative reading.
- **`μ`.** It keeps one zero-lift word from sending the log to minus infinity.

Version 1 shrank with `κ · P_r(v)` instead of `λ`. That term is almost nothing for a rare
word, which matters for seeding (§4.5).

**Tiny example**, input `do you like birds` (`birds` is unknown), `N = 8` lines,
`T[·, ·] = 4`, `V_r = 11`:

```
idf:    do 0.811   you 0.811   like 0.588   birds 2.197
α:      do 0.184   you 0.184   like 0.133   birds 0.499       the unknown word has half the weight

P_r(dog) = (0.25 + 1/12) / (4 + 1) = 0.0667

ratio for dog under do, you, like:  (0.0625 + 0.02) / (0.75 · 0.0667 + 0.02) = 1.179
ratio for dog under birds:          1          (no row)
L(dog | b) = 0.501 · 1.179 + 0.499 · 1 = 1.090

L:   i 1.216   love 1.175   my 1.000   dog 1.090   cat 1.090   name 0.642   hal 0.642
     zebra (never seen in a reply) 0.807

S("i like green tea")       = +0.039     (masked: "like" earns nothing; unmasked +0.036)
S("i love my dog")          = +0.035
S("i love my cat")          = +0.035
S("i love my name is hal")  = −0.038
S("my name is hal")         = −0.085
S("do you like")            = −0.357     = ln 0.7: only the partner's words
```

The readings are small because half the weight sits on `birds`, about which nothing is known.
That is correct behaviour: the system is saying "I know little about this line".

**Learning, before and after.** One more seed pair is learned, from a dialogue in which
neither speaker is the system: cue `do you like birds`, reply `my cat likes birds`, both
lines class `partner:human`. Neither line is voice text, so the voice does not change. `T`
gains 1/16 in each of 16 cells, `N` goes 8 → 10, `V_r` 11 → 13,
`idf(birds)` 2.197 → 1.299. The same input again:

```
                              before      after
L(cat | b)                    1.090       1.491
L(dog | b)                    1.090       0.926
L(my | b)                     1.000       1.131

S("i love my cat")            +0.035      +0.038      ← now first
S("i love my dog")            +0.035      −0.002
S("i like green tea")         +0.039      −0.018      ← was first
S("my name is hal")           −0.085      −0.141

seed weight (§4.5), cat       0.090       0.491       ← now the largest; only "my" (0.131) is also above 0
seed weight, i                0.216       0
```

So one heard exchange changes which word starts the walks and which candidate wins. It does
not change what the walks can say: `likes` and `birds` are heard words and cannot be spoken.

**On the pool** (`scratchpad/proposal_ref/fit_check4.py`): the formulas exactly as written
above, words as in §3.2, 1,000 held-out pairs, one split, exploratory. Each cell is 10,000 /
40,000 training rows.

| reading | paired win rate | pooled AUROC | recall@1 of 20 |
|---|---|---|---|
| IDF word overlap (the echo signal) | 0.614 / 0.614 | 0.627 / 0.627 | 0.255 / 0.254 |
| `S` unmasked, `λ = 0.02` | 0.675 / 0.715 | 0.672 / 0.713 | 0.164 / 0.249 |
| `S` masked, `λ = 0.02` | 0.632 / 0.680 | 0.643 / 0.673 | 0.136 / 0.198 |
| version 1 form (`κ = 2`), unmasked | 0.677 / 0.733 | 0.669 / 0.720 | 0.185 / 0.267 |
| version 1 form (`κ = 2`), masked | 0.625 / 0.676 | 0.625 / 0.675 | 0.127 / 0.194 |

IDF word overlap is `O(y | b) = Σ idf(v) over distinct words v in both y and b, divided by the
number of distinct words in y`. The negative for the win rate and AUROC is one shuffled reply
from the same corpus. For recall@1 it is 19 random held-out replies from other dialogues of
the same corpus.

Reading the table:

- On win rate and AUROC the masked reading sits above word overlap at 40,000 rows, and it
  rises with data. The pool has 198,740 rows.
- **On recall@1 the masked reading is below word overlap** (0.198 against 0.254). The
  unmasked reading only matches it. Recall@1 is the measure the decision rule in §6.2 uses,
  so on this evidence the rule would not pass.
- The two shrinkage forms do not differ on fit beyond what 1,000 pairs can resolve
  (`λ` = 0.005 / 0.02 / 0.08 gives masked win rates 0.678 / 0.680 / 0.673 at 40,000 rows).
  They differ on seeding (§4.5).
- A critic's earlier form, which divided by the voice probability instead of `P_r`, scored
  0.55–0.56 AUROC in that critic's own script. That is a different script and split, so the
  gap is a pointer to the denominator, not a measured effect of it.
- By a checker's paired bootstrap over dialogues at 40,000 rows, masked minus overlap is
  +0.067 [+0.026, +0.108] on win rate and −0.056 [−0.093, −0.021] on recall@1. At 10,000
  rows the win-rate gap is not resolved.
- Version 1's table (0.666 / 0.720 and 0.627 / 0.666) was computed with a different,
  unshrunk formula and a token-count `P_r`, and did not name its statistic. It is replaced
  by the table above.
- This is one split and 1,000 pairs. It is a reason to run the bake-off, not a result.

### 4.5 Seeding from the turn-pair table **[checked on the pool for one property only]**

```
seed weight(v) = max( L(v | b) − 1, 0 )        for v in the voice vocabulary
```

Words that are *more* expected than usual after this line become seeds. The fallback order
when no word has positive weight: the §3.7 weights; then a uniform draw among the words of
the line that are in the voice vocabulary; then, if there is none, a forward walk from
`START`.

Why the shrinkage form matters here. Seeds are drawn in proportion to `L − 1`, so whatever
gets the largest lift starts the walks. Checked on 150 held-out cues, 50 draws each:

| form | drawn seeds that no cue word was seen with in more than one exchange (10k / 40k rows) | the same for the top-lift seed |
|---|---|---|
| version 1 (`κ = 2`) | 72% / 65% | 95% / 93% |
| `λ = 0.02` | 38% / 31% | 6% / 7% |

Under version 1, most seeds were words seen once after a cue word: MegaHAL's
improbable-keyword behaviour, brought back. A checker found this; my re-run on the same
split reproduces it. Three limits of the check:

- The partner's own words were left out of the seeds, and every reply word of the pool
  counted as voice (the pool has no voice/heard split).
- The `λ` row moves with the guess: `λ` = 0.005 / 0.08 gives 46% / 32% drawn and 23% / 1%
  top at 10,000 rows.
- Whether seeds chosen this way give better replies is untested.

### 4.6 Choosing the reply **[learner is tested code; its use here is untested]**

Default: emit the candidate with the highest reading from §4.4 (or whichever reading passes
the bake-off). Ties are broken by a seeded hash.

**While `T` holds no exchanges, `L = 1` for every word.** Then `S = 0` for every candidate
with at least one word outside the partner's line, `S = ln(1 − μ)` for a candidate made only
of the partner's words, and the hash chooses among the first group. Selection is random
apart from that one exclusion. With the 349-line seed that is every turn (§7).

On top of the default sits the existing pick learner, **off, and it stays off unless Roy
rules on decision 7**. It is take-the-best with a fixed-order prior (`TTBFixPrior`,
`TTBCardShare`):

```
a criterion  = (a reading, a direction: prefer high or prefer low)
w_j, n_j     = wins and trials of criterion j over the picked-versus-unpicked pairs it separated

rec(j)       = ( w_j + A ) / ( n_j + 2A )           learned criteria: start at 0.5, "no opinion"
rec(default) = ( w + 2A ) / ( n + 2A )              the default order (rank by S): starts at 1.0

choose:  take criteria with rec > 0.5, highest first (ties by index). A criterion is skipped
         on a card if any surviving candidate lacks its reading, or the survivors do not
         differ on it. Otherwise it keeps the candidates at its preferred extreme. Stop when
         one candidate is left. A tie left at the end goes to the default order.

update on a pick, card of M candidates (the whole menu, M ≥ 2) with 1 picked:
         each picked-versus-unpicked pair counts 1 / (M − 1)
         for every criterion that separates the pair:  n_j += share,  w_j += share if it favoured the pick
```

With no picks the learner **is** the default selector. A learned criterion changes the top
line only once its shrunk record beats the default's. The learned criteria are named in the
prereg.

Three cautions:

- `A = 30` restored restraint in simulation (SIM-PICK-2), but there `A` was counted in pair
  comparisons under the uncorrected update. With the card-normalised update `A` is counted in
  cards, so 30 is a stronger prior than the one simulated. The value has to be restated.
- Live pick teaching was underpowered twice (about 195 decisive picks needed, 49 and 40
  obtained). It is the slow channel.
- **Who picks.** Human pickers are ruled out and every picker on this PC is an LLM. An LLM's
  picks would write `w_j` and `n_j`, which are internal tables. That is the single rule
  broken through the data. This is decision 7.

**What learns, at the default settings.** With a human partner, each line heard changes `T`
(under the system's own words), `N`, `df`, the heard counts and the exchange store. It never
changes what a walk can say while `β = 0` and own-line learning is off. With an LLM partner
nothing is learned live: the system is a fixed function of its seed.

---

## 5 · Things that could help

Each is an arm for the bake-off. None has a measured gain on picks yet.

### Inside the rule: nothing pretrained

**H1 · Turn-pair lift.** §4.3–4.4. The main candidate. Numbers in the §4.4 table.

**H2 · Word vectors built from the pool itself, mean-centred.** **[checked: critic's script re-run]**

```
r_w    = fixed sparse random vector for word w        (dim = 1024, 8 entries of ±1, seeded by a hash of w)
M_w   += Σ_{v in reply} g(v) · r_v                    for each distinct word w of the cue        g = idf
p(b)   = unit( Σ_{w in b} g(w) · M_w )                "what usually follows a line like b"
p~(b)  = unit( p(b) − p̄ )                             p̄ = mean of p over a set of cues
y_vec  = unit( Σ_{v in y} g(v) · r_v )
fit(y | b) = p~(b) · y_vec
```

Without the subtraction every line points the same way (mean cosine 0.988 between unrelated
lines) and the reading is at chance. With it, at 20,000 training pairs and 2,000 held-out
pairs:

| reading | pooled AUROC | recall@1 of 20 |
|---|---|---|
| as first designed, no centring | 0.546 | 0.072 |
| mean-centred, `p̄` over the held-out cues (what the script does) | 0.748 | 0.192 |
| mean-centred, `p̄` over the training cues **[checker's run]** | 0.746 | 0.181 |
| word overlap, same script | 0.655 | 0.251 |

This table uses a different script, tokeniser and test set from §4.4. The two tables cannot
be set side by side.

My reading of this: H2 is H1's table seen through a random projection. Subtracting the mean
does the same job as dividing by `P_r`: it removes what every line predicts. They are two
normalisations of the same counts, so I expect them to overlap, not add. H2 does not mask
shared words, so part of the 0.748 is echo. And its recall@1 is below word overlap, like H1.

**H3 · Counting word forms together.** **[tested code in `retrieval.py`, `repetition.py`]**

```
stem(w)                rule-based suffix stripping (word_stem); dog, dogs → one row
char n-grams           3–5 character pieces with TF-IDF cosine; survives typos
```

Apply to the row and column labels of `T`, to `df` and to the exchange store, not to the
output. With sparse counts, pooling `dog` and `dogs` puts their evidence in one row; how
much that adds is not measured. On
whole-line retrieval, a bundle that included the stem-based match (with sentence queries and
a deeper menu) showed no difference from the earlier retrieval: 134 against 126, with Gemma
as sole judge. Stemming and character n-grams were not tested on their own. On the turn-pair
table they are untested.

**H4 · The system's own previous line, through a second table.** **[untested]**

`T` is learned from (line → the answer to it). Read under the system's own previous line `a`,
it predicts the answer to `a`, which is the line `b` just received, not the reply still to be
chosen. So `a` needs its own table:

```
T2[u, v]:  same update as T, from pairs (a line → the same speaker's next line, two turns on)

L_h(v) = ( L_T(v | b) + ρ · L_T2(v | a) ) / ( 1 + ρ )        ρ = 0.5 (guess)
```

`L_T2` is the §4.4 lift computed on `T2` with its own `P_r`. This carries the topic past the
current line in §4.4 and §4.5.

Which pairs `T2` counts:

- Seed dialogues: every (line → the same speaker's next line) pair, for both speakers.
- Live: only (partner's line → partner's next line), and only for a `partner:human` partner.
- The pair (own line → own next reply) is never counted, for the reason in §4.3.

So live rows of `T2` are written under the partner's words and read under the system's own,
the mirror of the lopsidedness in §4.3. When there is no previous own line, `L_T2 = 1` for
every word. Goodman found caching the largest single gain at small
training sizes, measured on news text and in perplexity, and warned that a cache can lock in
its own errors. Version 1 read old lines through `T` itself, which a checker showed predicts
the wrong line.

**H5 · Form readings that are learned, not listed.** **[untested]**

```
T_first[u_1, v_1]      first word of the cue → first word of the reply
T_end[punct, v_1]      final punctuation of the cue → first word of the reply
```

Same update and same lift formula as §4.3–4.4, on one position each. This is how the system
can learn that a line ending in "?" and starting with "do" is usually answered by a line
starting "yes", "no" or "i", without a hand list of question words.

**H6 · More human exchanges.** The lift reading rose with rows. A 100,000-row arm costs
minutes. A crowd-written pool is human text, so it is inside the rule; whose voice it gives
is decision 4.

**H7 · Harder test negatives.** Not a component, but it changes every number above. A
shuffled human reply is an easy negative. Harder ones are defined in §6.2. They must never be
chosen by a score of the reply itself, or the baseline is beaten by construction.

### Boundary cases: outside knowledge, no transformer

These need the same ruling as MiniLM (decision 2).

**H8 · Static word vectors (GloVe, word2vec, fastText).** A fixed table `E`, one vector per
word, trained on a large outside corpus.

```
emb(line)  = unit( Σ_w idf(w) · E[w] )
key_vec(x) = cos( emb(b), emb(x.cue) )            replaces or joins BM25 in §4.2
```

Use them to *find similar cues*, not to score a reply against a line: similarity between a
line and its reply is resemblance, not fit. Not measured here.

**H9 · WordNet.** A hand-built dictionary of word relations. No machine learning at all.

```
match(u, u') = 1 if same stem;  δ if they share a synset;  0 otherwise        δ = 0.5 (guess)
```

Lets `dog` in the input find rows stored under `puppy`. Used in v4 experiments.

**H10 · A small tagger or parser (spaCy).** Would give H5 word classes instead of positions.
Pretrained statistical model; already used in ENA's claim extraction.

**H11 · Frozen MiniLM.** The only retrieval change with a measured gain in this repo: context
match won 116 to 83, with Gemma as the only judge. A pretrained transformer encoder.

### Checked or argued, and dropped

- Induced frames and slots: checked. The units come out 1.35–2.08 tokens long.
- Self-learned vectors without centring: checked. They collapse (see H2).
- An outcome table: not run. By arithmetic, one bit per session cannot be powered.
- Raising the order past two words: not run here. Goodman found no gain past trigrams at
  100,000 words with proper smoothing (news text, perplexity), so none is expected.

---

## 6 · How it would be tested

### 6.1 Part A: exact checks

| check | passes when |
|---|---|
| Estimator fixture | the §3.5 numbers are reproduced to 1e-6 |
| Normalisation | `Σ_w P(w | x) = 1` to 1e-9, summed over the `V` types plus the unknown bucket, at 200 random contexts |
| Generation support | `Σ_w G(w | x) = 1`, and `G(w | x) > 0` only for words attested after the last context word |
| Mix | with `β > 0`, `Σ_w G(w | x) = 1` and no step undefined, at every step of both halves of 1,000 seeded walks |
| Pair attestation | 100% of adjacent word pairs in 1,000 replies are in the voice tables at `β = 0`, and in the voice or heard tables at `β > 0`, at `τ = 0, 0.5, 1` |
| Dial | at `τ = 0` and `β = 0`, every window of up to three symbols of a walk not cut by the length guard is in the voice tables, `START` and `END` counted |
| Replay | tables rebuilt from the log are byte-identical |
| Ledger | every sampled word has at least one supporting line in the table it was drawn from, and that line holds the pair; the seed word has at least one voice line holding it, with `β > 0` as well |
| Source switches, fixtures | `i love my name is hal` gives `X = 1` and `i love my dog` gives `X = 0`; the overlapping pair `a b c d e` / `x b c d y` gives `X = 1` for `a b c d y`; the mixed example of §3.8 gives `a b c` with probability 0.25 and `X = 1` over seed and heard lines |
| Source switches, properties | the left-to-right pass equals an exhaustive search over every assignment of (line, position) to the reply's symbols, on small random corpora, for walked replies and for arbitrary strings over the vocabulary; for replies that reached both ends, `X = 0` exactly when the folded reply is a whole source line; unattested three-symbol windows never exceed `2X`; a guard-cut stretch of one line gives `X = 0` |
| Surface | with `β > 0`, every word and adjacent pair of 1,000 replies has a CASE and SEP entry in the voice or heard tables |

### 6.2 The relevance bake-off (decides Part B)

- **Data:** the pool, split by dialogue. A **fresh** held-out split: seed 20261115 has now
  been looked at many times. A second untouched split is set aside for step 4 below.
- **Arms:** word overlap (baseline), H1 masked and unmasked, H2 centred, H1 + H3, H1 + H4,
  H1 + H5, each at 349 / 1k / 10k / 100k rows. For each arm, a copy trained on shuffled
  pairs, and a random-score control.
- **Negatives:**
  1. 19 random replies from other held-out dialogues of the same corpus.
  2. The replies to the 19 held-out cues most similar to this cue by BM25, cue to cue.
     Held-out cues that are word-for-word the test cue are left out. This set is close to
     how §4.2 fills the menu with stored replies.
- **Measures:** paired win rate, pooled AUROC and recall@1 of 20, with bootstrap intervals
  resampled by dialogue.
- **Proposed decision rule:**
  1. The prereg names **one** masked arm and **one** training set: the dialogue seed that
     will ship, or, if that seed is not yet chosen, a pool sample with the same number of
     exchanges. A pass at a larger size does not count for a smaller seed. No picking the
     best of many afterwards.
  2. That arm must beat word overlap on recall@1 on both negative sets, paired bootstrap by
     dialogue, interval excluding zero.
  3. On recall@1, on both negative sets, it must also beat its own shuffled-pair copy and
     the random-score control, by the same bootstrap.
  4. It is then re-scored once on the second untouched split and must pass steps 2 and 3
     there as well. There is no second attempt on that split.
  5. Otherwise build Part A only.
- **Cost:** minutes of CPU. No LLM.

Where this stands today, on one exploratory split at 40,000 rows, recall@1:

| negatives | word overlap | `S` masked | `S` unmasked | random score |
|---|---|---|---|---|
| set 1, random | 0.254 | 0.198 | 0.249 | 0.051 |
| set 2, replies to the nearest cues **[checker's run]** | 0.143 | 0.087 | 0.110 | 0.058 |

On this evidence the rule would pass on neither set. On set 2 the masked reading is only
just above a random score (+0.029, interval [+0.005, +0.052]). The masked reading was higher
at 40,000 rows than at 10,000 (+0.062 on set 1) and has not been run at 100,000.

My view on the bar. Word overlap is the echo signal, which the no-echo ruling would forbid
as a selector, so it is a yardstick here and not a rival. I keep the strict bar anyway,
because PAIR-FIT-1 cleared a weaker one and then showed no gain on picks. Roy may set a
different bar in the prereg.

Version 1's rule said "a masked reading" across many arms, and its hard negatives were
"replies retrieved by word overlap with the cue". A checker showed a random score could pass
that: negatives picked to maximise the baseline's own score leave the baseline unable to
rank the true reply first.

### 6.3 Supply test

Does the menu hold a line that is both well-formed and fitting?

- For each of `n` held-out cues, build the menu the shipped way. The menu code, the exchange
  store and `S` are built in a test harness for this; "Part B is built" in §4 means switched
  on for use.
- A named reader marks (i) the top line by `S`, which is the one that would be emitted,
  (ii) the top five by `S`, and (iii) five lines drawn at random from the menu, without
  being told which set a line came from.
- Every mark is reported separately for walks and for stored replies. The pass bar is set on
  walks. If only stored replies fit, the supply is retrieval's and is reported as that.
- Old five-line menus held a fitting line about 36% of the time (interval 0.26 to 0.47),
  under a different reader, cue set and menu builder. That figure is context only. The
  comparison that counts is (ii) against (iii) on the same cues.
- The reader is outside the system. On this PC that means an LLM used for evaluation only:
  its marks are written to no table and tune no constant.
- The pass bar and `n` are fixed in the prereg.
- If supply fails, Part B is not built whatever §6.2 says.

### 6.4 Lock-in test, before own-line learning is switched on

- Run on the seed that will ship, with the shipped selector and exchange store.
- The partner lines are one fixed scripted list, none repeating, replayed with partner
  learning off (as for class `partner:llm`). No table changes during the run except the
  own-line counts.
- Arms: own-line learning off; on; on with own-reply offering (§4.2).
- All arms run the same list for the same number of turns. That number is the turn at which
  the "on" arm's emitted own tokens, counted raw before the cap, reach a prereg-fixed share
  of seed tokens. With a large seed, a fixed 500 turns cannot move the counts.
- Measures: the share of replies identical to an earlier own reply given to a different
  partner line, and distinct replies per run, each against the off arm with a paired
  interval.
- The prereg fixes the bar: the largest rise in repeat share over the off arm that still
  allows own-line learning to be switched on.
- Report the off arm's repeat rate on its own: the highest-reading choice already repeats.

---

## 7 · Known limits

- **Relevance is not solved.** With shared words masked the reading scores 0.63–0.68 on
  paired win rate against easy negatives (0.68–0.72 unmasked), and it is below word overlap
  on recall@1 on both negative sets tried (§6.2). PAIR-FIT-1, the closest thing already on disk and also blind to shared words,
  reached 0.60–0.61 and showed no demonstrated gain on picks (149 against 140).
- **A 349-line seed is too small, and with it selection is random.** It holds no exchanges,
  so `T` is empty, `S = 0` for every candidate that is not a pure echo, and the hash chooses
  among them. It covers 0.4% of
  held-out pool replies in three or fewer attested spans (1.7% in five). Part B needs a
  dialogue seed.
- **Whose voice.** If the pool is the seed, the voice is a crowdworker's. No LLM-free
  own-voice corpus exists on disk.
- **It is a recombiner.** New content can only come from text it holds.
- **Every live partner on this PC is an LLM.** Their lines teach nothing (§3.8), so at the
  default settings the live system is a fixed function of its seed. Learning comes only from
  human-pool replay or a human partner.
- **Live learning is lopsided even with a human partner.** `T` rows are written under the
  system's own words (§4.3).
- **The seed rule and the no-echo ruling conflict** (§3.7, decision 6).
- **One turn at a time.** Nothing here measures coherence over several turns.
- **All constants are guesses:** `τ, β, λ, μ, ω, ρ, δ, A, K, R, maxlen`.

---

## 8 · Decisions that are Roy's

1. Conversational successor, or the attribution instrument the study is scoped as? Part A
   serves both.
2. Do MiniLM, static word vectors, WordNet or a tagger count as LLM involvement?
3. Does an LLM partner count once its lines are learned into the counts?
4. Whose voice seeds it, and which speaker of each seed dialogue is the system?
5. Port deviations (first proposal, §3): fix to match C, or declare?
6. Does the no-echo ruling apply here? §3.7 puts a partner word in every seeded reply, and
   §3.9 only logs echoes.
7. Who may teach the pick learner? Every picker available is an LLM, and its picks would
   write internal tables.

---

## 9 · Files behind the numbers

Kept beside this file, in `megahal_study_20261115/proposal_ref/`:

| file | what |
|---|---|
| `ref2.py` | reference for the §3.3–3.6 formulas and both ledgers on the tiny corpus; the probability and `X` of §3.8's mixed example (one enumerated path, no mixed ledger); the source-switch count by the greedy pass and a dynamic program (the count and where the cuts fall, not the runs or their classes); §4.3–4.5. It has no surface channel and no length-guard case, and its random check walks forward from `START` over one class. Run: `python ref2.py` |
| `ref2_output.txt` | its output as last run |
| `fit_check4.py` | the §4.4 and §4.5 pool tables. Run: `python fit_check4.py <pool.jsonl> words 10000 40000` |

Scratch, temporary, outside the repo:
`C:\Users\roypo\AppData\Local\Temp\claude\7781c27d8059ffa3\c14a4036-0e92-435e-a738-995438b52a45\scratchpad\`

| file | what |
|---|---|
| `proposal_ref\ref.py`, `fit_check3.py` | version 1's scripts, superseded |
| `critic_mech\c3_memory.py` | the H2 table |
| `rederive_lens\`, `adv_logic\`, `cold_reader_check\` | the first-pass checkers' scripts |
| `v2check_rederive2\`, `v2check_consistency2\` | the second-pass checkers' scripts; the §6.2 set 2 row is `v2check_consistency2\hardneg_check.py` |
| `v3check_rederive3\`, `v3check_adversarial3\` | the checkers' scripts for the version 3 changes |
| `wf_out\` | full research, designs and critiques from the first workflow |

Repo code the formulas come from:

| formula | file |
|---|---|
| PPM-C blend, bits per character | `mercy_model_v5/experiments/identity_prior_20261101/letter_prior.py` |
| BM25, character n-grams | `mercy_model_v5/src/mercy_v5/retrieval.py` |
| pair fit (the earlier count reading) | `mercy_model_v5/src/mercy_v5/pair_fit.py` |
| fixed-order prior | `mercy_model_v5/experiments/sim_pick_2_20261110/ref_variants.py` |
| card-normalised update | `mercy_searcher/learner_on_20261113/variants.py` |
| event log | `mercy_model_v5/src/mercy_v5/events.py` |
| echo reasons (the repo uses them to exclude candidates; here they would only be logged) | `mercy_model_v5/src/mercy_v5/repetition.py` |

---

## 10 · Check record

Version 1 of this file was checked by four independent agents: one re-derived every formula
from the text alone without seeing my code, one compared every number and formula with the
scripts and repo code, one looked for contradictions, and one read it cold.

What held:

- Every worked number in §3.5, §3.6 and the version 1 §4.4 example reproduced.
- The scoring estimator sums to 1 (error 1e-16 on 200 contexts over 2,000 pool lines).
- `G` sums to 1 and gives mass only to attested successors.
- Every adjacent pair is attested at every `τ`.
- The repo formulas (PPM-C recursion, BM25 constants, the two prior formulas, the card
  share) were transcribed correctly.

What was wrong and is changed in this version:

| where | fault in version 1 | change |
|---|---|---|
| §3.8 | the borrowing mix did not sum to 1 in reachable cases | three-case `mix(x)` |
| §4.4 | the pool table was computed with a different formula from the one printed, and named no statistic | formulas re-run exactly as written; three statistics named |
| §4.4–4.5 | shrinkage let single coincidences dominate the seeds | additive `λ`; confirmed by my re-run |
| §4.4 | a pure echo scored 0 and outranked negative readings | empty `y'` scores `ln(1 − μ)` |
| §6.2 | a random score could pass the decision rule | one named arm tied to the shipped seed; negatives not chosen by the baseline's own score (set 2 still lowers the baseline, but a random score stays below it); second split with a pass bar |
| §3.6 | switch points read zero at `τ = 0` by construction | counted at any depth (this version 2 fix was itself wrong; see the third pass) |
| §3.3, §3.6 | backward tables could never stop; empty forward half undefined | roles of `START` and `END` swap; `f_1 = END` |
| §3.6 | the "47% to 6%" dial figure described a different mechanism on LLM-written text | replaced by three labelled exploratory runs |
| §1, §3.11 | Part A alone had no rule for choosing | one walk, `K = 1` |
| §1, §4.1–4.3 | what is written at the end of a turn was not stated; live pair rule was inconsistent | step-5 table; explicit store, menu and pair rules |
| §3.10 | `D` is positive by construction on generated replies | rules on what may be scored |
| H4 | old lines read through `T` predict the wrong line | second table `T2` |
| §4.6, §8 | LLM picks would write internal tables; no-echo conflict unflagged | decisions 6 and 7 |
| several | tags claimed more than the code supports; symbols reused | tags narrowed; `P_r`, `α`, `A`, `rec`, `emb`, `unsure_V` renamed; §2.1 added |

**Second pass, on version 2.** Two more independent agents checked this version: one
re-derived every worked number from the text alone, one compared the text with `ref2.py` and
`fit_check4.py` and re-ran both.

- Every worked number and every pool-table number reproduced digit for digit.
- The three-case mix summed to 1 at every step of 1,000 forward walks on pool text.
- Twelve further faults were found and are fixed above. The main ones:
  - a splice made at the seed word was not counted as a switch point (version 2 fixed this
    by narrowing the seed's support; the third pass removed both the narrowing and the
    switch-point count);
  - the before/after example contradicted the class rule;
  - sums were not said to run over word occurrences (my two scripts disagreed; `ref2.py` is
    corrected, and no printed number changed);
  - own replies on the menu were one switch in §4.2 and two in §6.4;
  - the §6.2 rule had no pass bar on the second split and was not tied to the shipped seed;
  - the §6.3 and §6.4 tests could pass or fail for the wrong reason.
- The second checker also ran the harder negative set once. That is the second row of the
  §6.2 table.

**Third pass: an outside review** (Codex, `PROPOSAL_REVIEW_20261115.md`, on version 2). It
re-ran `ref2.py` and built counterexamples by hand. I reproduced all three findings before
changing anything.

| finding | what was wrong | change |
|---|---|---|
| 1 | the switch-point count compared neighbouring support lists, so it read 0 for a reply spliced through a word both lines share | replaced by minimum source switches `X`, computed on the whole reply (§3.6) |
| 2 | with borrowing on, narrowing the seed's support could leave it empty; the `τ = 0` window guarantee fails with `β > 0`; borrowed words had no case or separator entry | narrowing removed; guarantee scoped to `β = 0`; surface fallback added (§3.2, §3.6, §3.8) |
| 3 | `ref2.py` did not implement the narrowing rule the text described, so the text's "all six seeds" claim was not backed by the cited script | `ref2.py` now computes `X`; the scripts are kept beside this file (§9) |

The review's wider judgement stands and I agree with it: the evidence supports further work
on the attribution core (Part A), and does not support a claim of improved conversation.

**Fourth pass, on the version 3 changes.** Two independent agents checked only what the
third pass changed. One rebuilt the walk, the mix and `X` from this text alone. One attacked
`X` and compared the text with `ref2.py` and the review.

- Every fixture reproduced. `X` matched an exhaustive search on 9,008 walked replies and
  9,173 arbitrary strings.
- On seeded walks over pool text the pair guarantee, the `τ = 0` window guarantee at
  `β = 0`, and the mix in both halves all held with no failure. This covers the backward
  half with borrowing, which earlier passes had not run.
- Faults found, all in what the text left open, and fixed above:
  - a reply cut by the length guard was charged a switch for a boundary it never drew;
  - the cutting into runs is not unique, and a run's class is not the table a word was
    drawn from; the text now says which cutting is recorded and what it does not mean;
  - the source lines for `X` were not named (seed lines; never the system's own replies);
  - the depth-1 count included the forced first step, so it read 1, not 0, at `τ = 0`;
  - "known words" could admit a seed the voice does not hold;
  - the surface fallback did not cover the pieces before the first and after the last word.
- No printed number changed.

Not re-checked: the fixes from this fourth pass, the H2 table, and every number labelled
**[checker's run]**. `ref2.py` does not implement the surface channel, the length-guard
case, the recorded runs, or a ledger for mixed walks; those parts of the text rest on the
checkers' own scripts.

---

## 11 · Follow-up review of version 3 — Codex, 2026-11-16

This review checked the current text and the version 3 `proposal_ref/ref2.py` kept beside
it. The three findings from the outside review of version 2 are now addressed in the
specification: `X` replaces local support breaks, the seed's voice support is no longer
narrowed, and the borrowing guarantee and surface fallback are stated explicitly. The
checks below do not validate the surface implementation or rerun the pool experiments.

**What reproduced.** The revised reference gives `X = 1` for `a b c d y` from source lines
`a b c d e` and `x b c d y`, and `X = 0` for the original first line. It also gives `X = 1`
for `i love my name is hal`, independently of which word was the generation seed, because
`X` now reads only the completed reply. Rerunning the reference's existing synthetic check
gave 11,998 completed walks, no greedy-versus-DP mismatch, and no failure of its
zero-switch/whole-source-line equivalence. These are checks of that reference's fixtures,
not an independent replication of the fourth-pass pool or exhaustive-search claims.

Two specification issues remain:

1. **The domain of `X` depends on the source set.** In §3.6, the first source-set rule says
   to compute `X` over seed lines and, with borrowing on, also over seed plus heard lines.
   The third rule then says every walked reply has all its symbols in a source line. That
   statement holds for the union, but can fail for seed lines alone.

   Counterexample: seed line `a b z`, heard line `d b c`. The mixed walk already used in
   `ref2.py` can emit `a b c` at `tau = 0`, `beta = 1`. The word `c` is absent from seed
   lines. Therefore `X_seed` is undefined, while `X_seed+heard = 1`. The current greedy
   `min_switches` function returns 2 on the seed-only input instead of rejecting it; its
   DP counterpart returns `None`. The greedy function currently assumes the domain
   condition has been checked by its caller.

   **Proposed correction:** check vocabulary coverage separately for each source set before
   computing `X`. Report undefined when any emitted symbol is missing from that set; do not
   replace that result with a switch count. Qualify the every-walk coverage claim for the
   union of the source classes that can supply the walk's vocabulary. Keep excluding own
   replies from source lines. Add the mixed example as an exact fixture: seed-only result
   undefined, seed-plus-heard result 1, and the guarded greedy and DP results agree on both.

2. **The walk procedure restricts Part B seeds to input words.** Step 1 of §3.6 says there
   is one weight per distinct word of the partner's line in the voice vocabulary. Its later
   no-seed rule also sends the walk to `START` whenever the input has no voice word. Those
   are the Part A rule and a possible Part B fallback, but §4.5 permits any voice word with
   positive `max(L(v | b) - 1, 0)` to seed Part B.

   Counterexample using the existing tiny reference: input `dogs` has no word in the voice
   vocabulary, but `L(dog | dogs) = 2.25`, so §4.5 gives voice word `dog` seed weight 1.25.
   Section 3.6 would instead send that same input directly to `START`. Restricting all Part B
   seeds to input words would also defeat the option in §3.7 to exclude partner words.

   **Proposed correction:** define the seed candidate set by mode. Part A uses the distinct
   input words in the voice vocabulary. Part B first uses the voice-vocabulary candidates
   with positive §4.5 weight, subject to the no-echo decision if enabled. Only when that set
   is empty does Part B enter its stated fallback sequence. Scope the no-input-voice-word
   shortcut in §3.6 to Part A and the appropriate Part B fallback stage. Add the `dogs`
   example as an exact fixture.

These are review findings and proposed corrections; this addendum does not claim that the
reference functions or the earlier specification paragraphs have been changed. The
conversational evidence and the Part B acceptance decision are unchanged by these checks.

---

## 12 · spaCy relational-feature test — Codex, 2026-11-16

Roy authorized testing spaCy-derived relational features alongside the current word counts.
The fixed plan was recorded before outcome evaluation. This was an offline, single-split
reply-discrimination test; no generated-reply quality, live dialogue ability, or Part B
acceptance is established by it. No LLM parsed, trained, scored, or judged the replies.

**Setup.** The existing 198,740-row human pool; 40,000 training exchanges; 1,000 test exchanges
from distinct dialogues. The old 1,500-dialogue exploratory holdout was excluded. Fresh
dialogue groups were selected with seed 20261116, with another 1,500 reserved and not
evaluated. Training exact-pair duplicates of protected dialogues were excluded. All arms
ranked identical menus of the real reply plus 19 other-dialogue replies from the same
corpus. Menus used either random negatives or replies to the nearest cues by BM25.

The parser was frozen `en_core_web_sm` 3.8.0 under spaCy 3.8.18, running locally on CPU with
no transformer. It parsed 73,395 unique utterances. Relational features preserved directed
dependency tuples, lexical and POS backoffs, direct predicate negation, direct
subject-predicate-object tuples, and question-form heuristics. I/you were mapped to the
two speaker roles. The scorer remained the additive count-lift estimator, with lambda
0.02 and mu 0.3. Combinations were the fixed equal-weight mean of their two scores.

**Primary masked recall@1 of 20:**

| selector | random menus | harder menus |
|---|---:|---:|
| word counts | 17.0% | 11.1% |
| lemma counts | 17.3% | 13.4% |
| relational features | 12.5% | 10.3% |
| words + relations | 17.4% | 11.2% |
| lemmas + relations | 17.9% | 12.6% |
| IDF word overlap, yardstick | 25.2% | 20.6% |
| words + relations, shuffled training | 6.0% | 5.8% |
| random scores | 5.2% | 5.8% |

The primary contrast, words-plus-relations minus words, was **+0.4 percentage points,
95% paired bootstrap interval [-1.0, +1.8]**, on random menus and **+0.1 points
[-1.2, +1.3]** on harder menus. Both intervals include zero. The combined arm beat its
shuffled control, but did not show an incremental gain over words, and remained below
overlap. The fixed primary decision rule therefore failed.

Unmasked words-plus-relations also showed no resolved gain over unmasked words: +0.8
points [-0.7, +2.2] and +0.6 [-0.6, +1.8]. The lemma/tokenization control was descriptively
stronger in the unmasked companion (27.6% / 18.2%, versus words' 22.2% / 14.7%); that is a
secondary observation, not a replacement primary winner or a pure syntax ablation.

**Limits and diagnostics.** Relational masking excluded exact repeated features and any
feature with a shared lexical anchor lemma; structural features could remain. This is
conservative and differs from word masking. Retained relation features covered 87.4% of
test cue features and 89.8% of reply features. The small parser misread the diagnostic
`Dogs chase cats.` as a noun phrase; fuller determiner-bearing versions passed the
extraction checks. The failure was retained, and the parser and corpus parses were not
changed. These results concern this feature recipe and its use in cross-turn counting;
they do not show that parsing cannot help through another representation or selector.

The test mixture was 695 EmpatheticDialogues and 305 PersonaChat queries, unlike the older
row-sampled checks; percentages should not be compared across those runs. Another
dialogue's reply can also fit the cue, so recovery of the recorded reply remains a proxy
for response quality. The untouched reserve was not scored and no settings were retuned
after observing the results. This run supplies no basis to enable Part B.

**Artifacts.** The fixed plan, runnable source, parser metadata, split/menu manifest, per-query
scores, metrics, chart, and full report are in:

`C:\Users\roypo\Documents\Codex\2026-11-15\megahal-study-20261115-proposal-detailed-logic\outputs\`

Main report: `SPACY_RELATIONS_REPORT_20261116.md`.
Frozen plan: `SPACY_RELATIONS_TEST_PLAN_20261116.md`.
Runnable source: `spacy_relations_experiment.py`.
Pool SHA-256: `877cca2a66d9c64790b36676feb376abd36e21260d25cbb7ce997ac88af45945`.

---

## 13 · Structured answering diagnostic — Codex, 2026-11-16

Roy authorized building the bounded structured-answering diagnostic discussed after §12.
This is an engineered prototype and a synthetic regression suite, not a learned extension
to the conversational selector. No study count table or voice/heard corpus was updated.

**Mechanism.** Store simple active subject-predicate-object assertions with polarity,
speaker and evidence IDs. Resolve I/you to the two participants. Answer yes/no, subject-WH
and object-WH queries through explicit matching of those structures. Missing evidence
returns UNKNOWN; explicit opposing assertions return CONFLICT. Entity questions can
return multiple explicitly supported entities. Every case starts with a fresh memory.

**Diagnostic.** Freeze 280 specified synthetic cases in 11 families, covering roles,
negation, speaker identity, question type, missing evidence, contradiction, multiple
answers, short wording and unsupported constructions. Run the same answering mechanism
with (a) specified reference frames and (b) frames extracted from frozen spaCy
`en_core_web_sm` 3.8.0. Neither the parser nor the reasoner is trained on these cases.
The reasoner receives only frames, and the extractor receives only text and speaker
metadata. Expected answers are used for evaluation, not answer selection.

| result | specified frames | spaCy extraction |
|---|---:|---:|
| exact answers over all 280 cases | 280/280 (100%) | 249/280 (88.9%) |
| both members of the 108 paired contrasts correct | 100% | 83.3% |
| correct within speaker-identity families | 48/48 | 48/48 |
| incorrect non-UNKNOWN answers | 0 | 1 |

Of the 31 spaCy-path failures, 30 were unnecessary UNKNOWN responses. One answer listed
only one of the two expected entities after an unparsed fact was dropped. All 234 cases
whose complete extracted frames matched the specified reference were answered correctly.
Fifteen additional cases were correct despite a frame mismatch, so answer accuracy alone
overstates extraction fidelity. On supported cases, complete frame accuracy was 82.3%.

The old natural-dialogue-trained count selectors were retained as descriptive transfer
baselines on identical answer menus. Masked words scored 26.4%; masked lemmas 19.3%; always
UNKNOWN scored 32.9%. This is not a matched comparison of engineered and learned QA:
the count models received no QA training, and their text interface does not resolve the
event speaker metadata into bindings. These figures do not establish a general
conversational performance gain.

**Example, with source identities kept apart:**

```text
SELF:    I like tea.
PARTNER: I do not like tea.

PARTNER asks: Do you like tea?    -> YES     (SELF statement)
PARTNER asks: Do I like tea?      -> NO      (PARTNER statement)
PARTNER asks: Do you like coffee? -> UNKNOWN (no matching statement)
```

**What remains.** Some failures are incorrect dependency parses; others are consequences
of the strict extractor. For example, spaCy labeled the question mark in `Who helps Ben?`
as a second direct object, and the extractor rejected the question. The incomplete-list
failure also shows that evidence-completeness status must reach the answer layer:
reasoning correctly over accepted facts does not guarantee a complete answer about the
original text. These failures were retained without post-outcome rule changes.

The prototype has no general coreference, temporal revision, belief attribution, passive
or modal reasoning, or intent model. Facts are treated as local assertions, not externally
verified truth. Passing this declared grammar is not evidence of learned semantic
generalization or open-domain conversation, and it does not enable Part B. The reserved
natural-dialogue confirmation groups remain untouched.

**Artifacts**, in the output folder named in §12:

- `STRUCTURED_QA_REPORT_20261116.md`: results and error analysis.
- `STRUCTURED_QA_PLAN_20261116.md`: fixed scope and evaluation plan.
- `structured_qa_diagnostic.py`: reasoner, extractor, frozen-suite runner, demo and `ask` CLI.
- `STRUCTURED_QA_FIXTURES_20261116.jsonl`: specified cases, reference frames and expected answers.
- `STRUCTURED_QA_TRACES_20261116.jsonl`: per-case outputs, parses and source provenance.
- `STRUCTURED_QA_README_20261116.md`: runnable commands.

Fixture SHA-256: `245bf3b361ffebfffe6eb6f70a1fa59847142fbb000602867a1f16fdb074b98d`.

---

## 14 · Controlled extraction/completeness comparison — Codex, 2026-11-16

Roy authorized an implementation pass followed by a controlled experiment. The original
prototype and its hashes were preserved. Two independent changes were implemented:

- **Extraction repairs:** exclude punctuation from dependency counts, then permit a unique
  interpretation from a bounded active-clause surface grammar when direct extraction
  fails. The repair layer uses the lexical indexes already shipped with the unchanged
  small spaCy model. It is engineered extraction logic, not parser retraining.
- **Completeness handling:** keep query interpretation, input coverage and answer
  completeness separate. If any supplied statement is rejected, withhold a full YES/NO
  or entity-list answer as UNKNOWN while retaining the supported value and evidence IDs.
  An already supported CONFLICT remains reportable. This first policy uses no relevance
  oracle, so unrelated rejected text can also trigger abstention.

The old 280 cases were used as development/regression material. The baseline reproduced
249/280; repairs and both changes reached 280/280 on that development set. These figures
are not fresh validation.

**Fresh evaluation.** Freeze 200 new cases in 35 source/world groups before outcome scoring.
Sixty cases use 15 verbatim human utterances with authored questions and speaker assignments;
the remainder are constructed clean, mixed-input and unsupported/ambiguous cases. Fixed
sampling exclusions yielded only 15 eligible human utterances, below the target 40; the
criteria were not relaxed. All are from EmpatheticDialogues. Reference annotations were
authored before scoring and source/consistency-checked, not independently human-adjudicated.
The reserved natural-dialogue confirmation groups were not used.

| arm | exact answers / 200 | correct non-UNKNOWN / 154 answerable | wrong full answers | UNKNOWN outputs |
|---|---:|---:|---:|---:|
| baseline | 172 (86%) | 126 (81.8%) | 15 | 59 |
| extraction repairs only | 184 (92%) | 138 (89.6%) | 16 | 46 |
| completeness only | 158 (79%) | 112 (72.7%) | 0 | 88 |
| both changes | 168 (84%) | 122 (79.2%) | 0 | 78 |

Repairs raised correct answerable coverage by **7.8 percentage points**, with descriptive
paired cluster-bootstrap interval **[+0.7, +20.1]**. However, wrong full answers rose by one
net: two newly exposed errors and one corrected old error. The predefined repair gate
required no increase in wrong answers, so it failed.

Completeness handling eliminated the incomplete-list and missed-counterevidence full
claims on mixed relevant cases. It did not recover their full answers; it returned
qualified UNKNOWN outputs and retained the support. On all 16 mixed irrelevant cases,
the global guard also withheld answers that were actually available. With repairs,
those cases dropped from 16/16 correct to 0/16.

The combined arm reduced wrong full answers to zero, but its correct answerable coverage
was **2.6 points below baseline**, interval **[-10.0, +10.1]**. It failed the predefined
net-improvement rule. All arms made zero wrong assertions on the 12 designated
unsupported/ambiguous cases. The intervals describe resampling these fixed source/world
groups, not a population claim about conversation.

**Concrete failure mechanism.** Repairs can recover `The mechanic repairs the bicycle`
while still rejecting `The visitor also repairs the bicycle` or an adverb-bearing denial.
The unguarded path can then give an incomplete list or miss an explicit contradiction.
The guarded path detects incomplete input, but its current global policy cannot distinguish
that relevant loss from an unrelated rejected statement about a gardener watering a flower.

All 800 arm outputs passed checks that cited accepted frames suffice for the reported
supported value and that coverage flags agree with input rejections. This does not prove
that extraction captured all meaning. No rule was changed after fresh outcomes, and no
study table or model was trained on the fixtures. These remain standalone experimental
components; no Part B deployment or conversational improvement is established.

**Artifacts**, in the output folder named in §12:

- `CONTROLLED_QA_REPORT_20261116.md`: full results and tradeoffs.
- `CONTROLLED_QA_PLAN_20261116.md`: fixed four-arm plan and acceptance rules.
- `structured_qa_controlled_v2.py`: separate extraction and completeness implementation.
- `controlled_qa_experiment.py`: frozen runner and `ask` CLI.
- `CONTROLLED_QA_FIXTURES_20261116.jsonl`, `CONTROLLED_QA_TRACES_20261116.jsonl`: cases and traces.
- `CONTROLLED_QA_README_20261116.md`: reproduction instructions.

Fresh fixture SHA-256: `58b7e4f8270cd8d3c11f1c6669b6509c6af0738013a3b2a671e45ab8d253981d`.

---

## 15 · Current policy: remove blanket UNKNOWN — Codex, 2026-11-16

Roy reaffirmed the no-abstain rule and authorized removal of the blanket UNKNOWN policy.
The §14 abstaining arms and their results are historical controls, not the current
response policy. Mandatory substantive response is a constraint; withholding answers is
not credited as progress on that constraint.

The current entry point is `structured_qa_current.py`. It keeps repaired extraction and
all evidence/completeness diagnostics. Rejected input no longer replaces an available
supported answer with UNKNOWN. Response selection chooses an available non-abstention
candidate without an evidence-coverage veto.

An internal UNKNOWN can still mean that the reasoner derived no assertion. That state is
not an emitted response or a justification for inventing a fact. The standalone prototype
does not yet implement a general conversational generator: outside its bounded structured
answers, the caller supplies a ranked response menu. An empty or wholly abstaining menu
is an explicit generation failure, not successful responding. Response quality still
requires separate evaluation.

On replay of the same 200 cases, the blanket override count was zero. Thirty-two
previously suppressed non-UNKNOWN results were restored: 16 correct complete answers and
16 existing incomplete-list/missed-counterevidence errors. Full-answer correctness was
184/200, matching the earlier repairs-only arm. The errors remain visible rather than
being hidden by withholding the reply. Completeness flags and source IDs were preserved.

Response-selection contract checks also showed that all 46 unresolved internal evidence
states could select a supplied candidate. Those generic test menus verify control flow,
not conversational quality or a new claim of response coverage on natural dialogue.
The frozen experiment sources and results were not rewritten.

Artifacts in the output folder: `structured_qa_current.py`,
`QA_CURRENT_README_20261116.md`, and `NO_BLANKET_REGRESSION_20261116.json`.
