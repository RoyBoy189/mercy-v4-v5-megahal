# MegaHAL offline conversation prototype

This command-line prototype keeps the conversation in memory for the life of one process. Send a turn in ordinary text. The dialogue layer keeps scheduling details, scopes explicit corrections to the current or named event, and handles short time and place follow-ups. It also records simple offers such as “I’ll bring coffee” for the current event. Other event statements go through the learned extractor and the existing event answerer.

## Run

Extract the ZIP and open PowerShell in the extracted directory. The earlier MegaHAL study environment has Python 3.12.10, spaCy 3.8.18, `en_core_web_sm` 3.8.0, and NumPy 2.3.2.

~~~powershell
$qaPython = 'C:\Users\roypo\Documents\Codex\2026-11-15\megahal-study-20261115-proposal-detailed-logic\work\spacy-env\Scripts\python.exe'
& $qaPython '.\conversation.py'
~~~

Enter one turn per line and use `/quit` to exit. For automation, pass `--jsonl` and send one JSON object with a `text` field per line. Each reply contains the response text and kind, source turn IDs, and a trace with the active topic and any updated slots. Extracted event traces include source offsets and the existing model's selected spans. Start a new process for a fresh conversation.

~~~powershell
& $qaPython -m unittest -v
~~~

The project includes the fitted event extractor, a deterministic conversation layer, seven regression tests, and subagent transcripts. The subagent was outside the runtime and sent text through the same JSONL interface. Both exploratory sessions can be replayed using their corresponding archived builds under the trial directory. The report records which turns worked and what changed afterward.
