# Mercy extended conversation audit

Mercy handled the schedule changes it recognized, including suspending and resuming a proposal. It repeatedly asked broad questions when a message used ordinary conversational phrasing or contained more than one move. It also made an unconditional cancellation from a conditional statement in a separate probe. These failures came from different parts of the chat.

## What ran

One subagent held an adaptive 33-turn conversation with the released offline CLI. It chose each new message after seeing Mercy's actual reply. The audit also ran six smaller, independent probes through the same JSONL entry point. The package and model hashes matched the delivery manifest. The chat loaded its context-aware reply-move classifier at threshold 0.60 and used fixed reply order. The MiniLM rankers, dynamic response bias, and value-of-information policy from subsequent experiments were separate from this runtime.

## How Mercy picks

1. The chat routes the text using patterns for schedule questions, proposals, corrections, missing fields, and cancellations. A message that misses those patterns may enter the learned event extractor or receive a fixed fallback.
2. A short reply eligible to answer a live schedule question can reach the context classifier. The score estimates a reply move such as acceptance, rejection, counterproposal, or supplying a detail. Separate checks determine whether the move can make the proposed edit.
3. The selected route constructs the wording and evidence. This build uses the first available wording. Confidence in a reply move and confidence in the event extractor's status prediction are separate scores. Most live turns in this session showed neither a learned reply-move score nor evidence of a ranking comparison.

## What the subagent saw

**21 of 33** replies contained a question. **Eight** repeated “Are you asking about the time, the place, or a change to the plan?” Only **five** turns emitted reply-move scores. Each was above 0.60. This session produced no low-confidence reply-move result.

| Turn | Observation | What the trace or branch shows |
| --- | --- | --- |
| 7–9 | Mercy quoted “in the depot” and then asked whether a place had been recorded. | The extractor put `at 6 p.m. in the depot` in one time span. The location field stayed empty. The answer builder quoted the time span and asked for the missing field. |
| 11–12 | Mercy returned to the Friday proposal and applied it after “Yeah, please.” | The request resumed explicitly and the acceptance score was 0.927. |
| 16–20 | Mercy appropriately confirmed a suggested time while the venue was still open. It then repeated the confirmation and later asked again for the venue the user had supplied in the same turn as the approval. | Turn 18 scored `accept` at 0.641. The separate text check could not consume the compound reply. The second sentence about the room also went unhandled. |
| 26–28 | Mercy gave the broad fallback to “Why did we move it?” and again after being told the loading dock was closed for an inspection. | The question did not match a supported cause or explanation path. The fallback was a routing result. |
| 32–33 | Mercy recalled the briefing on Friday at 7 p.m. and recapped its venue after another event was canceled. | The per-event schedule fields and cancellation scope worked. |

Two statements phrased as plans also reached the general event extractor. It labeled the relevant spans at turns 2 and 7 as `occurred` with scores of 0.511 and 0.462. The renderer acknowledged them as recorded events. That is evidence of overly definite behavior in the fallback route. This session is too small to assess probability calibration.

## Targeted probes

- **Guard rejects a correctly interpreted approval.** In the staff-briefing probe, “Yes, that works for me” scored **0.986** as acceptance. The exact-phrase requirement blocked the update and repeated the question. A plain “Yes” scored **0.871** and made the change.
- **A confident label can be wrong.** “Thursday suits everyone, let's settle on that” scored **0.979** as a counterproposal even though Thursday was already the proposed day. Mercy asked for the same confirmation again.
- **A missing field can be a parser problem.** “South Atrium” never reached the classifier. “In the South Atrium” reached it, scored **0.983** as supplying the venue, and was stored.
- **A rule can commit with no classifier pass.** “The garden tour is canceled if it rains” immediately marked the tour canceled. The next schedule answer confirmed that state. The cancellation pattern matched the phrase `is canceled` and discarded the rain condition.
- **An available explanation can still be out of reach.** After hearing the correct explanation for mirror fog, Mercy answered both direct why-questions with the broad scheduling fallback.
- **Some confirmations earn their place.** After a topic switch, a bare “Yes” left the suspended proposal untouched. Explicitly returning to it and answering a fresh confirmation moved the intended meeting.

The evidence points to a specific order of fixes. Handle compound replies and preserve conditional statements in routing first. Consume details already present in the turn before asking again. Then test reply-choice confidence on cases the router actually sends to the model. The broad scheduling fallback, missing cause path, and conditional-cancellation error arise outside the reply confidence check.

The bundle includes the raw continuous transcript, the subagent's independent readout, and the six probe traces. A fresh CLI process replayed all 33 user messages and reproduced every full reply and trace exactly. With the released Mercy trial extracted, run `audit_probes.py --runtime <path-to-conversation.py> --output <new-path>` using the original spaCy environment. The script verifies the runtime hash before running the probes.
