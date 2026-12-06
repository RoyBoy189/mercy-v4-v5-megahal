# Mercy offline conversation trial

Open PowerShell in the extracted folder. Use Python 3.12.10 with spaCy 3.8.18 and `en_core_web_sm` 3.8.0. The shipped chat reads the qualified classifier and its weights from `results`. It accepts one turn at a time and exits on `/quit`.

```powershell
$trialPython = 'C:\Users\roypo\Documents\Codex\2026-11-15\megahal-study-20261115-proposal-detailed-logic\work\spacy-env\Scripts\python.exe'
& $trialPython -B conversation.py
```

```powershell
@'
{"text":"The briefing is set for Tuesday at 8 p.m."}
{"text":"What about Friday?"}
{"text":"Yes."}
{"text":"Where is the briefing?"}
{"text":"6 p.m."}
{"text":"No."}
{"text":"At the depot."}
'@ | & $trialPython -B conversation.py --jsonl
```

## Replay the experiment

Use a Python environment with scikit-learn 1.7.2 for fitting and CPU PyTorch 2.4.1, Transformers 4.57.6, and tokenizers 0.22.2 for ranking. The existing spaCy environment can also use the dependency targets under `work/megahal-ranker/training-deps` and `work/megahal-dialogue-selection/encoder-deps` in Roy’s study workspace. Add their absolute paths to `PYTHONPATH`, separated by `;` in PowerShell.

MiniLM uses the six hash-pinned files from the local `sentence-transformers/all-MiniLM-L6-v2` snapshot `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. The default location is the Hugging Face cache under the current user’s profile. Pass `--snapshot` to the `menus` command to use an equivalent local copy. Encoder loading uses local files throughout.

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:USE_TF = '0'
& $trialPython -B run_trial.py gold --results replay
& $trialPython -B run_trial.py fit --results replay
& $trialPython -B run_trial.py chat --results replay
& $trialPython -B run_trial.py menus --results replay
& $trialPython -B run_trial.py decide --results replay
```

Use a new output directory for each run. Every stage checks the freeze and retains its traces as JSON. `results/promotion.json` records the delivered CLI decision. `results/chat.json` contains the per-turn state and evidence for the conversation comparison. `results/menus.json` contains the shared menus, picks, scores, and token matches for B’s misses.
