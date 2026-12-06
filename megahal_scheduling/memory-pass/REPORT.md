# Mercy memory-pass replay

The original chat was inconsistent across the 33-turn subagent conversation. It tracked and safely resumed a Friday proposal, yet also asked for a venue it had just quoted and missed some clear requests. The memory-pass build improves several of those turns and still struggles with parts of ordinary conversation.

## Same 33 user turns

| Measure | Original | Memory pass |
| --- | ---: | ---: |
| Replies | 33 | 33 |
| Replies containing a question | 21 | 16 |
| Identical generic scheduling fallbacks | 8 | 3 |
| Targeted audit checks across the conversation and six probes | 2/11 | 10/11 |

- **Turn 8.** Mercy answered “In the depot” and cited turn 7. The earlier reply quoted the depot as part of a time span and asked whether a location had been recorded. A separate regression also recovered the depot from the raw source when the extractor still bundled it into the time span.
- **Turn 18.** Mercy captured both parts of the user's reply together. It confirmed 7 p.m. from the pending proposal and recorded the side entrance room from the new message. The replay preserved the final schedule and recap.
- **Turn 28.** When asked why the packing shift moved, Mercy recalled the user's explicit reason in turn 27 and cited the loading dock closure for an inspection.
- **Conditional cancellation probe.** “The garden tour is canceled if it rains” preserved the Saturday schedule and recorded the rain condition. A separate test checked an explicit, unconditional cancellation in a later sentence.

The pass checks the active request and scoped event before responding. For a selected event, it can inspect the exact stored source. For an explicitly supplied reason, it searches the 12 most recent prior user turns and checks the topic and date of the relevant change. Approval and the explicit venue directive can update two fields together. Each reply carries a `trace.memory` record, with exact user-source offsets when recovery is used.

## Where it still struggled

It repeated the Thursday proposal after “Thursday suits everyone, let's settle on that,” which the classifier continued to treat as a counterproposal. It still gave a generic scheduling response when asked what to tell volunteers about room access. Those examples leave questions about general phrasing and open-ended conversation. The measured changes come from replaying a conversation used to diagnose the failures. A new adaptive session could go in a different direction once Mercy gives a different answer.

All 26 unit tests passed. The 16 older context pairs held at eight passing pairs, and the two older probes held at one passing pair. The full audit replay verified exact source offsets in both versions, reproduced the recorded baseline, and reproduced the new comparisons byte for byte on a second run.
