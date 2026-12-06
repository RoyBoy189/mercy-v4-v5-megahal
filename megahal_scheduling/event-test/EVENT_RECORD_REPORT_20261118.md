# MegaHAL event-record test

November 18, 2026 · Offline diagnostic

The event query module passed **31 of 33** questions when supplied with hand-specified event records and interpreted queries. The same module passed **23 of 33** when every report was treated as an assertion that the event occurred. The earlier span ranker passed **9 of 33** from raw text. Its score is a reference for the existing pipeline. The record arms receive event and query annotations that the ranker has to infer from text.

## Results

| Scenario | Questions | Full event records | Status removed | Prior span ranker |
| --- | ---: | ---: | ---: | ---: |
| Attaching details to the right event | 4 | 4 | 4 | 3 |
| Identifying the right occurrence | 5 | 5 | 5 | 1 |
| Relative time and its anchor | 5 | 5 | 5 | 1 |
| Plans, possibilities, conditions, and cancellation | 8 | 8 | 1 | 0 |
| Conflicting reports and corrections | 5 | 5 | 4 | 1 |
| Useful replies from partial details | 3 | 3 | 3 | 2 |
| Time calculation probe and its control | 2 | 1 | 1 | 1 |
| No relevant event | 1 | 0 | 0 | 0 |
| **Total** | **33** | **31** | **23** | **9** |

All three arms emitted 33 replies. The full-record arm passed 21 direct answers and 10 substantive replies that qualified, disambiguated, asked a focused question, or presented opposing accounts. It made no direct reply that failed the answer-and-source rubric. The status-removed arm passed 18 direct answers and five substantive replies of the other kinds. Five of its direct replies failed the rubric, including treating the planned venue of a canceled tour as where it took place. The raw ranker passed seven direct answers and two other replies. Fifteen raw direct replies missed the rubric on content, provenance, or both.

## What the records let the reply do

- **Resolve relative time across utterances.** The registrar “sealed the envelope after that” following a report that the messenger arrived at sunset. The query returned “After the messenger arrived.” and cited both utterances. The exact sealing time is still unspecified.
- **Keep an expectation attached to the time.** When asked when a tailor finished, the record output was “You said, ‘The tailor expected to finish the fitting by Saturday.’ Did it happen?” With the event status removed, the module answered “By Saturday.”
- **Preserve conflicting reports.** Oona reported that an alarm sounded at dawn and Samir reported that it did not sound. The module stated the disagreement and presented both accounts with attribution.
- **Apply corrections to the field they change.** A reading originally reported as Tuesday in the auditorium was corrected to Wednesday. The date answer cited the correction. The location answer still cited the original report.

## Two misses

The briefing was said to end at 11 a.m. and to last thirty minutes. The record contains both values. The query module matches an event and retrieves its stored details, so it failed the question whose answer required computing the 10:30 a.m. start.

The translator question had no relevant event in memory. The module emitted a generic clarification and received no credit. This case still fails the substantive-response requirement.

## What the test establishes

The records preserve event identity, participant roles, relative time, speaker commitment, and correction scope in forms the query module can use. The status-removed comparison isolates the effect of commitment annotations within this implementation. The test uses 19 synthetic dialogues with records, structured query selectors, and a predeclared rubric authored for the experiment. Both record-based arms receive the interpreted question and have to match a predicate and participants or distinguish named occurrences. They receive no target event ID. The results measure querying supplied records. Extraction from raw dialogue, recovery from record errors, and natural conversational quality remain open.

The representation borrows event and temporal links and keeps source attribution with event status. The test code uses ordinary Python and the raw comparator uses the prior frozen spaCy pipeline and linear weights. Runtime inference and scoring use no LLM. [Uniform Meaning Representation](https://umr4nlp.github.io/web/UMRSchemaPages/Document-Level-Graph.html) · [CAEVO temporal event ordering](https://aclanthology.org/Q14-1022/)

## Run the test

Extract the archive and run PowerShell from the extracted directory.

~~~powershell
$qaPython = 'C:\Users\roypo\Documents\Codex\2026-11-15\megahal-study-20261115-proposal-detailed-logic\work\spacy-env\Scripts\python.exe'
& $qaPython '.\event_query.py' --scenario 'sealed-envelope' --question 1
& $qaPython '.\run_event_test.py' --out '.\replayed-results.json'
~~~

The record-only demo uses Python's standard library. The three-arm replay requires the earlier Python 3.12.10 environment with spaCy 3.8.18 and the English model 3.8.0. The scorer checks the frozen hashes and writes to a new path. The archive includes the source, reference annotations, protocol, frozen baseline, and per-question responses and scores.
