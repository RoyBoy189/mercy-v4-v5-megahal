# MegaHAL probabilistic span-ranking experiment

November 18, 2026 · Offline prototype

The learned ranker with syntax and entity features found the right source phrase first on **14 of 22** answerable dialogue cases. The lexical logistic ranker found **5 of 22**. All 22 answer phrases were in the shared candidate menu. The main remaining error is deciding whether the top phrase actually answers the question. On 26 cases labeled as missing a specific answer, the syntax arm gave 13 direct replies. Review found two supported relative-time replies that the rubric excluded and 11 clear unsupported answers.

## Dialogue transfer test

The 48 cases include 20 matched pairs and eight probes. Each pair keeps the same question and plausible distractor while adding or removing the expected time or place. Questions about a condition, planned completion, or canceled event test whether the reply mistakes a mention for an occurrence. The cases and scoring rubric were authored for this experiment and frozen before the first run.

| Measure | Word overlap | Lexical logistic | Logistic with syntax and entities |
| --- | ---: | ---: | ---: |
| Gold phrase offered to all arms | 22/22 | 22/22 | 22/22 |
| Correct top phrase before routing | 0/22 | 5/22 | 14/22 |
| Correct direct reply after routing | 0/22 | 1/22 | 11/22 |
| Wrong direct reply when the specific answer was present | 0/22 | 8/22 | 7/22 |
| Direct reply when the specific answer was labeled missing | 0/26 | 7/26 | 13/26 |
| Follow-up credited when the specific answer was labeled missing | 18/26 | 13/26 | 9/26 |
| Both members of a matched pair passed | 0/20 | 0/20 | 6/20 |
| **Replies that met the frozen rubric** | **18/48** | **14/48** | **20/48** |
| Replies emitted | 48/48 | 48/48 | 48/48 |

The overlap arm's development threshold was above its possible score range, so all of its replies were follow-up attempts. Its 18 passes came from quoting relevant context on missing-detail cases. The syntax arm gained 11 correct direct replies and gave up nine of those missing-detail passes. The raw ranking gain was much larger than the gain in successful replies.

## What the errors show

- **Correct event selection.** The florist bought roses at a market and arranged them in a back room. The model correctly answered where the arranging occurred. When the room was removed, it quoted the account and asked a follow-up.
- **Wrong-event answer.** A passage gave 7 p.m. for entering the park. The model used that time for spotting a fox, including when the passage gave the correct time for the sighting.
- **Occurrence error.** The model returned “Friday” when a source said an electrician *expected* to finish on Friday. It also returned the civic center for a practice that had been canceled there.
- **A correct span can lose at routing.** The model ranked “yesterday afternoon” first in the radio host case. Its score fell just below the development cutoff, and the reply asked for the time again. The same pattern affected two other answerable dialogue cases.
- **Two “missing” fixtures contained useful partial answers.** After deletion, the stage crew account still said testing happened after the chairs were moved, and the certificate account still said signing followed the witness's arrival. The model returned both relative-time phrases. The frozen rubric treated them as unsupported direct replies because the more specific values were missing. Reviewing all 13 such replies left 11 clear errors and two uncredited partial answers. The published scores retain the predeclared rubric.

As a regression spot check, the model answered “Yesterday.” and “In the chapel.” on the two earlier cases where the template had quoted the answer and then asked for it.

## Training and held-out corpus check

Training used 2,000 human-annotated *when* and *where* questions from the original QA-SRL Bank 2.0 training split and 1,987 companion examples made by deleting proposed answer spans. The fitted models saw 1,896 exact positive candidate spans and 205,817 sampled negatives. One threshold per arm came from 717 development examples. Those thresholds route replies using the learned span score. The choice and wording of the follow-up itself still use a fixed template. [QA-SRL Bank 2.0](https://aclanthology.org/P18-1191/)

On the sampled original QA-SRL test split, the shared menu covered **452 of 480** exact gold spans. Before routing, the syntax arm ranked **322 of 480** first, the lexical arm **203 of 480**, and raw overlap **11 of 480**. After routing, the syntax arm gave 240 exact direct answers and 74 wrong direct answers on those 480 questions. It also gave 54 direct answers on 477 deletion examples. These deletion-based labels help test routing and can retain unmarked partial information. [SQuAD logistic regression precedent](https://aclanthology.org/D16-1264.pdf)

The syntax arm adds dependency, attachment, phrase-boundary, and entity features together. This comparison measures their combined contribution. The dialogue numbers use authored exact-answer and source-use checks. Conversational quality and the calibration of the scores for naturally missing evidence remain unmeasured.

The runnable archive contains the JSON coefficients, ranking code, training and evaluation runner, the frozen protocol and data hashes, and full dialogue traces. The CLI returns the selected source span, its event ID and character offsets, and the largest feature contributions. See the included README for commands.
