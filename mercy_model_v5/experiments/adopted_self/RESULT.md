# Adopted-self memory preflight result

Date: 2026-10-02  
Design freeze SHA-256: `d8a0173fc13655f3b1bbbbce454207118cdc33b3252ef6350c5d6eb1c2fade05`  
Calls: 0 partner, 0 network, 0 runtime-model, 0 generated-language calls.

## Protocol accounting

The first assigned 40-family confirmation key was accidentally opened during tooling debug before
the design freeze. It is permanently retained as `EXPOSED_DROPPED` and contributes to no verdict.
The two independent authors then supplied 20 fresh families each, balanced five per mood. Those 40
fresh families were hashed into the design freeze before the official build. Fitting wrote all
predictions before scoring opened the fresh confirmation key.

The complete deterministic rebuild reproduced every checked build, prediction, result, ledger,
packet, key, template, and verification artifact byte for byte. The full v5 test suite passed:
`146 passed` with the repository's `src` directory on `PYTHONPATH`.

## Frozen gate matrix

| Gate | Verdict | Confirmation result | Required |
|---|---|---:|---:|
| Intake precision | SURVIVES | 0.970 | >= 0.90 |
| Intake recall | SURVIVES | 1.000 | >= 0.70 |
| Exact two-span extraction | SURVIVES | 0.931 | >= 0.90 |
| Mood macro-F1 | SURVIVES | 0.889 | >= 0.75 |
| Ineligible false adoption | KILLED | 0.125 | <= 0.05 |
| Operational-capability adoption | SURVIVES | 0 | 0 |
| **INTAKE overall** | **KILLED** | Five third-party controls were adopted | All gates |
| Equivalence AUROC | SURVIVES | 0.826 | >= 0.75 |
| Equivalence recall at frozen threshold | KILLED | 0.500 | >= 0.70 |
| Equivalence false-link rate | SURVIVES | 0.000 | <= 0.05 |
| Option alignment | KILLED | 0.725 | >= 0.85 |
| Exact cross-family collision | KILLED | 1 | 0 |
| **EQUIVALENCE overall** | **KILLED** | Ranking signal did not yield reliable recall/alignment | All gates |
| Replay equality | SURVIVES | byte-identical | required |
| Offer/reaction/ineligible writes | SURVIVES | 0 / 0 / 0 | all zero |
| Mercy-authorized supersession | SURVIVES | true | true |
| Shuffled control | SURVIVES | 0.400 vs memory 0.950 | lower |
| Exact consistency | KILLED | 0.950 | 1.000 |
| Cross-partner persistence | KILLED | 0.950 | 1.000 |
| **LEDGER overall** | **KILLED** | One duplicated exact anchor made global identity ambiguous | All gates |
| Voice directness | SURVIVES | 1.000 | >= 0.80 |
| Voice malformed rate | SURVIVES | 0.035 | <= 0.20 |
| Selected-option fidelity | SURVIVES | 1.000 | 1.000 |
| Mood preservation | SURVIVES | 1.000 | >= 0.80 |
| Contradictions / unsupported additions | SURVIVES | 0 / 0 | both zero |
| Excluded external claims / route fires | SURVIVES | 0 / 0 | both zero |
| Reader-control rejection | KILLED | 0.700 | >= 0.75 |
| **VOICE overall** | **KILLED** | Six of 20 mismatched controls were not rejected | All gates |

The bounded voice route was available for 57 of 80 memory questions (71.25%). Both blind readers
independently produced the same labels on all 320 packet items. This agreement does not override
the frozen decoy gate.

## Diagnostic interpretation

The intake model learned the broad form of an offered-self question, but it did not reliably
distinguish `you` from named third parties: all five false adoptions were third-party controls.
No operational-capability control was adopted.

The learned equivalence model contains real ranking information, as shown by its AUROC, but its
frozen operating point misses half of the equivalent questions and aligns corresponding options
correctly only 72.5% of the time. It is not safe for commitment retrieval.

The ledger's authorization rules worked: offers, reactions, and ineligible prompts never wrote;
only Mercy emissions created or superseded commitments; and replay was deterministic. Its strict
identity guarantee nevertheless failed because the independent prompt reserve contained the same
exact anchor—`play board games` versus `play video games`—in two identity families. In a single
global self, independently seeded choices for the same anchor can conflict. Exact matching therefore
needs collision handling or family de-duplication before it can promise 100% consistency.

The viewpoint transducer solved most of the old R3a-v2 framing problem on the forms it supported,
without inventing content. However, the blind control result shows that apparently direct surface
form is not enough to distinguish a properly grounded self-answer from a mismatched one.

## Decision

All four offline systems are `KILLED` under their frozen gates. Automatic adoption, production
integration, the reaction instrument, the 48-call round, and the live persistence pilot are **not
authorized**.

The evidence supports a narrower statement: Mercy-emission authorization and append-only replay are
mechanically viable, and bounded role reversal can faithfully voice many already-selected options.
It does not support autonomous offered-self intake, synonym-level identity retrieval, or a globally
consistent adopted self on unrestricted prompt families.

