# Retired: quote-only conversation supply

Roy requested removal after the completed pilot. No new live collection,
re-freeze, or CLI dry run is supported. The HTTP transport and live session
initialization have been disabled as well as the collection CLI.

`run.py check`, `run.py report --out runs/gemma_pilot_001`, and
`run.py verify --out runs/gemma_pilot_001` remain read-only evidence operations.

The original `PILOT_MANIFEST.json` and all raw records are unchanged. Exact
pre-retirement sources are in `frozen_source/`, with their original manifest
hashes. `RETIREMENT.json` records the explicit source replacements. Historical
source verification uses those original bytes for the three retired files,
and verifies current unchanged sources and encoder artifacts normally.

The four echo forms remain in historical parsing/provenance code to verify
what was actually displayed. They are no longer a supported conversation
supplier. The earlier source-and-evidence ZIP remains the original frozen
snapshot; this retirement is a subsequent change, not a rewrite of the study.
