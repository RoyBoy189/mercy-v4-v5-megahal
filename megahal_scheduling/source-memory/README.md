# Mercy chat with source-linked memory

Open PowerShell in the extracted folder. Use the earlier trial's Python 3.12.10 environment with spaCy 3.8.18 and `en_core_web_sm` 3.8.0. The CLI accepts ordinary chat input or `--jsonl` with one `{"text":"..."}` object per line. Exit the plain-text loop with `/quit`.

```powershell
$mercyPython = 'C:\Users\roypo\Documents\Codex\2026-11-15\megahal-study-20261115-proposal-detailed-logic\work\spacy-env\Scripts\python.exe'
& $mercyPython -B -X utf8 conversation.py
& $mercyPython -B -X utf8 -m unittest discover -s .
& $mercyPython -B -X utf8 replay_sources.py --output reproduced_sources.json
```

To reproduce both columns of the comparison, pass `--baseline` with the `conversation.py` path from the extracted `MERCY_MEMORY_PASS_20261119.zip`. Each replay starts a fresh CLI process for every history. It verifies the reply, exact user-source spans, and authorized schedule write against a common response rubric. Choose a new `--output` filename for each run.

`trace.dialogue.active.evidence` records the exact question presented to the partner, its scope, and the associated source turns. `trace.memory.actions` shows question-source checks and the status of explicit reasons recalled from earlier turns. The release manifest identifies the packaged files. The copied classifier, fitted weights, and promotion decision are the earlier model's provenance.
