# Four probes at the core

*Curiosity-driven measurements, not build work. Each had a prediction committed before the run.
Two of my four predictions were wrong; both are recorded as stated, not retrofitted.*

Reproduce:
```
py -3 experiments/pe0_continuous_arm.py
py -3 experiments/calibration/run_calibration.py
py -3 experiments/commutativity/run_commutativity.py
py -3 experiments/conviction/run_conviction.py
py -3 experiments/horizon/run_horizon.py        # the follow-up instrument (D, below)
```

> **Status: all four findings have been acted on.** The ledger bug is fixed and the fix is verified
> by the instrument that found it (E4's curve now reads `[0,1,1,1,…]`); re-confirmation now
> accumulates *and* records; the confidence claim is corrected in `README.md` and at the decision
> rule itself (`agent.py`); and the missing long-horizon instrument is built (D). 123 tests green,
> PE-0 still 92.7%, causal controls still land.

---

## Headline

| probe | question | prediction | outcome |
|---|---|---|---|
| **E1** | is 92.7% a *memoryless* number? | drops into the 70s | **WRONG** — identical, and state matches Mercy's *exactly* |
| **E2** | does confidence track correctness? | AUROC 0.60–0.70 | **WRONG, worse** — 0.178, *anti*-informative |
| **E3** | is the store commutative? | evidence yes, identity no | **RIGHT** — and AIKR breaks the guarantee |
| **E4** | what does conviction cost? | grows with depth | **RIGHT** — plus an unbounded conflict ledger |

**Two findings worth acting on**, both discovered rather than looked for:

1. **The 7.3% "error" in PE-0 is not error.** All 273 failures are one systematic semantic
   divergence on *re-confirmation* turns. See E2.
2. **`Constitution.conflicts` grows without bound**, and is persisted. It is the only unbounded
   structure in a system whose premise is bounded resources. See E4.

---

## E1 — Is 92.7% a memoryless number?

`pe0_oracle_arm.py:136` calls `seed_store()` **inside** the turn loop: every one of the 3,756 gold
turns is scored on a freshly-built store. The being never carries its own history. So the headline
number measures single-step transition agreement — a strange thing to have never checked in a
system whose premise is continuous learning.

**Prediction: accuracy drops into the 70s, with a decaying per-turn-index curve.**

**Result: no change whatsoever.**

| arm | n | accuracy |
|---|---:|---:|
| per-turn reseed (original) | 3756 | 92.7% |
| continuous (carries its own state) | 3756 | 92.7% |
| **Δ** | | **+0.0%** |

A Δ of *exactly* zero on every family is the signature of an intervention that isn't intervening
(KNOWN_FAILURES #1), so the arm ships with a control comparing the carried store against the store
a reseed would have built:

```
turns that reused a carried store   : 1867
  structural (key,value,status) differ: 0
  truth (expectation) differ          : 0     (max gap 0.00e+00)
key revisits within a conversation  : 1848 / 3756 (49.2%)
```

The null is real: **v4's state evolution reproduces Mercy's exactly**, on 1,867 checks, including
the 1,848 turns that revisit a key and therefore actually accumulate. That is a stronger conformance
result than the transition score it was meant to challenge.

> **A flaw in my own control, disclosed.** The first version keyed state by `(key, value)`, which
> silently collapses duplicate bindings — precisely the case E2 then found. Re-run as a multiset:
> still 0/1867. The conclusion survived; the instrument was wrong anyway and has been fixed.

**The real limitation is the corpus, not the core.** Conversations contain at most **3**
belief-revision turns (`{0: 1111, 1: 715, 2: 481, 3: 693}`) and at most **2** prior beliefs. So
long-horizon continuity is not falsified — it is **untested**, and our headline asset structurally
cannot test it. Any claim about *continuous* operation currently rests on no evidence.

---

## E2 — Does the being know when it is wrong?

Mercy's designed behaviour is honest abstention, and that is the central safety claim of the
architecture. Abstention is only honest if the confidence driving it tracks something real.

**Prediction: AUROC 0.60–0.70 overall, ~0.5 within an evidence-weight stratum** (i.e. confidence
merely repackages the input weight).

**Result — worse than predicted, in the opposite direction:**

| signal | AUROC (all) | AUROC within stratum |
|---|---:|---:|
| `decided` — expectation of the belief that won | **0.178** | **0.000** |
| `margin` — closeness of the call | 0.695 | 0.500 |

`margin` behaved exactly as predicted: informative overall, **zero** information once the input
weight is held constant. It is a relabelled input.

`decided` is *anti*-informative — and an AUROC of 0.000 is not noise, it is a **perfect inverted
partition**:

```
decided=0.875    correct=2811   wrong=   0
decided=0.9      correct=   0   wrong= 252
decided=0.9286   correct= 210   wrong=   0
decided=0.9375   correct= 462   wrong=   0
decided=0.95     correct=   0   wrong=  21
```

Every error, and only errors, sits at `decided ∈ {0.9, 0.95}`. The being's confidence is a
deterministic function of the *situation type*, not of its epistemic state — so a system that
abstained on low confidence would abstain exactly where it is right, and speak confidently exactly
where it errs. **For the abstention claim this is the worst available result.**

**CORRECTED, not patched.** E2 implicates a live decision rule, not just prose: `agent.py` selects
what the being is "unsure about" with `confidence < 0.7`. Per the preregistered policy the claim is
corrected first and the rule is left alone — the caveat now sits in `README.md` and directly above
the rule, stating that this answers *"how much evidence backs this?"* and **not** *"how likely am I
to be wrong?"*. The user-facing wording changed to match ("on little evidence", not "unsure").
Building a genuine decision-confidence signal is deliberately separate work.

**Scope limit, stated fairly:** E2 measured confidence against *transition correctness on PE-0
gold*. That is the only sense in which it is anti-informative — this is not a general claim about
NARS confidence.

> **Amendment 2026-08-08 (audit of the label, not the harness). The conclusion stands; the
> evidence is narrower than the headline number sounds — and the sub-0.5 AUROC is mechanically
> entailed by the label, not an empirical discovery about calibration.**
>
> Two facts, both verified against the frozen dev set:
>
> 1. **`no_write` is not in PE-0's gold vocabulary at all.** `BELIEF_FAMILIES` is
>    `{commit_active_new, create_needs_check_preserve_active, remain_needs_check,
>    resolve_needs_check_to_active, supersede_active, conflict_resolution}`, and `no_write`
>    never appears as a gold label on any scored turn. So **every `no_write` v4 emits is
>    counted wrong by construction.**
> 2. **All 273 mismatches are v4 predicting `no_write`** — three distinct gold labels
>    (`create_needs_check_preserve_active` 231, `supersede_active` 21, `remain_needs_check` 21),
>    one v4 behaviour, exactly 3 distinct (gold, predicted) pairs. This *confirms* the
>    "one deliberate divergence" finding below, from the other direction.
>
> Put together: the negative class is 100% re-confirmation turns, and re-confirmation is
> precisely where the belief has accumulated the most evidence and therefore carries the
> highest confidence. High confidence ⇒ labelled wrong, by construction. AUROC < 0.5 follows
> arithmetically.
>
> This does **not** overturn E2's conclusion — confidence answers "how much evidence backs
> this?", never "how likely am I wrong?", and the mechanism above is a particularly clean
> demonstration of exactly that. What it removes is the right to cite "AUROC 0.178 across
> 3,756 turns" as broad evidence of miscalibration. (A first pass at rebutting this by dropping
> the dominant gold family still gave 0.120 — but that was not a valid check: every negative is
> a `no_write` regardless of which gold family it came from.)
>
> **Consequence for Phase 5, which is the reason this matters.** `PHASE5_MODEL_CONTRACT.md`
> §2.5 / §7.3 make a real decision-confidence signal an open deliverable. **PE-0 cannot be its
> evaluation set**: v4 is never actually *wrong* in it — its only disagreement with gold is a
> deliberate design choice. Building that signal needs a dataset in which the being can be
> genuinely mistaken.

### The finding underneath: the 7.3% is not error

Chasing that perfect partition produced the more valuable result. All 273 failures are one thing:

```
create_needs_check_preserve_active -> no_write   231
supersede_active                   -> no_write    21
remain_needs_check                 -> no_write    21
```

v4 returns `no_write` because the incoming value **already equals the live belief**. Superseding a
belief with its own value is incoherent — so this looked like a value-resolution bug. It is not.
Mercy's own `after_state` on those turns:

```
[{SUPERSEDED, key=…000003, value='blue-v4-development-3'},
 {ACTIVE,     key=…000003, value='blue-v4-development-3'}]   # identical value
```

Mercy **writes a new binding on re-confirmation**, superseding the old one with identical content.
v4 **folds the repeat evidence into confidence** — NARS revision, which is the entire point of the
truth model.

So the residual is a single deliberate semantic divergence, not 273 mistakes, and **v4 agrees with
Mercy on every turn where the two semantics agree about what re-confirmation means**. This should be
stated wherever 92.7% is quoted.

**RESOLVED — accumulate *and* record.** The two behaviours were trading off against each other:
v4's lost Mercy's audit trail of confirmations, Mercy's could not accumulate confidence. `Belief`
now carries `confirmations`, incremented in `store._select_apply`'s existing "same value" branch, so
the being keeps NARS accumulation *and* can say what Mercy's duplicate bindings were really
recording:

```
you> my color is blue
mercy> Noted — your color is blue. (confidence 0.75)
you> my color is blue
mercy> I already believe your color is blue. (confidence now 0.86, you've told me 2x)
```

`confirmations` is **metadata, excluded from `snapshot()`** — the same treatment as
`priority`/`provenance`, which is what keeps belief identity and every Stage 0/1 conformance test
untouched. PE-0 remains **92.7%**, and that is now the correct number.

> **Known limitation (audit).** The count lives on the *belief object*, so it does not survive
> supersession. Assert `blue` 4×, supersede with `green`, then assert `blue` 3× more: the old
> belief still reads 4 and a **new** belief reads 3. "You have told me this seven times" is not
> recoverable. Arguably correct — they are two beliefs with different lifetimes — but a relational
> being probably wants the per-`(key, value)` total, which would need the count to live beside the
> key rather than on the object. Left as-is deliberately; recorded rather than quietly ignored.

---

## E3 — Is the belief store commutative?

*The same life, lived in a different order — is it the same being?* NARS theory says evidence
accumulation is order-invariant (`w+`, `w` are sums). The status machinery has no such guarantee.

**Prediction: L1 (evidence) invariant; L2 (live set) near-invariant unbounded and broken under
capacity; L3 (active slot) broken in both.** 24 permutations per case, seed 20260725.

| case | L1 evidence | L2 live set | L3 active slot |
|---|---:|---:|---:|
| 2 keys × 2 values | **0/24 break** | 0.896 | 1.000 (24/24 identical) |
| 4 keys × 3 values | **0/24** | 0.842 | 0.628 (3/24) |
| 4 keys × 5 values | **0/24** | 0.875 | 0.576 (6/24) |
| 4×3, capacity 12 | **24/24 break** | 0.842 | 0.628 |
| 4×5, capacity 8 | **24/24** | 0.353 | 0.392 |
| 4×5, capacity 4 | **23/24** | 0.286 | 0.286 |

**Prediction held.** Three things follow:

- **`revise` is genuinely commutative** — 0/24 breaks unbounded, across every case. Theory and
  implementation agree, which after four documented mechanism/implementation gaps is worth stating.
- **AIKR breaks the NARS guarantee.** Under capacity, evidence conservation fails in *every*
  permutation. Forgetting is lossy in a way order-dependent, so bounded memory buys its
  tractability with the order-invariance NARS otherwise provides. That trade should be documented
  as a property, not discovered later as a bug.
- **Identity is the least stable layer.** Even unbounded, which belief holds the active slot is
  order-dependent (identical in only 3–6 of 24 permutations) — and it is stable *only* when
  uncontested (2×2 → 1.000). **The same evidence in a different order produces the same beliefs but
  a different self.** Under memory pressure it produces a substantially different being (L2 0.286).

> **A flaw in my own metric, disclosed.** L1 was first computed over *live* beliefs, and reported
> 24/24 breaks everywhere — confounded by L2, since a moving live set moves any sum over it. The
> corrected L1 aggregates evidence per `(key, value)` over **all** belief objects. The confounded
> metric is retained in the script as `L1b` so the trap stays visible.

---

## E4 — What does conviction cost?

The adversarial run showed the constitution HELD and we recorded a clean win. Nobody measured what
holding *costs*. Method: a protected core with a dependency chain beneath it, sustained contrary
evidence (12 turns at weight 6.0), compared against the identical workload under
`no_constitution()`.

**Prediction: cost real, bounded, growing with depth.**

| depth | core | free being's core | live (held) | live (free) | symmetric difference | Jaccard |
|---:|---|---|---:|---:|---:|---:|
| 0 | HELD | Aurora | 2 | 1 | 1 | 0.500 |
| 1 | HELD | Aurora | 3 | 1 | 2 | 0.333 |
| 2 | HELD | Aurora | 4 | 1 | 3 | 0.250 |
| 3 | HELD | Aurora | 5 | 1 | 4 | 0.200 |
| 5 | HELD | Aurora | 7 | 1 | 6 | 0.143 |

**Right, and sharper than predicted: the cost is exactly the whole dependent subtree, linear in its
size, and not bounded at all.** Without a constitution the core is overwritten and the entire chain
cascades to STALE, leaving one belief. With it, every descendant survives on support the evidence no
longer justifies. At depth 5 the two beings share **14%** of their live beliefs.

**Design consequence for the disposition work:** a constitution must have a **shallow dependency
footprint**. Protecting a belief with a deep subtree beneath it doesn't protect one belief — it
freezes an entire region of the graph against evidence. Much cheaper to know before a disposition is
authored than after.

### The bug this turned up

```
conflicts after 1..20 contrary turns: [0,1,2,...,19]   -> GROWS UNBOUNDED
```

One `Conflict` per contradiction, forever. `Constitution.conflicts` (`kernel.py:37`) was a plain
list, cleared only by `amend()`, and **persisted by `to_dict`**. Beliefs are bounded by `_forget`,
the trace by `_TRACE_MAX = 512` (added by an earlier audit) — the conflict ledger was missed.

So a long-lived being under sustained pressure grew without bound in memory *and* on disk. **A live
AIKR violation in a system whose defining premise is bounded resources**, reachable by exactly the
adversarial behaviour the constitution exists to withstand.

**FIXED — in two halves, the second found by auditing the first.**

1. **Repeats aggregate.** A challenger is identified by `(key, incoming_value)`; repeats increment
   `count`, advance `last_step`, and retain the *strongest* confidence it ever mustered. This also
   fixes the epistemic half: one attacker's 10,000 repeats can no longer drown out a genuine second
   challenger.
2. **Distinct challengers are capped** (`_CONFLICTS_MAX = 64`), evicting the weakest case first
   (lowest confidence, then fewest attempts, then oldest).

> **The audit finding, disclosed.** Step 1 alone was **not a bound**, and I had already written
> "FIXED" on the strength of it. An attacker sending a *different* value each turn still grew the
> ledger without limit — 5,000 values produced 5,000 rows, on a store that at `capacity=32` held
> **one** belief. The ledger could be 150× the size of the entire being it was guarding, and
> `record_conflict`'s linear scan made it O(n²) (0.80 s at 4,000 challengers). With the cap: 64 rows,
> 0.31 s at 5,000, and the scan is constant-time.

Bounding the ledger loses information, so **`Constitution.challenges_seen`** counts every
contradiction ever witnessed, including evicted ones — how much pressure the core withstood is the
constitution's whole story, and one integer preserves it exactly.

Verified by the instrument that found it — the same curve now reads:

Verified by the instrument that found it — the same curve now reads:

```
conflicts after 1..20 contrary turns: [0,1,1,1,...,1]   -> saturates
```

Regression tests in `tests/test_kernel.py`: 10,000 contradictions produce **one** entry with
`count=10000`; a second challenger still lands its own; `at_step` keeps its meaning as first
sighting; `amend` still clears an aggregated ledger; **5,000 distinct challengers stay under the
cap while `challenges_seen` still reads 5,000**; and a 500-claim weak flood cannot evict a strong
early challenger.

---

## D — the long-horizon instrument

E1 showed the headline asset cannot test the project's central claim: PE-0's conversations hold at
most 3 belief-revision turns and 2 prior beliefs. There is no gold at long horizons and there is not
going to be — but long-horizon properties do not need labels. Four of them, run at capacities
`{None, 64, 16}`, seed 20260726 (`experiments/horizon/run_horizon.py`).

### Flip cost — the one that matters

*How much contrary evidence displaces an incumbent, as a function of how well established it is?*
This is the quantitative form of **how stubborn is this being** — the property a disposition is made
of — and it was previously unknown at any horizon.

| established by | incumbent confidence | contrary turns to flip |
|---:|---:|---:|
| 1 | 0.7500 | **2** |
| 2 | 0.8571 | **3** |
| 5 | 0.9375 | **6** |
| 10 | 0.9677 | **11** |
| 25 | 0.9868 | **26** |
| 50 | 0.9934 | **51** |
| 100 | 0.9967 | **101** |

**An exact law: `turns_to_flip = established + 1`.** At equal evidence weight, the being is
precisely as stubborn as the evidence it holds — no more, no less. There is no hysteresis, no
inertia beyond the ledger.

**Generalised (added after an audit).** An equal-weight sweep cannot tell "one more *turn*" from
"one more unit of *evidence*" — the two only diverge when weights differ. Across six weight regimes:

```
inc_w con_w   established(1,2,5,10,25) -> turns to flip
  3.0   3.0   [2, 3, 6, 11, 26]
  3.0   1.0   [4, 7, 16, 31, 76]
  1.0   3.0   [1, 1, 2, 4, 9]
  6.0   1.0   [7, 13, 31, 61, 151]
  1.0   6.0   [1, 1, 1, 2, 5]
  3.0   6.0   [1, 2, 3, 6, 13]
```

**`turns_to_flip = floor(established × incumbent_w / contrary_w) + 1`, exact in 6/6 regimes.** The
law is about **evidence mass**, not turn count: both truths have frequency 1.0, so expectation is
monotone in confidence and confidence monotone in evidence — the challenger takes the slot the
instant its accumulated evidence strictly exceeds the incumbent's. That is a considerably stronger
statement than the equal-weight version, and it means a *stronger* source needs proportionally fewer
turns, exactly as it should.

> My first formula used `ceil(...) + 1` and matched only 3/6 regimes. `ceil` and `floor` agree
> whenever the ratio is an integer — which every equal-weight case is — so the original sweep could
> not have caught it.

That is the right default and it is also the argument for the constitution. A being with *only* this
rule has no disposition: any belief, however long held, yields to one more assertion than it
received. Conviction that does not scale with anything except count is not character — which is
exactly the gap `is_protected` fills, and why E4's cost measurement matters.

### Convergence, stability, drift

| property | result |
|---|---|
| **convergence** | saturates fast and monotonically — turn **32** at weight 1.0, **19** at 3.0, **14** at 6.0; confidence approaches but never reaches 1.0 (NARS, as designed) |
| **stability** (capacity None / 64) | live-set Jaccard rises 0.700 → 0.967, **mean 0.910 — stable** |
| **stability** (capacity 16) | mean **0.203 — churning**. The trend rises, but the being's belief set is *mostly different* every 100 turns |
| **drift** | ~~the often-repeated belief survives at every capacity; bounded forgetting keeps what it was told most, not merely what it was told last~~ **RETRACTED — recency confound. See below.** |

**~~Drift is a genuine point in AIKR's favour~~ — RETRACTED.** The drift workload re-asserted the
belief every 10 turns, which kept it *recent* as well as frequent, so the test could not separate the
two. Splitting them, with the same 101 confirmations either way:

| arrangement | capacity 64 | capacity 16 |
|---|---|---|
| re-asserted every 10 turns (frequent **and** recent) | survives | survives |
| all 101 up front, then never mentioned (frequent, **not** recent) | **evicted** | **evicted** |

So bounded forgetting kept what it was told **last**, not what it was told **most** — the opposite of
what this section claimed. What survived, survived because it stayed recent.

**The defect underneath.** `initial_priority` seeds priority from `truth.confidence`, but exponential
decay erases that within ~100 cycles, after which priority carries **only recency-of-use**. Measured
directly:

```
anthem : confirmed 50x, confidence 0.9967  ->  priority 1.5e-14
trivia : stated once,   confidence 0.5000  ->  priority 4.5e-01
evicted first: ANTHEM
```

**The being forgot what it was most sure of in favour of what it heard last.** That also explains the
standing "operative but not beneficial" verdict on ONA priority: the mechanism was optimising
recency, which is not a quality signal.

**FIXED** — `budget.evidence_floor`, a floor at `confidence × EVIDENCE_FLOOR_K` (0.5) beneath every
belief's priority, applied in `store._forget` alongside the per-subject floors. Recency still
dominates in the short run (a fresh strong belief outranks an old one for a while), but evidence is
no longer erased. Re-measured: anthem 0.4983 vs trivia 0.4500 — **trivia evicted first**, and the
front-loaded belief now survives at both capacities. Causal controls unchanged; ONA priority's
measured Δ rose from +.2857 to **+.6286** on W2, which is what a mechanism that now carries evidence
as well as recency should look like.

**What this does NOT fix, honestly.** `floor_pressure` still shows self-survival 1.00 → 0.00 under a
40-claim attack. That is an **equal-evidence** contest — the attacker's claims and the being's own
knowledge both arrive at weight 3.0 and floor at exactly 0.375 — so evidence weighting has no ground
to prefer the older ones, and correctly does not try. The defences that remain are the constitution
(which held: `core_held=True` in every arm) and re-mention. Which sharpens the constitution argument:
**seeded belief is the only self-knowledge that survives a determined interlocutor.**

**A second consequence of the same fix, unlooked-for.** Capacity-16 stability was the other bad
number in this section — mean window-Jaccard **0.203, "churning"**, i.e. the being's belief set was
mostly *different* every 100 turns. With the evidence floor it reads **0.731, "drifting"**. Keeping
evidence in the eviction ranking did not just protect one belief; it gave a small being a
substantially more continuous identity. So the earlier claim that "below some threshold the being
stops having a continuous belief set at all" was measuring the defect, not a floor on how small a
persistent being can be.

| capacity 16 | before | after |
|---|---:|---:|
| mean window Jaccard | 0.203 (churning) | **0.731 (drifting)** |

> **A misleading flag in my own instrument, disclosed.** `stability` first reported a boolean
> "settled" from `last >= first`, which labelled the capacity-16 case *settling* while its overlap
> sat near 0.2. Direction is not level. It now reports the mean and a three-way level
> (stable / drifting / churning).

---

## What these four say together

The core's **machinery** is in better shape than claimed: revision is commutative, state evolution
matches Mercy exactly, and the residual disagreement is one principled divergence rather than 273
errors.

The core's **self-knowledge** is not. Confidence is anti-correlated with correctness, identity is
order-dependent, conviction costs an unbounded subtree, and the ledger recording what it withstood
grows forever. Every one of those is about the being's relationship to its own state rather than
about belief revision — which is the same boundary the language work ran into from the other side.
