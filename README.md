# Mercy v4, Mercy v5, and MegaHAL research

This private repository collects the local Mercy v4 and v5 source snapshots and the related MegaHAL research projects. The original directory layout preserves the relationships used by their experiment code and manifests.

| Project | Contents |
| --- | --- |
| [Mercy v4](mercy_model_v4/README.md) | Belief revision, inference, learning, persistence, examples, and experiment source |
| [Mercy v5](mercy_model_v5/README.md) | Witnessed-response runtime, event logs, process memory, retrieval, and repetition policy |
| [MegaHAL port](megahal_study_20261115/REPORT_LAYERS_0_3.md) | Count-based port, fixtures, reference arithmetic, results, and errata |
| [MegaHAL Part A](megahal_parta_core_20261119/BUILD_SPEC.md) | Attribution instrument, source, frozen fixtures, oracles, and tests |
| [MegaHAL diffusion](megahal_diffusion_20261126/README.md) | Continuous diffusion toy, notebook, and experiment results |
| [MegaHAL scheduling](megahal_scheduling/MEGAHAL_REVIEW_RECONCILIATION_20261119.md) | Historical scheduling, context selection, learned extraction, response, and source-memory prototypes |

## Provenance and local assets

[SNAPSHOT.json](SNAPSHOT.json) records the base Mercy commits and the SHA-256 hash of every imported file. The v4 and v5 source snapshots include local changes in the imported files. Original repository histories stay with their source repositories.

The snapshots include source, tests, selected authored or frozen fixtures, model coefficients used by the scheduling prototypes, and selected research reports. Local session histories, the retired continuity pilot's raw journal, bulky training corpora, and local embedding arrays stay in the original workspace. Some historical commands still need those local inputs.

Mercy v5 can run with an explicit JSONL response pool and its SHA-256. To reproduce the pinned default, restore the pool to `mercy_model_v4/experiments/ctp/pool/pool.jsonl` and consult `mercy_model_v5/src/mercy_v5/pool_pin.py` for the optional vector and pair-fit files. Pass `--no-dense` and `--no-pair-fit` to use the pinned pool without those two optional files.

## Quick checks

Run each command from the named project directory with Python 3.11 and pytest available.

| Directory | Check |
| --- | --- |
| `mercy_model_v4` | `python -m pytest -q tests/test_truth.py tests/test_inference.py tests/test_persistence.py tests/test_stream.py` |
| `mercy_model_v5` | `python -m pytest -q tests/test_events.py tests/test_no_echo.py tests/test_no_repetition.py tests/test_no_facts_runtime.py tests/test_cli.py -k 'not retired_pilot_read_only_verification'` |
| `megahal_study_20261115` | `python -m pytest -q tests/test_layers_0_3.py` |
| `megahal_parta_core_20261119` | `python -m pytest -q tests/test_vendor.py tests/test_corpus.py` |
| `megahal_scheduling/source-memory` | `python -m pytest -q test_source_memory.py` |
