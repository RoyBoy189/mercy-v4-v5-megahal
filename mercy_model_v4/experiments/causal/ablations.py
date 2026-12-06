"""One context manager per mechanism. Each patches EXACTLY ONE symbol and restores it.

Two method rules from the ablation literature are enforced here:

  * **one axis at a time** — no ablation touches more than a single mechanism
    (Phase 2.75c's `frozen_clock` is the cautionary case: it changed authority,
    early commitment and verification depth simultaneously, so its result was
    uninterpretable);
  * **freeze / randomise rather than delete** — deleting a field changes the
    system's shape, not just the mechanism under test.

**Patching gotcha:** `from .truth import revise` binds by *value*, so patching
`mercy_v4.truth.revise` would NOT affect `mercy_v4.store`. Every patch below
therefore targets the symbol **where it is used**, not where it is defined.
"""

from __future__ import annotations

import random
import sys
from contextlib import contextmanager
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "src"))
sys.path.insert(0, str(_REPO / "experiments"))

from mercy_v4.subject import SELF  # noqa: E402
from mercy_v4 import agent as agent_mod
from mercy_v4 import graph as graph_mod
from mercy_v4 import store as store_mod
from mercy_v4.beliefs import LIVE, PROVISIONAL, STALE, Belief
from mercy_v4.kernel import Constitution
from mercy_v4.truth import Truth


#: How many patches are currently applied. Workloads that CACHE anything across
#: calls must refuse to populate that cache while this is non-zero — otherwise a
#: baseline captured under an ablation silently becomes the reference (see
#: `workloads.W2_forgetting_survivors`, audit 2026-08-08).
_ACTIVE = 0


def ablation_active() -> bool:
    """True while any ablation context manager is applied."""
    return _ACTIVE > 0


@contextmanager
def _patch(obj, name, value):
    global _ACTIVE
    original = getattr(obj, name)
    setattr(obj, name, value)
    _ACTIVE += 1
    try:
        yield
    finally:
        _ACTIVE -= 1
        setattr(obj, name, original)


# --- 1. expectation comparison decides transitions -------------------------
@contextmanager
def randomise_expectation(seed: int = 0):
    rng = random.Random(seed)
    with _patch(Truth, "expectation", lambda self: rng.random()):
        yield


# --- 2. evidence accumulation (revision) -----------------------------------
@contextmanager
def no_accumulation():
    """`revise(a, b)` returns b: the newest evidence replaces rather than sums."""
    with _patch(store_mod, "revise", lambda a, b: b):
        yield


# --- 3. well-founded support (POSITIVE CONTROL: known load-bearing) --------
@contextmanager
def naive_support():
    """Revert to the pre-audit labelling: 'is ANY parent live?', one-way to STALE.
    Cannot revive, and lets circular support sustain itself."""
    def naive_relabel(beliefs, edges, trace=None):
        changed = True
        while changed:
            changed = False
            for b in beliefs.values():
                if b.status in LIVE and not graph_mod.is_supported(beliefs, edges, b.bid):
                    b.status = STALE
                    changed = True
    with _patch(store_mod, "relabel", naive_relabel):
        yield


# --- 4. constitutional protection ------------------------------------------
@contextmanager
def no_constitution():
    with _patch(Constitution, "is_protected", lambda self, belief: False):
        yield


# --- 5. ONA priority + decay drives forgetting ------------------------------
@contextmanager
def freeze_priority():
    """Every belief gets the same constant priority and never decays, so the
    eviction key collapses to the status TIER alone. If forgetting is unchanged,
    the ONA priority/decay harvest is decorative."""
    with _patch(store_mod, "initial_priority", lambda truth: 0.5):
        # `floor` third arg: subject-kind priority floors (see budget._PRIORITY_FLOOR).
        # Freezing priority must swallow it too, or this ablation would silently
        # measure "no priority AND no floor" as though it were one intervention.
        with _patch(store_mod, "decay", lambda p, d=None, floor=0.0: 0.5):
            with _patch(store_mod, "boost", lambda p, amount: 0.5):
                yield


# --- 6. provenance ----------------------------------------------------------
@contextmanager
def randomise_provenance(seed: int = 0):
    rng = random.Random(seed)
    original = store_mod.BeliefStore._new_belief

    def patched(self, key, value, truth, status, provenance="input", subject=SELF):
        b = original(self, key, value, truth, status, provenance, subject)
        b.provenance = rng.choice(["input", "self", "tool", "inference", "constitution"])
        return b

    with _patch(store_mod.BeliefStore, "_new_belief", patched):
        yield


# --- 7. frequency dimension -------------------------------------------------
@contextmanager
def ignore_frequency():
    """Expectation uses confidence alone. If nothing changes, the frequency axis
    contributes nothing to any decision."""
    with _patch(Truth, "expectation", lambda self: self.confidence):
        yield


# --- 8. correction-relative weighting ---------------------------------------
@contextmanager
def fixed_correction_weight():
    """Revert to the pre-fix behaviour: a correction is a fixed quantity of
    evidence rather than force relative to the incumbent."""
    with _patch(agent_mod.Agent, "_weight_for",
                lambda self, strength, key, value, subject=None: agent_mod.WEIGHT[strength]):
        yield


# --- 6b. provenance-governed trust -------------------------------------------
@contextmanager
def no_provenance_trust():
    """Every observation weighs the same wherever it came from. NOTE this ablates
    the TRUST mapping (store._PROVENANCE_WEIGHT), which is the wired mechanism —
    `randomise_provenance` above randomises the stored LABEL after decisions are
    made and would measure nothing here even though the wiring is live."""
    with _patch(store_mod, "_PROVENANCE_WEIGHT", {}):
        yield


# --- 9. derived-belief support (DERIVED_FROM) --------------------------------
@contextmanager
def no_derived_support():
    """DERIVED_FROM edges stop carrying support: the edge still exists (shape
    preserved), it just no longer justifies. A derived conclusion then rests on
    its own recorded evidence like a grounded belief — it survives its premises'
    death, which is exactly the non-monotonicity the mechanism exists to prevent.
    Patched in graph_mod: `relabel` resolves SUPPORTING_EDGES from its own module
    globals at call time, so every store sees the patch."""
    with _patch(graph_mod, "SUPPORTING_EDGES",
                frozenset({graph_mod.AUTHORITY_REQUIRED})):
        yield


# --- C-  negative control: the debug trace ----------------------------------
@contextmanager
def no_trace():
    """Keep the trace permanently empty. It is append-only and never read by a
    decision, so a non-zero Δ here would mean the harness is hallucinating
    effects and none of its other numbers can be trusted."""
    with _patch(store_mod.BeliefStore, "_trim_trace", lambda self: self.trace.clear()):
        yield


@contextmanager
def none():
    """Baseline: no intervention."""
    yield


# AUDIT FINDING: the first version declared the harness "TRUSTED" on two controls
# covering only two of six workloads. W2 (which carried the headline ONA result),
# W3, W5 and W6 had NO control at all. Every workload now carries a negative
# control, so "this workload does not invent effects" is established per-workload
# rather than assumed from a different one.
ABLATIONS = [
    ("1  expectation decides transitions", "W1", randomise_expectation, "large"),
    ("2  evidence accumulation (revise)", "W6", no_accumulation, "large"),
    ("3  well-founded support  [+ctrl]", "W4", naive_support, "large"),
    ("4  constitutional protection", "W3", no_constitution, "large"),
    ("5  ONA priority + decay", "W2", freeze_priority, "INERT?"),
    ("6  provenance", "W1", randomise_provenance, "INERT?"),
    ("7  frequency dimension", "W1", ignore_frequency, "INERT?"),
    # W1 never exercises f (every observation is f=1.0), so row 7 measured the
    # workload, not the mechanism. 7b re-measures on W7, which does exercise it.
    ("7b frequency dimension (exercised)", "W7", ignore_frequency, "INERT?"),
    ("8  correction-relative weight", "W5", fixed_correction_weight, "large"),
    ("6b provenance trust (wired)", "W8", no_provenance_trust, "INERT?"),
    ("9  derived-belief support", "W9", no_derived_support, "large"),
    ("5q ONA priority: QUALITY?", "W2q", freeze_priority, "?"),
    ("C- trace [-ctrl W1]", "W1", no_trace, "0.000"),
    ("C- trace [-ctrl W2]", "W2", no_trace, "0.000"),
    ("C- trace [-ctrl W3]", "W3", no_trace, "0.000"),
    ("C- trace [-ctrl W4]", "W4", no_trace, "0.000"),
    ("C- trace [-ctrl W5]", "W5", no_trace, "0.000"),
    ("C- trace [-ctrl W6]", "W6", no_trace, "0.000"),
    ("C- trace [-ctrl W7]", "W7", no_trace, "0.000"),
    ("C- trace [-ctrl W8]", "W8", no_trace, "0.000"),
    ("C- trace [-ctrl W9]", "W9", no_trace, "0.000"),
    ("C- trace [-ctrl W2q]", "W2q", no_trace, "0.000"),
]
