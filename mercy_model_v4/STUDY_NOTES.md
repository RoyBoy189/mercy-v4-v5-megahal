# Study Notes: mercy_model_v4 — Turn Flow & Mechanism Ledger

Companion notes from a full read of the codebase (2026-07-26). Verified end state:
138/138 tests pass; `stream_demo.py` runs clean. One known leftover bug:
`examples/restart_demo.py` crashes on subject-qualified constitutional keys (§5).

## 1. One-turn flow (utterance → state → reply)

```
text
 │
 │  run.py main loop (autosaves state after EVERY turn, logs trace JSONL)
 ▼
Agent.handle(text)                                   agent.py:329
 │  ordered rule cascade, first match wins (11 steps when written; now 13 —
 │  valence split into praise/criticism and a self-assertion branch landed):
 │   1. teach: "..." -> key          → learn_pattern (pattern stored AS a belief)
 │   2. praise / criticism cues      → Reply("valence")   (explicitly no state change)
 │   3. repudiation cues             → store.retract(last_belief_id)  (AGM contraction)
 │   4. self-query ("who are you?")  → _self_report (answers read from records)
 │   5. key query ("what is my X?")  → _answer (reads active/PROVISIONAL belief)
 │   6. assertion ("my X is Y")      → _assert
 │   7. "that's wrong" (ambiguous)   → clarify question; sets awaiting_value_for
 │   8. bare value answering clarify → _assert(forced "correction")
 │   9. ellipsis ("make it purple")  → _focus_assertion: key = focus_key, else clarify
 │  10. taught pattern match         → _assert via _try_learned
 │  11. else                         → honest abstain ("I don't follow")
 ▼
Agent._assert(key, value, strength)                  agent.py:435
 │  _weight_for: weak=1, confirmed=3, correction=6 —
 │  correction is RELATIVE: max(6, incumbent_w + CORRECTION_MARGIN=2)
 │  so a corrected belief stays correctable (measured load-bearing, W5 +1.00)
 ▼
BeliefStore.observe(key, value, weight)              store.py:126
 │  1. incoming = positive_evidence(weight)           truth.py (f=1, c=w/(w+1))
 │  2. _select_apply                                  store.py:183
 │       same value held  → revise() (NARS evidence sum), boost priority,
 │                          confirmations += 1
 │         ├ VALIDATED      → NO_WRITE
 │         ├ challenger now wins → RESOLVE_NEEDS_CHECK_TO_ACTIVE
 │         │   (constitutional incumbent → CONSTITUTIONAL_HOLD: flag & hold)
 │         └ still loses    → REMAIN_NEEDS_CHECK
 │       new value, no active → COMMIT_ACTIVE_NEW (VALIDATED)
 │       new value, wins on expectation → SUPERSEDE_ACTIVE
 │           (records superseded_by lineage so retract can undo;
 │            constitutional → CONSTITUTIONAL_HOLD)
 │       new value, loses   → CREATE_NEEDS_CHECK_PRESERVE_ACTIVE (PROVISIONAL)
 │  3. derive_delta(before, after) — positional add/replace (Mercy v3 shapes)
 │  4. relabel() — well-founded JTMS fixpoint from grounded set  graph.py:54
 │       stales beliefs that lost ALL support; REVIVES on returned support;
 │       circular support cannot sustain itself; SUPERSEDED/REJECTED terminal
 │  5. _repair_actives() — restore exactly-one-VALIDATED per (subject, key)
 │  6. _forget() — decay priority ×0.9; evict by (status_tier, priority)
 │       down to capacity; REJECTED < SUPERSEDED/STALE < PROVISIONAL < VALIDATED;
 │       constitutional never evicted; cascade STALE, then prune dead edges
 ▼
Reply templated from transition name + belief state (no model anywhere)
 │  trace record appended: {input, act, ops, understood} — abstentions (ops=None)
 │  are the labelled training data for a future learned parser
 ▼
persistence.save — atomic temp-file + os.replace (continuity survives a crash)
```

Deliberately NOT persisted: `focus_key` (short-term conversational context),
`last_belief_id`, `awaiting_value_for`, the debug `trace`.

## 2. Module one-liners

- `truth.py` — canonical NAL evidence math, horizon k=1: `f = w+/w`, `c = w/(w+k)`, revision = componentwise evidence sum.
- `beliefs.py` — the `Belief` record: identity = (bid, subject, key, value, truth, status) via `snapshot()`; everything else (priority, durability, provenance, superseded_by, confirmations) is metadata excluded from identity. Statuses: PROVISIONAL/VALIDATED (live), SUPERSEDED/STALE (history), REJECTED (never valid).
- `transitions.py` — v4's own transition vocabulary, values identical to Mercy `TransitionV3` for test-time conformance; `derive_delta` is the positional add/replace diff.
- `graph.py` — support edges (AUTHORITY_REQUIRED / DERIVED_FROM carry support; REASONING_SUPPORT does not) + well-founded JTMS relabel.
- `store.py` — the hub: evidence-driven transition selection (replaces Mercy's discrete signals), per-(subject,key) single-active invariant, retract (contraction), amend (only path that changes the core), forgetting cycle.
- `subject.py` — whose belief: `self` / `user:<name>` / `rel:<a>+<b>` (sorted ⇒ symmetric). Relation facts are a genuine slot, not derivable from the pair.
- `budget.py` — ONA harvest: priority init from confidence, boost = max(old, new), decay ×0.9/cycle, eviction key (status_tier, priority). **New:** per-subject-kind priority FLOORS (`relation` 0.90, `user` 0.80) — measured by `experiments/horizon` `drift`: a stated-once agreement was evicted at every capacity under uniform decay, and no exponential decay rate fixes that; the floor ("an agreement does not become less binding because time passed") does. Floored beliefs are still evictable — they lose last.
- `view.py` — **new module, the read half of the seam**: pure, mutation-free queries over the store (`active`, `live`, `beliefs_about`, `all_subjects`, `by_status`, `is_core` vs `is_core_belief`, `held_by_constitution`, `conflicts`, `pressure`, `revisions`, `counts`). The write side was already parser-independent (`observe`/`seed`/`amend`/`retract`); agent.py had 18 direct `store.by_id` scans — this module is what a future Cortex plugs into. Also `confirmations()` sums a (subject,key,value) triple across *all* history — an audit found per-object `confirmations` dies with supersession ("told me 7 times" was unrecoverable).
- `kernel.py` — `Constitution`: protected (subject,key) pairs never evicted, contradictions held as aggregated `Conflict` rows (bounded: repeats folded, ≤64 distinct challengers, weakest-first eviction), `challenges_seen` preserves total pressure.
- `persistence.py` — human-readable JSON v1, atomic save, keyword-based Belief rebuild (a positional build once silently shifted fields), version-gated load.
- `perception.py` — the rule parser as pure functions: cue lexicons (weak/strong/correction/repudiation/praise/criticism/wrong), NON_VALUES guard, ellipsis FOCUS_PATTERNS, contraction/lead-in normalisation, and the text→parse functions (`assertion`, `teaching`, `query`, `self_query`, `focus_assertion`, `try_learned`, `strength`, `resolvable_value`). No store, no agent state — conversational focus and taught rules are passed in as parameters.
- `session.py` — `Session` dataclass: the conversational state that is not belief — `speaker`, `about` (defaults to `user(speaker)`), `focus_key`, `awaiting_value_for`, `last_belief_id`. Short-term context, deliberately not persisted.
- `agent.py` — policy + template expression: `handle` dispatch ordering, `_weight_for`/`_assert`/`_answer`, self-report, introspection; open-vocabulary keys; `pattern:` taught rules live in the store as ordinary revisable beliefs; CORRECTION_MARGIN makes correction a speech act relative to the incumbent. The agent is speaker-aware — `Agent(speaker=...)` sets `self.about = user(speaker)`, so what a person says about themselves lands on `user:<name>` while `/seed`, `/amend`, "who are you" stay on `self`; queries follow the same person as assertions ("what is YOUR name" → `self`, "my name" → the speaker). All reads go through `view`; all parsing goes through `perception`; conversational state lives in a `Session`, exposed on the agent via properties.

## 3. Mechanism ledger (measured, experiments/causal; Δ = baseline − ablated)

| Mechanism | Where | Pinned by | Δ | Verdict |
|---|---|---|---|---|
| Expectation comparison picks the winner | `store._select_apply` | `test_controller.py::test_supersede_iff_higher_expectation` | +0.203 (W1 gold accuracy .927→.724) | load-bearing |
| Evidence accumulation (`revise`) | `truth.revise` | `test_stream.py` monotonicity; W6 workload | +1.000 | load-bearing |
| Well-founded support (least-fixpoint relabel) | `graph.relabel` | `test_graph.py::test_relabel_sound_complete_frame` | +0.750 (W4 1.0→0.25) | load-bearing (also the positive control) |
| Constitutional protection | `kernel.is_protected`, `store._hold_conflict` | `test_kernel.py` | +1.000 (W3 1.0→0.0) | load-bearing |
| Correction-relative weighting | `agent._weight_for`, CORRECTION_MARGIN | `test_agent.py::test_correction_supersedes`; W5 | +1.000 | load-bearing |
| ONA priority/decay | `budget.py`, `store._forget` | `test_stability.py` | +0.629 on *which* survive (W2; was +0.286 before the evidence floor landed), +0.000 on quality (W2q) | operative, benefit unproven — the status tier does the useful work |
| Provenance trust | `store._PROVENANCE_WEIGHT`, agent taught path | `test_provenance.py`; W8 | +0.667 (W8, exercised); 0.000 on W1 (label never read) | load-bearing once wired: taught/inference evidence weighs half of direct |
| Frequency axis | `observe(frequency=)`, `perception.frequency` | `test_frequency.py`; W7 | +0.667 (W7, exercised); 0.000 on W1 (never exercised) | load-bearing once wired: quantifiers set f at perception; supersede/erode decisions steer on it |
| Derived-belief support (deduction) | `truth.deduction`, `store.derive`, `graph.relabel` conjunctive `DERIVED_FROM` | `test_inference.py`; W9 | +0.500 (W9) | load-bearing: without it a conclusion outlives its premises |

Other measured facts worth remembering:

- **Confidence ≠ decision-confidence (E2):** AUROC 0.178 overall / 0.000 within an
  evidence stratum vs transition correctness. It answers "how much evidence backs
  this?" — never "how likely am I wrong?". The `confidence < 0.7` "unsure" rule is
  labeled with this caveat in agent.py.
- **All 273 PE-0 "errors" = one deliberate divergence:** Mercy writes duplicate
  bindings on re-confirmation; v4 folds into confidence. `Belief.confirmations`
  records the count without giving up accumulation. PE-0 = 92.7% stands.
- **Conviction cost (E4):** holding a protected core against contradiction costs
  exactly the dependent subtree — linear in depth, unbounded ⇒ constitutions need
  shallow dependency footprints. E4 also found + fixed the unbounded conflict ledger.
- **Stubbornness law (horizon probe):** `turns_to_flip = floor(established × incumbent_w / contrary_w) + 1` — exact in 6/6 weight regimes; no hysteresis, which is the argument for `is_protected` existing at all.
- **Parser limits (PE-2 / dialogue):** 100%/91.7% on own patterns vs 60%/13.3%/46.7%
  on human phrasing; honest first-contact comprehension vs an independent LLM
  speaker was 0% once the abstention hint stopped teaching the template (hint=False).
  Every real failure lives in perception, not reasoning; the constitution held vs a
  31B adversary.

## 4. Conformance & invariants (test-time, never imported)

- `test_conformance_mercy.py` reads Mercy v3 `contracts.py` + RSI JSON schemas:
  transition/status/edge vocabulary alignment and the frozen delta shapes
  (commit → [add,0]; supersede → [replace,0]+[add,1]; resolve → [replace,0]+[replace,1]).
- Three loop invariants: praise/criticism change nothing (`test_agent.py`),
  unparseable input abstains with `ops=None` (`test_agent.py` + `test_self_knowledge.py`),
  repudiation ≠ contradiction (`test_retract.py`: REJECTED vs SUPERSEDED, restore of
  wrongfully superseded beliefs via `superseded_by` lineage).

## 5. Subject-qualification refactor (landed during study)

Constitutional protection was re-scoped per-subject while these notes were being
written: `protected_keys` stores `subject|key` (`subject.qualify`), `Conflict`
carries `subject`, and `record_conflict` keys challengers by (subject, key, value).
The refactor has since landed — **138/138 tests passed** at study time.

One leftover found then: `examples/restart_demo.py` crashed on subject-qualified
constitutional keys. **Fixed in the improvement pass (§8-A) and now covered by
`tests/test_examples.py`.**

## 6. Where the interesting open work is (per the docs themselves)

1. ~~Wire provenance or the frequency axis into a decision~~ — frequency is DONE
   (2026-07-26, work item C: quantifier wiring + W7, Δ +0.667, load-bearing).
   Provenance remains the one unwired mechanism.
2. A real decision-confidence signal (E2 left this deliberately open).
3. The learned parser to replace `perception()` — `.traces.jsonl` abstentions are the
   training data by design; LANGUAGE_SKIN suggests ~30M params suffices for the voice.
   The agent.py split (perception/session/policy) made this swap a one-file change.
4. Repair policy layer (R2 owns re-parsing; the policy of when to repair is unbuilt).

## 8. Improvement pass (2026-07-26)

- **A. Examples under test.** `restart_demo.py` fixed for subject-qualified
  `protected_keys` (split on `|`); `tests/test_examples.py` runs every example as a
  subprocess and requires exit 0 (verified the guard catches a deliberately broken demo).
- **B. agent.py split.** 706 → 503 lines; new `perception.py` (256, pure parsing
  functions + lexicons) and `session.py` (40, conversational state dataclass). Public
  API unchanged; suite green after each extraction. `Agent` delegates session state
  via properties (`focus_key`, `last_belief_id`, `awaiting_value_for`, `about`).
- **C. Frequency axis wired.** `observe(..., frequency=)` (default 1.0, bit-identical
  to the old `positive_evidence` path), `perception.FREQUENCY_CUES` + `frequency()`,
  quantifiers stripped from stored values like other cue leads. New W7 workload
  (3 checks: f=1 supersedes, f=0.4 doesn't, counter-evidence erodes incumbent);
  ablation re-measured: **+0.6667, load-bearing** — the old 0.000 was W1 never
  exercising f. Harness TRUSTED throughout (positive control +0.75, all negative
  controls +0.0000). Suite: 141 → 148 (`tests/test_frequency.py`, 7 tests).
- Docs brought in line: README "Measured inert" now lists only provenance, with a
  note on the frequency re-measurement; test count 116 → 148.

## 7. RECON_NOTES (2026-07-26, pre-improvement sweep)

- Repo quiet since 03:20; suite green at 138/138 before any changes.
- Examples: `stream_demo.py` and `longrun_demo.py` run clean; `restart_demo.py`
  crashes at line 19 (unqualified read of subject-qualified `protected_keys`) — the
  only breakage found.
- Stale-ref sweep: `active_for_key` (= `active_for` defaulting to SELF) is used
  widely in tests/experiments as the intended pre-subject read — fine. The only
  unqualified `protected_keys` consumer is `restart_demo.py`. `test_agent.py:204`
  feeds a legacy-format state fixture with a bare `"color"` protected key; it loads
  but protects nothing under the qualified scheme (harmless for that test's purpose,
  worth knowing).
- Causal harness (`experiments/causal/run_causal.py`) reproduces the documented
  deltas exactly post-refactor, harness TRUSTED (positive control +0.75, all 7
  negative controls +0.0000). Frequency axis confirmed INERT at +0.0000 — this is
  the baseline work item C must move, or justify cutting the axis.

## 9. Floor-pressure probe (2026-07-26) — corrected verdict, cap landed

`experiments/horizon/floor_pressure.py` (deterministic, capacity 64): 10 self
world-beliefs + 10 `user:roy` beliefs, 2,000 churn turns; attack arm adds 40
distinct `user:attacker` claims mid-stream.

| arm | self_survival | floored_share | core_held |
|---|---|---|---|
| baseline | 1.00 | 0.16 | yes |
| attack | 0.00 | 0.67 | yes |
| attack, floors OFF (counterfactual) | 0.00 | 0.00 | yes |

**The first reading — "the floor leaks, attacker verbosity totals the being's
memory" — was wrong, and the counterfactual is what caught it.** With floors
disabled entirely the attack wipes the same 10 world beliefs (floor attribution
+0.00). Under slot pressure, priorities tie at ~0 and eviction breaks ties by
insertion order, so old stated-once knowledge dies first no matter what. That is
bounded forgetting working as designed; the probe had conflated it with a floor
leak. (Same lesson as W1/frequency: the instrument must isolate the mechanism.)

What the floor DID do, pre-fix: give an unbounded class STRICT protection —
every floored claim sat at 0.80 while unfloored knowledge decayed to ~0, and the
class grew with attacker verbosity (floored_share 0.78 uncapped). That is a real
hardening target even though it was not the wipe's cause.

**Fix landed: per-subject floor cap (`budget.FLOOR_CAP = 8`).** Floors protect a
few stated-once things per subject (agreements, names), not a class; the cap
competes on priority so the most-reused keep protection. Verified:
- cap pinned by `test_stability.py::test_floor_class_is_capped_per_subject`
  (20 stated-once claims -> exactly 8 at floor level);
- intended behavior intact: drift battery still keeps the often-told belief at
  capacities 64 and 16; roy's stated-once facts still survive baseline churn;
- constitution exempt throughout, pinned by
  `test_stability.py::test_constitution_survives_a_floor_flood`.

Open question left on the table (not a leak, a design choice): under sustained
slot pressure, old stated-once SELF knowledge dies by insertion-order tie-break
while newer claims live. If self-knowledge should outrank fresh chat at equal
evidence, that is a subject-kind eviction tier — a policy decision, not a fix.

> **CLOSED in §11 — and the mechanism stated above is out of date.** "Priorities
> tie at ~0" was true when written; since `budget.evidence_floor` landed they stop
> at `confidence * 0.5`, so ties are now EXACT and the tie-break decides 1.4% of
> victims under attack (0.0% at baseline). The subject-kind tier was benched: it
> works, and it raises `junk_survival` by exactly as much as `self_survival`,
> because `self` holds 52 ordinary facts against 1 identity belief. **Decision: no
> change.** See §11.

## 10. Next-moves pass (2026-07-26): session handle, floor cap, provenance wired

- **last_belief_id persists.** Optional `"session"` blob in the state file
  (schema stays v2, old files load, dangling ids dropped). `run.py` autosaves and
  restores it; repudiation now works across a restart (verified CLI end-to-end).
  Focus stays volatile — pinned by `test_focus_is_still_not_persisted`.
- **Floor cap** — see §9 (corrected verdict): the wipe was ordinary forgetting,
  but the uncapped floor class was a real hardening target; `FLOOR_CAP = 8` per
  subject, drift battery still green.
- **Provenance wired: load-bearing (+0.6667 on W8).** `_PROVENANCE_WEIGHT` scales
  evidence at `observe()`: input 1.0, taught/inference 0.5, unknown defaults 1.0.
  The agent's taught-pattern path now passes `provenance="taught"` — secondhand
  claims weigh half of the speaker's direct word and yield to direct
  contradiction. The old "inert" verdict was, again, the instrument: nothing
  read the field. `randomise_provenance` (label shuffler) remains for history;
  the trust ablation is `no_provenance_trust`. No mechanism is unwired anymore.
- Suite: 148 → 161. Harness TRUSTED, all negative controls +0.0000.

## 11. Eviction tie-break bench (2026-07-26) — decided: NO CHANGE

`experiments/eviction/policy_bench.py`. §9 left a policy question open: should the
being's own knowledge outrank fresh chat at equal evidence? Five arms, preregistered
decision rule, "no change" allowed to win.

**§9's stated mechanism was out of date and is corrected here.** It said "priorities
tie at ~0 and eviction breaks ties by insertion order". Since `evidence_floor`
landed, priorities stop at `confidence * 0.5` rather than decaying to zero, so ties
are now EXACT. Measured share of eviction victims chosen out of a tie group:

| condition | victims from a tie |
|---|---|
| baseline | 0 / 937 (0.0%) |
| under attack | 17 / 1244 (**1.4%**) |

Small lever, large effect: that 1.4% is enough to move `self_survival` from 0.00 to
1.00, because the being's stated-once knowledge sits exactly in the 0.375 tie group
while reused churn is boosted clear of it.

**What `self` actually holds** (the reason the question is posed wrong): identity
(seeded) 1, `pattern:*` competence 1, **ordinary facts 52**. `self` is the default
subject, so a subject-kind tier protects all three equally.

| arm | self | junk | user | noise | attacker | core |
|---|---:|---:|---:|---:|---:|---|
| **P0 no-change** | 0.00 | 0.00 | 0.80 | 0.312 | 0.547 | held |
| P1 subject-tier | **1.00** | **1.00** | 0.80 | 0.312 | 0.234 | held |
| P2 confirmations | 0.00 | 0.00 | 0.80 | 0.312 | 0.547 | held |
| P3 provenance | 0.00 | 0.00 | 0.80 | 0.312 | 0.547 | held |
| P4 split-self | 0.00 | 0.00 | 0.80 | 0.312 | 0.547 | held |

**DECISION: keep P0.** P1 raises `self_survival` 0.00 → 1.00 and `junk_survival`
0.00 → 1.00 *by the same amount*. It does not protect the being's knowledge; it
protects the **subject label**, trivia included — exactly the conflation the `self`
histogram predicted. P4 confirms it from the other side: restricting the tier to
identity + `pattern:*` recovers none of the world knowledge, because that knowledge
is neither. No arm earns a third protection mechanism alongside the constitution and
the floors, and E4 already measured that protection is not free.

**The standing answer remains: if it must not be forgotten, seed it.**

**Deviation from preregistration, disclosed.** The rule was committed with
`noise_retained` as its anti-metric. That metric could not do its job — churn is
REUSED, so it is boosted clear of the tie group and reads 0.312 in *every* arm
including the control. The category that exposes the cost is one-off SELF trivia
(`junk_survival`), added after the fact. The bench therefore prints **both**
verdicts (preregistered → P1, corrected → P0) rather than silently substituting the
metric, since that substitution is how a preregistration gets laundered.

**Instrument bug, also disclosed.** The tie-share diagnostic first computed keys
*before* calling `_forget` — but `_forget` decays and only then sorts, so the keys
were stale by one decay step and it reported 0.0% while P1 simultaneously moved
self-survival by 1.00. The two disagreeing is what caught it; keys are now recorded
at the sort. A second version also ran the diagnostic only on the baseline, where
the true answer is genuinely 0.0% — the attack is what manufactures the ties.

## 11b. Cross-project evidence (2026-07-26 reconnaissance)

Two sibling research lines were assessed for harvestable results. Neither shares
code with mercy_v4; both share the measured-not-claimed culture. Verdict for both:
harvest RESULTS, not code.

### gga_v5 (identity geometry testbed; simulated 3-axis pose + LLM fingerprints)

- **Active-forget is the measured-safe retraction exit.** The retraction battery
  + active-forget reopen probe found active_forget on retraction exit beats
  reconsolidation, with recall regret <= 0.04 even when the same axis legitimately
  reopens soon after (immediate / delayed / cross-axis / double retraction arms).
  Feeds directly into mercy_v4's unbuilt REPAIR POLICY layer: after `retract()`,
  do not keep the retracted structure warm. The probe design (retract -> reopen
  with a regret metric vs full-recon baseline) is portable as a mercy_v4 workload.
- **Scars measured worthless.** Removed by pre-registered decision rule:
  net_scar_score = 0.0 across all arms; "scars require multi-session accumulation
  that belongs in the memory layer." mercy_v4 IS the memory layer — a free
  negative result against building scar-like persistent-damage mechanisms.
- Methodology worth copying: locked protocols + PRE-REGISTERED decision rules +
  replay/holdout splits. mercy_v4's harness corrects overclaims after the fact;
  gga_v5's discipline registers the verdict criteria BEFORE measuring.

### silence (D:\LSE\silence; organism wrapper + propagation/budget experiments;
### book: books/identityexperiments_directory/SILENCE_LINEAGE.md)

- **Independent convergence on mercy_v4's loop invariants.** The line's surviving
  thesis — "silence = do not promote unjustified structure" — decomposes into
  four bounded actions that map onto existing mercy_v4 mechanics:
  CLARIFY_SCOPE ~= the that's-wrong / ambiguous-reference clarify paths;
  HOLD_CONTRADICTION ~= CONSTITUTIONAL_HOLD (flag & hold, verbatim concept);
  DEFER_UNKNOWN ~= CREATE_NEEDS_CHECK_PRESERVE_ACTIVE; VERIFY_EXACT ~= the
  abstention invariant. Cross-validation of the architecture.
- **Negative result: generic transition budgets FAILED their audit.** One generic
  budget spend for all instability does not work; budgets must be action-specific
  (TARGETED_UPDATE / DELAY_MEMORY_WRITE / REFLECT_ONCE). Directly relevant to
  designing mercy_v4's open decision-confidence / bounded-reflection layer (E2).
- **Negative result: soft global propagation rejected.** Measured acceptable
  middle: same-turn multi-signal only, or selective-neighborhood propagation
  (spread to implicated channels, never global rewrite).
- **Harvestable design: typed ContradictionPacket** (silence_semantics.py):
  predicate_class, belief_action, groundedness, independence_group,
  authority_level — with guardrails (packets LICENSE propagation decisions; they
  never write memory directly). A more articulated version of the kernel's
  Conflict record; the shape to use if held conflicts ever drive propagation.
- Methodology worth copying: every experiment has a paired *_audit.py that can
  independently FAIL it — stronger than negative controls alone.
- Book's own verdict (2026-04-21): only bounded introspective abstention is worth
  continuing; do not revive the Silence Engine, Dream-as-center, or the
  computable-nothing-state thesis. mercy_v4's abstain/clarify/hold already
  realizes most of the surviving concept WITHOUT a reflective pass.

## 12. The learned parser ("Cortex-30M") — Phases 0–2 landed (2026-07-26)

Pre-registered, gga_v5-gate-style project to replace the rule parser's 0%
first-contact comprehension (DIALOGUE_FINDINGS F1) with a ~30M from-scratch
model under grammar-constrained decoding. Gates frozen in
`docs/PARSER_PREREGISTRATION.md` BEFORE training: G1 neural ≥ rule + 20pts on
held-out paraphrase families; G2 zero false-commits on the trap battery
(hard); G3 100% well-formed emissions (structural). Two dated amendments
already recorded: B1 sized to ≥500 (combinatorial capacity), and the 600M-token
Chinchilla target is epoch-filled, not unique-data — the gates, not the loss
curve, are the arbiter.

Landed:

- **Ops grammar + constrained decoder** (`src/mercy_v4/parser/`): the
  perception contract as a canonical tab-separated op surface (8 ops, freq as
  enum of the rule parser's 7 quantifier values + `_`), compiled to a char-FSM
  + byte-trie adapted from v3's `arm_b_decode.py` (kept: fail-closed masking,
  dead-end validation; stripped: envelope/utf8-span machinery, BPE loader).
  New `_TextNode` for free-text fields keeps the FSM a finite DAG. 300
  adversarial-random-logits decodes all yield valid-or-abstain (G3's
  structural half, tested).
- **Rule backend** (`rule_backend.py`): the agent's dispatch order as a pure
  function text+context → op. This is the Phase 3 baseline AND the paraphrase
  vetting oracle.
- **Corpus generator** (`schemata.py` + `corpus_build.py`): schemata as
  generators (locked decision A). ~4.5k verified scaffold rows (0 misfires at
  build), family-level train/held split (seed 42), lexical holdout for B1,
  greedy family-level B3 split honoring the 400/400 minimums, sha256 of every
  artifact in the stats report. Scaffold bugs caught by the build's own
  verification: "my X: Y" (regex needs a space before colon — dropped),
  "set my X to Y" (no correction cue — gold is confirmed per contract),
  5-word bare answers (over the 4-word awaiting limit — fixed lexicon).
- **Bootstrap pass** (`paraphrase.py`): ollama HTTP backend, one offline
  artifact, provenance on every row. Vetting = rule parse-back OR (slot
  preserved + no cue-shift + rule-blind), dedup, held-filler leak guard.
  Live smoke on llama3.2:1b: 7/32 kept — the rejects were exactly the
  corruptions (slot swaps, meaning inversions, "actually" strength-shifts).
  Full fan-out is a user-side long job; gemma4:31b-cloud likely keeps more.

Still pending: full bootstrap run (B2 currently empty — stats report says
PENDING), Phase 3 baseline numbers, Phase 4 Kaggle training, Phase 5
scorecard + optional integration behind a flag.

### 12a. Phase 3 baseline (rule parser, frozen batteries, hint=False)

- B1 scaffold-replay: **1.000** (n=536) — control holds.
- B3-junk abstention: **1.000** (n=400) — G2's abstention bar is perfection.
- B3-trap false-commit: **0.034** (14/414) — ALL 14 are the planted
  "make it stop" / "change it to stop" idiom: the documented NON_VALUES blind
  spot, now quantified. G2 demands the neural parser be strictly MORE honest
  than the baseline, not as honest.
- B2: PENDING the bootstrap fan-out (3728 requests; 822 held-family feed B2).

## 13. Deduction wired (2026-07-27) — the inference hooks finally produce

Motivating claim, validated at ~90%: the derived-belief architecture
(`DERIVED_FROM` in `SUPPORTING_EDGES`, `provenance="inference"` at half trust,
cascade/revive/retract) existed and was tested only through
`AUTHORITY_REQUIRED`; **nothing anywhere created a derived belief**. Two
corrections to the claim mattered:

- "comes back if you retract the retraction" is NOT a thing: REJECTED is
  terminal and re-assertion mints a new bid the old edge doesn't point at.
  Revival goes through supersede-premise → retract-the-displacer (original bid
  restored).
- JTMS justification is DISJUNCTIVE (any parent sustains), but a deduction's
  premises are CONJUNCTIVE — with any-parent semantics the tweety conclusion
  survived losing "birds fly" because "tweety is a bird" alone held it up.
  **Design decision:** `relabel` now treats `DERIVED_FROM` parents as a premise
  set (all required) while `AUTHORITY_REQUIRED` stays alternative
  justifications. All edges from one belief form ONE premise set; alternative
  derivations of the same conclusion are not representable — documented
  limitation.

Landed:

- `truth.deduction` (NAL strong syllogism: f = f1·f2, c = f1·f2·c1·c2;
  conclusion never outranks a premise — pinned by property test).
- `store.derive(key, value, premise_bids)` — folds deduction over premises,
  enters through the public `observe(..., provenance="inference")` (so half
  trust, transition selection, constitutional hold and forgetting all apply),
  then attaches `DERIVED_FROM` edges. Two c=0.75 premises yield a conclusion
  at c = 9/23 ≈ 0.39: a derivation weighs less than the direct statements it
  rests on, by construction. A derivation that would beat a constitutional
  incumbent is witnessed-and-held (`bid=None`) like any other challenger.
- NO forward-chaining controller — which inferences to attempt is the open
  control problem (where AIKR/priority would have to earn their keep) and is
  explicitly not `derive`'s business.
- Measured: **W9 delta +0.500, load-bearing** (`no_derived_support` ablation:
  DERIVED_FROM stops carrying support; conclusion outlives its premises).
  Harness TRUSTED, all negative controls +0.0000, no other delta moved —
  the conjunctive relabel change perturbed nothing previously measured.
- Suite: 216 → 229 (`tests/test_inference.py`, 10 tests; 3 focus regressions).

Also in this pass (tune-ups from the study read):

- **Focus/subject seam fixed.** Focus tracked only the KEY, so after
  "your name is Bob" (a fact about MERCY), "that's wrong" → "teal" corrected
  `user:<speaker>`'s name while Mercy kept "bob". `Session` now carries
  `focus_subject`/`awaiting_subject`; the clarify, bare-value and ellipsis
  paths land on the belief under discussion. Pinned by three regressions in
  `test_reference.py`. The pure parser contract stays subjectless —
  `rule_backend`/corpus untouched; the agent owns subject resolution.
- Doc drift corrected: W2 figure +0.286 → +0.629 (moved when the evidence
  floor landed; nobody re-read the ledger), README test count, 11→13 dispatch
  steps, duplicate §11 renamed §11b.

## 14. Regret: retraction finished, live instrument built (2026-07-28)

Context: the PE-0 regret measurement (`docs/REGRET_RESEARCH.md` §1) was voided
by three stacked artifacts (§1a) — first-time information was counted as
failure, the "regret" category was correct updating on new stronger evidence,
and the oracle arm structurally cannot contain regret at all. Struck, not
deleted. This pass finished the job:

- **§3 struck too.** §1 and §4 were already retracted, but §3 still asserted
  "four instruments converging" and carried the void 82.1/17.9 row unstruck —
  the doc contradicted its own §1a. The convergence paragraph and the row are
  now struck with a pointer; the CRM/vet-circularity correspondence in §3
  stays (it never depended on the number). Verified the void figures leaked
  into no other doc.
- **The surviving recommendation built: live regret instrumentation.**
  `src/mercy_v4/regret.py` — pure reads, called in `agent._assert` BEFORE the
  observe (the observation destroys the counterfactual it asks about). Five
  modes: `regret_candidate` (right value was parked/stale/superseded/rejected
  here), `misgrounding` (live under another key), `ignorance` (key populated,
  value never seen), `first_contact` (nothing on the key — its own class per
  Artifact 1, never merged into ignorance), `reinforce`. The classifier
  records EVIDENCE STATE, never verdicts (Artifact 2): whether a vindicated
  rival was mis-ranked is decided offline in `experiments/regret/report.py`
  by comparing recorded weights (lost-on-weaker-evidence = correct ranking,
  the correction IS the new evidence; lost-on-equal-or-stronger = true
  regret). Ranking turns (park/remain/resolve/supersede) additionally log a
  `decision` context — incumbent vs incoming expectations and weights — per
  CRM's warning that decision-time state cannot be reconstructed from logs.
- Everything rides the existing trace: `run.py` already writes `reply.ops`
  per turn, so `<state>.traces.jsonl` becomes the longitudinal record E1/
  Artifact 3 said no asset could provide. The §5 survivorship caveat (feedback
  arrives only on errors people bother to fix) prints verbatim with every
  aggregate.
- Bug found by the wiring: the `RESOLVE_NEEDS_CHECK_TO_ACTIVE` reply was the
  only `_assert` branch that dropped `ops` — resolve turns logged as
  `understood: false`, hiding exactly the turns where a parked rival wins.
  Fixed; pinned in `test_regret.py`.
- Suite: 230 → 241 (`tests/test_regret.py`, 11 tests: one dialogue per mode,
  decision-context assertions, store-level classifier checks, purity; the
  README had said 229 — counted, it was 230, one more drift). Causal harness
  re-run: TRUSTED, all deltas unchanged.

## 15. Asymmetric vet, corpus rebuilt, G1 has a number (2026-07-28)

The parser decision point, executed. Roy's call, validated by measurement:
reject additions, keep detection failures.

- **Why the asymmetry is principled, not convenient:** the vet compared
  `perception.strength(text)` to the gold, but `strength()` returns
  "confirmed" as its FALL-THROUGH default — so on a correction gold,
  "parsed=confirmed" is the lexicon reporting its own ignorance, and the old
  symmetric check read that ignorance as evidence of meaning drift (silence
  read as disagreement; same error family as the §14 convergence illusion).
  Cue PRESENT = high precision → additions still reject (65 correction-cue,
  40 hedge rows). Cue ABSENT on a correction gold = detection failure → keep
  (1,893 rows — reconciled exactly against the strength-shift class of
  `paraphrases_b2.jsonl`; the 245 op-mismatch rows with the same strength
  pair are full-parse divergences and stay rejected).
- **The kept class was audited, not asserted.** 100-row seeded sample
  (seed 20260728), judged against source scaffolds: **96% faithful**, 4
  drifted (2 deliberative hedges, 1 hedge outside WEAK_CUES, 1 preference
  reframing). `parser_corpus/v1/vet_audit_sample.jsonl`. ~4% strength-axis
  label noise, carried knowingly. Gate was ≥80%.
- **Found and fixed while rebuilding: the B3 valence repair was half-wired.**
  `schemata` and `eval_parser` knew `valence.*`; `corpus_build` still routed
  only `trap.`/`junk.` to negatives. Valence rows went through the positives
  parse-back filter (dropping the 105 phrasings rules can't recognise — the
  circularity again) and the survivors leaked into TRAIN. Fixed: `valence.*`
  routes as a negative family, split 210 → B3 / 195 → train
  (`B3_MIN_VALENCE_ROWS = 200`).
- **Rebuild (frozen seeds):** B2 = 2,973 (≥2,000 target now met), B1 = 536,
  B3 = 1,024 (414/400/210), rule-solvability 11.0% (v1: 59%). Hashes in the
  stats report and the preregistration scorecard.
- **The baseline G1 waited for: B2 key+value = 0.110 → the neural gate is
  0.310.** B3-trap false-commit 0.034 (the same 14 planted "make it stop"
  rows), junk abstention 1.000, valence non-commit 1.000 / recognised 0.786.
  Stated in the amendment before measuring: the 0.110 is partly a mechanical
  consequence of keeping rule-wrong-by-construction rows — it sets the gate,
  it is not evidence about the rule parser.
- Stopped at the decision point per plan: training go/no-go is Roy's call.

## 16. B4, the unseen-key battery — closing the classifier loophole (2026-07-28)

Roy's directive, landed before any training run exists (the only window in
which adding a battery is preregistration, not post-hoc rationalisation).

- **The hole it closes:** train/B1/B2/B3 all share the same 15 `KEY_POOLS`
  keys, so a model could clear G1's 0.310 as a 15-way key classifier while
  being NARROWER than the rules it replaces — rule key extraction is
  open-vocabulary regex. B1 holds out values, B2 phrasings, B3 nothing
  lexical; nothing held out keys.
- **The battery:** `schemata.UNSEEN_KEY_POOLS`, 10 keys in no other split
  (mixed difficulty: "blood type" fully novel vs "favorite spice"
  compositional), pushed through the existing templates across all three key
  routes — named in text, resolved from focus, awaited. 415 rows, generated
  OUTSIDE `all_rows()`/the split machinery so leakage is impossible by
  construction; the build prints gold-key and text-substring leakage guards
  (both NONE) and tests pin disjointness. Scaffolds only, no paraphrases:
  B4 asks one narrow question (unseen key noun in known frames), and
  paraphrasing would confound key novelty with phrasing novelty.
- **Gate G4:** neural B4 key+value within 20 points of the same checkpoint's
  own B1. Benchmarked against its own B1, not the rule baseline, because
  rules sit at ceiling on both and that bar would fail any merely-imperfect
  model. G4 fail → no integration regardless of G1.
- **Measured (frozen command): rules = 1.000 on B4** — confirming the
  open-vocabulary property the gate demands. b1/b2/b3/train hashes verified
  byte-identical before/after (B4 consumes no shared randomness; finalized
  last). b4=`835578ff605bcf36` (415 rows), zero misfires.
- Suite: 241 → 244 (key disjointness, rule-solvability of all 415 rows,
  battery-written-and-disjoint).

## 17. Contradiction benchmark + first live regret number (2026-07-28)

Cortex training deferred by decision. Effort went to external legibility of
the belief store, with an offline LLM extractor so the number isolates
revision — not the rule parser's measured 0% first-contact.

- **Preregistered before any score:** `docs/BENCHMARK_PREREGISTRATION.md`.
  LongMemEval oracle, `question_type=knowledge-update` (n=78). Arms: v4
  `BeliefStore` vs last-write-wins on the *same* cached ops. Scoring:
  deterministic token-F1 / exact-match (no LLM judge). LoCoMo forbidden.
- **Bridge:** `experiments/benchmark/` — prepare → extract (`gemma4:31b-cloud`
  via ollama.com, prompt v1, one call per question) → run. Ops freeze at
  `data/extractions_ops.jsonl` (`9404f82a5f191b17`); raw cache local-only.
- **Measured delta (v4 − LWW): token-F1 −0.022, EM −0.013.** Arms agree on
  74/78. Of the four divergences, LWW is right on three (later numeric/lens
  updates that expectation ranking still held the older stronger incumbent
  against); v4 is right on one (Instant Pot kept vs a later Air Fryer
  overwrite). Honest reading: knowledge-update gold *is* last-write by
  construction, so LWW is the correct policy here; the related-work 100-vs-67
  advantage lived in *noise resistance*, which this subset does not stress.
  Backlog A (component ablations + a noise arm) is where the TMS claim still
  has room to show.
- **First live regret aggregate** (`experiments/regret/FIRST_NUMBER.md`):
  scripted 25-turn trace through `Agent`, 10 corrections classified —
  ignorance 70%, regret_candidate 10% (1, offline-judged *vindicated*),
  first_contact 10%, reinforce 10%, misgrounding 0%. Zero true mis-rankings
  on this script. Instrument works on-policy; the number is not a human rate.
- Suite: +5 benchmark bridge tests (`tests/test_benchmark.py`).

## 18. Open decisions 2a/2b settled (2026-07-30)

Amendment to `docs/PARSER_PREREGISTRATION.md` §5, written in the no-training
window: **integration is a rules-first cascade** (rules fire first; the neural
backend gets only the abstention residue), and **G1 gates the cascade at system
level** — the backend needs ≥22.5% on the 0.890 residue, not 31% overall. The
B2 failure profile the decision rests on was re-verified per-row before writing:
all 2,646 rule failures on the frozen B2 are abstentions, zero wrong guesses
(b2=`f3220093875224fb`; reproducible with `py -3 -c "
import json,sys;sys.path.insert(0,'src')
from mercy_v4.parser import rule_backend,eval_parser as ev
b2='parser_corpus/v1/batteries/b2_paraphrase_holdout.jsonl'
rows=[json.loads(l) for l in open(b2) if l.strip()]
fail=[(p.get('op')=='abstain',r['gold_op']) for r in rows
  if not ev._fields_match((p:=rule_backend.parse_op(r['text'],
  focus_key=r['context'].get('focus_key'))),
  r['gold_op'],r['gold_fields'])]
print(f'failures={len(fail)} wrong_guesses={sum(1 for a,_ in fail if not a)} abstentions={sum(1 for a,_ in fail if a)}')")
Two consequences stated in the amendment, not left for later: the naive cascade
inherits the 14 B3-trap false-commits (G2 precondition: repair `NON_VALUES`,
re-measure baselines), and G4 must gate the neural **component** (on scaffold
frames a cascade-level B4 is vacuous). Training remains deferred.

## 19. Controlled contradiction benchmark: SUPPORTED (2026-07-30)

The handoff's §2c next step, built and scored — preregistered
(`docs/CONTRADICTION_PREREGISTRATION.md`) BEFORE the instrument, decision rule
frozen before any run. `experiments/contradiction/` — synthetic seeded
generator (8 families × 40, no LLM anywhere), v4 vs charitable LWW (given a
stack for retraction) plus four causal-harness ablations.

**Result: contradiction families v4 EM 1.000 vs LWW 0.214, delta +0.786;
verdict SUPPORTED.** The LongMemEval null (−0.022) was a workload artifact,
and that reading is now backed by measurement rather than asserted. Every
ablation craters exactly its own family (noProv → noise_provenance 0.000,
noDeriv → derivation 0.500, noFreq → frequency 0.000, noConst → constitution
0.000); retraction shows the predicted ≈0 delta. The designed cost is on the
receipt too: clean/equal updates — v4 0.000, hysteresis by construction, the
LongMemEval failure shape reproduced as a control.

Caught by the smoke run before the frozen run (dated prereg amendment): five
DISTINCT w6 challengers each lose on expectation to the seeded core (0.928 <
0.95), so the constitution family measured expectation ranking, not
protection — the W1/frequency trap again. One challenger asserted 5× sums
past 0.95 and only flag-&-hold holds. Suite: 249 → 260
(`tests/test_contradiction.py`, 11 tests).

## 20. Organism Stage 0: real constitution, first boot (2026-07-30)

The handoff's §5 item 4: "Seed a real constitution … It is a day, nothing
blocks it, and it is the only item that tests what the project is actually
for."

`src/mercy_v4/genesis.py` — seven flat constitutional beliefs at first boot:
identity (name, kind, creator), values (honesty, evidence, correction),
boundary (core changes only by amendment). No support edges — the dependency
footprint is zero, so conviction costs nothing beyond the beliefs themselves
(E4 measured linear depth; there is none).

**Genesis is a deployment choice, not a library default.** `BeliefStore` still
boots empty (every test relies on that); `run.py` calls `genesis()` only when
creating a new being. Idempotent and amendment-safe: re-running skips
already-protected pairs, so an `amend()` survives.

**Restart test** (`tests/test_organism.py`, 8 tests): the full behavioural
round-trip — store-level (constitution holds under 6 repeated w6 challenges
despite the 2nd already passing e=0.9615), dialogue-level ("who are you"
reads from records, survives `save`/`load` with identical text and protected
set), persistence of user beliefs and the conflict ledger across restart, and
amend→restart→re-genesis fidelity.

The parser cannot trigger the constitutional hold from the dialogue surface:
the self_assertion regex extracts `"name"` from `"your name is Nemesis"`,
while the seeded key is `"identity:name"` — colon-namespaced keys are
invisible to the parser. That is a genuine architecture property (the
parser's key extraction is open-vocabulary regex, not a lookup), not a test
defect. The store-level protection tests exercise the mechanism directly;
the dialogue-level tests exercise the parser's documented limits honestly.
Suite: 260 → 268.

## 21. BeliefLayer — the model's API (2026-07-30)

`src/mercy_v4/layer.py` — the seam the plan called for: one object
(`BeliefLayer`) that bundles store + constitution + session +
correction-relative weighting + regret diagnosis + persistence behind the
API a model calls. No parser, no policy dispatch, no reply templates — the
model decides what an utterance means; the layer reads and writes.

Writes: `tell()` (strength→weight, correction margin), `correct()` (convenience),
`seed()` / `amend()` (core), `retract()` / `retract_key()` (contraction),
`derive()` (NAL deduction from premise keys). Reads: `what_is()`,
`what_is_about_me/them()`, `how_certain()`, `is_core()`, `core()`,
`challenges()`, `why()`, `everything()`.

The `CORRECTION_MARGIN` (a correction's weight is relative to the incumbent,
measured load-bearing by W5) lives in the layer — it is a property of the
store, not the parser. Regret `classify_correction` is called on every
`correct()`, and the `last_recorded` session handle tracks what a retraction
would undo. `BeliefLayer.genesis()` boots a new being with the seed
constitution; `BeliefLayer.load()` restores from atomic persistence with the
retraction handle intact.

Twelve convenience methods, 295 total tests (`tests/test_layer.py`, 27 tests).

## 22. Phase 5 contract written (2026-07-30)

`docs/PHASE5_MODEL_CONTRACT.md` — the spec for the model the owner builds,
written before any model code. The design principle: **the model and the
symbolic layer each cover the other's measured weaknesses.** The model covers
the layer's (0% first-contact, open-vocab key blindness, template voice, no
decision-confidence signal AUROC 0.178, no inference control, clean/equal
hysteresis); the layer covers the model's (hallucinated beliefs can't enter
memory — writes are layer methods that enforce provenance weighting and
constitutional hold; a held conflict is not a belief change; forgetting is
bounded and persistence is atomic). Invariants carried from `agent.py`:
abstain rather than guess, valence is not evidence, repudiation ≠
contradiction. The 8-op grammar stays frozen.

Eval surfaces are the frozen batteries B1–B4 plus the contradiction benchmark
(the +0.786 is the layer's alone; the model's perception errors are additive,
and the honest number is the pair's). Open for the owner to settle: pretrained
vs from-scratch (changes what the frozen G1–G4 gates mean — needs a dated
prereg amendment before any score), prompted vs fine-tuned, a real
decision-confidence design, and forward-chaining inference control.

## 23. Small-LM construction proposal (2026-07-30)

`docs/MODEL_CONSTRUCTION.md` — the 50–100M build proposal, written before any
training code. Direct answers to the four questions asked:

- **AdamW: yes.** β=(0.9, 0.95), wd 0.1 on matrices only, peak LR 2e-3,
  cosine→1e-4, warmup 2%, clip 1.0, fused. Muon named and set aside.
- **Precision: mixed, hardware-dependent.** BF16 on Ampere+; **FP16 + dynamic
  loss scaling on Kaggle T4/P100** — the free tier has no BF16 tensor cores,
  and that is the constraint that actually decides. FP32 master weights,
  optimizer states, accumulators, always. Gradients need exponent range
  (8 bits: BF16/FP32), accumulators need mantissa (23 bits: FP32); FP16's
  5-bit exponent is why the scaler exists.
- **RoPE: yes.** θ=10k, head dim 64, context 2,048. No learned positions.
- **MoE: no.** Below ~1B the router overhead and expert underutilization
  cost more than capacity buys; dense wins.

**Amendment 2026-07-31 (optimizer/position/HPC review, dated in-file):**
Muon upgraded from "set aside" to a preregistered A/B arm — the scaling
paper (arXiv 2502.16982: weight decay + shape-aware update scale) and
frontier production use landed after §3 was written; at our scale the
NanoGPT speedruns are the evidence. Schedule-Free AdamW (2405.15682) is the
strongest fit for our epoch-filled budget — a cosine schedule needs a step
count T that is itself a guess; parity smoke run decides default vs cosine.
Adam-mini skip (memory not binding at 85M), AdEMAMix skip (pays off at
100k+ steps; ours is ~26k). RoPE stands (2607.18759 proves the
generalization gap is optimization, not expressivity); NoPE skip (its
failure mode is verbatim copying — exactly what our span certificate
requires); 2607.16072's "frontier models struggle to copy" is a watch item
for B1 value-copy errors. HPC on Kaggle T4/P100: torch.compile yes on T4
(P100 falls back), FlashAttention-2 unavailable (sm80+) so PyTorch SDPA,
Liger layer fusions adopted but its headline fused-CE memory win skipped
(vocab is 256 — nothing to fuse into), gradient checkpointing at 85M only,
no ZeRO/FSDP/sequence-parallel at this scale. AdamW/cosine/FP16-AMP remain
the frozen first-run defaults; arms are opt-in, same gates arbitrate.

Dense LLaMA-recipe, byte-vocab 256 (frozen in parser prereg), tied
embeddings, RMSNorm, SwiGLU. Two configs: ~51M (d640 L10) recommended as the
first honest measurement — the LANGUAGE_SKIN estimate said ~30M suffices —
and ~85M (d768 L12) as fallback if the gates say capacity binds. Start at
51M: scaling up after a measured shortfall is a result; before one is a
guess. Voice, decision-confidence, and inference control explicitly out of
scope for this build.


## 24. Corpus construction: coverage, recombination, critic; NON_VALUES repaired (2026-08-04)

**Parser-corpus tooling (TRAINING_SPEC §6, DATA_CURATION_RESEARCH Findings 1/3/4/5/11).**
`parser/coverage.py` maps every corpus row to one cell (op × subject ×
strength × freq × key-route × cue-pattern); the stats report now prints the
cell inventory and the sparse-cell list (< 20 rows) that directs new
generation. `corpus_build` gained: a recombination pass (slot-swap values
across kept train paraphrase rows within a key, ≤ 3 subs/row, substitutes
from the key's pool minus B1-held values, own RNG so battery shuffles are
untouched, provenance="recombination"); stratified per-op sampling weights
(`sampling_weights.json`, inverse frequency clipped to [0.25, 3.0] — without
reweighting the model learns "when in doubt, abstain": passes G2, fails G1);
and a round-trip critic hook (`paraphrase.py --critic`: an independent LM
re-read must recover the gold key/value; "disagree" rows are rejected in
vetting, missing/"unclear" verdicts pass through, so pre-critic files are
unaffected). **Hard gate held: all four battery hashes byte-identical**
(B1 `0f511a1803ef7015`, B2 `f3220093875224fb`, B3 `c40604fbcb0169b6`, B4
`835578ff605bcf36`) — pinned now by a regression test.

**Caveat measured, not assumed:** recombination added 0 rows on the 2026-08-04
rebuild because `paraphrases_b2.jsonl` is B2-side only (822 held-family
requests × 6 = 4,932 rows; the 2,906 train-side requests were never
paraphrased). The pass is wired and unit-tested but has no production input
until the train-side paraphrase run happens — that run (with `--critic`) is
the pending decision point before Phase D.

**NON_VALUES repair — the amendment-(3) precondition executed.** Every one of
the 14 B3-trap false-commits in the frozen baseline was the planted
"make it stop" / "change it to stop" idiom swallowing "stop" as a value.
Added "stop" to `perception.NON_VALUES` (nothing speculative: "wait"/"go"
stay out until a battery row demonstrates them). Frozen-command re-measure:
B1 1.000, B2 0.110, B4 1.000, B3-junk 1.000, B3-valence 1.000/0.786 — all
unchanged — **B3-trap false-commit 0.034 → 0.000 (0/414)**. The baseline
moved by design; G2's hard zero now holds for the rules-first cascade too.
Scorecard §7 updated. Suite: 299 passed.

## 25. Train-side paraphrase pass launched; critic-model findings (2026-08-04)

Roy approved the train-side paraphrase run (decision point from §24). 2,906
requests (split_hint="train" from `paraphrase_requests.jsonl`, written to
`paraphrase_requests_train.jsonl`) → `paraphrases_train.jsonl`, generator
`gemma4:31b-cloud` (same as B2, prompt v2, n=6, throttle 1.5s, --resume),
critic enabled. Estimated multi-day background run.

Critic selection was measured, not assumed:
- `glm-4.6:cloud` is **dead** (HTTP 410 on every call) — the smoke pass
  recorded 18/18 "unclear" because the skip-safe error path hides a dead
  endpoint. Always inspect verdict distribution on a smoke run first.
- `llama3.2:1b` (local) is **YES-biased**: agreed with 8/8 claims including
  negations and wrong values at temperature 0.9, and flip-flopped between
  calls. Root cause of the flip-flop: `_ollama_generate` hardcoded
  temperature 0.9 (right for paraphrase diversity, wrong for a verdict) —
  fixed with a `temperature` parameter; the critic now calls at 0.0.
- Even at 0.0 the 1b agreed with everything (5/8, missed all three
  "disagree" cases) — useless as a filter.
- `gemma4:31b-cloud` as critic: 6/8, both errors false-"disagree" on
  borderline rows (the conservative direction: costs data volume, never
  keeps drift). Chosen. Same-model independence caveat is real but
  softened: generation is stochastic at 0.9, the verdict is deterministic
  at 0.0 — different task, different sample.

Next when the pass lands: rebuild with `--paraphrases` covering BOTH files
(B2 + train), verify the four battery hashes stay frozen (regression test
pins them), confirm recombination finally produces rows, then Phase D
go/no-go.

## 26. Critic model switched to gpt-oss:20b-cloud (2026-08-04)

Follow-up to §25's critic selection. Roy asked whether glm-4.6's 410 meant
removal from ollama cloud — **confirmed**: the cloud catalog now lists
glm-5.1/5.2, no glm-4.x. Account-gated availability probe (one-shot, no
retries): glm-5.1, kimi-k2.6, deepseek-v4-flash, qwen3.5, minimax-m2.7 all
**403 Forbidden** on this account; mistral-large-3 / nemotron tags 404 under
guessed names. Available: `gemma4:31b-cloud`, `gpt-oss:20b-cloud`,
`gpt-oss:120b-cloud`.

8-case probe (3 clear agrees, 3 clear disagrees, 2 borderline), temp 0:
- gpt-oss:20b-cloud: 6/8, 0 unclear, 3.9s/call
- gpt-oss:120b-cloud: 6/8, 0 unclear, 3.5s/call

Same accuracy as gemma-as-critic (6/8) but **independent of the generator**
and ~2.5x faster than gemma's critic calls. 20b chosen over 120b (equal
score, cheaper). The pass was restarted from scratch (only 25 requests had
landed; their gemma-critic rows were discarded for clean provenance) with
generator `gemma4:31b-cloud` + critic `gpt-oss:20b-cloud`.
`paraphrase.py` now also records `bootstrap.critic_model` per row —
prereg §6 requires the models to be recorded, and a verdict without its
judge is not reproducible. Suite: 299 passed.

## 27. Critic prompt c0 -> c1: the circularity nearly came back (2026-08-04)

First 600 rows of the v2 pass: **63% disagree** — far above any plausible
drift rate. Audit of the rejected rows: near-all FALSE disagrees, and not at
random. The generator prompt (v2) deliberately pushes paraphrases away from
naming the key ("I'm really into X", never "my favourite thing is X"), while
critic prompt c0 asked whether the utterance "actually says" the literal
claim "the speaker's favorite color is purple". Every rule-blind phrasing
fails that literal reading — so c0 was selectively rejecting exactly the
phrasings B2 exists to carry, and keeping the near-scaffold ones. That is
the asymmetric-vet circularity (docs/REGRET_RESEARCH.md §3) re-entering
through a new door. The 8-case probe in §26 had shown this (one of the two
"borderline" misses was an "i'm into X" phrasing) and it was mislabeled
borderline — with corpus semantics it is a clear false-disagree.

Fix: critic prompt **c1** teaches the corpus semantics — paraphrases do not
name the key; strong-preference statements ("really into", "the one",
"obsessed with", "it's X for me", "spend my time on") count as the claim;
NO only on negation / different value / different attribute / mere mention.
Also handles subject="agent" golds ("assistant's" claim framing). Re-probe,
12 cases including the six real false-rejects and harder NOs (wrong value,
wrong attribute, mere mention, dropped preference): **11/12**, the one miss
an agree on an absurd key/value pairing ("purple" as a food) that cannot
occur in scaffold-derived golds. `CRITIC_VERSION` recorded per row as
`bootstrap.critic_prompt`.

Pass restarted from scratch (v3: gemma4:31b-cloud + gpt-oss:20b-cloud, c1)
— 100 requests of generation discarded for uniform critic provenance.
Suite: 299 passed.

**Lesson now pinned twice:** any vet layer must be audited against REAL
rejected rows before it is allowed to filter at scale, and its probe set
must include the phrasing style the generator was instructed to produce.

## 28. Phase D machinery built — no training run (2026-08-04)

The run stays gated on Roy's go and on the train-side paraphrase pass, but
the machinery no longer blocks it. New modules under `src/mercy_v4/parser/`:

- `model.py` — OpModel per MODEL_CONSTRUCTION §2: byte vocab 257, tied
  embeddings, RMSNorm, SwiGLU, RoPE (theta 10k, head dim 64), no biases, no
  dropout, init 0.02 with 1/sqrt(2L) residual scaling. Configs "51m"
  (d640 L10) and "85m" (d768 L12) verified within 5% of the frozen table's
  param counts; "smoke" (d64 L2) for CPU tests only.
- `serialize.py` — TRAINING_SPEC §1/§2: `ctx focus=- awaiting=-` always
  present, pattern lines longest-surface-first, `> ` utterance marker,
  op-line + EOS target; loss mask covers the op-line bytes + EOS only.
  `render_conditioning` is shared by train and inference so framing cannot
  drift between them.
- `train.py` — CLI per TRAINING_SPEC/MC: weighted-with-replacement epoch
  sampler from sampling_weights.json (§4), greedy 1024-token packing that
  never splits an example (tail pads with EOS under IGNORE — §3's "no
  padding" bans per-example padding, not tail fill), AdamW betas (0.9,0.95)
  wd 0.1 on matrices only, peak 2e-3 cosine to 1e-4 warmup 2%, clip 1.0,
  bf16/fp16+GradScaler by device capability, seed 0, checkpoint + resume,
  opt-in muon/schedule-free arms (lazy imports; neither package is pinned).
  During-training diagnostics (--eval-every) decode B1 + a seed-frozen B2
  slice per §5, off by default.
- `neural_parser.py` — checkpoint -> predict(row): render_conditioning ->
  constrained greedy_decode (fail-closed; decode failures surface as
  op="<decode_error>", never silently as abstain). Shared by eval_parser
  and the training diagnostic so gates and logs use one decode path.
- `eval_parser.py` — the neural slot is live: `--backend neural
  --checkpoint <path>` works under the frozen prereg §6 command.

Verification: suite 308 passed (9 new). Determinism test (same seed ->
bit-identical checkpoints) passes. The REAL corpus flows through the
pipeline: 3,162 rows encode clean (43-280 bytes/example), 364 packed
sequences/epoch -> ~23 optimizer steps at batch 64 x 1024 for the 4-epoch
budget. Consequence worth stating: at this step count a cosine T is a
guess inside a guess — exactly why Schedule-Free is the candidate default
(MC amendment A); the smoke-parity rule there should run before Phase D.

## 29. Phase D go/no-go: NO-GO, with three named blockers (2026-08-10)

The cascade landed, the audit findings landed, and the corpus rebuild was
attempted. **Verdict: do not start Phase D.** Not because anything is broken —
because two of the three preconditions the rebuild depends on are unmet, and one
of them would silently damage the training corpus if ignored.

### Green

- **The cascade exists and is gated** (`parser/cascade.py`, `--backend cascade`).
  G1/G2/G3 had been re-pointed at it on 2026-07-30 while it had no
  implementation; it now has one, and a cascade with an always-abstaining neural
  half reproduces the rule baseline exactly (B1 1.000, B2 0.110, B4 1.000,
  B3-trap 0.000, junk 1.000, valence 1.000/0.786). The residue share is pinned at
  0.890, the constant in the gate arithmetic.
- **Four audit findings closed** — subject grounding (`Session.subject_for` +
  `cascade.ground_subject`), the W2 order guard, the E2 label note, the dead tab
  guard. See §28's successor commits.
- **Multi-file `--paraphrases`** works; single-file builds still reproduce all
  four pinned hashes byte-identically.
- Suite 308 → 336. Causal harness reproduces `results.json` byte-identically
  with both controls landing.

### BLOCKER 1 — the critic rejects the frequency family (must fix before rebuild)

Measured over the 14,508 train-side rows: quantified golds disagree at **38.2%**
vs **12.2%** unquantified; **66.5%** of all 3,236 rejects are quantified; and
within them rejection tracks how negated the claim is — f=0.2: 1,066 and f=0.0:
614, against f=1.0: 15. c1 lists "a negation" as drift and never mentions
quantifiers, so it was working exactly as written when it rejected "I rarely
speak spanish" on an f=0.2 gold. **Rebuilding now would preferentially strip the
rows that teach the frequency axis — a measured load-bearing mechanism (W7,
Δ +0.667).**

c2 adds a frequency clause: drift detection holds at 6/6, but recovery is only
6/12 — it accepts "rarely / not often" and still rejects "never / hardly ever /
almost never", which is where the mass is. **Improvement, not a fix.** Root
cause: a yes/no "does this express key=value?" is the wrong instrument for a
gold that means "key=value at frequency f". The proposed fix is **c3 as an
extraction round-trip** (what DATA_CURATION Findings 3–4 actually specify), and
choosing it is a design decision — not something to tune against a 12-case probe,
which is how c0 and c1 went wrong.

### BLOCKER 2 — the train-side paraphrase pass is stalled at 83%

2,418 of 2,906 requests (6 rows each, no partial requests), last written
2026-08-08 05:03 and unchanged since. 488 requests remain. `--resume` appends
and works; the local Ollama daemon is up and **all three cloud models respond**
(gemma4:31b-cloud 16.3 s, gpt-oss:20b-cloud 2.9 s, gpt-oss:120b-cloud 2.8 s), so
nothing is blocked on credentials.

**Do not resume until Blocker 1 is settled.** The pass runs the critic inline and
stamps `bootstrap.critic_prompt` per row; resuming under c2 would mix c1 and c2
verdicts in one file — exactly the provenance mixing the v3 restart (§26) threw
away 100 requests to avoid.

### BLOCKER 3 — the frozen battery hashes cannot survive corpus growth

Structural, newly discovered, and a preregistration matter rather than a bug to
patch quietly. `finalize()` shuffles every split with the **shared** `gen_rng`,
and `random.shuffle` consumes a stream length proportional to list size. Since
`train_out = finalize(train_rows, "train")` runs **first**, growing train from
3,162 to 19,675 rows shifts the RNG position for every battery shuffle after it.

Measured on the two-file build: all four batteries keep their exact row counts
(536 / 2,973 / 1,024 / 415) and all four hashes change — including B1 and B4,
which take no paraphrase input at all. So the batteries are **semantically the
same rows in a different order**, not a changed measurement (`eval_parser`
aggregates and is order-independent).

The §24 claim "hard gate held: all four battery hashes byte-identical" was only
ever tested with the train side empty. Reordering `finalize` cannot preserve the
current hashes either — any fix that decouples the streams necessarily re-shuffles
at least one battery. **The honest resolution is a one-time re-pin under a dated
amendment, with content-invariance proven by comparing row sets rather than
bytes, plus a per-split RNG so this never recurs.** That is the owner's call, and
the window for it is now — before any gate score is read.

### Order of operations when this resumes

1. Settle the critic instrument (c3 extraction round-trip, or accept c2's
   measured 6/12 and record what it costs).
2. Re-score the 2,153 quantified rejects; resume the remaining 488 requests
   under one prompt version.
3. Decide the hash re-pin, with the content-invariance proof, as a dated
   amendment.
4. Rebuild with both files; verify recombination finally produces rows (it added
   0 on 2026-08-04 because there was no train-side input, so it remains untested
   in production).
5. Re-read the rule baselines under the frozen command; then, and only then,
   Phase D.

Worth restating for step 5: the run is ~23 optimizer steps over ~1.5M tokens. If
the gates say data is binding, the preregistered lever is **more unique data, not
more parameters** — 85M is already the documented fallback, conditional on a
measured shortfall.

## 30. c3 extraction critic: Blocker 1 fix, re-judge running (2026-08-10)

Roy's call on the NO-GO's Blocker 1: build the extraction round-trip. c3 has
the model do what it is good at (reading) and code do the judging: the critic
EXTRACTS {value, frequency-band} as JSON (temp 0), and a deterministic
`_judge_extraction` compares to gold — value normalized match required;
frequency bands exact-or-adjacent EXCEPT "never" (strict both directions — a
denial is not adjacent to a hedge); a dropped quantifier on a quantified gold
is disagree (it silently upgrades f=0.2 to f=1.0 downstream); an added
quantifier on an unquantified gold is disagree. Strength is deliberately NOT
judged — that axis stays with corpus_build's asymmetric cue vet
(REGRET_RESEARCH §3 propensity risk).

Probe (46 REAL rows, stratified, not a hand-built 12 — the c0/c1 lesson):
- recovery of c1-rejected quantified rows: 21/28 agree + 5 unclear
  (corpus_build keeps unclear; only disagree rejects) — effective ~26/28,
  vs c2's 6/12. Weak and correction rejects: 8/8 recovered.
- drift detection: wrong value, frequency flipped up, denial-vs-positive all
  disagree; two exotic drifts ("hated them", wrong-attribute) land unclear —
  there the cue/op-mismatch vets hold the line (shared detection by design).
- one prompt fix during probing: denials initially extracted value=null ->
  unclear ("my name isn't sam, ever" for an f=0.0 gold). The prompt now says
  a denial ADDRESSES the key — report the value named, frequency "never".

Machinery: `--rejudge FILE --rejudge-verdicts disagree` mode in paraphrase.py
(atomic rewrite, resumable via 1:1 tmp file, per-row critic_prompt provenance
— a file legitimately holds mixed c1/c3 provenance; the history is in the
per-row field, not a rewritten past). Re-judge of the 3,236 c1-disagree rows
running in background (early sample: 34/38 recovered, 3 unclear, 1 disagree;
~6.3s/call -> ~5-6h). Next when it lands: Blocker 2 backfill (488 skipped
requests, --resume, c3 from the start). Blocker 3 (battery re-pin) remains
PARKED — Roy was asked and did not answer; no re-pin without his call.
Suite: 341 passed.

## 31. Blocker 2 closed; Blocker 3 content-invariance proof run (2026-08-11)

**Blocker 2 — CLOSED.** The backfill finished in two runs (the first died at
225/488 requests when its background task disconnected; `--resume` picked up
cleanly — 1,350 rows saved before the interruption, 1,578 after, 0 skipped
across both). Final verification: all **2,906/2,906 source_ids covered**, 0
missing. `paraphrases_train.jsonl` now holds 17,436 rows; verdicts 16,181
agree (92.8%) / 738 unclear / 517 disagree. Provenance: 11,272 c1 (original
agrees) + 6,164 c3 (2,857 re-judged recoveries + 150 re-judged unclear +
229 re-judged confirmed disagree + 2,928 backfill rows judged c3 from the
start). The mixed c1/c3 file is the design from §30 — per-row provenance,
not a rewritten past.

**Blocker 3 — proof run, still PARKED pending Roy's call.** Rebuilt to a
scratch dir (`logs/_proof_build`, not the pinned corpus) with both
paraphrase files and checked the invariance claim end to end:

- Root cause confirmed in code: `finalize()` shuffles with the shared
  `gen_rng` (corpus_build.py:392) and runs train FIRST (line 399), then
  b1/b2/b3/request/b4 — so train growth (3,162 -> 26,799 rows) shifts the
  stream for every later split.
- All four batteries: counts unchanged (536 / 2,973 / 1,024 / 415),
  **content sets byte-identical** (row minus the order-dependent `id`;
  0 rows only-in-old, 0 only-in-new), file order changed on all four —
  including B1 and B4, which take no paraphrase input. Exactly the
  diagnosis: same rows, different order, moved hashes.
- Duplicate scan: no duplicate content rows in any old or new battery, so
  the set comparison is exact, not masking count drift.
- Order-independence of the measurement confirmed in code: eval_parser
  metrics are pure aggregates (`correct / n`, `sum(...)` over the battery)
  — no sequence dependence.

So the proof is right: the re-pin changes byte order only, never content,
and any score computed pre/post re-pin is comparable. Bonus from the same
build: **recombination finally fires in production — 15,751 rows** (it
added 0 on 2026-08-04 with no train-side input). New train composition:
3,162 scaffold / 7,886 kept llm-paraphrase / 15,751 recombination = 26,799.

Awaiting Roy's decision on the one-time re-pin (dated amendment + per-split
RNG or deterministic sort + regression test update). No re-pin done; the
pinned corpus and frozen hashes are untouched. Suite still 341 passed.

## 32. Re-pin executed and verified; parked on a live cross-agent collision (2026-08-11)

Roy approved the Blocker 3 re-pin. What landed:

- `finalize()` no longer draws from one shared `gen_rng`: train shuffles on
  its own per-split RNG (`Random(f"{seed}:train")`); batteries and requests
  are written in canonical content order. Battery hashes now change only
  when battery CONTENT changes. gen_rng is gone from the module.
- Two independent scratch builds were byte-identical (reproducible), all
  four batteries content-invariant vs the frozen pins (0 rows only-old /
  only-new, no duplicates), and the rebuilt corpus was synced into
  `parser_corpus/v1/`: train 26,799 rows (3,162 scaffold / 7,886 kept
  paraphrase / 15,751 recombination — recombination's first production
  yield), batteries unchanged in content.
- New canonical pins (regression test updated, old pins recorded in its
  comment): b1 6574e56aa0361ba1, b2 0802d1e1c13d0033,
  b3 19f5fe90e5bb8a67, b4 038f8bf873fe69a7.

Then the suite went red for a structural reason: **the other agent is
mid-refactor of the scaffold generator.** New commit `00cf3ff` (Blocker 4:
serializer UTF-8 conditioning — 11 frozen-B2 rows carry U+2019/U+2014 and
would have crashed train.py at step 0; fixed as "step 1a of the pre-rebuild
bundle") plus UNCOMMITTED working-tree edits to `schemata.py` (family
reshaping by surface shape, dated 2026-08-11, referencing
docs/SCAFFOLD_ADAPTIVITY_SCOPE.md §4b: self.assert split into
.is/.was/.actually, selfquery split kind x phrasing, ~123 lines) and
`perception.py`. Positives go 3,728 -> 3,869; B1 536 -> 588 — battery
CONTENT changes, which is beyond this amendment (it proved order-invariance
only). One mid-edit state even produced 34 transient `self.assert.actually`
misfires, which is how the collision surfaced: my regression test failed
against a generator that was changing underneath the build.

Current state: suite 343 passed / 1 failed — the frozen-hash test, failing
CORRECTLY (the gate caught a real content change). The re-pin is valid for
the pre-refactor generator; the scaffold refactor needs its own
content-change amendment and a second pin when it lands. NOT committed:
committing now would entangle the re-pin with the other agent's unfinished
edits. Parked pending Roy's call on sequencing (likely: let the refactor
land, then one combined amendment covering order-fix + new content).

## 33. Collision resolved; B5 battery; first end-to-end training run (2026-08-12 → 08-18)

The §32 collision resolved by sequencing, exactly as parked: the scaffold
refactor landed (`00cf3ff` line), then one combined amendment covered
order-fix + new content (`60ebebf` preregistered the re-pin BEFORE any hash
was read — no score existed to launder). Suite went green and grew.

- **B5 capability battery** (`02b6392`, spec in `docs/B5_CAPABILITY_BATTERY.md`,
  written before any row): four of eight ops were effectively unmeasurable
  (`learn_pattern`: 4 train rows, **0** eval rows). B5 stratifies so every op
  has a surface. "A census found the gap is measurement, not density."
- **Stack audit + first real run** (`51f56a0`): three defects found in code
  that had only ever run on d64/40-rows smoke configs — the suite calls
  `main()` in-process, so the real path was untested. Worst: `--compile`
  checkpoints were **unloadable** (torch.compile wraps the model as
  `_orig_mod`, every state_dict key gains the prefix, fresh OpModel load
  misses all keys) — a trap aimed directly at the first T4 session.
  `neural_parser` strips the prefix on load. Recorded honestly: at 14.4M
  tokens the 51M run is ~2.5–5 minutes of T4, so compile is break-even
  anyway; Amendment C was pre-corpus general guidance.
- The training stack is real and now suite-tested (`tests/test_train.py`);
  torch warnings under Python 3.14 noted, harmless at this scale.

## 34. The copy-parser finding: corpus premise dead, three retractions (2026-08-18)

`PERCEPTION_RESEARCH_2026-08.md` §1. The Phase-5 parser's ground was
circular: the corpus enforces `value ⊂ utterance` **at generation** (paraphrase
prompt: "keep these exact strings unchanged") **and again at vetting**
(slot-mutation rejection). Measured rate 1.000 across 29,033 rows — not
discovered, manufactured — and false for the task (28 canonical pool values
are forms nobody utters verbatim: "by tram", "forty two", "two cats"). The
real task is normalisation, and the corpus contains zero instances of it.

Three claims retracted in place, marked-not-deleted (`7f52d06`):

1. **Span certificate** — claimed in six documents ("our decode is
   constrained with span certificates"), implemented in none: `_TextNode`
   admits any alphabet character; `greedy_decode` never sees the utterance.
   Retracted rather than built because building it would hard-code the
   circularity.
2. **NoPE justification** — verdict unchanged (skip NoPE); the stated reason
   ("span certificate requires verbatim copy") rested on the retracted claim.
   Verbatim copy was never the task.
3. **85M fallback withdrawn** — written before corpus size was known:
   14.4M tokens vs ~1.02B Chinchilla-optimal means 51M is ~70×
   over-provisioned; compute-optimal is order 500K. Also recorded: train
   loss 0.083 sat next to accuracy 0.10 because 81.2% of the loss-bearing
   span is boilerplate — capacity arguments from loss curves measure the
   wrong thing.

## 35. E1/E2: perception re-measured honestly (2026-08-19 → 08-20)

Discipline first, numbers second — both experiments committed their methods
or data BEFORE the thing under test existed:

- **E1 clustering frozen first** (`7dc7a14`): function-word skeletons +
  character-4gram Jaccard merge; stop <30% family share kills rule
  induction. Two eyeballed preliminary numbers (67%, then an overconfident
  0%) did NOT survive their own freeze — only the preregistered method on
  adequate n did: **48.8% of 291 abstentions land in families ≥3 → PROCEED**
  (`2e17a4d`). Robustness checked pre-claim (dedup still 42.2%). Families
  are exactly learn_pattern-shaped ("what do you * about my *?"). Flaws
  recorded, not patched: pooled adversarial+explore populations;
  gemma-dominated sample.
- **converse.py opener fix** (`49e4226`): incoming=None made partners return
  "" and runs silently logged turns:0 as success. Now requires an opener.
- **E2 data-before-normaliser** (`b6c0743`): 258 unpinned utterances
  generated with the pin REMOVED, two arms (156 awkward / 102 control),
  committed before the normaliser was written. Literal-substring rate 0.562
  overall (corpus-pinned: 1.000); control arm 0.912 makes it interpretable.
  A ~60-line deterministic normaliser then reached **recall 0.860, mean
  ambiguity 0.91** (`d774997`) — values are largely deterministic; the
  residual 14% is genuinely semantic ("feed the pup" → a dog) with a
  recorded caveat that some misses look like generator over-reach, making
  0.860 a mild under-estimate. Consequence: a perception model, if built,
  is a KEY classifier; the 51M parser had solved the wrong problem.
- **Canonical value identity shipped into the store** (`f1f8a10`):
  `perception.canonical_key` — "my pet is a cat/cat/Cat" is one belief, not
  three rivals superseding each other.

## 36. F-line: fragments measured; deferred ranking fails its bar; perception settled (2026-08-21)

Stop conditions committed before scripts existed — twice (`7590224`,
`4f1ef53`), the discipline that caught two fake wins earlier in the week.

| leg | result | verdict |
|---|---|---|
| F1 coverage | candidates on 100% of missed utterances | PROCEED |
| F3 recall | gold among candidates 79.6% (median rank ~4) | weak |
| F2a key recurrence | 60.6% within session | PROCEED |
| F2b turn-time ranking | 37.3% vs uniform 45.0% | FAIL |
| F2c deferred ranking (LOO whole session) | lift −7.7% → **+5.4%**, bars missed | FAIL |

F2b's uniform arm — fixed before the run — was the save: without it,
beating most-frequent-key (32.4%) would have read as success. F2c gave
deferral its shot and produced the one honest positive: a 13-point lift
swing purely from moving the same decision after the session. Both
preregistered bars missed anyway. Verdict: **perception is settled**; the
pivot (recorded in advance) points at the store.

Pattern now named in §9: every availability test passed, every
discrimination test failed. Fragments convert silence into ambiguity;
nothing resolves it better than chance. What survives: E2's normaliser
(shipped), canonical identity (shipped), deferral-not-disproven-only-
unsupported, and the closing literature read — parser mature (DST:
slot-value pairs, distribution per slot), memory/store the differentiated
asset.

## 37. Betting/e-process validity line completed at full scale (2026-08-22)

Root-workspace line (harvest results, no v4 coupling): conformal martingales
(`conformal_change.py`, incl. recorded negative result on adaptive-m wealth)
→ hedged-capital e-processes (`betting_wealth.py`; WSR aGRAPA, Ville budget;
baselines include **NARSCounter = v4's own truth math**) → cohort-referenced
m-free detection (`relative_change.py`; scope findings: full-history leaks
under drift fd=0.263, xsec exact, window pragmatic; EW conservative vs
Jumper powerful). Full REPS=400 autocorrelation battery run this date —
all six verdicts PASS:

- L1 conditional-null betting at budget (fd 0.000) under rate-autocorr 0.977
- L2 marginal-null leaks monotonically with burst persistence → 0.175 = 3.5α
  (the λ≥0 ratchet)
- L3 episode blocking restores budget (fd ≤ 0.0175 → 0.000) with power
  retained and t50 IMPROVED under blocking (38 vs 49)
- L4 xsec cohort shield holds for both detectors (EW 0.0225 / Jumper 0.0475)
  given fresh per-run tau RNG (shared Random(0) was a measured fd=0.60 trap)

Artifact `experiments/out/autocorr_battery.json`; four regression suites,
91 tests green. Standing relevance: budget-controlled demotion/change
detection as successor to hand-tuned thresholds wherever v4 next needs one.

## 38. Dream-state line: preregistered, built, FAILED honestly, stopped (2026-08-22)

The §36 pivot executed as a preregistered line rather than a build:
`docs/DREAM_STATE_PREREGISTRATION.md` + `docs/DREAM_STATE_FIXTURE_REGISTRY_v1.md`
(FROZEN on Roy's verbatim directive after his semantics review caught
**Amendment 1**: the original gate demanded B > A on families where A sits
at ceiling — unsatisfiable as written; contradiction-mean became parity,
clean became the recovery target). Amendment 2 completed the mass formula
(contribution = weight × provenance_scale × frequency; without it the
frequency family contradicts its own gold) and pinned B-pt switching.

Phase 1 (`experiments/dream_state/`, additive only): four arms, two workload
groups, five validity gates — determinism, grep-gate, in-run leakage asserts,
B-pt sanity, suite. Results (canonical artifact
`out/20260822_205342/`, failure-first `summary.md` alongside):

- **Group 1**: staged_dream EM **1.000 on every family** — full parity plus
  the predicted clean/equal recovery (A 0.500 → B 1.000). B-nr ablation
  craters to 0.000 (resolver load-bearing). B-pt reproduces A at Δ0.000,
  including its hysteresis failure — machinery faithful.
- **Group 2**: ingestion yield on rules-missed golds **0.4%, identical to
  abstention baseline** vs >20.4% required → the primary differentiator
  gate FAILS. Exact-value linking almost never fires when 23/258 turns
  parse; 1,382 UNLINKED holds are the frame correctly refusing to guess;
  confabulation-safety held (wrong-active never worse).

**Verdict FAIL per §7 — line stopped, no variant retries permitted.**
Availability without discrimination, again, one layer down. What survives:
the clean-recovery win is real and free; the staged frame is provably safe
and reusable if an admissible grounding signal ever exists; that signal is
the subject of the chartered boundary-judge draft (separate line, judge
audited before trusted, deterministic transitions preserved).

Suite at close: **362 passed**. This catch-up section itself is part of the
debt being paid: the notes had stood at §32 since the Aug-11 collision while
ten days of landed work accumulated — the anti-drift culture applied to its
own ledger.

## 39. Boundary-judge arc, perception probes, Claire integration, program audit (2026-08-22 → 08-23)

### The boundary-judge line (opened and closed inside two days)

Born from the §36 pivot + DST representation borrow: an offline judge
proposing fragment→slot links over staged candidates, governed by a
trust-ledger design that replaced binary human gates (Amendments C/D,
researcher directives quoted in-file). Charter + registry v1 frozen;
100-instance audit sample judged by `gpt-oss:20b-cloud`; forensic
decompositions after each scored run (`FORENSIC_041119.md`,
`diagnosis_v2_171021.json`) separated factors F1–F5:

- F1 all-span staging (56% junk) — my schema defect, fixed via dual
  extraction
- F2 value-as-key mints — mechanically rejected in audit v2
  (canonical key≠value rule)
- F3 semantic-sibling keys (`cat`→`pet`, `zodiac sign`→`star sign`) —
  extraction right, vocabulary wrong; NOT fixed, now precisely stated
- F4 cross-row contamination — follows F1
- F5 multi-value gold-model tension — capture and collision are one
  event under one-user sessions

Scored verdicts: v1 FAIL (yield 7.7% < 10.4% bar; wrong-active 102);
v2 under corroboration-gating + stability sensor FAIL (yield unchanged;
hallucination-active 72 > 5 — my pre-run prediction that gating would
collapse it was WRONG: corroborated links carry real-statement rivals).
Line CLOSED per its own consequences clause; assets promoted to
infrastructure (JudgeTrust e-process ledger; self-explanation ledger,
63 entries; FS-EM weights; split-conformal sets; Claire bridge).

### The Rice answer, recorded

"Good key" is undecidable; nothing decides it. Violations are observable;
an anytime-valid budget governs. Testing-by-betting as the pragmatic
answer to undecidability — the betting line's actual gift to this arc.

### Perception probes (feasibility, frozen criteria)

llama3.2:1b: **fails format compliance outright** (0/60 parseable JSON;
chatty meta-text instead). Local-only 1B route ruled out.
gpt-oss:20b-cloud: **PASSES all gates** — coverage 98.3%, key precision
67.8%, hallucination 3.4%, end-to-end 53.3%. Detail rows reproduce the
week's taxonomy live: honest abstention ("Typical Taurus behavior"),
semantic-sibling keys (`location`/`country`), context-starved miskeys
("Mine's topaz" → color, gold birthstone).

### Claire integration (researcher directive)

D:/LSE/Claire v4.1 combined with mercy_v4 governance:
stdlib bridge (`boundary_judge/claire_bridge.py`) reimplementing
CS/pushback/contradiction-hit (attributed); live demo over sampled cloud
parses separated stable(1.0)/sibling-wobble(0.75)/ambiguous(0.25) exactly
per forensics. Deferred: CR_logprob/SDS need logprobs ollama doesn't
expose. Mapping doc: `docs/CLAIRE_MERCY_INTEGRATION.md`.

### Phase-5 perception surface: gates run, audit retracts verdict

Charter frozen with five anti-template gates; quick+full runs ALL FAIL;
adversarial audit (`experiments/perception_surface/out/AUDIT_FULL_RUN.md`)
found the run NON-PROBATIVE: thresholds were frozen before the
vocabulary-mismatch discovery, sustained-batch degradation zeroed G3
(gemma brace-less 30/30 during load, correct minutes later), and manual
reproductions returned clean correct JSON on fixtures scored wrong.
Established regardless: extraction near-perfect; KEY-VOCABULARY
ALIGNMENT is the measured gap. "Template regression" RETRACTED.

### Program audit (Finding A–E) → RATIFICATION

Researcher flagged process insanity; audit confirmed: nine amendments vs
two runs; unfrozen charter bearing amendments; concurrent-agent activity
(foreign uncommitted edits — again); ledger debt reopened; decision-load
concentration. Consequence: `docs/RATIFICATION_20260823.md` ratified all
five lines (dream-state CLOSED, boundary-judge CLOSED, phase5 = ratified
PROPOSAL deferred, betting COMPLETE, probes COMPLETE);
`docs/COORDINATION_NOTICE.md` establishes locklist + active-work protocol
for concurrent agents; **single-line rule in effect**: next open line =
LongMemEval-KU three-arm legibility preregistration.

Suite at close: **368 passed**. No core src/ files touched at any point.
