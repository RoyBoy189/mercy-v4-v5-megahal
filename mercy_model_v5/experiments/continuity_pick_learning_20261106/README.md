# Mercy conversation-supply pilot

Isolated pilot of fixed ENA quote surfaces, stable external Gemma preferences, and faithful append-only records.
It does not implement a GRU, lexical learner, semantic interpreter, correction detector, or counted study.
No imports, reports, tests, or dry runs call a model service. Live calls require `run --live`.

## Commands

Use `C:\Users\roypo\miniconda3\envs\mercy311new\python.exe -B -X utf8` from this folder.

```
python -B -m pytest -q -p no:cacheprovider tests
python -B run.py prepare
python -B run.py dry-run --out work/synthetic_001
python -B run.py run --live --out runs/gemma_pilot_001
python -B run.py report --out runs/gemma_pilot_001
```

Run the same live command to resume. The manifest pins code, tests, this README, dependency versions,
the read-only MiniLM loader, and all six encoder artifacts. It refuses source drift. Keep the original
manifest/run if a repair is needed; do not overwrite frozen inputs or reset the call count to conceal attempts.

The run always stops after smoke, four eight-decision sessions, and sixteen same/reversed-order audits.
Budget: 104 planned successful calls, hard cap 150 attempts, at most three attempts per logical request.
A failed smoke stops before pilot collection. Passing screening never starts any further study.

## Provenance and feedback

Four forms are applied to each of the latest three whole partner utterances, plus `Go on.`. Exact-text
duplicates retain every source occurrence; the most recent is canonical. Source binding verifies copying,
not meaning or appropriateness. A candidate that also quotes the current utterance is not earlier-source-only.

Each menu stores the exact public prefix before feedback. Picking an alternative never changes the baseline
response actually spoken. The next partner call sees only actual speech, with no preview menu or pick.
The picker receives no private profile or model ranking. Null means no preference, not a training label.

Records are immutable individual JSON files in a verified hash chain, atomically published by one OS-locked
writer. There is no mutable checkpoint authority. Uncommitted temporary files after interruption are retained
and ignored. Started requests without a durable response count as uncertain attempts on resume.

Derived READOUT.md, READOUT.json, and TRANSCRIPTS.md can be regenerated without a model. All raw HTTP response
bytes are stored as base64 within call-result records, along with exact request bodies and available metadata.
Synthetic runs have a different run identity and actor and cannot become Gemma evidence.

## Antecedents (not an assertion of six equivalent null studies)

| Earlier work | Evidence inspected | What it establishes / does not establish |
|---|---|---|
| Process-memory replay | The saved result described in the November 5 capability audit | Busy altered choices without an advantage over shuffled history in that tested mechanism; not every possible history learner. |
| MIRROR-1, November 3 | `ena_mirror_1_20261103/README.md` | Apparatus includes a pick-trained chooser and accepted-reply mirror. The README reports no human-owner run; apparatus is not a null learning result. |
| MIRROR-1 offline, November 4 | `ena_pool_rerank_20261103/runs/llm_partner/MIRROR1_OFFLINE/MIRROR1_OFFLINE_RESULT.md` | Rescoring of 40 saved pools and 12 picks from one model partner; no observed counterfactual picks under mirror menus. Descriptive rank changes, not an independent history-versus-shuffle replication. |
| KEY-1 | `ena_key_1_20261103/README.md` | Source-key versus accepted-own-context-key apparatus and frozen design; that README is not evidence of a completed comparison. |
| PICK-FRAME-1 | `fable_research/pick_frame_20261106/RESULT_PICK_FRAME_1.md`, review corrections | T1's typing yardstick depends on the hand extractor; 9/52 covered typed cases misfire. The cleaner T2 is coarse and performs poorly. Response picks have not been validated as compositional meaning annotations. |

Learning from picks alone is not novel here. A later ordered-history learner would need to specify its
incremental difference from these mechanisms. This pilot gathers no evidence for deploying such a learner.

## Boundary

All participants are simulated. Report preferences and failures, never human utility or semantic correctness.
Raw records remain available even if the pilot is thin or fails every screen. The only next action is a
review checkpoint: a further proposal would need prospective precision/power analysis and a justified
model/data budget. Nothing in this implementation automatically trains or expands collection.
