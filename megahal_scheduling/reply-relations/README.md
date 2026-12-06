# Running the Mercy reply relation experiment

The bundle includes the frozen training and test conversations, the learned logistic weights, and a trace for every scored candidate and target turn. The encoder uses the same local all-MiniLM-L6-v2 snapshot as the earlier Mercy trial. It checks the six model and tokenizer hashes and loads them without network access.

Replay with Python 3.12, CPU PyTorch 2.4.1, Transformers 4.57.6, tokenizers 0.22.2, scikit-learn 1.7.2, and NumPy 2.3.2. In the current workspace, point `PYTHONPATH` to the existing `work/megahal-ranker/training-deps` and `work/megahal-dialogue-selection/encoder-deps` dependency targets. Open PowerShell in the extracted folder.

```powershell
$mercyPython = 'C:\Users\roypo\Documents\Codex\2026-11-15\megahal-study-20261115-proposal-detailed-logic\work\spacy-env\Scripts\python.exe'
$mercyWorkspace = 'C:\Users\roypo\Documents\Codex\2026-11-17\c-users-roypo-documents-codex-2026'
$env:PYTHONPATH = "$mercyWorkspace\work\megahal-ranker\training-deps;$mercyWorkspace\work\megahal-dialogue-selection\encoder-deps"
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:USE_TF = '0'
& $mercyPython -B -X utf8 experiment.py run --output replay
```

Use a new output directory for a second run. Pass `--snapshot` to point to a hash-identical local copy of the pinned MiniLM snapshot if needed. Training and scoring verify the freeze before starting. `results/evaluation.json` includes all picks and the family breakdown. `results/weights.json` contains only the fitted logistic coefficients and biases. `PROTOCOL.md` describes what was fixed before fitting.
