# Mercy offline chat with a memory pass

Open PowerShell in the extracted folder. Use the earlier trial's Python 3.12.10 environment with spaCy 3.8.18 and `en_core_web_sm` 3.8.0. The chat uses the bundled event extractor and qualified schedule reply classifier. It reads each line as one user turn and exits with `/quit`.

```powershell
$mercyPython = 'C:\Users\roypo\Documents\Codex\2026-11-15\megahal-study-20261115-proposal-detailed-logic\work\spacy-env\Scripts\python.exe'
& $mercyPython -B -X utf8 conversation.py
```

Add `--jsonl` for the existing `{"text":"..."}` input format. Each JSON reply includes a `trace.memory` field. It records the scoped schedule or fact, the pending request, and any source-backed recovery or relationship used in the reply. Source pointers identify exact portions of user turns.

```powershell
& $mercyPython -B -X utf8 -m unittest discover -s .
& $mercyPython -B -X utf8 replay_audit.py --output reproduced_audit.json
```

The replay compares the memory build against the earlier CLI and verifies the earlier replies against the original recorded audit. `results/audit_replay.json` contains the 33-turn comparison and the six targeted pairs of traces. `MEMORY_PASS_MANIFEST.json` identifies the packaged version. The earlier classifier's training manifest and promotion results are included as model provenance.
