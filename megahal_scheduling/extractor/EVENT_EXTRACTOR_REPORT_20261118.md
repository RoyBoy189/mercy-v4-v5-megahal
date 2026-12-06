# MegaHAL learned event extractor

November 18, 2026 · Offline experiment

The extractor produced **47/64** substantive replies, up from **41/64** for the frozen span ranker. Both produced **37** supported direct replies. Unsupported direct replies fell from **13 to 4**. The increase of six substantive replies missed the predeclared minimum increase of eight, so the experiment **did not pass the screen**.

## Results on 32 matched pairs

| Arm | Replies emitted | Supported direct | Unsupported direct | Substantive non-direct | Total passed | Both pair members passed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Frozen span ranker | 64 | 37 | 13 | 4 | 41 | 16/32 |
| Learned event extractor | 64 | 37 | 4 | 10 | 47 | 21/32 |
| Nearest-verb attachment | 64 | 37 | 4 | 10 | 47 | 21/32 |
| Learned extractor with status removed | 64 | 35 | 6 | 6 | 41 | 17/32 |
| Supplied reference records | 64 | 50 | 0 | 14 | 64 | 32/32 |

Against the span ranker, the extractor gained **11** successes and lost **5**. Its strongest gain was on the stance questions, which rose from 5/16 to 11/16. Time-swap performance fell from 13/16 to 10/16. Place swaps stayed at 15/16, and missing-detail pairs rose from 8/16 to 11/16.

The learned and nearest-verb arms produced **identical event records and replies** on all 64 cases. They used the same learned scoring and status models. The comparison gives no measured benefit from freeing a detail to attach to a verb other than its nearest governor. Removing status from the learned records reduced the score by six on its own comparison.

## Where the extractor failed

Of 124 annotated fields, **122** were present in the eligible span geometry and **88** were assigned to the correct event and slot with the exact annotated boundaries. All 116 reference triggers were offered. **114/116** had the exact expected participant slots. In one conditional event, the parser identified the wrong actor for landing the plane. In the canceled piano case, it failed to supply the pianist as the actor of playing.

**Fourteen of the 17 failed replies had an exact annotated phrase assigned to the wrong time or place slot.** The dispatcher inspected the truck *at noon* *at the terminal*. The extractor attached both spans to *inspect*, then put noon in the location slot and the terminal in the time slot. It answered “At noon.” to the place question, including in the variant with the terminal removed. In another case, it fused “after class in the library” into one time span. Independent time and place models compete by margin above their own thresholds during decoding. This experiment did not test whether a joint role score would correct the swaps.

Stance matched all **116/116** reference triggers, including **10 non-occurrence or planned mentions**, on this authored set. The model also classified the scope of the canceled piano performance correctly even though the participant and place extraction failed. The stance counts are a controlled diagnostic with only a few examples of each non-occurrence status.

## Reproduction and scope

The attachment models used up to 900 human-annotated QA-SRL cases per target role. Their fitted data included 835 exact positive time edges and 839 exact positive place edges. The seven-way stance classifier used 252 authored training utterances and 84 authored development utterances with separate wording and scenario families. It resolved 78 development cases correctly and made zero false occurred predictions on that set. The 64 dialogue cases are synthetic, with author involvement in fixture design and implementation. The event answerer received interpreted queries in the record-based arms. The span comparator read the raw question, so that comparison is descriptive. [QA-SRL Bank 2.0](https://aclanthology.org/P18-1191/)

Mercy's reader supplies exact-offset evidence units. The extractor keeps all input turns and parses the original text. It checks that each trigger, selected field, and stance-evidence sentence matches its recorded character offsets. The status trace binds the source sentence and its trigger. Participant extraction uses the existing spaCy dependency parser. The models, answerer, and scorer run without an LLM.

A complete refit reproduced the JSON weights byte for byte. The frozen 64-case scoring replay reproduced the result file byte for byte. The earlier 33-question event test also reproduced its recorded JSON byte for byte.

## Run the package

Extract the archive and run from its directory. Use the earlier Python 3.12.10 environment with spaCy 3.8.18, `en_core_web_sm` 3.8.0, and NumPy 2.3.2.

~~~powershell
$qaPython = 'C:\Users\roypo\Documents\Codex\2026-11-15\megahal-study-20261115-proposal-detailed-logic\work\spacy-env\Scripts\python.exe'
& $qaPython '.\event_extractor.py' '.\EXTRACTOR_DEMO_20261118.json'
& $qaPython '.\run_extractor_test.py' --out '.\replayed-results.json'
~~~

The Python interface accepts a list of records with `event_id`, `speaker`, and `text` plus the exported model. `extract_events` returns query-compatible event rows and a trace. `answer_records` accepts those rows and an interpreted query.

To refit, use the original QA-SRL training and development files from `qasrl-v2/orig` and a local training dependency target. The freeze manifest records source hashes and versions. [Original QA-SRL data archive](https://qasrl.org/data/qasrl-v2.tar)

~~~powershell
& $qaPython -m pip install --target '.\training-deps' --no-deps scikit-learn==1.7.2 scipy==1.16.3 threadpoolctl==3.6.0 joblib==1.5.2
$env:PYTHONPATH = (Resolve-Path -LiteralPath '.\training-deps').Path
$env:OPENBLAS_NUM_THREADS = '1'
& $qaPython '.\fit_extractor.py' --data '.\qasrl-v2\orig' --out '.\refitted-weights.json'
~~~

The archive includes the scorer, model and baseline weights, exact source fixtures, freeze manifest, protocol, and per-question traces and pair IDs.
