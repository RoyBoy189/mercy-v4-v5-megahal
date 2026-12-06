# How Mercy could learn to pick a sound quote, from what it sees and what it doesn't

*An explainer of the math and logic, for someone new to this project. 6c, 2026-10-26. This explains a
**proposal** (`OWN_EXPECTATION_PROPOSAL_20261026.md`); nothing here has been built or run on real data yet.*

---

## 1. The setting, in plain terms

There are two programs.

- **ENA** is a reader. Given a question, such as "What charges did the founder face?", it searches a collection of
  about 600 news articles and returns them ranked by relevance. It reads the top few and pulls out short **quotes**
  (claims) that might answer the question.
- **Mercy** is a small learning program. It is *not* a large language model. It has no built-in knowledge of
  English or of the world. It learns by counting what happens.

**Mercy's job here:** ENA hands it about five candidate quotes for a question, and Mercy must pick one. We want it
to pick the most *sound* one, and to get better at that over time.

**The difficulty: there is no answer key.**
- The project's founder (Roy) has ruled that Mercy may not learn from "gold", meaning the true answers written by
  whoever built the question set.
- Mercy may not learn from people rating its choices either.
- So Mercy has to find something in the world itself that tells it, after the fact, whether a choice was good.

## 2. The signal: does the quote come back?

When Mercy picks a quote, it has read only ENA's top documents (the **read set**). ENA's ranking continues past
those. The next six documents (ranks 5 to 10) are what Mercy will see next, and we call them the **window**.

**The test.** Do the quote's distinctive words turn up again in the window, in articles Mercy hasn't read yet?
- If a claim is real and relevant, other articles about the same story tend to repeat it.
- If it is a stray sentence, they usually don't.

**The handle.** The words of what the quote claims (its object), after removing common filler words ("the", "of")
and any word that is already in the question. Write it H. For a question about a founder's charges and a quote whose
object is "wire fraud counts", the handle might be {wire, fraud, counts}. (This is the project's frozen handle rule,
THP-1. It is a fixed rule: it does not depend on what Mercy has read.)

**The outcome:**
```
o = 1   if some document in the window contains every word of H AND at least one of the question's words
o = 0   otherwise
```
The question-word condition keeps a match on topic: "wire fraud counts" in an article about something else
doesn't count.

Earlier studies on this project found this "recurrence" signal is real but has a catch, below.

## 3. The catch: common words come back by luck

A handle made of common words ("said", "year") will appear in some window document almost every time, whether the
quote is any good or not. A handle of rare words ("wire", "fraud", "counts") almost never appears by chance, so when
it does appear, it means something.

So the raw outcome `o` rewards picking common words. A simple fixed rule, "pick the quote with the shortest
handle", wins on `o` partly for that reason: short handles are easier to match.

**The fix is to compare what happened with what was expected.** To do that without help, Mercy needs its own
expectations. That is what an LLM's "log probabilities" are: a measure of how expected each word was. Mercy needs
its own, much smaller, version.

## 4. Mercy's own expectations, built only from what it has read

**Mercy keeps one simple tally.** For each word, it counts how many documents it has seen so far contain that word.

| symbol | meaning |
|---|---|
| `N` | the number of documents Mercy has seen so far |
| `df(w)` | how many of those contain word w (the "document frequency") |

It starts with N = 0 and an empty tally. There is no outside data and no word list. The tally only grows as Mercy
reads.

**Mercy's expected chance that one document contains w:**
```
q(w) = (df(w) + ½) / (N + 1)
```

**Why the ½ and the +1?** Without them, a word Mercy has never seen would get chance 0, and a word in every
document would get chance 1. Both would claim certainty from very little evidence. Adding half a document to the
count and one document to the total keeps every estimate strictly between 0 and 1. As N grows, the correction stops
mattering. (This is the same smoothing Mercy already uses elsewhere.)

**The chance that one document contains the whole handle H, plus a question word.** Version 1 assumes the words
turn up independently and multiplies:
```
q(H) = q(w₁) × q(w₂) × … × q(wₖ) × q(Q)
```
Here `q(Q)` is Mercy's own count of how many seen documents contain at least one of the question's words, smoothed the
same way. The worked example below leaves `q(Q)` out (sets it to 1) to keep the arithmetic short.

**The chance that at least one of the |W| window documents contains H.** |W| is usually 6. It can be fewer,
because documents Mercy has already read, and the quote's own source article, are removed from the window.
```
p = 1 − (1 − q(H))^|W|
```
`(1 − q(H))` is the chance that one document *misses* the handle. Raising it to the 6th power gives the chance that
all six miss it. One minus that is the chance that at least one hits.

**`p` is Mercy's expectation:** how likely it thinks the quote's words are to come back by chance alone.

### Worked example

Mercy has read N = 200 documents.

**A rare handle, {wire, fraud, counts}, seen in 10, 20 and 30 of those documents:**
- q(wire) = 10.5 / 201 = 0.052, q(fraud) = 0.102, q(counts) = 0.152;
- q(H) = 0.052 × 0.102 × 0.152 = 0.00081;
- p = 1 − (1 − 0.00081)⁶ = **0.0048**, about a 1 in 200 chance of coming back by luck.

**A common handle, {said, year}, seen in 150 and 120 documents:**
- q = 0.749 and 0.600;
- q(H) = 0.449;
- p = 1 − (0.551)⁶ = **0.972**: it almost always comes back.

## 5. Scoring what happened: the "support" score

Mercy has chosen a quote and seen the window, so it knows o. How much should that move its opinion of the quote?

### 5.1 The first idea: surprise, signed

Information theory measures surprise as `−log(chance)`. An event you gave chance 1/2 carries 0.69 units of surprise
(natural log). One you gave chance 1/200 carries 5.3. That is exactly what an LLM's log prob measures, word by word.

The proposal's first score counted surprise *for* the quote when the words appeared, and *against* it when they
didn't:
```
S = o·(−log p) − (1 − o)·(−log(1 − p))
```

| handle | p | words appeared (o = 1) | words absent (o = 0) |
|---|---|---|---|
| rare {wire, fraud, counts} | 0.0048 | S = **+5.33** (very surprising, strong support) | S = −0.005 (expected, almost no penalty) |
| common {said, year} | 0.972 | S = +0.03 (expected, almost no credit) | S = **−3.57** (very surprising, strong penalty) |

This captures "what we see" and "what we don't see":
- seeing something unexpected is strong evidence for the quote;
- *not* seeing something you fully expected is strong evidence against it.

**A link to log probs.** When p is small, `−log p ≈ −log 6 − Σ log q(wᵢ)`. That is a sum of each word's surprise,
the same arithmetic an LLM uses to score a sentence. (In the example, 5.329 against the exact 5.331.)

### 5.2 The problem this score has: it rewards rarity even when nothing is going on

A good score should average **zero** when a quote is pure chance, meaning its words come back exactly as often as
expected and no more. Check S under pure chance (o = 1 with probability p):
```
average of S  =  p·(−log p) + (1 − p)·log(1 − p)
```

| handle | p | average S under pure chance |
|---|---|---|
| rare | 0.0048 | **+0.021** |
| common | 0.972 | **−0.073** |

So S hands rare handles a small bonus and common handles a penalty, **even when neither quote is any good**. Over
hundreds of episodes, a learner would drift toward rare words for no real reason. That is the frequency trap of §3
again, in a subtler form. **The proposal's first score is wrong in this way, and it is corrected below.**

### 5.3 The corrected score: centred support

Subtract the chance average from S. After simplifying (the algebra is in the box below), the result is:
```
Sc = (o − p) · log( 1 / (p·(1 − p)) )
```

> **Algebra.** S − E[S] = o(−log p) − (1−o)(−log(1−p)) − p(−log p) + (1−p)(−log(1−p))
> = (o − p)(−log p) + (o − p)(−log(1 − p)), because −(1−o) + (1−p) = o − p
> = (o − p)·[−log p − log(1 − p)] = (o − p)·log(1/(p(1−p))).

**How to read it:**
- **(o − p)** is "what happened minus what I expected". It is +0.995 if a 0.5% event happened, and −0.972 if a
  97% event failed. Under pure chance its average is exactly 0, so **Sc averages exactly 0 for a quote that is only
  luck**, whatever its words.
- **log(1/(p(1−p)))** is a weight. It is large when p is near 0 or 1, where the outcome is very telling, and smallest
  at p = ½ (1.39), where the outcome is a coin flip either way.

| handle | p | words appeared | words absent |
|---|---|---|---|
| rare | 0.0048 | Sc = **+5.31** | Sc = −0.026 |
| common | 0.972 | Sc = +0.10 | Sc = **−3.50** |

The numbers barely change. What changes is the average under chance, which is now zero, so the bias is gone.

**A simpler cousin** is `o − p` alone, with no weight. It is also zero on average under chance, and it is the form a
previous study (FREQ-ADJUST-1) used, with an expectation computed for Mercy rather than by it. The proposal keeps
both: Sc as the main score, `o − p` as a check.

## 6. Choosing: what Mercy can know *before* it sees the window

The support score arrives **after** the choice. To choose well next time, Mercy has to connect it to something it
can see **at the moment of choosing**. These readings come from Mercy's own tally, computed before the window is
seen.

| reading | what it is | formula, in words |
|---|---|---|
| **surprise** | how unexpected the quote's words are, given everything Mercy has read | −log q(H) |
| **question link** | whether the quote's words have shown up near the question's words in documents Mercy has read | Mercy's own count of shared documents, compared with what chance would give |
| **already seen** | whether the quote's words appear in the read set beyond the quote's own source article | yes / no |

**Turning readings into labels.** Each reading becomes one of three bands (low / middle / high) by comparing it with
Mercy's *own past values* of that reading: the bottom third, middle third and top third so far. Nobody picks a
threshold. With 3 × 3 × 2 combinations, each quote falls into one of **18 cells**.

**What the cells are for.** A cell is a label, and on its own it does nothing. It matters only because Mercy
attaches a record of support to each one.

## 7. Learning over time

For every cell, Mercy keeps the **number of times** it chose a quote from that cell (n) and the **total support**
those choices earned. Its opinion of the cell is a **shrunk average**:
```
value(cell) = total support / (n + K)        (K = a fixed number, e.g. 5)
```

**Why shrink?** One lucky +5.31 would otherwise make a cell look brilliant after a single try. Dividing by n + K
instead of n treats each cell as if it had already seen K tries scoring 0, so it has to *earn* its value. With
K = 5, four tries scoring +5.31, −0.03, −0.03 and +0.10 give 5.35 / 9 = **0.59**, not 1.34.

**Why not the usual "success/failure" count?** The support score is a continuous number that can be large, not a
yes/no. Counting it as successes and failures, the Beta-count learner Mercy uses elsewhere, would mangle it. An
earlier study flagged exactly this.

**The loop, per question:**
1. **See** the question and the read set. Update the tally with the newly read documents.
2. **Read** each candidate quote: its surprise, question link and already-seen bands, which give its cell.
3. **Choose** the quote whose cell has the highest value. Ties go to ENA's order. Mercy always picks; it never
   declines to answer.
4. **See** the window. Compute o, p and the support Sc for the chosen quote.
5. **Learn.** Add Sc to that cell's record. Update the tally with the window documents.

**Two things get better as Mercy goes:**
- Its **expectations** sharpen as the tally grows, so p means more.
- Its **choices** sharpen as the cells' records fill.

Nothing is handed to it. That is the sense of "learn over time to make the correct choices".

## 8. How we would know if it works

**First, invented worlds where we know the truth.** These are made up in code, before any real article is opened.
1. **A world where something real predicts soundness.** Sound quotes come back more than chance, and one reading
   tracks them. Mercy should find it, and its choices should improve.
2. **A world where only word frequency matters.** Nothing is sound or unsound; common words just come back more.
   Mercy must *not* appear to improve here. **This world is what would have caught the flaw in §5.2.**
3. **A world where absence carries the signal.** Unsound quotes have words Mercy expects but doesn't see. The
   absence part of the score must do the work.

**Then the real articles.** These are 314 questions from the project's development set.

**What gets compared:**
- **Mercy learning**, against **Mercy frozen**: the same readings, but never updating its cells.
- **Two free fixed rules:** "shortest handle" and "ENA's first quote".
- **A random pick.**

**Order matters for a learner that goes question by question.** So the whole run is repeated over 20 shuffled
question orders.

**The measure is a learning curve.** Split the stream into five blocks and see whether *Mercy learning minus Mercy
frozen* grows from the first block to the last.

**Success** is that gap growing, with the last block's interval above zero. Beating the free rules within 314
questions may be too much to ask, and we would say so if it doesn't happen.

**Guarding against fooling ourselves:**
- **The rules are written down and fingerprinted before any real result is computed.** The fingerprint is a
  cryptographic hash, so the rules can't be quietly changed after seeing the numbers.
- **A placebo check:** score the chosen quote against a window from a *different* question. A real effect should
  shrink there.

## 9. What this can and cannot tell us

**"Sound" here means supported beyond Mercy's own expectation by what it reads next.** It does not mean true.
- A false claim repeated across many outlets would score well.
- That is the honest limit of any signal that doesn't use an answer key.

**The risks:**
- **Absence may carry little.** In an earlier simulated maze, reading outcomes against Mercy's own expectation
  worked well, but only when a hidden condition shifted. On logs of Mercy's past conversations, the same idea added
  nothing.
- **Mercy starts knowing nothing.** By the end of 314 questions it will have read only about 2,000 documents, so its
  expectations may stay rough.
- **The "surprise" reading is close to "how rare are the words",** which is related to the shortest-handle rule. The
  founder has ruled against handing Mercy shortcuts ("hints"). Whether this reading counts as one is his decision.
  The proposal suggests running with and without it.
- **Multiplying word chances assumes words appear independently.** Words that travel together, like "wire" and
  "fraud", make a handle look more surprising than it is. A later version would use Mercy's own counts of word
  pairs.

## Glossary

| term | meaning |
|---|---|
| **ENA** | the reader that finds articles and pulls out candidate quotes |
| **Mercy** | the small counting learner that chooses among them |
| **gold** | the true answers written by the question set's author; forbidden as a learning signal |
| **read set** | the top documents ENA read before the quotes were offered |
| **window** | the next six documents (ranks 5 to 10), seen only after the choice |
| **handle (H)** | the words of what the quote claims, minus filler words and the question's own words |
| **o** | 1 if a window document contains the whole handle and a question word, else 0 |
| **tally / df(w)** | how many documents Mercy has seen that contain word w |
| **q(w), q(H), p** | Mercy's expected chance of seeing a word, a handle, or the handle somewhere in the window |
| **support (Sc)** | how much the outcome should raise or lower Mercy's opinion: (o − p)·log(1/(p(1−p))) |
| **cell** | one of 18 labels for a quote, from its three readings |
| **shrunk average** | a cell's total support divided by (tries + K), so a few lucky tries can't dominate |
| **log prob** | in a language model, the log of how expected each word was; here, Mercy's small version of that idea |
