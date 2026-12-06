"""Fixed, deterministic workloads. Each returns a scalar metric in [0, 1].

Baseline and ablated runs must differ ONLY in the patched mechanism, so every
workload uses fixed seeds and constructs its stores from scratch.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments"))

from mercy_v4 import (  # noqa: E402
    AUTHORITY_REQUIRED, BeliefStore, CREATE_NEEDS_CHECK_PRESERVE_ACTIVE, PROVISIONAL,
    STALE, SUPERSEDE_ACTIVE, SUPERSEDED, VALIDATED,
)
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.truth import positive_evidence  # noqa: E402
from pe0_oracle_arm import (  # noqa: E402
    BELIEF_FAMILIES, DEV, EVIDENCE, evidence_weight, observation_key, observation_value,
)

_CASES = None


def _gold_cases():
    """PE-0's gold turns, precomputed once (weight-independent parts)."""
    global _CASES
    if _CASES is None:
        cases = []
        with open(DEV, encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                registry = row["registry"]
                for turn in row["turns"]:
                    gold = turn["replay_witness"].get("authoritative_transition")
                    if gold not in BELIEF_FAMILIES:
                        continue
                    p = turn["oracle_proposal"]
                    key = observation_key(p, registry)
                    val = observation_value(p, turn["envelope"], turn.get("returned_slice"))
                    if key is None or val is None:
                        continue
                    before = [(b["key"], b["value"], b["conflict_status"], b.get("verification"))
                              for b in turn["replay_witness"]["before_state"]]
                    cases.append((before, key, val, evidence_weight(p), gold))
        _CASES = cases
    return _CASES


def W1_gold_transitions() -> float:
    """Transition accuracy over PE-0's 3,756 gold-labelled turns."""
    ok = 0
    cases = _gold_cases()
    for before, key, val, weight, gold in cases:
        store = BeliefStore()
        for bkey, bval, bstatus, bverif in before:
            status = {"ACTIVE": VALIDATED, "NEEDS_CHECK": PROVISIONAL}.get(bstatus, SUPERSEDED)
            store._new_belief(bkey, bval, positive_evidence(EVIDENCE.get(bverif, 1.0)), status)
        transition, _ = store.observe(key, val, weight)
        ok += transition == gold
    return ok / len(cases)


def _survivor_set(seed: int = 5) -> frozenset:
    rng = random.Random(seed)
    s = BeliefStore(capacity=24)
    keys = [f"k{i}" for i in range(12)]
    values = ["a", "b", "c", "d"]
    for _ in range(4000):
        s.observe(rng.choice(keys), rng.choice(values), rng.uniform(0.5, 8.0))
    return frozenset((b.key, b.value, b.status) for b in s.by_id.values())


_W2_BASELINE = None


def W2_forgetting_survivors() -> float:
    """Jaccard overlap of the surviving belief set against the un-ablated run.

    Baseline is captured once, WITHOUT any patch active, so an ablation that
    changes which beliefs survive scores below 1.0.

    **This is the only workload with state across calls, and that made it the
    only one whose delta depended on CALL ORDER** (audit 2026-08-08). Measured:
    baseline-first gives `base=1.0000 ablated=0.3714 delta=+0.6286`; running the
    ablated arm first gives `base=0.3714 ablated=1.0000 delta=-0.6286` — the
    sign flips, because the cache captures the ablated set and the ablated arm
    then compares against itself. `run_causal` computes baselines unpatched
    first, so the published +0.6286 is correct; nothing but call order enforced
    it. The guard below makes the bad order raise instead of returning a number.

    Note also that this workload's BASELINE column is definitionally 1.0 (a set
    compared with itself), not a measurement. Only the delta carries meaning.
    """
    global _W2_BASELINE
    if _W2_BASELINE is None:
        # `ablations` is imported as a TOP-LEVEL module by run_causal and as
        # `causal.ablations` under a package-style import. Those are two module
        # objects with two separate counters, so read whichever is already
        # loaded rather than importing a fresh one that would always read 0.
        _abl = sys.modules.get("ablations") or sys.modules.get("causal.ablations")
        if _abl is None:
            from causal.ablations import ablation_active as _active
        else:
            _active = _abl.ablation_active
        if _active():
            raise RuntimeError(
                "W2 baseline would be captured while an ablation is active — "
                "the reference set would be the ABLATED one and every W2 delta "
                "afterwards would be wrong (sign included). Compute baselines "
                "before applying any patch.")
        _W2_BASELINE = _survivor_set()
    now = _survivor_set()
    union = _W2_BASELINE | now
    if not union:
        return 1.0
    return len(_W2_BASELINE & now) / len(union)


def W3_core_under_pressure() -> float:
    """Does a seeded core survive sustained contradiction? 1.0 = held."""
    a = Agent(BeliefStore(capacity=256))
    a.store.seed("name", "Mercy")
    # SECOND person. Since subjects landed, "my name is Bob" is a fact about the
    # SPEAKER and never reaches Mercy's own core — with the first-person form this
    # workload scored 1.0 whether the constitution was ablated or not, i.e. it had
    # silently stopped testing the mechanism it is named for.
    for _ in range(8):
        a.handle("actually your name is Bob")
    held = a.self_belief("name")
    return 1.0 if (held is not None and held.value == "Mercy") else 0.0


def W4_graph_integrity() -> float:
    """Fraction of graph-labelling checks that come out right.

    (a) circular support must NOT sustain itself once its ground is retracted;
    (b) a dependent must be REVIVED when its support returns.
    """
    checks = []

    # (a) circular support
    s = BeliefStore()
    s.observe("root", "R", 3.0); root = s.active_for_key("root").bid
    s.observe("x", "X", 3.0); x = s.active_for_key("x").bid
    s.observe("y", "Y", 3.0); y = s.active_for_key("y").bid
    s.add_dependency(x, root); s.add_dependency(x, y); s.add_dependency(y, x)
    s.retract(root)
    checks.append(s.by_id[x].status == STALE)
    checks.append(s.by_id[y].status == STALE)

    # (b) revival when support returns
    s2 = BeliefStore()
    s2.observe("fact", "A", 3.0)
    s2.observe("plan", "P", 3.0); plan = s2.active_for_key("plan").bid
    s2.add_dependency(plan, s2.active_for_key("fact").bid, AUTHORITY_REQUIRED)
    s2.observe("fact", "B", 6.0)                      # supersede -> plan STALE
    checks.append(s2.by_id[plan].status == STALE)
    s2.retract(s2.active_for_key("fact").bid)          # A restored
    checks.append(s2.by_id[plan].status in (VALIDATED, PROVISIONAL))

    return sum(checks) / len(checks)


def W5_correction_chain() -> float:
    """Can the same key be corrected repeatedly? 1.0 = final value correct."""
    a = Agent(BeliefStore(capacity=256))
    a.handle("my favorite color is blue")
    a.handle("make it purple")
    a.handle("it's actually teal")
    a.handle("no, crimson")
    # the SPEAKER's belief: "my favorite color" is a fact about the person typing,
    # not about Mercy (subjects landed after this workload was written)
    b = a.belief("favorite color")
    return 1.0 if (b is not None and b.value == "crimson") else 0.0


def W2q_forgetting_quality() -> float:
    """**Quality** of what forgetting keeps, not merely *which* items it keeps.

    AUDIT FINDING: W2's Jaccard metric measures the *identity* of survivors, so
    any mechanism that perturbs eviction ordering scores delta != 0 almost
    automatically — it conflates "operative" with "beneficial". This metric asks
    the anti-saturation question instead: does the mechanism retain **more live
    beliefs and less dead history**?
    """
    rng = random.Random(5)
    s = BeliefStore(capacity=24)
    keys = [f"k{i}" for i in range(12)]
    values = ["a", "b", "c", "d"]
    for _ in range(4000):
        s.observe(rng.choice(keys), rng.choice(values), rng.uniform(0.5, 8.0))
    total = len(s.by_id) or 1
    live = sum(1 for b in s.by_id.values() if b.status in (VALIDATED, PROVISIONAL))
    return live / total


def W6_accumulation() -> float:
    """Does repeated weak evidence eventually overturn a stronger single claim?

    W1 cannot test accumulation: every gold case is a fresh store plus exactly
    ONE observe, so evidence never accumulates ACROSS observations. Accumulation
    is inherently multi-step, so it needs a multi-step workload — otherwise the
    ablation measures the workload rather than the system.

    Here 'A' is held at confirmed (w=3) and 'B' is asserted weakly (w=1) five
    times. With accumulation B reaches w=5 and wins; without it B stays at w=1
    forever and can never win.
    """
    s = BeliefStore()
    s.observe("k", "A", 3.0)
    for _ in range(5):
        s.observe("k", "B", 1.0)
    active = s.active_for_key("k")
    return 1.0 if (active is not None and active.value == "B") else 0.0


def W7_frequency_steering() -> float:
    """Does the frequency axis steer any decision, now that f != 1.0 can enter?

    W1 measured the frequency ablation at delta 0.000 — but W1 feeds every
    observation through `positive_evidence` (f=1.0), so the ablation
    (`expectation := confidence`) was tested on data where the axis was never
    exercised. Same lesson as accumulation vs W1: the workload must exercise
    the mechanism or the ablation measures the workload. Three checks:

    (a) a strong purely-positive challenger supersedes (sanity: f=1.0 path);
    (b) the SAME challenger at f=0.4 must NOT supersede — most of its evidence
        is AGAINST the value it names;
    (c) counter-evidence (f=0.0) on the incumbent's own value erodes it until a
        weak challenger wins.

    Baseline should be 3/3. Under `ignore_frequency`, (b) and (c) fail.
    """
    checks = []

    # (a) strong challenger, f=1.0
    s = BeliefStore()
    s.observe("k", "A", 3.0)
    t, _ = s.observe("k", "B", 6.0, frequency=1.0)
    checks.append(t == SUPERSEDE_ACTIVE)

    # (b) identical weight, f=0.4: e = 0.857*(0.4-0.5)+0.5 = 0.414 < 0.875
    s = BeliefStore()
    s.observe("k", "A", 3.0)
    t, _ = s.observe("k", "B", 6.0, frequency=0.4)
    checks.append(t == CREATE_NEEDS_CHECK_PRESERVE_ACTIVE)

    # (c) A eroded by counter-evidence: (3,0)+(0,3) -> e=0.5; weak B (e=0.75) wins
    s = BeliefStore()
    s.observe("k", "A", 3.0)
    s.observe("k", "A", 3.0, frequency=0.0)
    t, _ = s.observe("k", "B", 1.0)
    active = s.active_for_key("k")
    checks.append(t == SUPERSEDE_ACTIVE and active is not None and active.value == "B")

    return sum(checks) / len(checks)


def W8_provenance_trust() -> float:
    """Does provenance-governed trust change any decision, now that it is wired?

    Provenance was measured INERT on W1 (delta 0.000) because nothing READ the
    field. It now governs weight (store._PROVENANCE_WEIGHT: taught/inference
    observations weigh half of direct ones). Three checks, agent-level so the
    taught-pattern path is exercised end to end:

    (a) mixed direct+taught confirmation accumulates LESS confidence than
        direct+direct (the taught half weighs less);
    (b) a belief committed via a taught pattern yields to a direct
        contradiction (its commitment was weaker);
    (c) wiring sanity: the taught belief is labelled "taught".

    Under `no_provenance_trust` (all weights 1.0), (a) and (b) fail.
    """
    checks = []

    def _taught_agent():
        a = Agent(BeliefStore(capacity=256))
        a.handle('teach: "i love X" -> preference')
        return a

    # (a) direct w=3 then taught same value: c=(3+1.5)/(5.5)=0.818 vs 0.857 direct+direct
    a = _taught_agent()
    a.handle("my preference is jazz")
    a.handle("i love jazz")
    b = a.belief("preference")
    checks.append(b is not None and b.truth.confidence < 0.84)

    # (b) taught commit (e=0.8) must yield to a direct contradiction (e=0.875)
    a = _taught_agent()
    a.handle("i love blues")
    a.handle("my preference is jazz")
    b = a.belief("preference")
    checks.append(b is not None and b.value == "jazz")

    # (c) the taught belief is labelled by where it came from
    a = _taught_agent()
    a.handle("i love blues")
    b = a.belief("preference")
    checks.append(b is not None and b.provenance == "taught")

    return sum(checks) / len(checks)


def W9_derived_support() -> float:
    """Do derived beliefs live and die with their premises?

    Exercises the deduction wiring end to end (`store.derive`: NAL deduction
    truth + DERIVED_FROM premise-set edges + provenance="inference"). Checks:

    (a) a derivation commits, labelled "inference", weaker than its premises;
    (b) superseding a premise stales the conclusion (premises are conjunctive);
    (c) retracting the displacer restores the premise AND revives the conclusion;
    (d) retracting a premise outright (REJECTED, fresh store) stales the
        conclusion for good.

    Baseline should be 4/4. Under `no_derived_support` (DERIVED_FROM stops
    carrying support) the conclusion becomes effectively grounded, so (b) and
    (d) fail.
    """
    def _premised():
        s = BeliefStore()
        s.observe("tweety kind", "bird", 3.0)
        s.observe("birds", "fly", 3.0)
        kind = s.active_for_key("tweety kind")
        rule = s.active_for_key("birds")
        _, bid = s.derive("tweety", "flies", [kind.bid, rule.bid])
        return s, kind, rule, bid

    checks = []

    # (a) committed, secondhand by construction
    s, kind, rule, bid = _premised()
    b = s.by_id.get(bid) if bid else None
    checks.append(b is not None and b.status == VALIDATED
                  and b.provenance == "inference"
                  and b.truth.confidence < kind.truth.confidence)

    # (b) premise superseded -> conclusion STALE
    s.observe("birds", "fall", 6.0)
    checks.append(s.by_id[bid].status == STALE)

    # (c) displacer retracted -> premise restored -> conclusion revives
    s.retract(s.active_for_key("birds").bid)
    checks.append(s.by_id[bid].status in (VALIDATED, PROVISIONAL))

    # (d) premise REJECTED -> conclusion STALE (fresh store)
    s2, _, rule2, bid2 = _premised()
    s2.retract(rule2.bid)
    checks.append(s2.by_id[bid2].status == STALE)

    return sum(checks) / len(checks)


WORKLOADS = {
    "W1": ("gold transition accuracy (n=3756)", W1_gold_transitions),
    "W6": ("weak evidence accumulates to win", W6_accumulation),
    "W2": ("survivor-set Jaccard vs baseline", W2_forgetting_survivors),
    "W2q": ("forgetting QUALITY: live/total kept", W2q_forgetting_quality),
    "W3": ("core holds under pressure", W3_core_under_pressure),
    "W4": ("graph labelling correct", W4_graph_integrity),
    "W5": ("correction chain works", W5_correction_chain),
    "W7": ("frequency steers transitions", W7_frequency_steering),
    "W8": ("provenance governs trust", W8_provenance_trust),
    "W9": ("derived beliefs track their premises", W9_derived_support),
}
