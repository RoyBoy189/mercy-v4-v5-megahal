# Replaying the Mercy reply-bias experiment

The bundle contains the frozen transcripts and reply menus, simulated next-turn feedback, learned coefficients, and scores for every comparison. The runner uses the same local, hash-checked all-MiniLM-L6-v2 snapshot as the earlier Mercy experiments. It runs offline and uses fixed scoring settings.

Use Python 3.12 with CPU PyTorch 2.4.1, Transformers 4.57.6, tokenizers 0.22.2, scikit-learn 1.7.2, and NumPy 2.3.2. In the current workspace the two dependency targets can be used with the existing spaCy Python. Open PowerShell in the extracted folder.

```powershell
$mercyPython = 'C:\Users\roypo\Documents\Codex\2026-11-15\megahal-study-20261115-proposal-detailed-logic\work\spacy-env\Scripts\python.exe'
$mercyWorkspace = 'C:\Users\roypo\Documents\Codex\2026-11-17\c-users-roypo-documents-codex-2026'
$env:PYTHONPATH = "$mercyWorkspace\work\megahal-ranker\training-deps;$mercyWorkspace\work\megahal-dialogue-selection\encoder-deps"
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:USE_TF = '0'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
& $mercyPython -B -X utf8 experiment.py run --output replay
```

Use a new output directory for each replay. Pass `--snapshot` to use an equivalent local model folder. `results/evaluation.json` records each reply and its score. `results/weights.json` shows the evidence and uncertainty coefficients, the preferences learned by reply type, and the development scores used to select the bias strength.
