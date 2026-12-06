# Run the MegaHAL span ranker

The archive is a standalone offline experiment. The default ranker accepts English questions beginning with *when* or *where* and a list of conversation records. Its reply identifies the source event when it uses a span or quotes prior context. The trace gives source character offsets, the top candidate's score, and the largest signed contributions to that score. Weights are plain JSON.

## Try the fitted model

Extract the archive and run PowerShell from the extracted directory. The earlier MegaHAL study already has the required parser installed.

~~~powershell
$qaPython = 'C:\Users\roypo\Documents\Codex\2026-11-15\megahal-study-20261115-proposal-detailed-logic\work\spacy-env\Scripts\python.exe'
& $qaPython '.\span_ranker.py' --fact 'PARTNER=The choir rehearsed in the chapel after meeting in the library.' --question 'Where did the choir rehearse?'
~~~

Select an arm with `--arm syntax`, `--arm lexical`, or `--arm overlap`. Repeat `--fact` for each conversation record, using `PARTNER=` or `SELF=`. The Python entry point is `respond(events, question, model, parser=None)`. Pass the selected arm's object from the bundled weights JSON. Events need `event_id`, `speaker`, and `text`.

## Refit and reproduce

Use Python 3.12.10, NumPy 2.3.2, spaCy 3.8.18, `en_core_web_sm` 3.8.0, scikit-learn 1.7.2, and SciPy 1.16.3. Install the training dependencies in an isolated environment or local target directory. Download the original `qasrl-v2.tar` archive and extract `qasrl-v2/orig`, which contains the three gzipped partitions. The source hashes and tested versions are in the included freeze manifest. [Original QA-SRL Bank download](https://qasrl.org/data/qasrl-v2.tar)

~~~powershell
& $qaPython -m pip install --target '.\training-deps' --no-deps scikit-learn==1.7.2 scipy==1.16.3 threadpoolctl==3.6.0 joblib==1.5.2
$env:PYTHONPATH = (Resolve-Path -LiteralPath '.\training-deps').Path
& $qaPython '.\run_span_experiment.py' --data '.\qasrl-v2\orig' --out '.\reproduced'
~~~

The scorer verifies the manifest and writes a new results file and model weights. Results include all source-span and reply traces for the authored dialogues, aggregate scores, and per-case checks for the held-out QA-SRL subset. Corpus case IDs are hashed. See the protocol for the sampling and scoring definitions.
