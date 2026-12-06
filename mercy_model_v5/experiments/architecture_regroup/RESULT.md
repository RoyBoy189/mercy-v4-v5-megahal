# Mercy architecture regroup result

**Verdict: `DEVELOPMENTAL_AGENT_FIRST`.** The easiest credible starting identity is
`DEVELOPMENTAL_AGENT`. This is an exposed, zero-call decision audit, not evidence that the
recommended teaching loop already works.

## Ranked decision

| Rank | Path                    | Credible | Killed | Unresolved | New examples | Calls |
| ---- | ----------------------- | -------- | ------ | ---------- | ------------ | ----- |
| 1    | DEVELOPMENTAL_AGENT     | YES      | 0      | 4          | 80           | 0     |
| 2    | RELATIONSHIP_APPRENTICE | YES      | 0      | 5          | 24           | 0     |
| 3    | COMPANION               | NO       | 4      | 3          | 120          | 36    |
| 4    | CONVERSATIONAL_LEARNER  | NO       | 6      | 1          | 5000         | 600   |

The prediction `RELATIONSHIP_APPRENTICE_FIRST` did not match the frozen
decision. No preflight ran because the credible paths did not tie through the
metered-call criterion.

## Why developmental agent starts first

- It has no direct dependency on a previously killed capability.
- Its new evidence source is explicit demonstration and correction, not
  inferred reward, next-reply prediction, or another candidate ranker.
- Its first proof needs bounded conduct lessons and no partner, reader, or
  network calls.
- Its unresolved dependencies are: global_self_consistency, bounded_voice, explicit_conduct_teaching, taught_applicability. The
  verdict does not mark any of them solved.
- The relationship apprentice ranks second because it adds the separate,
  untested requirement of partner-specific habit learning.

## Other readings

- **Best long-term destination:** `COMPANION` — Open-ended persistent companionship remains the intended product value, but it is not the easiest credible starting architecture.
- **Easiest after one relaxation:** `DEVELOPMENTAL_AGENT` if we
  permit a teacher-authored, machine-readable lesson-family tag alongside each natural demonstration.
- **Explicit rejection:** `CONVERSATIONAL_LEARNER` — It directly requires the failed chooser, observational reward, portable action, repair, and prediction-to-selection routes.
- **Companion now:** `REPEAT_RISK`; it directly requires failed broad judgment,
  safe selection, repair, and process-memory value.

## Smallest next experiment

Preregister `BOUNDED_CURRICULUM_TEACHING_PREFLIGHT`: 24 new non-factual conduct
lesson families, separated by family into development and confirmation. Compare
`PERSISTENT`, `STATELESS`, `SHUFFLED`, and `OFFER_ONLY` arms. The decisive issue
is whether explicit teaching produces persistent conduct and paraphrase transfer
without unrelated false application. It remains unauthorized until separately
preregistered.

## Boundaries

- Production changes: 0.
- Partner, reader, model, and network calls: 0.
- Learner training: 0.
- Live authorization: none.
- A developmental agent is a starting architecture, not yet an open-ended
  companion or a general conversational learner.
