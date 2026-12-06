# START_HERE

The on-ramp. Read this first; it should take five minutes and tell you where everything
else is.

This file deliberately carries **no test counts, no result numbers, and no dates** in its
body — those live in the artifacts that own them, and a summary that repeats them goes
stale silently. Anything perishable here is a link.

---

## What this is, in five sentences

`mercy_model_v4` is a small, continuously-learning **belief-revision reasoner** in the
NARS family. Its learning lives in a **symbolic, continuously-revised belief store** —
never in frozen network weights — using NARS evidential truth `(frequency, confidence)`,
Mercy v3's transition semantics, and RSI-style selective invalidation. It holds a
**constitution**: a protected core that contradictions are flagged-and-held against
rather than applied to, changeable only by deliberate amendment. It runs under AIKR
(bounded attention, bounded forgetting) and **survives a restart** with its disposition
intact. It is not a chatbot and is not trying to be — it is the **memory half of a pair**,
and the perception/generation half is specified but unbuilt.

Perception today is a rule parser and expression is templates. Both are scheduled for
replacement, and their measured limits are documented rather than hidden.

## Run it

```bash
py -3 run.py                    # talk to it; state autosaves every turn
py -3 -m pytest -q              # the suite
py -3 examples/stream_demo.py   # a belief revised, superseded, dependents relabeled
```

---

## Reading order

1. **`docs/LEARNING_CURRICULUM.md`** — the mechanics of the symbolic core in dependency
   order, predict-then-verify, with the traps this project already paid for attached to
   the units where they recur. Start here if you need to *understand* the machinery.
   **`docs/ARCHITECTURE_STUDY_GUIDE.md`** schedules it as a two-week course, and
   **`docs/ARCHITECTURE_STUDY_NOTEBOOK.md`** is its prediction/observation workbook.
2. **`STUDY_NOTES.md` §1–§3** — the one-turn flow diagram, the module one-liners, and
   the mechanism ledger. Start here if you need to *orient* fast. §4 onward is a dated
   chronological record; the highest-numbered sections are the live frontier.
3. **`docs/CORE_PROBES.md`** — the four probes at the core (E1–E4) plus the long-horizon
   instrument. ⚠ **Contains claims marked RETRACTED**; they are marked, not deleted, on
   purpose. Read the marks.
4. **`docs/CAUSAL_MEASUREMENT_RESEARCH.md`** — which mechanisms are load-bearing, by
   ablation, with controls.
5. **`docs/PHASE5_MODEL_CONTRACT.md`** — the seam: what the model must cover, what the
   layer guarantees back, what the model must not break, and what is still open.
6. **`docs/RELATED_WORK.md`** — where this sits in the field.
7. **`docs/HANDOFF_20260728.md`** — dated history. Superseded as an on-ramp by this file;
   still the best record of the three decisions that were open at the time.

Preregistrations (`BENCHMARK_`, `CONTRADICTION_`, `PARSER_PREREGISTRATION.md`) are
reference, not reading — consult them before reading any score they govern.

---

## Module map

`src/mercy_v4/` — the core, stdlib only.

| module | one line |
|---|---|
| `truth.py` | NARS evidential truth `(f, c)` at horizon k=1; revision, deduction, expectation |
| `beliefs.py` | the `Belief` record; five statuses; `snapshot()` is the identity boundary |
| `subject.py` | whose belief: `self` / `user:<name>` / `rel:<a>+<b>` (sorted ⇒ symmetric) |
| `transitions.py` | v4's transition vocabulary + Mercy-shaped positional `derive_delta` |
| `store.py` | the hub: evidence-driven transition selection, single-active invariant, retract, derive, amend, forgetting |
| `graph.py` | support edges + well-founded JTMS relabel (disjunctive authority, conjunctive premises) |
| `kernel.py` | `Constitution`: protection, flag-and-hold, the bounded conflict ledger |
| `budget.py` | ONA-harvested attention: priority, decay, eviction key, the two floors |
| `genesis.py` | the seed constitution a new being boots with — flat, shallow, identity only |
| `persistence.py` | human-readable JSON, atomic save, version-gated load |
| `view.py` | the **read** half of the seam: pure, mutation-free queries |
| `layer.py` | `BeliefLayer` — the **write** half; the object a model imports |
| `regret.py` | live correction diagnosis: where was the right value beforehand? |
| `perception.py` | the rule parser as pure functions (scheduled for replacement) |
| `session.py` | conversational state that is not belief; deliberately not persisted |
| `agent.py` | policy + template expression; the ordered `handle` cascade |
| `parser/` | the learned-parser build: corpus, serialization, model, training, eval |

---

## How claims work here

This repo's central discipline is that **a claimed mechanism and an operative mechanism
are different things**, and only measurement tells them apart.

- **Preregister, then measure.** What "done" means is frozen in a `*_PREREGISTRATION.md`
  before the number exists. Changes to a prereg are **dated amendments written in the
  file**, before any score is read — never after.
- **Ablate to establish load-bearing.** `experiments/causal/` runs each workload with one
  mechanism frozen or randomised and reports the delta. The harness reports its
  **positive and negative controls first**: if the positive control does not crater and
  the negative control is not exactly zero, **every other number in that run is void**.
  Read the controls before you read a delta.
- **A null result is a claim about the workload, too.** Two mechanisms measured inert
  and later measured load-bearing once a workload actually exercised them. `Δ ≈ 0` means
  "not operative *on this workload*" until a workload that exercises it says otherwise.
- **Retracted claims stay, marked.** Wrong conclusions are struck through and annotated
  in place, not deleted. The record of how a conclusion failed is the most reusable thing
  in the repo.
- **Conformance is test-time, never runtime.** Alignment with Mercy v3's `TransitionV3`
  and RSI's JSON schemas is verified by reading their files in
  `tests/test_conformance_mercy.py`. Nothing is imported.

---

## Hard rules

- **No runtime dependency on Mercy v3 or RSI.** v4 owns its vocabulary; conformance is a
  test, not a coupling.
- **Stdlib only in the core.** No torch, no heavy deps; it runs on CPU. (`parser/` is the
  exception and is opt-in.)
- **Every write goes through a layer method.** `tell` / `correct` / `seed` / `amend` /
  `retract` / `derive`. Nothing touches `store.by_id` from outside; that rule is what
  makes the model's safety structural rather than advisory.
- **The parser batteries and the G1–G4 gates are frozen.** The four battery hashes are
  pinned by a regression test. Changing what a gate means requires a dated prereg
  amendment *before* a score is read.
- **The 8-op grammar is frozen** (`src/mercy_v4/parser/ops_grammar.py`). A model that
  emits anything else does not satisfy the contract, whatever it scores.
- **Abstain rather than guess.** Unparseable input produces no store mutation. Valence is
  not evidence. Repudiation (`retract`) is not contradiction (`correct`). These are loop
  invariants under test, and the Phase-5 model inherits them.

---

## Where the frontier is

Pointers only — each of these ages faster than this file should.

- **The live frontier** is whatever the highest-numbered sections of `STUDY_NOTES.md`
  describe. Read from the bottom.
- **Decision-confidence.** The layer has no signal for "how likely am I wrong?" — only
  "how much evidence backs this?". `docs/CORE_PROBES.md` E2 measured the gap;
  `docs/PHASE5_MODEL_CONTRACT.md` §2.5 and §7.3 own the open design.
- **Inference control.** `store.derive` exists; nothing decides *which* derivations to
  attempt under AIKR pressure. `PHASE5_MODEL_CONTRACT.md` §2.6 / §7.4. The largest
  unbuilt piece.
- **The learned parser.** Machinery built, corpus in progress, training run gated.
  `docs/PARSER_PREREGISTRATION.md`, `docs/TRAINING_SPEC.md`, `docs/MODEL_CONSTRUCTION.md`.
- **The remaining Phase-5 decisions** — pretrained vs from-scratch, prompted vs
  fine-tuned, and the two above — are enumerated in `PHASE5_MODEL_CONTRACT.md` §7 and are
  the owner's to settle.
