# Mercy v4 architecture study guide

This is the execution companion to `LEARNING_CURRICULUM.md`. It turns that
dependency-ordered curriculum into ten 60–90 minute sessions. The curriculum
owns the detailed prompts and citations; this guide owns pacing, concrete
outputs, and the final checks.

Use `ARCHITECTURE_STUDY_NOTEBOOK.md` for predictions and observations. Do not
read a session's **Check** section until after running its exercise. Code and
focused tests are authoritative when a dated document disagrees with them.

All commands below run from `mercy_model_v4/`.

## Before Day 1

1. Record `git status --short`. Do not clean or reset the worktree.
2. Establish the baseline:

   ```powershell
   py -3 -m pytest -q
   ```

3. Record the pass count and warnings in the notebook.
4. For every session use this loop: read, predict, run, reconcile, state the
   invariant, and name one failure case.

## Week 1 — core decision mechanics

### Day 1 — one turn and the persistence boundary

**Read (20 minutes):** `docs/START_HERE.md`, `STUDY_NOTES.md` §§1–3,
`run.py`, and only the dispatch shape of `Agent.handle` in `agent.py`.

**Predict (10 minutes):** What store mutations result from praise, an
unparseable utterance, a correction, and a repudiation? Which session fields
survive restart?

**Run (20 minutes):**

```powershell
py -3 examples/stream_demo.py
py -3 examples/restart_demo.py
```

Optionally reproduce the README transcript without leaving state in the repo:

```powershell
py -3 run.py --state "$env:TEMP\mercy-v4-study.json" --no-traces
```

**Deliverable:** reproduce and annotate this flow:

```mermaid
flowchart LR
    U[utterance] --> P[perception: pure parse or abstain]
    P --> H[agent policy: ordered first match]
    H --> L[BeliefLayer: permitted read/write seam]
    L --> S[BeliefStore: select transition]
    S --> G[graph relabel and active repair]
    G --> B[budget decay and eviction]
    B --> V[pure views and reply template]
    V --> R[reply]
    B --> J[atomic JSON save]
```

Persistence boundary:

| State | Restart behavior | Reason |
|---|---|---|
| beliefs, truth, status, priority, provenance | persisted | long-term belief record |
| edges, counters, constitution, conflicts | persisted | support and disposition must survive |
| `last_belief_id` | persisted | retraction handle is memory |
| focus and awaited clarification | dropped | short-term conversational context |
| debug trace | dropped | diagnostic, not identity |

**Check:** Praise and unparseable input do not write beliefs. Corrections revise
or supersede; repudiation retracts. `save` uses a same-directory temporary file,
flush, fsync, and atomic replace so autosave cannot expose a partial state file.

### Day 2 — evidence math

**Read (15 minutes):** all of `truth.py` and `tests/test_truth.py`.

**Predict (20 minutes):** Calculate these before running anything:

1. Positive evidence of weights 1, 3, and 6.
2. Revision of two positive observations with weights 3 and 1.
3. Which of two distinct weight-3 positive claims wins.
4. Deduction from `Truth(0.8, 0.75)` and `Truth(0.9, 0.8)`.

**Run (15 minutes):**

```powershell
py -3 -m pytest tests/test_truth.py -v
```

**Deliverable:** explain the difference among frequency, confidence, and
expectation in your own words.

**Check:** For positive weight `w`, `f=1`, `c=w/(w+1)`, and
`e=.5+.5c`. The weights above produce confidences `.5`, `.75`, and about
`.857`; weights 3+1 revise to confidence `.8`. Equal weight-3 rivals tie at
expectation `.875`, so strict `>` preserves the incumbent. The deduction is
`Truth(f=.72, c=.432)`. Confidence approaches 1 with evidence but never means
“probability that this answer is correct.”

### Day 3 — belief identity and lifecycle

**Read (20 minutes):** `beliefs.py`, `subject.py`, `transitions.py`, and
`tests/test_subject.py`.

**Predict (15 minutes):** Classify every status as live, historical, or
terminal. Explain whether it can revive and whether it may occupy the active
slot. Then explain why `self|name` and `user:roy|name` cannot compete.

**Run (15 minutes):**

```powershell
py -3 -m pytest tests/test_subject.py -v
py -3 -m pytest tests/test_controller.py::test_deterministic_for_fixed_stream -v
```

**Deliverable:** complete this lifecycle table from memory:

| Status | Meaning | Live? | Can relabel revive it? |
|---|---|---:|---:|
| `VALIDATED` | active winner for a subject/key slot | yes | n/a |
| `PROVISIONAL` | live challenger, not the active winner | yes | n/a |
| `SUPERSEDED` | once valid, replaced by a winning claim | no | no |
| `STALE` | lost well-founded support | no | yes |
| `REJECTED` | repudiated as never valid | no | no |

**Check:** Identity is `(bid, subject, key, value, truth, status)` at the
snapshot boundary. Priority, provenance, confirmations, and supersession
lineage are mutable control/history metadata. Subject belongs in identity
because active-slot uniqueness, constitution protection, and competition are
all per `(subject, key)`.

### Day 4 — controller and the active invariant

**Read (25 minutes):** `BeliefStore.observe`, `_select_apply`, `_recompute`,
`_repair_actives`, plus `derive_delta` in `transitions.py`.

**Predict (20 minutes):** Hand-run this sequence, recording transition and all
statuses after each observation:

```text
observe(colour, blue,  w=3)
observe(colour, blue,  w=1)
observe(colour, green, w=3)
observe(colour, green, w=3)
observe(colour, teal,  w=1)
observe(colour, green, w=1)
```

**Run (20 minutes):**

```powershell
py -3 -m pytest tests/test_controller.py tests/test_stream.py -v
py -3 examples/stream_demo.py
```

**Deliverable:** explain why `_repair_actives` is required even though the
normal observation path already preserves one active belief.

**Check:** The transitions are `COMMIT_ACTIVE_NEW`, `NO_WRITE`,
`CREATE_NEEDS_CHECK_PRESERVE_ACTIVE`, `RESOLVE_NEEDS_CHECK_TO_ACTIVE`,
`CREATE_NEEDS_CHECK_PRESERVE_ACTIVE`, and `NO_WRITE`. The resolution leaves
blue `SUPERSEDED`, green `VALIDATED`, and teal `PROVISIONAL`. Repair is needed
after revival and restoration paths; it deliberately leaves already
well-formed pairs alone so constitutional holds and prior decisions are not
silently reranked.

### Day 5 — support graph and constitution

**Read (25 minutes):** `graph.py`, `kernel.py`, `genesis.py`, and the docstrings
of `store._hold_conflict` and `store.amend`.

**Predict (20 minutes):** Work through four frames: two-node circular support,
two alternative authority parents, two conjunctive derivation parents, and a
stale premise restored after retraction. Then predict what changes when a
strong contradiction targets a constitutional incumbent.

**Run (20 minutes):**

```powershell
py -3 -m pytest tests/test_graph.py tests/test_kernel.py tests/test_organism.py -v
```

**Deliverable:** derive
`floor(established * incumbent_weight / contrary_weight) + 1` as the number of
contrary turns needed to strictly exceed the incumbent.

**Check:** Relabel computes the least fixpoint upward from grounded beliefs, so
circular support cannot sustain itself. Authority parents are alternatives;
derived premises are conjunctive. `STALE` can revive, but decision-terminal
statuses cannot. A constitutional contradiction records/aggregates a bounded
conflict and increments lifetime pressure without changing the protected
belief. Only `amend` changes the core.

## Week 2 — bounded operation, continuity, and seams

### Day 6 — attention and forgetting

**Read (25 minutes):** `budget.py`, `store._forget`, and
`docs/ONA_CONTROL_NOTES.md`.

**Predict (20 minutes):** Rank beliefs with different statuses and priorities.
Repeat after applying the subject floor and evidence floor. Explain what happens
when protected beliefs alone exceed configured capacity.

**Run (20 minutes):**

```powershell
py -3 -m pytest tests/test_stability.py -v
py -3 experiments/horizon/floor_pressure.py
```

**Deliverable:** write an eviction decision procedure from memory.

**Check:** Decay takes the maximum of decayed priority, the capped subject
floor, and `confidence * 0.5`. Eviction sorts by status tier and then priority;
rejected history goes first and validated beliefs last. Protected beliefs are
never evicted, making capacity soft below the constitution. Exponential decay
always loses eventually to steady fresh arrivals; a floor changes that limit.
The per-subject cap prevents a verbose source from manufacturing an unbounded
protected class.

### Day 7 — contraction and deduction

**Read (25 minutes):** `store.retract`, `store.derive`, `truth.deduction`, and
the `DERIVED_FROM` logic in `graph.relabel`.

**Predict (20 minutes):** Trace these separately:

1. A green belief supersedes blue and is then repudiated.
2. A derived conclusion loses one of two premises.
3. The premise returns after the displacing belief is retracted.
4. A derivation contradicts a constitutional belief.

**Run (20 minutes):**

```powershell
py -3 -m pytest tests/test_retract.py tests/test_inference.py -v
```

**Deliverable:** define revision, contraction, and deduction in one sentence
each, then name what is absent from the inference architecture.

**Check:** Supersession means the old claim was valid and the world changed;
retraction means the target was never valid, so anything it wrongly displaced
is restored. Deduction enters through `observe` and inherits provenance
discounting, transition selection, constitutional hold, relabeling, and
forgetting. No component selects which derivations to attempt; forward
inference under resource pressure remains open.

### Day 8 — persistence and continuity

**Read (20 minutes):** `persistence.py`, `session.py`,
`tests/test_persistence.py`, and `tests/test_session_persistence.py`.

**Predict (15 minutes):** List every top-level JSON field, then classify session
fields as memory or context. Predict how a version-1 belief without `subject`
loads.

**Run (20 minutes):**

```powershell
py -3 -m pytest tests/test_persistence.py tests/test_session_persistence.py tests/test_organism.py -v
py -3 examples/restart_demo.py
```

Inspect the demo's state file if retained, then remove only that disposable
file.

**Deliverable:** state what “the disposition survives” means in bytes.

**Check:** Beliefs, edges, capacity, counters, constitution, and conflict
ledger round-trip through readable JSON; `last_belief_id` may accompany them.
Focus does not. Version 1 defaults absent subjects to `SELF`, matching the only
subject semantics that existed when those files were written. This establishes
record and disposition continuity, not experiential continuity.

### Day 9 — model-facing seam and admissible claims

**Read (25 minutes):** `view.py`, `layer.py`, `regret.py`, and §§1, 3–5 of
`docs/PHASE5_MODEL_CONTRACT.md`. Then inspect the docstrings in
`experiments/causal/run_causal.py`, `ablations.py`, and `workloads.py`.

**Predict (20 minutes):** Map each layer write to the store method it reaches.
Explain why correction diagnosis precedes mutation. Name the causal harness's
positive and negative controls and what each validates.

**Run (20 minutes):**

```powershell
py -3 -m pytest tests/test_layer.py tests/test_regret.py tests/test_perception_contract.py -v
py -3 experiments/causal/run_causal.py
```

**Deliverable:** draw the permission boundary between generated text, pure
reads, structured operations, and store writes.

**Check:** Generated text is never reparsed into memory. All writes pass through
the layer/store paths that apply provenance, correction-relative strength,
constitutional protection, relabeling, and resource limits. Regret records the
pre-decision evidence state for offline verdicts. The causal harness must first
show that a known-broken support algorithm craters and that removing the debug
trace changes nothing; otherwise its mechanism deltas are void.

### Day 10 — controlled tie-policy ablation

Read `docs/CAPSTONE_STRICT_TIE_ABLATION.md`, but hide its Results section until
you have written your prediction.

1. Record the starting status and diff for `src/mercy_v4/store.py`.
2. Temporarily change both `_select_apply` expectation comparisons from `>` to
   `>=`. Do not change tests to match.
3. Run:

   ```powershell
   py -3 -m pytest tests/test_controller.py tests/test_stream.py `
       tests/test_contradiction.py tests/test_graph.py tests/test_kernel.py `
       tests/test_retract.py tests/test_layer.py -q
   ```

4. Explain every failure before reading the capstone memo.
5. Reverse only the two comparator edits. Do not use reset or checkout in a
   dirty worktree.
6. Confirm the file matches its starting diff and run the full suite.

**Deliverable:** a change-impact memo covering the invariant, observed blast
radius, persistence implications, and ship/reject decision.

## Completion interview

Without looking at the repository, answer all ten:

1. Trace a turn from raw text to durable state.
2. Calculate the active winner from two evidence bodies.
3. Explain all five statuses and their revival rules.
4. Explain why support is a least fixpoint.
5. Explain flag-and-hold and bounded conflict pressure.
6. Predict eviction at capacity using both floors.
7. Distinguish correction, supersession, retraction, and deduction.
8. State exactly what survives restart.
9. Identify the only permitted model-facing write seam and its invariants.
10. Explain why changing `>` to `>=` recovers clean equal updates but discards
    hysteresis.

You are done when each answer includes the mechanism, the invariant it protects,
and at least one test or experiment that could falsify it.

