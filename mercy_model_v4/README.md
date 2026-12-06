# Mercy Model v4

A small, **own**, continuously-learning **belief-revision reasoner** (NARS-family). It distills the
load-bearing *knowledge* of two earlier projects and rebuilds it clean, with no runtime dependency on
either:

- from **Mercy v3** — the belief state model and the **transition truth-table** (what
  `COMMIT` / `SUPERSEDE` / `NEEDS_CHECK` / `RESOLVE` do to state);
- from **RSI (Claim Authority Kernel)** — the claim lifecycle and **selective invalidation**
  (a retraction propagates only to dependents that lose *all* their support);
- **new** — NARS evidential truth `(frequency, confidence)` + revision, and (later) a
  resource/attention/forgetting controller for continuous operation.

The learning lives in a symbolic, continuously-revised belief store — never in frozen net weights.
A neural net, if ever added, is only a perception surface, not the seat of learning.

## Status

- **Stage 0** — fused belief core + conformance to Mercy's transition truth-table. ✅
- **Stage 1** — revision under an evidence stream. ✅
- **Stage 2** — AIKR continuous operation: attention budget + bounded forgetting
  (harvested from ONA; see `docs/ONA_CONTROL_NOTES.md`). ✅
- **Stage 3** — persistence + the kernel: a **constitutional core** the memory protects
  (never evicted, never casually superseded — contradictions are *flagged & held*, the core
  changes only via a deliberate `amend`), and `save`/`load` so the being **survives a restart**. ✅
- **Contraction (`retract`)** — AGM contraction: repudiate a belief that was *never valid*
  (a misparse), as opposed to superseding one that *was* valid. Restores anything it wrongly
  superseded and cascades to dependents. See `docs/RECOVERY_LAYER_RESEARCH.md`. ✅
- **Deduction (`derive`)** — the first NAL syllogism wired: a conclusion deduced from live
  premises enters through `observe(provenance="inference")` (half trust) and carries its
  premises as `DERIVED_FROM` edges — a conjunctive premise SET, so losing *any* premise
  stales the conclusion, and a premise restored by `retract` revives it. Non-monotonic
  reasoning on the existing truth-maintenance machinery; no forward-chaining controller
  (which inferences to attempt remains open). ✅
- **Regret instrument (live)** — every correction is classified at the moment it arrives:
  was the right value already parked here (*regret candidate*), filed under another key
  (*misgrounding*), never seen (*ignorance*), or is this first contact (no decision existed)?
  Evidence state is recorded, verdicts are made offline (`experiments/regret/report.py`).
  Built because no offline asset can produce this number — the PE-0 attempt was structurally
  void (see `docs/REGRET_RESEARCH.md` §1a). ✅
- **Contradiction benchmark (LongMemEval knowledge-update)** — offline LLM extractor
  → v4 store vs last-write-wins on the same ops. Measured token-F1 **0.505 vs 0.527**
  (delta **−0.022**); arms agree on 74/78. Clean updates favour LWW by construction;
  see `docs/BENCHMARK_PREREGISTRATION.md`. ✅
- **Controlled contradiction benchmark (synthetic, preregistered)** — the workload
  that actually exercises the machinery: 8 families × 40 seeded scenarios
  (noise, provenance, retraction, derivation, constitution, frequency,
  accumulation, clean control). Measured contradiction EM **1.000 vs 0.214**
  (delta **+0.786**, verdict SUPPORTED): the LongMemEval null was a workload
  artifact. Every ablation craters exactly its own family; the designed cost
  shows too (clean/equal updates: v4 0.000, hysteresis by construction).
  See `docs/CONTRADICTION_PREREGISTRATION.md` §10. ✅
- **Organism Stage 0** — a real constitution at first boot (`mercy_v4.genesis`);
  seven flat seeded beliefs, shallow dependency footprint (no edges). Restart
  test: same holds, same refusal of contradiction, same answer to "who are you"
  after save/load — the disposition survives. See `tests/test_organism.py`. ✅
- **BeliefLayer** — the model's API: one object bundles the store, constitution,
  session state (retraction handle), correction-relative weighting, regret
  diagnosis, and persistence. No parser, no policy — the model decides what
  an utterance means; the layer writes and reads. See `src/mercy_v4/layer.py`. ✅
- **Stage 4** — perception grounding (roadmap, optional). Cortex training deferred
  pending this legibility pass; G1/G4 gates remain frozen in the parser prereg.

295 tests pass (`py -3 -m pytest -q`).

### Measured mechanisms, not claimed ones

Every mechanism this project claims is load-bearing has been **ablated and measured**
(`experiments/causal/`, results in `docs/CAUSAL_MEASUREMENT_RESEARCH.md`). Load-bearing:
expectation comparison (delta +.20), evidence accumulation (+1.00), well-founded support (+.75),
constitutional protection (+1.00), ONA priority/decay (+.63 on *which* beliefs survive, but **+.00 on quality** - operative, benefit unproven), correction-relative weighting (+1.00),
frequency (+.67 on W7), provenance-governed trust (+.67 on W8), derived-belief support (+.50 on W9).

**Every recorded mechanism is now wired.** The two axes once measured inert were moved off
zero the same way: the "inert" verdict was a workload artifact (W1 never exercised the
mechanism), not a property of the mechanism. Frequency is set by quantifiers at perception
("sometimes" 0.5, "rarely" 0.2, ...) and enters via `observe(..., frequency=)`; provenance
governs *trust* — a taught pattern's or an inference's evidence weighs half of a direct
statement (`observe(..., provenance=)`). Each has a workload that exercises it (W7, W8) and
an ablation that measures it.

## Run it

New here? **[docs/START_HERE.md](docs/START_HERE.md)** is the on-ramp (five minutes), and
**[docs/LEARNING_CURRICULUM.md](docs/LEARNING_CURRICULUM.md)** walks the symbolic core's
mechanics in dependency order.

```bash
py -3 run.py            # talk to it; state autosaves every turn
```

```
you> my favorite color is blue
mercy> Noted — your favorite color is blue. (confidence 0.75)
you> actually my favorite color is green
mercy> Updated — your favorite color was blue, now green. (confidence 0.86)
you> no, i didn't say that
mercy> Retracted: I should never have recorded favorite color = green.
       Restored what it displaced: favorite color = blue.
```

Perception is a **rule parser** and expression is **templates** — no model, no training.

**What that costs, measured.** In PE-2 the rule baseline scored 100% / 100% / 91.7%
(strength / key / value) on inputs matching its own patterns, and **60% / 13.3% / 46.7% on
human-style phrasing it wasn't written for**. So it handles the documented forms and says
*"I don't follow"* otherwise — it is **not** a general language understander, and that experiment
was itself small (30 same-author examples). A learned parser can later replace `perceive()` without
touching the core; that is the point of the layering.

Three properties the loop does enforce, all tested: **praise and criticism change nothing**
(valence is not an evidence channel), **unparseable input abstains** rather than guessing a belief
in, and **repudiation ≠ contradiction** (`retract` vs `supersede`).

> **What confidence is, and is not** (measured — E2 in [docs/CORE_PROBES.md](docs/CORE_PROBES.md)).
> The `confidence` shown above is **not a validated self-assessment**. Scored against transition
> correctness on PE-0's 3,756 gold turns it separates right from wrong at **AUROC 0.178** — worse
> than chance — and at **0.000** within a single evidence-weight stratum. It is a deterministic
> function of the *situation type*, so it answers *"how much evidence backs this?"* (true, useful)
> and **not** *"how likely am I to be wrong?"* (unsupported). The abstention that IS tested is the
> parser-level one above: unparseable input abstains. Building a real decision-confidence signal is
> separate, still-open work.

### It can answer questions about its own mind

Not by generating a plausible story — **from the stored record**. A language model asked this can
only confabulate; here the answer is read off the belief lifecycle.

```
you> what have you changed your mind about?
mercy> I've revised these:
  · your favorite color: I held blue, now green
  · your favorite food: I recorded crimson and retracted it — I should never have held it

you> what are you unsure about?
mercy> I'm unsure about:
  · your city is oslo, but on little evidence (confidence 0.50)
  · bob for your name — unconfirmed (I hold Mercy more strongly)

you> who are you?
mercy> At my core:
  · name is Mercy
These don't change on evidence — only by deliberate amendment.
```

Also supported: *"what do you know about me?"*, *"what tensions are you holding?"*

### It follows the conversation

A value with no key ("make it purple") is resolved against **what's under discussion** — the store
knows the topic, so no model is needed. When the referent is genuinely ambiguous it **asks instead
of guessing**, and it never writes a belief it isn't sure about.

```
you> my favorite color is blue
you> make it purple      mercy> Updated — favorite color was blue, now purple.
you> it's actually teal  mercy> Updated — favorite color was purple, now teal.
you> that's wrong        mercy> Sorry — what should your favorite color be?
you> amber               mercy> Updated — favorite color was teal, now amber.

you> make it purple      mercy> I'm not sure what you're referring to —
                                 which thing do you mean?      (no topic yet)
```

Focus is deliberately **not persisted**: conversational context is short-term, not life history, so
it doesn't survive a restart.

### Turn logging (`<state>.traces.jsonl`)

Every turn is logged as an `(utterance → operation)` pair, with **`understood: false` on the turns
it could not parse**. Those failures are the point: they are labelled examples of language the rule
parser can't handle, and therefore the material a learned parser would need. Logging only successes
would teach a future model to imitate these regexes. Correction turns additionally carry a
`failure_mode` (where was the right value beforehand?) and ranking turns a `decision` context
(the evidence the ranking was made on) — the longitudinal regret record; aggregate it with
`py -3 experiments/regret/report.py <traces.jsonl>`. Disable with `--no-traces`. Bounded memory covers `by_id`, `edges` (deduped), and
`trace` (ring-buffered); per-step work is bounded but polynomial in capacity (relabel is ~O(C·E)).
Persistence is human-readable JSON (an auditable constitution). See `examples/restart_demo.py`.

## Design

- **Own vocabulary, no runtime coupling.** v4 defines its own transition/status/edge names.
  Alignment with Mercy's `TransitionV3` and RSI's JSON schemas is a *test-time conformance check*,
  not an import.
- **Evidence-driven, not signal-driven.** Mercy selected transitions from discrete signals (event
  type, grounding); v4 selects them from evidence/confidence. It reuses Mercy's *state-mutation
  semantics* (the delta shapes), verified against Mercy's own frozen cases.
- **Stdlib only.** No torch, no heavy deps; runs on CPU.

## Run

```bash
py -3 -m pytest -q            # property + conformance + stream tests
py -3 examples/stream_demo.py # a belief revised, superseded, dependents relabeled
```

See `../RESEARCH_LINE_continuous_belief_core.md` for the decision that led here.
