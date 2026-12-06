# LEARNING_CURRICULUM — the symbolic core, in dependency order

Everything needed to understand this system is already in the repo, but it is organised
as a **research record** — what was measured, when, and what got retracted. That is the
right shape for a lab notebook and the wrong shape for learning the machinery. This
document is the missing route: from "what is a `Truth`" to "why does `_repair_actives`
exist", in the order the mechanisms actually depend on each other.

**Scope:** the symbolic core as built. Not the parser corpus, not the training stack,
not Phase 5 design work.

**This document does not restate the code.** It points at symbols, tests, and existing
docs. A third narrative that can silently drift from the implementation is a liability;
a unit that cites `test_relabel_sound_complete_frame` fails loudly the moment that test
is renamed. If a unit and the code disagree, **the code is right and this file is a bug**.

---

## How to use it

Each unit has the same five parts:

| part | what it is for |
|---|---|
| **Question** | the one thing the unit makes you able to answer without lookup |
| **Read** | the module, and the specific symbols inside it |
| **Predict first** | answer *in writing*, before running anything |
| **Settles it** | the exact command whose output adjudicates your prediction |
| **Trap** | the plausible-but-wrong belief this repo already paid for, with its citation |

The **Trap** field is why this beats re-reading `STUDY_NOTES.md`. This project has a
documented history of confident, reasonable, wrong conclusions — two of four `CORE_PROBES`
predictions were wrong, the `drift` result was a recency confound, the conflict ledger
looked bounded and wasn't, the critic prompt re-imported the exact circularity it was
built to prevent. Each trap is attached to the unit where you would re-derive it.

**Predict before you run.** The prediction step is not ceremony — it is the only thing
that distinguishes understanding the mechanism from recognising the code. Write the
answer down where you can be wrong about it later.

All commands are run from the `mercy_model_v4/` directory. `pytest` picks up
`pythonpath = ["src"]` from `pyproject.toml`, so no install step is needed.

**Order matters within a block; blocks are strictly sequential.** Block B is the heart —
budget the most time there. Blocks A and D are each about a session; B and C are longer.

| block | units | what it covers |
|---|---|---|
| **A — Substrate** | A0–A3 | what a belief *is*, before anything decides about it |
| **B — Decision machinery** | B4–B7 | how a claim wins, parks, or is refused |
| **C — Living under bounds** | C8–C11 | what it costs to be a finite being that persists |
| **D — Instruments & seam** | D12–D13 | how the model plugs in; how to read a claim here |

---

# Block A — Substrate

## A0 · Orientation: one turn, end to end

**Question.** Name every stage between a keystroke and the state file on disk.

**Read.** `run.py` (`main`, `log_turn`), then the flow diagram in `STUDY_NOTES.md` §1.
Skim `agent.py`'s `handle` dispatch — you are reading it for the *shape* of the cascade
(ordered rules, first match wins, abstain last), not the regexes.

**Predict first.**
1. What happens to the store when you type praise? When you type something unparseable?
2. `run.py` saves after **every** turn. What breaks if the write is not atomic?
3. Which pieces of conversational state survive a restart, and which are dropped on
   purpose? Why is that a claim about what short-term context *is*, not an optimisation?

**Settles it.**
```
py -3 run.py                        # reproduce the README's four-turn colour transcript
py -3 examples/restart_demo.py      # the being survives a restart
```

**Trap.** The rule parser is *not* a language understander and is not trying to be. It is
perfect in-distribution (battery B1 1.000) and scores **0% first-contact comprehension**
against an independent speaker (`docs/DIALOGUE_FINDINGS.md` F1, hint=False). Every real failure in
this system lives in perception, not in reasoning. Do not spend learning time on the
regexes — they are the part that is scheduled to be replaced.

---

## A1 · Evidence math

**Question.** Given two observations and their weights, compute the resulting
`(frequency, confidence)` and say which of two rival beliefs holds the active slot.

**Read.** `truth.py`, all of it — it is 78 lines and it is the foundation of everything
downstream. Specifically: `K_HORIZON`, `Truth`, `expectation`, `truth_to_evidence` /
`evidence_to_truth` (the duality), `revise`, `positive_evidence`, `deduction`.

**Predict first.**
1. `f = w⁺/w`, `c = w/(w+k)` with `k = 1`. What does `c` converge to as evidence
   accumulates, and does it ever reach it?
2. `revise` is a componentwise sum of evidence. Is it commutative? Associative? Can it
   ever *lower* confidence?
3. Why does `truth_to_evidence` clamp at `_C_MAX = 0.9999` — what breaks without it?
4. `expectation() = c·(f − ½) + ½`. Two beliefs, both `f = 1.0`, confidences 0.75 and
   0.857. Which wins, and by what margin? Now make one of them `f = 0.5`.
5. `deduction` sets `c = f₁f₂c₁c₂`. Prove to yourself a conclusion can never be more
   confident than either premise.

**Settles it.**
```
py -3 -m pytest tests/test_truth.py -v
```
Five tests: evidence round-trip, revision commutes, confidence non-decreasing under
revision, frequency as a weighted average, expectation bounds.

**Trap.** `confidence` answers *"how much evidence backs this?"* — it does **not** answer
*"how likely am I to be wrong?"*. Scored against transition correctness on 3,756 gold
turns it separates right from wrong at **AUROC 0.178** (worse than chance) and **0.000**
within a single evidence-weight stratum (`docs/CORE_PROBES.md` E2). Building a real
decision-confidence signal is open work, and it is item 3 of the Phase-5 open questions.
Every time you are tempted to read a confidence number as a self-assessment, stop.

---

## A2 · The belief record and its status lifecycle

**Question.** Given a belief in any status, say what can still happen to it and what
cannot.

**Read.** `beliefs.py`. The five statuses, `LIVE = {PROVISIONAL, VALIDATED}`, and
`snapshot()` — which is the **identity boundary** of the whole system.

**Predict first.**
1. Five statuses: `PROVISIONAL`, `VALIDATED`, `SUPERSEDED`, `STALE`, `REJECTED`. Sort
   them into live / history / terminal, and say what distinguishes `SUPERSEDED` from
   `STALE` and both from `REJECTED`.
2. `snapshot()` includes `subject` but excludes `priority`, `provenance`,
   `superseded_by`, and `confirmations`. What is the rule that decides which side a
   field lands on? Why did adding `subject` require touching Stage-0 tests when adding
   `priority` did not?
3. `superseded_by` is metadata, yet a whole operation depends on it. Which one, and what
   would be impossible without it?

**Settles it.** Read `snapshot()` against the fields it omits, then
```
py -3 -m pytest tests/test_controller.py -v
```
(`test_deterministic_for_fixed_stream` is where identity vs. metadata bites.)

**Trap.** `Belief.confirmations` **dies with supersession**. Assert `blue` four times,
supersede with `green`, assert `blue` three more times, and you have two objects reading
4 and 3 — "you've told me this seven times" is unrecoverable from either. The
cross-history count is `view.confirmations(store, key, value, subject)`, which sums the
triple over all history. Found by audit; see `STUDY_NOTES.md` §2 and the docstring in
`view.py`.

---

## A3 · Subjects: whose belief is this?

**Question.** Explain why `rel:mercy+roy` is a genuine slot rather than a derived view
over `self` and `user:roy`.

**Read.** `subject.py`. `SELF`, `user()`, `relation()`, `kind()`, `parties()`,
`qualify()`, and the `_RESERVED` guard.

**Predict first.**
1. Before subjects existed, `/seed name = Mercy` and `"my name is Roy"` landed on the
   same key. What did the store do with them, and why was that not merely a cosmetic bug?
2. `relation("roy", "mercy")` sorts its parties. What property does that buy?
3. "We agreed the parser is the Cortex's job." Try to factor that into a fact about
   Mercy plus a fact about Roy. What is lost?
4. `qualify()` joins with `|`, and `|` is in `_RESERVED`. What attack does that close?

**Settles it.**
```
py -3 -m pytest tests/test_subject.py -v
```
Especially `test_mercys_name_and_the_users_name_no_longer_collide`,
`test_the_relation_is_its_own_slot`, `test_reserved_characters_cannot_forge_a_subject`,
and `test_protection_is_subject_scoped`.

**Trap.** Subject is not a tag — it is **identity-bearing** (A2). Two beliefs with the
same key and different subjects do not compete for one active slot, and protecting
Mercy's own name must not protect the user's. Every invariant from here on is
per-`(subject, key)`, never per-key. When you read older docs that say "per-key", read
"per-(subject, key)".

---

# Block B — The decision machinery

*This is the heart of the system. Everything in Block A exists to make this block
possible, and everything in Block C is about surviving it under bounds.*

## B4 · The controller: how a claim wins or parks

**Question.** Given the store's current state and one incoming observation, name the
transition and the resulting status of every belief on that key — without running it.

**Read.** `store.observe` (the pipeline) and `store._select_apply` (the decision).
Then `transitions.py` for the vocabulary and `derive_delta`.

The six-way table, from the `store.py` docstring:

| situation | transition |
|---|---|
| new key / no active | `COMMIT_ACTIVE_NEW` |
| same value, already active | `NO_WRITE` (confidence up, no structural change) |
| new value, wins on expectation | `SUPERSEDE_ACTIVE` |
| new value, loses | `CREATE_NEEDS_CHECK_PRESERVE_ACTIVE` |
| parked challenger revised, now wins | `RESOLVE_NEEDS_CHECK_TO_ACTIVE` |
| parked challenger revised, still loses | `REMAIN_NEEDS_CHECK` |

Plus two kernel outcomes that are v4's own and deliberately outside Mercy conformance:
`CONSTITUTIONAL_HOLD`, `CONSTITUTIONAL_AMEND` (Unit B7).

**Predict first.**
1. `observe` runs a fixed pipeline: weight by provenance → build incoming truth →
   snapshot → select+apply → delta → relabel → repair actives → forget → trim trace.
   Pick any two adjacent steps and say what breaks if you swap them.
2. Provenance multiplies the weight *before* the truth is built:
   `input` 1.0, `taught` 0.5, `inference` 0.5. Why is an unknown provenance 1.0 rather
   than 0.5, and is that the safe default?
3. Hand-run this sequence on an empty store, writing the transition **and** every
   belief's status after each step:
   ```
   observe(colour, blue,  w=3)
   observe(colour, blue,  w=1)
   observe(colour, green, w=3)
   observe(colour, green, w=3)
   observe(colour, teal,  w=1)
   observe(colour, green, w=1)
   ```
4. The winner test is strictly `>`. Construct the sequence where that single character
   is the whole difference between v4 and last-write-wins.
5. `derive_delta` is a *positional* diff over `(subject, key, value, status)` snapshots.
   Why does a delta shape stay stable when the snapshot tuple is widened?

**Settles it.**
```
py -3 -m pytest tests/test_controller.py tests/test_stream.py -v
py -3 examples/stream_demo.py
```
Then check your hand-run against a scratch script driving `BeliefStore.observe` directly.

**Trap.** Expectation comparison is the most load-bearing thing in the system —
randomising it costs **Δ +0.203** of gold transition accuracy (.927 → .724,
`docs/CAUSAL_MEASUREMENT_RESEARCH.md`). But the strict `>` is *also* why v4 scores
**0.000 against LWW's 1.000** on clean equal-weight sequential updates
(`docs/CONTRADICTION_PREREGISTRATION.md`). That is not a bug and not an oversight: it is
hysteresis, chosen, and the compensating lever is `correction` as a speech act
(`CORRECTION_MARGIN`, Unit D12). Any redesign that "fixes" the 0.000 by relaxing `>` is
throwing away the +0.786 as well.

---

## B5 · The single-active invariant

**Question.** Why does `_repair_actives` need to exist at all, given that
`_select_apply` already maintains the invariant?

**Read.** `store._recompute`, `store._repair_actives`, `store.active_for`.

The invariant: **at most one `VALIDATED` belief per `(subject, key)`** — the live belief
with the highest expectation. Every other live belief on that pair is `PROVISIONAL`.

**Predict first.**
1. `_select_apply` maintains the invariant on the write path. Name the two *other* paths
   that can break it, and what each does to leave a pair with zero or two actives.
2. `_repair_actives` only touches pairs where `actives != 1`. Why is leaving well-formed
   pairs alone a correctness requirement and not just an optimisation?
3. `_recompute` gives a **constitutional incumbent** the slot regardless of expectation.
   Construct the sequence where, without that clause, retracting an unrelated belief
   silently hands the core's slot to a challenger the kernel has been deliberately
   holding.

**Settles it.**
```
py -3 -m pytest tests/test_controller.py::test_at_most_one_active_per_key -v
py -3 -m pytest tests/test_retract.py::test_retract_preserves_single_active_invariant tests/test_retract.py::test_retract_cannot_demote_a_constitutional_incumbent -v
```

**Trap.** Invariants that hold on the write path are not invariants. Two of the three
paths that break this one (relabel-revival, retract-restore) came *later* than the
invariant did — which is the general shape of how this codebase acquires bugs, and why
`_repair_actives` is called after relabel on every entry point rather than only in
`observe`.

---

## B6 · Support and selective invalidation

**Question.** Explain, without hedging, why `relabel` computes a least fixpoint from the
grounded set instead of just checking "does this belief have a live parent?".

**Read.** `graph.py` — `Edge`, `SUPPORTING_EDGES`, `authority_parents`, `is_supported`,
and `relabel`. The `relabel` docstring is the specification; read it twice.

Two supporting edge types, justifying differently:
- `AUTHORITY_REQUIRED` — **alternative** justifications; any one live parent suffices.
- `DERIVED_FROM` — a **conjunctive premise set**; one dead premise stales the conclusion.
- `REASONING_SUPPORT` — carries no support at all.

**Predict first.**
1. Beliefs A and B justify each other and nothing else. Under "any live parent suffices",
   what happens? Under the least fixpoint? Which is correct, and why is that not a matter
   of taste?
2. A conclusion goes `STALE` when its premise is superseded. The superseder is then
   retracted, restoring the premise. What happens to the conclusion — and could a
   one-way stale-only pass ever produce that?
3. Revival sets a belief to `PROVISIONAL`, not to whatever it was. Who fixes that up,
   and what would go wrong if `relabel` restored `VALIDATED` directly?
4. `SUPERSEDED` and `REJECTED` are terminal — never revived. State the principle in one
   sentence (hint: it is about *why* they are out of force).

**Settles it.**
```
py -3 -m pytest tests/test_graph.py -v
```
Four tests: sound/complete on a fixed frame, multiple support survives losing one parent,
stale propagates down a chain, an independent belief is untouched.

**Trap — and the most useful single fact about this repo's methodology.** The
`naive_support` ablation (relabel replaced by the naive check) is the causal harness's
**positive control**: it craters W4 from 1.0 to 0.25, Δ +0.750. That number's job is not
to praise `relabel` — it is to prove the harness can detect a broken mechanism at all.
Paired with the negative control (`no_trace`, the debug ring buffer, which must read
exactly 0.000), it is what makes every *other* delta in the mechanism ledger admissible.
A measured delta from a harness whose controls did not land is not evidence. Carry that
into D13.

---

## B7 · The constitution: flag and hold

**Question.** Explain how a being can refuse a contradiction without either ignoring it
or being changed by it — and what that refusal costs.

**Read.** `kernel.py` (`Constitution`, `Conflict`, `record_conflict`, `_evict_weakest`,
`attempts_for`, `challenges_seen`), `store._hold_conflict`, `store.amend`, and
`genesis.py`.

**Predict first.**
1. A strong contradiction to a protected belief returns `CONSTITUTIONAL_HOLD`. What
   changed in the store? What changed in the constitution? Is the challenger's evidence
   lost?
2. Protection is per-`(subject, key)` **and** applies only to the belief in the active
   slot (`is_protected` vs `is_protected_pair`). Why both distinctions?
3. The ledger aggregates repeats from the same challenger. Show that this alone does
   **not** bound it. Now add the distinct-challenger cap (`_CONFLICTS_MAX = 64`) — what
   is the bound, and what does `_evict_weakest` preserve when it fires?
4. The ledger is bounded, so summing `count` under-reports total pressure. Which single
   integer fixes that, and why is "how much pressure did the core withstand" the
   constitution's whole story?
5. `genesis.GENESIS` has seven flat seeds and **no edges**. Given E4, why is flatness a
   design requirement rather than a coincidence?
6. `amend` retires the incumbent *even when the value is unchanged*. What goes wrong
   otherwise?

**Settles it.**
```
py -3 -m pytest tests/test_kernel.py tests/test_organism.py -v
```
14 + 8 tests. `test_a_flood_cannot_drown_out_a_second_challenger`,
`test_ledger_is_bounded_against_distinct_challengers_too`, and
`test_core_holds_under_sustained_contradiction` are the load-bearing ones.

**Trap.** The ledger *looked* bounded after repeats were aggregated, and wasn't — an
attacker sending a different value each turn grows it without limit, on a store that may
hold one belief. It is persisted to disk, which makes it the only unbounded structure in
a system whose entire premise is bounded resources. Found by E4 as a side effect of
measuring something else (`docs/CORE_PROBES.md` §E4). Both halves of the bound are
required; neither is sufficient.

---

### Synthesis exercise 1 — derive the stubbornness law

*Written, no code. Do this before Block C.*

From `truth.revise` (A1) and `_select_apply`'s strict `>` (B4) alone, derive how many
contrary turns it takes to flip an incumbent:

```
turns_to_flip = floor(established × incumbent_w / contrary_w) + 1
```

Then check it against `docs/CORE_PROBES.md` §D — exact in 6/6 weight regimes. Two things
to notice while you do it: the law is about **evidence mass**, not turn count (the
equal-weight sweep could not distinguish those, which is why the first published version
of the formula used `ceil` and matched only 3/6); and a being with *only* this rule has
no disposition at all — any belief, however long held, yields to one more assertion than
it received. **That is the argument for `is_protected` existing.** If you can write this
derivation down, you hold A1 and B4 together, which is most of the system.

---

# Block C — Living under bounds

*AIKR: Assumption of Insufficient Knowledge and Resources. This block is what it costs
to be a finite being that keeps running.*

## C8 · Attention, decay, and forgetting

**Question.** Given a store at capacity and a stream of fresh arrivals, say which
beliefs die and in what order — and why a decay rate alone cannot fix what a floor fixes.

**Read.** `budget.py` in full (`initial_priority`, `boost`, `decay`, `eviction_key`,
`_PRIORITY_FLOOR`, `FLOOR_CAP`, `floor_caps`, `EVIDENCE_FLOOR_K`, `evidence_floor`) and
`store._forget`. Background: `docs/ONA_CONTROL_NOTES.md`.

**Predict first.**
1. `eviction_key` is `(status_tier, priority)`, tiers
   `REJECTED −1 < SUPERSEDED/STALE 0 < PROVISIONAL 1 < VALIDATED 2`. Why is `REJECTED`
   below `SUPERSEDED` — what information does a never-valid belief lack that a
   once-true one has?
2. There are **two** floors and each cycle takes the max. Say what each one protects:
   the per-subject floor (`relation` 0.90, `user` 0.80) and the per-belief
   `evidence_floor = confidence × 0.5`.
3. A belief confirmed 50× at confidence .9967 sank to priority 1.5e-14 while a
   once-stated belief at confidence .50 sat at .45. Explain that from `decay` +
   `initial_priority` alone, and say what the being was therefore evicting.
4. `FLOOR_CAP = 8` per subject. Predict what class of beliefs an *uncapped* floor lets a
   verbose speaker accumulate, and what the cap costs the honest case. Then predict which
   beliefs die first when every priority has bottomed out on its floor.
5. In `_forget`, eviction deletes beliefs, then calls `relabel`, then prunes dead edges.
   Swap the last two and say exactly which cascade is lost.
6. Capacity is a **soft bound below the constitution** — if protected beliefs exceed
   capacity, protected wins. Is that the right call?

**Settles it.**
```
py -3 -m pytest tests/test_stability.py -v
py -3 experiments/horizon/floor_pressure.py
```
`test_evidence_outranks_recency_in_eviction`, `test_frequency_survives_without_recency`,
`test_floor_class_is_capped_per_subject`, and `test_constitution_survives_a_floor_flood`
are the four that encode the measured findings.

**Trap — three, all measured, all counterintuitive.**
- **A slower decay rate does not substitute for a floor.** It was tried first. Any
  exponential eventually falls below a steady stream of fresh arrivals — just later. The
  operative lever is a floor, and the floor's literal content is *"an agreement does not
  become less binding because time passed."*
- **An uncapped floor is a hardening target — but it was *not* the wipe.** The
  floor-pressure probe found that 40 stated-once claims from one attacker took
  self-survival 1.00 → 0.00, and the first reading was "the floor leaks". **That reading
  was wrong, and the counterfactual arm is what caught it:** with floors disabled
  entirely the attack wipes the same beliefs (floor attribution **+0.00**). Under slot
  pressure the eviction key ties and insertion order decides, so old stated-once
  knowledge dies first regardless — ordinary bounded forgetting, conflated with a floor
  leak. What the uncapped floor *did* do is give an unbounded class strict protection
  (floored share 0.78), which is why `FLOOR_CAP` landed anyway. Read `STUDY_NOTES.md` §9
  in full, including the §11 note that this mechanism description is itself now out of
  date: since `evidence_floor` landed, ties are *exact* rather than ~0, and the
  insertion-order tie-break decides 1.4% of victims under attack. **The reusable lesson
  is the shape, not the numbers: an instrument that does not isolate the mechanism will
  attribute an effect to whatever it happened to be looking at.** Same lesson as W1 and
  frequency in B6/D13.
- **The original `drift` result was a recency confound.** "Bounded forgetting keeps what
  it was told most" was retracted: 101 confirmations survive when re-asserted
  *periodically* (i.e. kept recent) and are evicted when front-loaded. Frequency without
  recency loses. The claim is marked RETRACTED in `docs/CORE_PROBES.md` §D rather than
  deleted — read it there.

Also worth holding: ONA priority/decay measures **+0.629 on *which* beliefs survive but
+0.000 on quality**. Verdict in the ledger is "operative, benefit unproven — the status
tier does the useful work." That is an honest open question, not a settled win.

---

## C9 · Contraction: repudiation is not contradiction

**Question.** State the difference between `retract` and `supersede` in one sentence, and
name three store-level consequences that follow from it.

**Read.** `store.retract`. Note `REJECTED`, the `superseded_by` restore loop, the
`_recompute` over affected pairs, and the constitutional guard.

**Predict first.**
1. "It changed" vs "you misheard me" — which is AGM revision and which is AGM
   contraction? Which status does each produce?
2. Retracting a belief restores what it wrongly superseded. Write the justification as a
   conditional: *if the displacer was never valid, then…*
3. The restored belief comes back as `PROVISIONAL`, not `VALIDATED`. Who decides the
   winner, and why not restore the old status directly?
4. Retract a belief that some other belief was derived from. Trace the cascade. Now
   retract the *conclusion* instead — what happens to the premises?
5. Constitutional beliefs cannot be retracted, only amended. Why is that asymmetry not
   arbitrary?

**Settles it.**
```
py -3 -m pytest tests/test_retract.py -v
```
11 tests, including `test_retract_restores_wrongly_superseded_belief`,
`test_rejected_is_evicted_before_other_history`, and `test_retraction_survives_persistence`.

**Trap.** This distinction is the one the Phase-5 model is contractually required not to
collapse — invariant 3 of `docs/PHASE5_MODEL_CONTRACT.md` §4. A model that routes "no, I
didn't say that" to `correct()` produces a store whose history is a lie: the repudiated
value sits in `SUPERSEDED` as something the being once truly held. The distinction is
cheap to preserve and impossible to reconstruct after the fact.

---

## C10 · Deduction, and the hole where the controller isn't

**Question.** Explain what `derive` gets *for free* by routing through the public
`observe`, and name the thing it deliberately does not do.

**Read.** `store.derive`, `truth.deduction`, and the `DERIVED_FROM` half of
`graph.relabel` (revisit B6).

**Predict first.**
1. `derive` calls `self.observe(..., provenance="inference")` rather than constructing a
   belief. List everything the conclusion therefore inherits.
2. Premises are conjunctive. Two premises, one dies — predict the conclusion's status.
   The premise is then restored by `retract` — predict again.
3. Chain three derivations. Confidence went 0.391 → 0.172 over a chain in the recorded
   run. Which property of `deduction` guarantees the direction of that drift?
4. A derivation whose conclusion contradicts a constitutional belief returns
   `(CONSTITUTIONAL_HOLD, None)`. Say in one sentence what that means about what this
   being can reason its way into.
5. Re-derive the same conclusion twice. What happens to the truth value, and to the
   edges?

**Settles it.**
```
py -3 -m pytest tests/test_inference.py -v
```
10 tests. `test_conclusion_stales_when_premise_superseded_and_revives_on_restore` and
`test_derivation_against_the_core_is_held_not_applied` are the two that carry the design.

**Trap.** `derive` exists; **nothing decides which derivations are worth attempting.**
That is deliberate — the docstring says so explicitly — and it is the largest unbuilt,
unmeasured piece in the whole system (`PHASE5_MODEL_CONTRACT.md` §2.6 and §7.4). Do not
read the presence of deduction as the presence of inference. Forward chaining under AIKR
pressure is an open control problem, and it is a *selection* problem, not a logic problem.

---

## C11 · Continuity: what survives a restart

**Question.** Say precisely what "the disposition survives" means, in terms of bytes on
disk.

**Read.** `persistence.py` (`to_dict`, `from_dict`, `save`, `load`, `load_session`,
`session_from_dict`, `SCHEMA_VERSION`) and `tests/test_organism.py`.

**Predict first.**
1. `save` writes to a temp file in the same directory, fsyncs, then `os.replace`. Given
   that `run.py` autosaves every turn, describe the failure this prevents.
2. JSON, not pickle — the stated reason is that a constitution should be auditable. What
   else does that buy, and what does it cost?
3. `from_dict` builds `Belief` with **keywords**. A positional build once silently
   shifted every field when `subject` was inserted. Which class of bug is that, and what
   makes it silent rather than loud?
4. `focus_key` and `awaiting_value_for` are not persisted; `last_belief_id` **is**.
   Justify that split in terms of what is memory and what is context.
5. `SCHEMA_VERSION = 2`, v1 still readable, missing `subject` defaults to `SELF`. Why
   does that need no migration script?

**Settles it.**
```
py -3 -m pytest tests/test_persistence.py tests/test_organism.py -v
py -3 examples/restart_demo.py
```
`test_restart_preserves_contradiction_ledger` and `test_amend_survives_restart` are the
organism-level ones: same holds, same refusal, same answer to "who are you", after
save/load.

**Trap.** Continuity here is *record* continuity, not experiential continuity, and the
docs are careful about that. What survives is a belief store plus one retraction handle.
The interesting claim — Organism Stage 0 — is narrower and stronger than it first sounds:
the being's *refusal of a contradiction* survives a restart, because the constitution and
its conflict ledger are both on disk.

---

### Synthesis exercise 2 — one turn at the state level

*Written, no code. Do this before Block D.*

A store already holds `favourite colour = blue` at weight 3. The turn is
`"actually my favourite colour is green"`. Without running anything, write down:

1. the parsed strength, and the weight it becomes under the correction-relative rule
   (`CORRECTION_MARGIN` in `layer.py`; read ahead to D12 if you need it);
2. the transition name;
3. the status of **both** beliefs afterwards, and the value of `superseded_by`;
4. the delta shape (`derive_delta`, positional);
5. what `relabel` does — and why;
6. the regret mode `classify_correction` returns, and why it must be computed *before*
   the observe;
7. each belief's priority after one `_forget` cycle, including which floor applies.

Then check it against `examples/stream_demo.py` and a scratch script over `BeliefLayer`.
Getting all seven right means you hold the core.

---

# Block D — Instruments and the seam

## D12 · The seam: what a model may touch

**Question.** Say why a hallucinating language model in front of this layer cannot
hallucinate a belief into memory.

**Read.** `view.py` (the read half — pure, mutation-free) and `layer.py` (the write half
— `tell`, `correct`, `seed`, `amend`, `retract`, `retract_key`, `derive`, plus
`what_is`, `why`, `core`, `everything`, `how_certain`, `challenges`). Then `regret.py`.

**Predict first.**
1. `view.py` was described as "the half of the seam that did not exist" — the write side
   was already parser-independent. What was `agent.py` doing that made it not so?
2. `CORRECTION_MARGIN = 2.0` lives in `layer.py`/`agent.py`, not in `perception.py`. The
   stated reason: a correction is a speech act whose force is *relative to the
   incumbent*, and that is a property of the store, not of the parser. Work out what
   would break if the parser emitted a fixed correction weight instead.
3. `is_core` (the slot) vs `is_core_belief` (this belief). Construct the case where
   confusing them mislabels a challenger as constitutional.
4. `regret.classify_correction` returns one of five modes. Why is `FIRST_CONTACT` never
   merged into `IGNORANCE` — what does the merge assume that is false?
5. The classifier records **evidence state, never verdicts**. Which analysis is thereby
   pushed offline, and what would a verdict written at classification time have to
   assume?
6. `layer.tell` computes the diagnosis *before* `store.observe`. Say why the ordering is
   load-bearing in one sentence.

**Settles it.**
```
py -3 -m pytest tests/test_layer.py tests/test_regret.py -v
py -3 experiments/regret/report.py experiments/regret/traces_scripted.jsonl
```

**Trap.** The seam's guarantee is **structural, not behavioural**. It is not that the
model is discouraged from writing bad beliefs — it is that the only write paths enforce
provenance weighting, correction-relative force, and constitutional hold, and generated
text never enters the store at all. Read `docs/PHASE5_MODEL_CONTRACT.md` §3 for the
permissions this buys the model, and §2 for the eight measured weaknesses the model is
supposed to cover in return. Then read §4: the three invariants (abstain rather than
guess; valence is not evidence; repudiation ≠ contradiction) are inherited, not optional.

---

## D13 · How to read a claim in this repo

**Question.** Given any number in `README.md`, say what would have to be true for it to
be admissible, and find the artifact that establishes it.

**Read.** `experiments/causal/run_causal.py` (the harness docstring is the method),
`ablations.py`, `workloads.py`, then `docs/CAUSAL_MEASUREMENT_RESEARCH.md` and the
mechanism ledger in `STUDY_NOTES.md` §3. Then `tests/test_conformance_mercy.py`.

**Predict first.**
1. The harness reports **two controls first**, and states that if either fails every
   other number is void. Name them and say what each rules out.
2. `Δ ≈ 0` was originally read as "this mechanism is inert". Frequency and provenance
   both measured 0.000 and both later measured +0.667. What was actually zero, and what
   is the general lesson about a null result from a single workload?
3. Conformance to Mercy v3 and RSI is checked at **test time** by reading their files —
   never imported. What does that buy, and what does it cost?
4. `docs/CORE_PROBES.md` contains claims marked RETRACTED rather than deleted. Argue for
   that convention against the obvious objection that it leaves wrong text in the repo.
5. Preregistration: `BENCHMARK_PREREGISTRATION.md`, `CONTRADICTION_PREREGISTRATION.md`,
   `PARSER_PREREGISTRATION.md`, and the dated in-file amendments in
   `MODEL_CONSTRUCTION.md`. What is the specific failure mode the dated-amendment rule
   prevents?

**Settles it.**
```
py -3 experiments/causal/run_causal.py
py -3 -m pytest tests/test_conformance_mercy.py -v
```
Read the controls at the top of the causal output before reading any delta below them.

**Trap — the one that has now recurred twice, through different doors.** A vetting layer
that looks principled can select exactly *against* the thing it is meant to admit. The
asymmetric-vet circularity (`docs/REGRET_RESEARCH.md` §3) came back through the corpus
critic prompt: c0 asked whether an utterance "actually says" the literal claim, while the
generator was explicitly instructed to produce phrasings that never name the key — so it
rejected 63% of rows, near-all false disagrees, keeping precisely the near-scaffold
phrasings the battery exists to avoid (`STUDY_NOTES.md` §27). The pinned lesson:
**any vet layer must be audited against real rejected rows before it filters at scale,
and its probe set must include the style the generator was told to produce.** This
generalises well past corpora — it is the shape of every filter that agrees with itself.

---

## When you are done

You should be able to answer, cold:

- what decides which of two rival beliefs is active, and what happens to the loser;
- why a belief can come back from `STALE` but never from `SUPERSEDED`;
- what a contradiction to the core does, and what it costs to hold;
- what dies first when memory is full, and which two floors change that;
- what `retract` restores and why `supersede` cannot restore it;
- what a derived belief inherits, and what nothing yet decides;
- what survives a restart, and what is dropped on purpose;
- and, for any number in the README, which artifact makes it admissible.

**What is deliberately not covered here:** the rule parser's internals (scheduled for
replacement — `perception.py`, `agent.py`'s cascade), the corpus and training stack
(`src/mercy_v4/parser/`, `docs/TRAINING_SPEC.md`, `docs/MODEL_CONSTRUCTION.md`), and
Phase-5 design work (`docs/PHASE5_MODEL_CONTRACT.md` §7's four open questions). The
seam in D12 is where this curriculum hands off to them.
