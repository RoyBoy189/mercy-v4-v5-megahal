# RETRIEVAL-V2 preregistration (Fable, 2026-11-09)

**Go.** Roy asked "How can you improve retrieval". Fable answered with fixes A–E and the test below. Roy replied "Ok let's try that". Fable's reading of that go: build A+B+D, then C as a separate arm, replay with zero calls, then run Gemma pairwise picks. E (leaving out pool rows) is not part of it.

## Arms
The arms are defined in `retrieval_v2.py`.

| Arm | Retrieval |
|---|---|
| `base` | v5 retrieval as it runs today |
| `abd` | sentence queries (A), two-way match (B), 200 lines to the chooser (D) |
| `abdc` | `abd` plus frozen MiniLM matching over pool contexts (C) |

- **Fixed across arms:** the v5 runtime, its default chooser, the echo rule, the 1/10 pinned pool, and the same 40 bed sessions with 340 partner turns.
- **Partner turns:** fixed. They are replayed, not generated.

## Pick test (Gemma: `gemma4:31b-cloud`, local ollama)
- **Comparisons:** P1 `abd` vs `base`; P2 `abdc` vs `abd`. Each comparison uses only the turns where the two lines differ.
- **What Gemma sees:** the partner's current turn and the two lines, in an order set by `sha256(comparison|card_id)`.
  - Earlier turns are not shown, because the bed's earlier partner turns answered Mercy lines that were never said in this replay.
- **Prompt and parsing:** the CHAT-PICK-1 picker prompt with k = 2 and its strict `{"pick"}` parser. The design has no "none" option. A pick that fails to parse twice counts as missing and is excluded.
- **Position audit:** cards with `sha256(comparison|card_id) % 8 == 0` are asked again in reversed order. Agreement is reported as a receipt only.
- **Call cap:** 900 calls in total. Reaching the cap means STATUS PARTIAL and no verdict.

## Primary rule (per comparison, over answered cards)
- **NEW_BETTER:** W_new > W_old and the exact two-sided sign test gives p < 0.05.
- **OLD_BETTER:** W_old > W_new and p < 0.05.
- **NO_DIFFERENCE:** any other result.
- **Required receipt:** the echo count is 0 in every arm. If it is not, the run is VOID, because that would be a bug.

## Receipts (not verdicts)
- Lines that differ.
- Distinct lines.
- Ten side-by-side samples.

## Predictions (frozen before the replay)
| | NEW_BETTER | NO_DIFFERENCE | OLD_BETTER |
|---|---:|---:|---:|
| P1 (`abd` vs `base`) | 0.45 | 0.45 | 0.10 |
| P2 (`abdc` vs `abd`) | 0.50 | 0.42 | 0.08 |

- `abd` differs from `base` on at least 60% of the 340 turns.
- Echo is 0 in every arm.
