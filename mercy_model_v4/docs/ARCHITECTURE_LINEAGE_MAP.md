# ARCHITECTURE_LINEAGE_MAP — what v4 inherited, refused, and now owes

Phase B of the architecture study (2026-09-06). v4 is neither the first nor the last
system in this repository, and the relationships are asserted across several documents
but were nowhere mapped. Three relations, which should not be flattened into "related
work":

| relation | meaning | systems |
|---|---|---|
| **ancestor** | v4 distils it and is **tested against its files** | `mercy_model_v3`, RSI Claim Authority Kernel |
| **consumer** | v4 is a dependency of it | the Gate-1 temporal adapter |
| **cousin** | independent line, overlapping problem, no code relation | `mercy_v2`, GGA v4/v5, Nexus, Claire, Mari, bounded-memory-planner |

## 0. Checked versus claimed

The distinction this document exists to make.

`tests/test_conformance_mercy.py` **reads the ancestors' real files at test time** —
`mercy_model_v3/src/mercy_model_v3/contracts.py` and RSI's
`schemas/{claim,edge}.schema.json` — and asserts v4's vocabulary against them. Verified
2026-09-06: **6 passed in 0.27s**. The test is `skipif`-guarded on those paths existing,
so it *could* silently skip; it does not, because both trees are present.

That makes the vocabulary alignment **checked**. Everything else below — what was
dropped and why — is read from the sources and is **claimed**, i.e. it is my reading,
not a test. Where the two ancestors carry a mechanism v4 does not, no test can notice,
because a conformance check on names cannot detect an absence of structure.

---

## 1. Ancestor — `mercy_model_v3`

v4's README credits v3 for "the belief state model and the transition truth-table". That
is accurate and it is a small fraction of what v3 is. v3 is a **shadow-lane
proposal → witness → audit pipeline**, and the transition table is one component inside
it.

### What v4 took

- `TransitionV3`'s six ordinary transitions, **by value**, so v4's own names are string-
  identical (`commit_active_new`, `supersede_active`, …).
- The **positional delta shapes** — `commit → [("add", 0)]`,
  `supersede → [("replace",0),("add",1)]`, `resolve → [("replace",0),("replace",1)]` —
  reproduced by `transitions.derive_delta` and asserted against v3's own replay tests.

### What v4 deliberately dropped

- **`SUPPRESS_SHARED_PROMOTION_NO_WRITE`**, the seventh transition. Documented as out of
  scope, and the reason is structural rather than a deferral: it is governed by
  `RequestedSurfaceV3` (`private_conversational` vs `shared`), and **v4 has no sharing
  surface at all**. There is no second audience for a belief to be promoted to.

### What v4 dropped without recording it — the interesting part

Three mechanisms in v3 have no v4 counterpart, and each maps onto a v4 problem that is
currently open:

1. **The model never emits a literal value.** `TypedTurnProposalV3` carries a
   `ValuePointerV3`, which is either a `text_span` (`0 <= start < end` into the turn) or a
   `memory_slot` id — enforced in `__post_init__`. A hallucinated value is not
   *discouraged* in v3, it is **unrepresentable**.

   v4's `store.observe(key, value, ...)` takes a free string. This is exactly the
   property v4's learned-parser line spent months trying to recover and then retracted:
   `RELATED_WORK.md`'s watch-item notes *"the span certificate is not implemented …
   `constrained_decode._TextNode` admits any alphabet character at every position and
   `greedy_decode` never receives the utterance"*, and the corpus's `value ⊂ utterance`
   rate of 1.000 turned out to be **enforced by a paraphrase pin, not discovered**.
   **v3 had the discipline in the type system and v4 gave it up.**

2. **Read selection over value-free metadata.** `EligibleMemorySlotV3` is described in
   v3 as *"value-free slot metadata exposed during the read-selection pass"* — the model
   chooses which slots to open **without seeing their contents**, then a `ReadSliceV3`
   returns values under a hard budget (`MAX_READ_SLOTS = 8`,
   `MAX_EXPOSED_VALUE_BYTES = 4096`, with byte accounting asserted). v4 has no least-
   exposure pass; `view.py` returns whatever is asked for.

3. **Abstention and failure are typed.** `AbstentionReasonV3` has nine members
   (`unknown_key`, `non_copyable_value`, `budget_exhausted`, `ambiguous_evidence`,
   `invalid_pointer`, …), and the contracts *enforce coherence*: an abstaining proposal
   may not claim typed semantics, a ready read slice may not carry an abstention reason.
   v4's abstention is a template string from `agent.py` (`"I don't follow."`) plus
   `understood: false` in the trace. The behaviour is tested; the **taxonomy** is absent.

**Reading:** v3's architecture is *the model proposes under a type discipline that makes
lying structurally hard; deterministic code decides and a witness replays it.* v4 kept
the deterministic decider and the transition semantics, and dropped the type discipline
on the proposal. That is defensible — v4's perception is rule-based, so there was no
untrusted proposer to constrain — but it becomes load-bearing again the moment a model
is put in front of the layer, which is what `PHASE5_MODEL_CONTRACT.md` proposes.

## 2. Ancestor — RSI Claim Authority Kernel

Two JSON schemas, read at test time.

| RSI | v4 | note |
|---|---|---|
| statuses: PROVISIONAL, USER_ACCEPTED, VALIDATED, SUPERSEDED, REJECTED, STALE, REGENERATED | PROVISIONAL, VALIDATED, SUPERSEDED, STALE, REJECTED | **dropped `USER_ACCEPTED` and `REGENERATED`** |
| edges: REASONING_SUPPORT, AUTHORITY_REQUIRED, CONTRADICTS, SUPERSEDES, DERIVED_FROM | AUTHORITY_REQUIRED, DERIVED_FROM, REASONING_SUPPORT | **dropped `CONTRADICTS` and `SUPERSEDES` as edges** |
| edge `score` ∈ [0,1] + `criticality` | unweighted edges | v4 puts strength in the belief's truth, not the justification |
| `provenance`: **array** of `{source_type, source_ref}`, 8 source types | **one string**, 6 values, mapped to a trust weight | see below |
| `version`: integer ≥ 1 per claim | none | v4 versions by creating a new belief |

Dropping `CONTRADICTS` and `SUPERSEDES` as *edges* is a real design decision, not a
simplification: v4 represents supersession as a **field** (`Belief.superseded_by`, which
is what lets `retract` undo it) and contradiction as a **kernel ledger row**
(`Conflict`), not as graph structure. So v4's graph carries **only support**, which is
what makes `graph.relabel` a clean well-founded JTMS fixpoint instead of a general
constraint network.

**The provenance narrowing is a regression, and it is already costing something.**
RSI's provenance is a list of typed source references; v4's is a single string whose only
job is to index `_PROVENANCE_WEIGHT` (`input`/`self`/`constitution`/`tool` → 1.0,
`taught`/`inference` → **0.5**). The temporal integration brief's friction point #1 —
*"`mercy_v4.Belief.provenance` is a short source-class string — cannot hold evidence
lineage"* — is therefore **not a gap v4 never had**; it is one v4's own ancestor had
solved, and the adapter now has to rebuild it externally as a claim-id → belief-id index
with evidence-group atoms.

## 3. Consumer — the Gate-1 temporal adapter

Exactly two files outside the package import `mercy_v4` (verified by search):
`gate1_fixtures/run_adapter_conformance.py` and `..._v2.py`. `temporal_runtime/`
(`clock`, `event_log`, `projections`, `reducer`, `replay`, `scheduler`) does **not**
import v4 — the adapter is the only seam, which is the layering the brief claims.

The routing v4 must honour (`../MERCY_V4_INTEGRATION_BRIEF.md`), and the checks the v2
conformance run actually asserts:

| governed delta | v4 route | conformance check |
|---|---|---|
| supported new claim | `observe()` — ordinary supersession rides its own semantics | 5 governed writes on the frozen Case B trace |
| single / weak-atom support | provisional, no validation | — |
| echo | no write | — |
| conflict | hold record, never a winner | **C9 conflict-no-write** |
| evidence-atom withdrawal | recompute the projection; belief stands on remaining atoms | **C16 withdrawal-no-retract** |
| ordinary key via `amend()` | **must raise** | **E3** |
| constitutional belief via `retract()` | **must raise** | **E4** |

E3 and E4 are the fail-closed constitutional refusals, and they are the two rules most
likely to be got wrong by an integrator reading only the method names: `amend` is
constitutional-**only** and `retract` is constitutional-**never**. Both are enforced in
`store.py` (`amend` raises on a non-protected pair; `retract` raises on a protected
belief), so the boundary is real rather than documented.

## 4. Cousins — NOT YET STUDIED

Named here so the gap is explicit rather than implied. No claim is made about these
beyond what a file listing shows.

The strongest lead is **`mercy_v2`**, which has independently grown overlapping
machinery: `mercy_memory_spine.py`, `mercy_project_governance.py`, a memory
"constitution", `tests/test_belief_lattice_resolution.py`, and
`docs/handoffs/current/HANDOFF_20260822_CONTRADICTION_RAIL.md`. Two systems in one
repository each built a constitution and a contradiction rail without sharing code; what
each learned is likely to transfer. Remaining: GGA v4/v5, Nexus, Claire
(`docs/CLAIRE_MERCY_INTEGRATION.md` exists inside v4 and was not read), Mari,
`bounded_memory_planner_mvp`.

---

## 5. Summary — the shape of the inheritance

v4 took the **decision semantics** from v3 and the **claim/justification vocabulary**
from RSI, and dropped, from both, the machinery for constraining an untrusted proposer:
v3's pointer types and typed abstentions, RSI's provenance lineage. That was coherent
while perception was a rule parser that could not hallucinate — there was nothing to
constrain. Two things have since changed it back into a live question: the Phase-5
contract puts a model in front of the layer, and the temporal adapter puts
machine-extracted claims behind it.

Both open items therefore have prior art **inside this repository**, which is the
practical finding of this pass:

- a proposer that cannot express an ungrounded value → `TypedTurnProposalV3.value_pointer`
- provenance that can carry lineage → RSI's `provenance[]` with `source_ref`

Neither is a harvest from the literature. Both are things this program already built,
in systems whose files v4's own test suite reads every time it runs.

---

## 6. Cross-architecture synthesis (Phase D)

With the three external harvest notes done — `HARVEST_NOTES_ONA_CONTROL_CYCLE.md`,
`HARVEST_NOTES_ATMS.md`, `HARVEST_NOTES_ACTR_ACTIVATION.md` — four axes separate these
systems. v4's column is where it actually sits, not where it aims.

| axis | mercy_v4 | v3 | RSI | ONA | ATMS | ACT-R |
|---|---|---|---|---|---|---|
| **what justifies a belief** | one conjunctive premise set + a provenance *string* | a pointer into the source text | typed provenance **array** + scored edges | evidential stamp | set of **minimal environments** | — |
| **what bounds memory** | status tier ≫ priority; two floors; capacity | byte + slot budgets | — | priority × durability, usage, 4096 concepts | nogoods (unbounded) | activation + retrieval threshold |
| **what schedules inference** | **nothing** | — | — | pop-max premise, fan-out set-point, P-controller | — | — |
| **what survives restart** | JSON + constitution | SHA-anchored shadow records | claim `version` | — | — | — |

Two readings fall out of the table.

**v4 is strongest exactly where the others are blank** (restart continuity, a protected
core, a bounded conflict ledger) and blank exactly where several of them are strong
(justification structure, inference scheduling). That is a coherent position, not a
deficiency — but it means the next increment of capability is mostly *import*, not
invention.

**The scheduling column is empty for a reason that outranks it.** `store.derive` takes
the conclusion's key and value as arguments; v4 has no rule that *produces* a conclusion.
So the "largest unbuilt piece" is two pieces — a conclusion generator, then a controller —
and ONA supplies only the second. Building it first yields a scheduler with an empty
queue.

### Candidates, ranked by measurable benefit per unit of new machinery

| # | candidate | source | new machinery | status of the benefit | cheapest decisive test |
|---|---|---|---|---|---|
| 1 | **provenance that carries lineage** | **RSI**, in this repo | array of `{source_type, source_ref}` + a persistence bump | the temporal adapter is **already paying** for its absence by rebuilding the index externally | does the adapter's claim→belief index shrink or disappear if `Belief.provenance` can hold it? |
| 2 | **value pointers instead of value strings** | **v3**, in this repo | a pointer type at the layer's write surface | prevents an ungrounded value *structurally*; the learned-parser line spent months on this and retracted the claim | can `layer.tell` accept a span and resolve it, without changing `store`? |
| 3 | **derived priority = min(parent priority) × expectation** | ONA `Cycle.c` | one line in `store.derive` | plausible, unproven; ONA's own priority scored **+0.00 on quality** here in Stage 2a | the causal harness, scoring *well-founded survival*, not identity-Jaccard |
| 4 | **base-level activation** | ACT-R | presentation-time storage (new bounded state), replaces `EVIDENCE_FLOOR_K` | best theory of the four; but `eviction_key` is `(status_tier, priority)` and the **tier dominates** | must beat the floors on `experiments/horizon` `drift` **and** survive the §9 floor-pressure attack |
| — | **group `DERIVED_FROM` edges by derivation** | ATMS (one idea, not the system) | a group id on `Edge`; one nesting level in `relabel` | defect **measured** but **unreachable** — see below | *checked and it failed* |
| — | **inference control** | ONA | a whole cycle | **blocked**: nothing generates conclusions to schedule | not a candidate until a conclusion generator exists |

### The candidate that was ranked first and then killed

Edge grouping went into this table at #1 — it was the one candidate backed by a defect
measured on the running system (a second independent derivation makes a conclusion *more*
fragile, and stales it while an alternative path is fully intact). Its own cheapest
falsification was a grep, so the grep was run.

**Every `derive` call site in the repository passes exactly one premise set per
conclusion.** `layer.py:296`, `experiments/contradiction/arms.py`,
`experiments/causal/workloads.py:334`, and all ten sites in `tests/test_inference.py` —
including lines 79–81, which re-derive with the *same* premises. Nothing constructs a
second route to a conclusion, because nothing generates conclusions at all.

The defect is real and unreachable. It drops out of the ranking and into the queue behind
the conclusion generator, recorded in `HARVEST_NOTES_ATMS.md` §5a so it is not
rediscovered later. That leaves **both of the external harvests unactionable** — one
blocked on a generator, the other (ACT-R) facing a tier-dominance prior that already
flattened ONA's priority to +0.00.

### The finding that matters most

**The top two candidates are in-repo, address live problems, and outrank everything
harvested from outside.** The temporal adapter is paying today for provenance v4 narrowed
from its own ancestor, and the Phase-5 contract proposes putting a model exactly where v3
had a type system that made ungrounded values unrepresentable. Both were solved once, in
this repository, by systems whose files v4's conformance suite opens on every run.

Reading three outside architectures produced one clear "no" (a full ATMS is the wrong
shape), one measured-but-unreachable defect, and two candidates that cannot move until a
piece v4 does not have exists. Reading v4's own ancestors produced the two best available
moves. That asymmetry is the result of this pass.
