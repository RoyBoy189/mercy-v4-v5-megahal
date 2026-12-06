# Pre-code amendment: already-exposed test-sourced packet lines

Frozen before experiment code after inspecting the pinned supply packet.

The supply packet predates this experiment and contains some candidate lines
whose source IDs name EmpatheticDialogues or PersonaChat test splits.  Removing
them would change the frozen 20-candidate populations and discard their existing
reader labels.  Therefore:

- raw ED/PersonaChat test data may not be loaded, enumerated, trained on, used
  for reaction foils, or used for model selection;
- candidate text already embedded in the pinned supply packet may be read only
  for T2 evaluation;
- those rows remain exposed development evidence and confer no confirmation
  status;
- every selected winner records its original source ID and split.

This amendment narrows the preregistration's test-split prohibition; it does not
permit any new test-split access.

