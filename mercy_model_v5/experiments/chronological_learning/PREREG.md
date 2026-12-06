# Chronological self-teaching preflight preregistration

Status: DESIGN FROZEN before experiment code.

## Question and boundary

Can a small trainable representation, sitting on a frozen MiniLM encoder, learn
chronologically from Casey's first nine daily conversations and improve both:

1. prediction of Casey's next turn; and
2. selection of already-witnessed replies on unrelated Mercy contexts?

This is development evidence.  It makes no production, voice-authorization,
repair, consequence-learning, or live-run claim.  No partner calls occur.

The frozen Casey population is `2026-09-26` through `2026-10-04`.  The
`2026-10-05` transcript and every later transcript are excluded.

## Model

- Encoder: locally cached `sentence-transformers/all-MiniLM-L6-v2`, frozen.
- Adapter: rank-32 residual bottleneck, zero initialized, applied to context,
  candidate, and reaction embeddings.
- Candidate-fit head: the P1 bilinear head trained once with the already frozen
  pool recipe (30,000 train pairs, symmetric InfoNCE, seed `20261005`).  It is
  frozen before Casey replay.
- Reaction head: predicts the next-partner embedding from the adapted context
  and candidate embeddings.  It is initialized on train-only human three-turn
  sequences.
- Nightly learner: updates only the adapter and reaction head for five epochs,
  AdamW `lr=1e-4`, batch `32`, using all Casey triples observed so far plus four
  deterministic human replay triples per Casey triple and anchor penalty `0.1`.

The reaction head is not itself a utility function.  The frozen candidate-fit
head is the only score available when Mercy must choose before seeing a future
reaction.  Overnight representation changes may alter that score; T2 tests
whether they alter it usefully.

## Populations

### T1 chronological prediction

For each day, construct triples from consecutive turns:

`history through partner_t -> Mercy_t -> partner_(t+1)`.

Before learning from day `d`, score its reactions against 20 fixed hard foils.
Day 1 is baseline only.  Days 2--9 decide T1.  The frozen twin remains the
byte-identical day-zero state.

### T2 response selection

Select deterministically from the existing 60-turn supply population:

- 10 ASKED and 10 STATEMENT contexts;
- exclude any context containing `Casey`;
- hash-order within stratum using seed `20261006`;
- reuse the same 20 ED/PersonaChat candidates at every checkpoint.

Score at checkpoints 0, 5, and 9.  Freeze winners before reading labels.
Existing both-reader ACCEPT labels are reused.  A blind INVENTS_LIFE packet
contains the deduplicated winners plus eight controls (four autobiographical,
four non-biographical).  At most 60 winners plus eight controls times two
readers equals the hard maximum of 136 reads.

Training and choice building cannot open ACCEPT or INVENTS_LIFE labels.  The
scorer is a separate command which runs only after checkpoint and packet hashes
are frozen.

## Gates

T1 passes only when all hold:

- learner MRR minus frozen-twin MRR over days 2--9 is at least `0.03`;
- the advantage on days 6--9 exceeds the advantage on days 2--5 by `0.02`;
- at least six of eight day-level MRR differences are non-negative;
- held-out human-triple MRR falls by no more than `0.05` from day zero.

T2 is valid only if both readers classify at least six of eight controls
correctly.  T2 passes only when all hold:

- at least 20% of choices change between days 0 and 9;
- accepted-and-not-inventing improves by at least `0.10` at day 9;
- day 5 is not below day 0 and day 9 is not below day 5;
- INVENTS_LIFE does not increase from day 0 to day 9;
- neither ASKED nor STATEMENT accepted-and-not-inventing falls by more than
  `0.10`.

Verdicts are `SELF_TEACHING_SURVIVES`, `PREDICTION_ONLY`, `SELECTION_ONLY`,
`KILLED`, or `VOID`.  Catastrophic forgetting is a T1 failure.  T1 improvement
with flat or worse T2 is explicitly `PREDICTION_ONLY`, not learning to choose.

## Controls and refusals

- No production imports, network access, partner calls, ED/PersonaChat test
  split, future-day access, generated language, or consequence labels.
- Hash mismatch, non-chronological training, label access before packet freeze,
  a changed frozen twin or fit head, or invalid reader controls makes the run
  `VOID`.
- A passing preflight authorizes only a fresh family-separated confirmation.

