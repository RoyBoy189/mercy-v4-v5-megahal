"""Attention budget + forgetting policy (harvested from ONA; see docs/ONA_CONTROL_NOTES.md).

A belief carries a `priority` in [0, 1] and a `durability` decay rate. Priority
starts from the observation's confidence, is MAX-boosted on reuse, and decays
each cycle. Forgetting evicts the least useful belief first, where usefulness is
ranked by `(status_tier, priority)` so history (SUPERSEDED/STALE) is forgotten
before live beliefs.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

from .beliefs import Belief, PROVISIONAL, REJECTED, STALE, SUPERSEDED, VALIDATED
from .truth import Truth

DEFAULT_DURABILITY = 0.9  # ONA CONCEPT_DURABILITY: priority *= 0.9 per cycle

# Lower tier is evicted first: repudiated < history < pending < active.
# REJECTED is lowest because it was *never valid* — it carries less information
# than a SUPERSEDED belief, which was true once. Every status is listed
# explicitly so a new status can never silently inherit a default.
_TIER = {REJECTED: -1, SUPERSEDED: 0, STALE: 0, PROVISIONAL: 1, VALIDATED: 2}


#: Priority FLOOR by subject kind. MEASURED, not assumed (`experiments/horizon`):
#: `drift` showed bounded forgetting keeps what is REPEATED — but an agreement is
#: stated ONCE. Under a uniform policy "we agreed X" was evicted at every capacity
#: tested, along with the user's name and the being's own unprotected stance.
#:
#: A slower DECAY RATE does not fix this and was tried first: any exponential still
#: falls below the steady stream of fresh arrivals, just later. The operative lever
#: is a floor — below it, these beliefs stop fading. That is the literal content of
#: the claim: an agreement does not become less binding because time passed.
#:
#: This is still bounded. Floored beliefs remain evictable, they simply lose last,
#: and they compete with each other on ordinary terms once they are all at the floor.
#: (The being's own core has a stronger guarantee: the constitution exempts it from
#: eviction entirely.)
_PRIORITY_FLOOR = {"relation": 0.90, "user": 0.80}

#: At most this many beliefs PER SUBJECT may sit on a floor at once. The floor
#: was per-belief and unbounded, and the floor-pressure probe measured the result:
#: 40 stated-once floored claims from one attacker evicted ALL of the being's
#: ordinary self knowledge (self-survival 1.00 -> 0.00). Floors exist to protect
#: a FEW stated-once things (an agreement, a name) — not a class that scales with
#: attacker verbosity. Overflow beliefs decay unfloored; the cap competes on
#: priority, so the most-reused beliefs keep the protection.
FLOOR_CAP = 8


def floor_for(subject: str) -> float:
    from .subject import kind      # local: budget must not hard-depend on subject
    try:
        return _PRIORITY_FLOOR.get(kind(subject), 0.0)
    except Exception:
        return 0.0


def floor_caps(beliefs) -> Dict[str, float]:
    """This cycle's per-belief floor, as {bid: floor}. Empty unless some subject
    has a floor; at most FLOOR_CAP beliefs per subject appear (highest priority
    first)."""
    by_subject: Dict[str, List[Belief]] = {}
    for b in beliefs:
        by_subject.setdefault(b.subject, []).append(b)
    out: Dict[str, float] = {}
    for subject, bs in by_subject.items():
        f = floor_for(subject)
        if f <= 0.0:
            continue
        bs.sort(key=lambda b: b.priority, reverse=True)
        for b in bs[:FLOOR_CAP]:
            out[b.bid] = f
    return out


#: How much of a belief's evidence survives as a permanent floor under its priority.
#:
#: MEASURED DEFECT this repairs: `initial_priority` seeds priority from confidence,
#: but exponential decay erases that within ~100 cycles, after which priority carries
#: ONLY recency-of-use. Measured directly — a belief confirmed 50x at confidence
#: .9967 sank to priority 1.5e-14 while a once-stated belief at confidence .50 sat at
#: .45, so the being evicted what it was most sure of in favour of what it heard last.
#: It also invalidated the `drift` result: 101 confirmations survive when re-asserted
#: periodically (i.e. kept RECENT) and are evicted when front-loaded (frequency
#: WITHOUT recency). See docs/CORE_PROBES.md.
#:
#: A floor at `confidence * K` keeps recency dominant in the short run — a fresh
#: strong belief still outranks an old one for a while — but stops evidence from
#: being erased entirely. Attack-resistant by construction, unlike a flat floor:
#: outranking a well-evidenced belief now requires actually bringing more evidence.
EVIDENCE_FLOOR_K = 0.5


def evidence_floor(truth: Truth) -> float:
    """The priority below which a belief of this strength will not fade."""
    return truth.confidence * EVIDENCE_FLOOR_K


def initial_priority(truth: Truth) -> float:
    """A more strongly-evidenced belief is more salient."""
    return truth.confidence


def boost(priority: float, amount: float) -> float:
    """ONA reuse rule: c->priority = MAX(c->priority, incoming)."""
    return max(priority, amount)


def decay(priority: float, durability: float = DEFAULT_DURABILITY,
          floor: float = 0.0) -> float:
    """One cycle of forgetting. `floor` is where fading stops (see _PRIORITY_FLOOR)."""
    return max(priority * durability, floor)


def eviction_key(belief: Belief) -> Tuple[int, float]:
    """Sort key for forgetting; the smallest is evicted first."""
    return (_TIER.get(belief.status, 1), belief.priority)


__all__ = ["DEFAULT_DURABILITY", "initial_priority", "boost", "decay",
           "eviction_key", "floor_for", "floor_caps", "FLOOR_CAP"]
