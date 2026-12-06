# Replaying Mercy's value-of-information test

The bundle includes the prior study's frozen menus and picks, the model and decision code, tests, and the first-pass coefficients and traces. The runner checks the archived fixtures against their original hashes and loads the same local, pinned MiniLM snapshot offline.

Use Python 3.12, CPU PyTorch 2.4.1, Transformers 4.57.6, tokenizers 0.22.2, scikit-learn 1.7.2, and NumPy 2.3.2. In the current study workspace, the existing spaCy Python and the two dependency targets work together. Open PowerShell in the extracted folder.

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

Choose a new output directory for each replay. Pass `--snapshot` to use a hash-identical local MiniLM folder. `results/evaluation.json` contains the sweep and each policy's first pick, expected value of asking, simulated feedback, and final reply. `results/weights.json` records the learned coefficients and development-only calibrations and thresholds. `PROTOCOL.md` documents the comparison and simulated outcome assumptions.

Run `diagnose.py` with the same Python to reproduce the hindsight substitutions from the packaged first-pass traces. The diagnostic reads the archived test outcomes and leaves the fitted models and policy unchanged.
