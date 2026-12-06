# RETRIEVAL-V2 result (Fable, 2026-11-09)

The run is COMPLETE: 511 calls against a cap of 900, 0 missing. The pin is `PIN.json`, the verdict is `out/VERDICT.json`, and the design is in `PREREG_RETRIEVAL_V2.md`. Gemma (`gemma4:31b-cloud`) saw only the partner's current turn and two Mercy lines, and picked one of them.

| Comparison | Turns that differ | New wins | Old wins | Sign p | Verdict |
|---|---:|---:|---:|---:|---|
| P1: A+B+D (sentence queries, two-way match, 200 deep) vs today's retrieval | 260 / 340 | 134 | 126 | 0.66 | **NO_DIFFERENCE** |
| P2: + C (meaning match over pool contexts, frozen MiniLM) vs A+B+D | 199 / 340 | 116 | 83 | 0.023 | **NEW_BETTER** (Wilson 0.51–0.65) |

## Receipts
- **Echo:** 0 in every arm.
- **Distinct lines:** base 298, abd 288, abdc 278.
- **Position audit:** P1 22/28 agree, P2 18/24 agree. Gemma picked the line in the first slot 124/260 times in P1 and 83/199 times in P2. The display order was randomised, so a slight preference for the second slot cannot favour either arm.

## Predictions against observed
- **P1:** NO_DIFFERENCE was predicted at 0.45, tied with NEW_BETTER. It held.
- **P2:** NEW_BETTER was predicted at 0.50, the most likely label. It held.
- **Turns that differ:** predicted at least 60%; observed 76%. Held.
- **Echo:** predicted 0; observed 0. Held.

## What it means
- **Meaning-matching carries the gain.** The word-level fixes alone (A+B+D) did not make Gemma prefer Mercy's lines. Adding the meaning match on top (C) did, by 116 to 83.
- **C scores only the pool row's context.** It asks which human exchange was about the same thing. It never scores Mercy's line against the partner, and the echo rule held at 0.
- **Limits:**
  - Gemma is the only judge.
  - Gemma saw a single turn, not the whole conversation.
  - `abdc` was never compared with `base` directly. That comparison was not preregistered, so "better than today" is an inference: P1 found no loss and P2 found a gain.
  - Whether C alone, without A+B+D, would do as well is untested.
  - Replay used the 1/10 pool. MiniLM vectors for the full pool would take about 150 MB at float16.

## Decision for Roy (recommendation, not ruling)
Make C, with A+B+D, part of v5 retrieval:
- `retrieval_v2.py` becomes `mercy_v5/retrieval.py`, with the vectors cached and pinned next to the pool.
- Before doing so, decide whether frozen MiniLM inside Mercy's runtime retrieval is acceptable. Fable reads the "frozen MiniLM is the only pretrained part" rule as allowing it.
