# MegaHAL same-message test

November 18, 2026

The delivered offline chat received **16 identical-message pairs** after different raw-text histories. **7 of 16 pairs passed on both sides.** Five passed on one side and four passed on neither. The chat used history to select a topic or a known version of an event. It struggled when the history changed what action a message was taking.

## Frozen first pass

| Context being tested | Both sides passed | Individual scenarios passed |
| --- | ---: | ---: |
| Topic focus and scoped edits | 3/4 | 6/8 |
| Answers, proposals, and pending decisions | 0/4 | 2/8 |
| Scheduled, reported, and canceled events | 2/4 | 5/8 |
| Corrections, repair, and recalling revised details | 2/4 | 6/8 |
| **Total** | **7/16** | **19/32** |

All 32 target turns received replies. Thirteen pairs produced different response text. The pass criteria also required a suitable conversational move, case-specific content, source turns, and the right effect on memory.

Four scenarios failed setup checks because the openings for an orientation and a lecture did not create the intended schedule entries. In one of those scenarios the target reply itself still met its rubric. The target-only score was 20/32, and 19/28 cases with valid setups met the target criteria. Both counts are included so the effects of opening coverage stay visible.

## What the history changed

**Focus worked.** Both conversations had the pottery class at the annex and the planning meetup in Room 4. One asked about the class, the other about the meetup. The identical “Where again?” returned “At the annex.” and “In Room 4.” respectively, each citing the correct source turn. In another pair, “Actually, Friday.” changed the briefing or the demo depending on which event had just been discussed. The rest of each schedule survived the edit.

**An ambiguous correction could still commit to the wrong event.** After the partner mentioned both rehearsals as needing a venue review, “Actually, in the blue room.” overwrote the evening rehearsal’s venue even though the partner had selected neither rehearsal. The frozen first pass recorded one out-of-scope memory change.

**The bot could carry uncertainty and still miss a question about it.** It correctly referred to the fair’s expected opening as tentative and gave the stated time after a completion report. “Is that definite?” then produced the same generic clarification in both histories.

## Separate follow-up probes

These probes were designed after seeing the first pass. The bot and first-pass results were held fixed.

- **“6 p.m.” after two different questions.** With a supported workshop opening, the bot correctly filled a missing start time when it had asked for one. When it had asked for a venue while an 8 p.m. start was already recorded, it silently changed that start to 6 p.m. The venue stayed empty. Both histories passed setup.
- **“Yes.” with the same stored facts.** Both histories had the briefing on Tuesday at the depot. In one the bot had asked, “Are you proposing Friday?” In the other it had asked, “What start time should I record for staff briefing?” The next “Yes.” produced the same generic reply both times and resolved neither interaction. This contrast holds the stored schedule and target text fixed. The conversational question is what differs.

One of the four probe scenarios passed. These probes are separate diagnosis and do not enter the 7/16 first-pass score.

## Interpretation

The chat already has usable topic focus. The clearest gap is keeping track of what its own previous question was asking the partner to do, including the difference between supplying a value and confirming a proposed change. The probes show how that gap can yield fluent replies while leaving a decision unresolved or changing an unrelated field.

The test uses short authored scenarios and an explicit rubric for each reply and memory effect. It measures the current prototype under these conditions. It supports conclusions about observable dialogue behavior.

## Reproduce

Extract the archive and run from its directory in the earlier MegaHAL Python 3.12.10 environment.

~~~powershell
$qaPython = 'C:\Users\roypo\Documents\Codex\2026-11-15\megahal-study-20261115-proposal-detailed-logic\work\spacy-env\Scripts\python.exe'
& $qaPython -B '.\run_context_test.py' --out '.\replayed-context.json'
& $qaPython -B '.\run_context_probes.py' --out '.\replayed-probes.json'
~~~

The package includes the fixtures, frozen runtime, evaluators, result files, and full reply and state traces. The evaluation and chatbot run without an LLM.
