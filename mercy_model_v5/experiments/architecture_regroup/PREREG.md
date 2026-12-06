# Mercy architecture regroup preregistration

Date: 2026-10-06

This is an exposed-evidence, zero-call architecture decision audit. It does not
train a learner, score new conversations, change production code, or authorize
live work.

## Common contract

Every credible starting path must:

- speak during normal operation rather than deliberately abstaining;
- use no runtime LLM, unrestricted generator, or factual-belief system;
- retain an append-only interaction history and a consistent Mercy self;
- prevent reactions from silently changing identity or policy;
- retain explicitly authorized conduct corrections;
- use prior interaction history later without leaking private partner content;
- keep speech supply, response choice, and learning evidence distinct; and
- avoid claiming understanding from matching or prediction alone.

## Compared paths

The frozen candidates are `COMPANION`, `DEVELOPMENTAL_AGENT`,
`CONVERSATIONAL_LEARNER`, and `RELATIONSHIP_APPRENTICE` as defined in
`DECISION_INPUTS.json`.

## Capability states

- `SUPPORTED`: a prior result supports the required capability at the stated
  mechanical or empirical level.
- `PARTIAL`: useful evidence exists, but the common contract is not yet met.
- `UNTESTED`: no decisive test exists for the proposed mechanism.
- `FAILED`: the required capability depends directly on a previously killed
  mechanism without a new teaching source.
- `UNAVAILABLE`: the capability conflicts with a frozen constraint.

`PARTIAL` and `UNTESTED` count as unresolved. `FAILED` and `UNAVAILABLE` count
as killed dependencies. A path with two or more killed dependencies is
`REPEAT_RISK` and cannot be recommended.

## Frozen ordering

Paths are ranked lexicographically by:

1. repeat-risk status;
2. killed dependency count;
3. unresolved dependency count;
4. teaching-authority rank;
5. estimated new teaching examples;
6. estimated metered partner calls for the first proof;
7. runtime-mechanism count;
8. safety-risk rank; and
9. negative product-value rank.

This is deliberately not a weighted score. Later benefits cannot compensate
for reliance on killed capabilities.

## Teaching authority

Authority is frozen as: explicit demonstration, explicit correction, reaction,
continued conversation, and long-term pattern. Reactions and continuation are
observations only. Long-term patterns may create hypotheses but cannot update
conduct without confirmation.

## Decision rules

- Recommend the highest-ranked non-`REPEAT_RISK` path.
- Report the easiest path after one named constraint relaxation separately.
- Report the best long-term destination separately from the easiest start.
- Run no discriminating preflight unless the first two credible paths have
  identical rank tuples through estimated metered calls.
- If no path is credible, return `NO_CREDIBLE_PATH_UNDER_CURRENT_CONSTRAINTS`.

Possible primary verdicts are `RELATIONSHIP_APPRENTICE_FIRST`,
`DEVELOPMENTAL_AGENT_FIRST`, `COMPANION_FIRST`,
`CONVERSATIONAL_LEARNER_FIRST`, and
`NO_CREDIBLE_PATH_UNDER_CURRENT_CONSTRAINTS`.

