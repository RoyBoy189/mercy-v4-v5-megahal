# Proposal — an LLM-free successor to MegaHAL

2026-11-15. Author: Claude (Fable 5.2). Status: **proposal only.** Nothing here is built, no
existing file was changed, and every experiment named below needs its own prereg and Roy's go.

Roy's request, verbatim: "what if the only rule was no llms involvement with the internal
workings of the architecture. look into the mistakes of this architecture and what else you
can find and give me a proposal on your suggested architecture deesign for this"

Everything not in quotes is my recommendation.

## 0 · How this was produced, and how far to trust it

Fourteen agents: five research tracks, three sceptics re-checking the claim-heavy tracks
against their sources, three independent designs, three critics.

| kind of claim | basis | trust |
|---|---|---|
| MegaHAL's behaviour | C 9.1.1 source read line by line from a public mirror (`pteichman/megahal`), plus the Ruby file on disk; re-checked by a second agent | high; the C was read, not compiled |
| The port's behaviour | read from `megahal/*.py`; layer 2 re-run from a scratch copy | high |
| Generator statistics | a throwaway probe on two stand-in corpora (both **LLM-written**, the frozen personality was deliberately not used) | medium; re-measure on human text |
| Critics' relevance numbers | one split each, not preregistered, each critic's own reading of the formulas | **low**; three critics agree in direction, none was reviewed |
| Mercy results | result files on disk, digits re-checked | high |

## 1 · The short version

1. MegaHAL's count engine is sound and worth keeping. Its three structural faults were never
   fixed by anyone, including Hutchens: one shared store with no speaker, no memory of the
   exchange, and a selector that reads nothing about the conversation.
2. I can specify with confidence the half of a successor that fixes the first two.
3. I cannot yet specify the third. Three designs each proposed an LLM-free way to judge
   whether a reply fits the partner's line. In the critics' checks **none beat plain word
   overlap.** That is the same wall chat Mercy was parked on.
4. So the proposal is: build the certain half now (the attribution study needs it anyway), and
   let one cheap, zero-LLM experiment decide whether a conversational successor is justified.

## 2 · MegaHAL's mistakes

Verified against the C source unless marked.

**Learning**
- The partner's line is learned into the model it speaks from *before* the reply is made
  (`megahal.c:474-477`). The paper says after; the Ruby rewrite moved it to after.
- It never learns its own output. Its voice is entirely other people's text.
- No forgetting. Counts only rise and silently stop at 65,535.
- Any line with `order` or fewer symbols is discarded. At order 4–5 that is every turn of two
  words or fewer: "yes", "thank you", "hi there".

**Model**
- Order is a hand-set constant the author kept changing: paper 4, C 9.1.1 default 5, a header
  comment saying 3, Ruby 2 words.
- Generation samples only from the single deepest context, with raw counts. Back-off never
  fires once a walk is under way.
- Consequence, confirmed by run (1,867,507 n-grams, 0 unattested): every n-gram up to
  `order+1` is attested by construction. At order 4, recombination first shows at 6-grams.
- Because words and separators alternate, odd orders add only separator context. Word choice
  sees one word at orders 2–3 and two words at orders 4–5.
- At about 350 lines and order 4 the generator mostly replays: 27–47% of replies were whole
  training lines, with under one source switch per reply on average (stand-in corpora).

**Selection and input**
- The score is the improbability of the keywords, with two hard length steps. Nothing
  measures fit to the input. The paper itself says the output is mostly gibberish.
- With no keyword in the input, every candidate scores 0 and the first one wins.
- The only link from input to reply is a bag of keywords chosen with three hand lists
  (384 banned, 28 auxiliary, 25 swap pairs). Hutchens wrote that these should be learned.
- Candidate count depends on the wall clock.

**Structure — unchanged in every descendant I could open (Ruby, cobe, Hailo, JMegaHal)**
- No speaker or self anywhere in the data. Counts carry no source.
- Context is one turn. Nothing but counts carries over.
- Nothing that happens after a reply changes anything.

Hutchens' own Ruby rewrite fixed plumbing: separate case and punctuation channels, order 2
over words, no short-line drop, learn after reply, fixed ten candidates. It left the last
three bullets untouched. The cobe maintainer names the same two weak points: undirected
random-walk search and scoring that ignores the input's context.

## 3 · The port on disk needs attention first

The port was built today and reports layers 0–3 as PASS. Reading it against the C source:

| # | finding | where |
|---|---|---|
| 1 | Both walks start from the seed alone. C re-seeds the backward walk from the forward part. This is not among D1–D7. All 27 unattested 4-grams and all 89 unattested 5-grams straddle the seed. With a C-style junction, 5-grams are 5104/5104 and 6-grams 4788/4904. | `megahal/generate.py:95-99` |
| 2 | So the report's "1.71% recombination" measures the port's junction, not MegaHAL. | `REPORT_LAYERS_0_3.md:51` |
| 3 | The bits/char estimator (D5) is not a probability distribution. Summed over the vocabulary it gives 1.67–4.14. Bits/char from it are not comparable between models. | `megahal/model.py:114-121` |
| 4 | D7 says auxiliaries are usable only when an ordinary keyword exists. The code uses them only when none exists. | `megahal/generate.py:59-71` |
| 5 | D4 counts the two END sentinels, so the port learns lines C would drop. | `megahal/model.py:80` |
| 6 | The walk has no keyword preference; C and Ruby both have one. Undeclared. | `megahal/generate.py:101-125` |
| 7 | The scorer's reverse pass looks reversed contexts up in the forward table. | `megahal/generate.py:127-149` |
| 8 | Splitting at apostrophes makes 31 list keys (DON'T, I'M …) unmatchable. Lookup is case-sensitive, so an all-caps input loses nearly all keywords (136 of 200 with none). | `megahal/segment.py`, `generate.py:50-55` |
| 9 | Layer 0 requires 351/351; the run passed on 349/349. The amendments sit inside the frozen file, and Amendment 2 says run 1 was "retained" though it was overwritten. | `PREREG_CORE_20261115.md:82-84, 180` |

Items 1, 3 and 9 matter most. Item 3 blocks every later bits/char comparison. A proper,
tested replacement already exists: `LetterPrior` in
`mercy_model_v5/experiments/identity_prior_20261101/letter_prior.py`.

Also resolvable now: the prereg says the C lists and the order could not be retrieved. Both
are on the public mirror. The ban and auxiliary lists equal the Ruby ones; the swap list
differs; 9.1.1 sets order 5.

## 4 · What the evidence rules out

- **Induced frames and slots.** The boundary rule yields units of 1.35–2.08 tokens, mostly
  function-word pairs, and 28% of old lines re-segment when the corpus grows 17%. Goodman
  found word classes from 100,000 words poor. The repo already killed this line once at
  0.46 malformed.
- **Self-learned vectors (random indexing, BEAGLE).** Built as designed on 20,000 pairs they
  collapse to one direction (mean cosine 0.989). The literature calls them substandard below
  a million words.
- **An outcome table.** One literal bit per session. CHAT-PICK needed about 195 decisive
  picks and had 49 and 40.
- **Raising the order.** With proper smoothing at 100,000 words the gain stops at two words
  of context, which is where MegaHAL already sits.
- **Context matching at this scale.** Jabberwacky and Cleverbot rely on millions of stored
  lines.

## 5 · The open problem: reading a reply against the partner's line

Real-versus-shuffled replies on the human pool, critics' unreviewed single-split checks:

| reading | AUC | recall@1 of 20 (chance 0.05) |
|---|---|---|
| Conservative design's trigger score | 0.55–0.56 | — |
| Memory design's learned-vector fit | 0.53–0.54 | 0.05–0.07 |
| Plain IDF word overlap | 0.61 | 0.19–0.27 |
| Stripped cross-turn lift (one critic only) | 0.67 at 10k rows, 0.72 at 40k | — |
| PAIR-FIT-1 on disk (measured 11-09) | 0.595–0.610, no gain in picks | — |

The only clearly working LLM-free signal is shared words, which is echo. One stripped
reading may clear it; that rests on a single unreviewed run. The one measured retrieval gain
in this repo (116 vs 83) came from frozen MiniLM.

## 6 · Proposed architecture

### Part A — build regardless (certain; also the study's instrument)

| component | what it is | what it fixes |
|---|---|---|
| **Log** | Append-only record of every line: session, turn, exact text, and a speaker class (`seed`, `partner:human`, `partner:llm`, `self`). Every table below is rebuilt by replaying it. Reuse `mercy_v5/events.py`. | no speaker; no retraction |
| **Tagged counts** | Word-level counts over 0–2 words of context, forward and backward, each carrying its class and source line ids. Lookup is case-folded. | one shared store; ledger impossible |
| **Surface channel** | Case and separators modelled separately and restored at output, as in the Ruby rewrite. | odd-order artefact; all-caps loss |
| **Estimator** | PPM-C blend, the `LetterPrior` formula moved to word level. A real probability, so bits/char is valid. | raw counts; invalid D5 |
| **Walk** | Sample from the blend but never below one word of context, so every adjacent word pair stays attested (0 of 749,972 unattested in the probe). Backward walk conditioned on the forward part. Any line length is learned, after the reply. | replay; junction; short-line drop |
| **Ledger** | Per emitted word: table, depth used, supporting line ids. Per reply: switch points, all K candidates with scores, RNG seed. | no provenance |
| **Voice and heard** | Voice = seed plus own lines; heard = everything else, kept apart. This session's partner text is never sampled as a span. | learn-before-reply; echo |
| **Receipts** | Echo reasons (`repetition.py`), verbatim-line flag, switch count. Logged, never used to block. | — |

Back-off is the dial between replay and recombination. In the probe it cut verbatim copying
from 47% to about 6% at 350 lines, at the cost of longer-span attestation.

### Part B — only if the test in §7 passes

| component | what it is |
|---|---|
| **Exchange store** | Each stored reply with the line it answered and the replier's own line before that. |
| **Two-line key** | Candidates are found by matching the partner's line *and* the system's own previous line. |
| **Mixed menu** | K candidates: stored replies verbatim beside recombined walks. |
| **Selector** | The reading that wins §7, always reported with shared words masked. A pick learner (`TTBCardShare` with the fixed-order prior) sits on top, off by default. |

### Deliberately off at first
- **Learning its own lines into the voice.** Goodman warns a cache locks in its own errors,
  and all three designs fed own-output counts into a deterministic argmax. Turn it on only
  after a lock-in test, with a per-item cap `min(self, 1 + seed)`.
- **Frozen MiniLM.** Optional plug-in for the key, pending decision 2 below.

### Known weak points
- A 349-line seed holds no exchanges and reaches 0.4% of human replies by span cover
  (29.8% at 100,000 lines). A voice that thin escapes into heard text on nearly every step.
- The voice-versus-heard bits/char receipt tracks training size, not voice. Held-out own
  lines scored better under the voice model on 43 / 38 / 21 of 50 as the heard model grew
  from 300 to 30,000 lines. It needs size-matched models.
- All constants in the three designs were guesses.

## 7 · Order of work

1. **Amend the port.** Dated amendment beside the prereg for §3 items 1–9. Roy decides: fix
   to match C, or declare as deviations.
2. **Relevance bake-off.** Zero LLM, existing pool, minutes of CPU, preregistered. Every
   candidate reading with and without shared words, against word overlap and a
   shuffled-pair null, at 349 / 1k / 10k / 100k rows, with bootstrap intervals.
   *Decision rule: if no reading beats word overlap with shared words removed, build Part A
   only. No conversational successor is justified.*
3. **Build Part A** with layers 4–8 on top. Can run alongside step 2.
4. **Supply test.** Do 50 generated candidates contain a line that is both well-formed and
   fitting? Old menus managed about 36%. Needs an outside reader.
5. **Part B**, then the lock-in test for own-line learning.

## 8 · Decisions that are Roy's

1. **Successor or instrument?** The study on disk is scoped as an attribution instrument.
   Part A serves both. Part B is a new line.
2. **Does frozen MiniLM count as LLM involvement?** It is a pretrained transformer encoder
   and carries the only measured retrieval gain here.
3. **Does an LLM partner count as involvement once its lines are learned?** Every partner on
   this PC is an LLM. If its lines enter the counts, an LLM shapes the internals through the
   data. My recommendation: class `partner:llm` gets weight zero in every table, and
   learning comes from human-pool replay or a human partner.
4. **Whose voice?** The pool (crowd-written, 151,000 of 198,740 rows are PersonaChat) or a
   human-authored seed. No LLM-free own-voice corpus exists on disk.
5. **Port deviations:** fix or declare.

## 9 · Where the detail is

Full agent outputs (41 MegaHAL findings, 32 literature findings with URLs, 39 Mercy findings,
25 code-inventory findings, probe tables, three designs, three critiques) are in the session
scratchpad, not in the repo:
`C:\Users\roypo\AppData\Local\Temp\claude\7781c27d8059ffa3\c14a4036-0e92-435e-a738-995438b52a45\scratchpad\wf_out\`
That folder is temporary. Say if any of it should be copied beside this file.
