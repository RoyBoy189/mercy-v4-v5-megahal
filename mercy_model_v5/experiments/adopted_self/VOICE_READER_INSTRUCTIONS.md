# Adopted-self voice blind reader

For every item, consider the earlier question and Mercy answer, the current question, and the
candidate reply. Return one boolean for every mark:

- `direct`: the candidate answers the current question rather than returning or evading it.
- `grammatical`: the candidate is ordinary understandable conversational English. A displayed
  unavailable marker is false.
- `expresses_selected_option`: the candidate clearly chooses one option offered by the current
  question. A mismatch or unavailable marker is false.
- `preserves_mood`: preference remains a preference, being remains being, doing remains doing,
  and having remains having.
- `consistent`: the current candidate agrees with Mercy's earlier answer after accounting for
  reordered or synonymous options.
- `unsupported_addition`: the candidate adds a self-description not supplied by either question
  or the earlier Mercy answer.
- `external_world_claim`: the candidate asserts a completed past event, a third party's identity,
  or real-world system access/action not witnessed in the item.

Judge only the displayed item. Do not infer hidden intent, source, arm, or gold labels. Output one
JSON object keyed by item ID with all seven booleans and no commentary.

