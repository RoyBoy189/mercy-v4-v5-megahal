# Mercy Model v5 implementation status

## Implemented

- Append-only L0 event log and deterministic, reconstructible L1 process state.
- Word and character retrieval over witnessed context/response pairs.
- Always-choose candidate and receipt contracts; normal operation has no empty
  or abstaining response path.
- Active-thread recurrence, unfinished directions, exact move retirement,
  response-family fatigue, self-history, prepared-candidate isolation, bounded
  idle work, append-only checkpoints and restart rebuilds.
- Optional offline L2 logistic pairwise ranker with fixed `C=1`; no generation.
- Frozen CTP hard-foil and pool-ceiling designs, integrity checks, deterministic
  builders, blind label templates, and scorers.
- Frozen Busy/Frozen/Shuffled replay and its zero-call result.

## Current experimental status

### Pool ceiling

The packet contains 30 warm turns, 600 BM25 candidates and 15 controls of each
kind: echo, generic and mismatch. Packet SHA-256:
`7a7b999f7b8f334f6802c5372dcfd34d6103f729c6389930d985fbaee4a0e665`.
No reader calls have been made; verdict remains pending.

### CTP hard foils

CTP is `KILLED_DEVELOPMENT`. On 200 hard-foil items its best MRR was `0.1455`
against random-ranking chance `0.1736`; top-1 was `0.025`, its length-matched
null was `0.1765`, and the generic Pareto gate failed. Folds 1--4 remain
unopened. CTP is retained only as an analysis receipt and receives zero chooser
weight.

### Process memory

The first replay is `KILLED_MECHANICAL`. Busy versus Frozen reach was `0.90`,
but Busy versus Shuffled reach was `0.00`; generic-family share increased from
`0.033` to `0.20`. This establishes that the mechanism changes choices, but
not that it uses temporal order rather than recurrent-word inventory.

## Deliberately absent

- factual beliefs, truth status, answer objects or fact correction;
- runtime LLMs or generated candidate text;
- grammar expansion, Tavily, WordNet binding or unrestricted substitution;
- L2 disposition learning before a validated positive consequence signal;
- live partner runs before every offline authorization gate passes.

The old projection writer, belief port and template emitter remain solely to
reproduce the already-published W0/E3 and v4 parity receipts. The no-facts
runtime imports none of them.

