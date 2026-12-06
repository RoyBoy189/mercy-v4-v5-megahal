"""Dependency graph + selective invalidation (JTMS relabeling).

Edge names are v4's own, aligned to RSI's `edge.schema.json` edge-type enum
(validated at test time). An edge ``(source, target, AUTHORITY_REQUIRED)`` means
*source depends on target's authority*: if target stops being live, source loses
that support.

Selective invalidation follows the JTMS rule — a belief is IN (live) iff it has
at least one valid justification. `AUTHORITY_REQUIRED` parents are alternative
justifications (staled only when ALL are lost); `DERIVED_FROM` parents are a
conjunctive premise set (staled when ANY is lost — a deduction needs all its
premises). Relabeling runs to a fixpoint so a staled belief can un-support its
own dependents. Grounded beliefs (no authority parents) are supported by their
own evidence and are never staled by relabeling.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from .beliefs import Belief, LIVE, PROVISIONAL, REJECTED, STALE, SUPERSEDED

AUTHORITY_REQUIRED = "AUTHORITY_REQUIRED"
DERIVED_FROM = "DERIVED_FROM"
REASONING_SUPPORT = "REASONING_SUPPORT"

#: edge types that carry authority support (losing all of them stales a belief)
SUPPORTING_EDGES = frozenset({AUTHORITY_REQUIRED, DERIVED_FROM})


@dataclass(frozen=True, slots=True)
class Edge:
    source: str        # dependent belief id
    target: str        # belief it depends on
    edge_type: str = AUTHORITY_REQUIRED


def authority_parents(edges: List[Edge], bid: str) -> List[str]:
    return [e.target for e in edges if e.source == bid and e.edge_type in SUPPORTING_EDGES]


def is_supported(beliefs: Dict[str, Belief], edges: List[Edge], bid: str) -> bool:
    parents = authority_parents(edges, bid)
    if not parents:
        return True  # grounded
    return any(beliefs[p].status in LIVE for p in parents if p in beliefs)


def remove_belief(beliefs: Dict[str, Belief], edges: List[Edge], bid: str) -> None:
    """Drop a belief and every edge touching it (used by Stage-2 eviction)."""
    beliefs.pop(bid, None)
    edges[:] = [e for e in edges if e.source != bid and e.target != bid]


def relabel(beliefs: Dict[str, Belief], edges: List[Edge], trace: List[str] | None = None) -> None:
    """**Well-founded** JTMS labeling.

    A belief is IN iff it is *grounded* (has no authority parents, so it rests on
    its own evidence) or is justified by its parents — computed as a **least
    fixpoint from the grounded set upward**, not as "any parent is currently live".

    The two supporting edge types justify differently:
      * `AUTHORITY_REQUIRED` parents are ALTERNATIVE justifications — any one
        IN parent suffices (classic JTMS disjunction);
      * `DERIVED_FROM` parents are a PREMISE SET — a deduced conclusion needs
        **all** of its premises, so one dead premise stales it. (All edges from
        one belief form a single premise set; alternative derivation paths for
        the same conclusion are not represented.)

    The fixpoint distinction matters twice:
      * beliefs whose support **returns** are revived (STALE -> live), which a
        one-way stale-only pass can never do; and
      * **circular support cannot sustain itself** — two beliefs justifying each
        other are not grounded, so neither enters the fixpoint.

    Terminal statuses (SUPERSEDED / REJECTED) are never revived; they are out of
    force by decision, not by loss of support.
    """
    terminal = {SUPERSEDED, REJECTED}
    candidates = [bid for bid, b in beliefs.items() if b.status not in terminal]
    any_of = {bid: [] for bid in candidates}   # AUTHORITY_REQUIRED: any suffices
    all_of = {bid: [] for bid in candidates}   # DERIVED_FROM: all required
    candidate_set = set(candidates)
    for e in edges:
        if e.source in candidate_set and e.edge_type in SUPPORTING_EDGES:
            (all_of if e.edge_type == DERIVED_FROM else any_of)[e.source].append(e.target)

    supported = {bid for bid in candidates
                 if not any_of[bid] and not all_of[bid]}           # grounded
    changed = True
    while changed:                                                 # least fixpoint
        changed = False
        for bid in candidates:
            if bid in supported:
                continue
            if (any(p in supported for p in any_of[bid])
                    or (all_of[bid] and all(p in supported for p in all_of[bid]))):
                supported.add(bid)
                changed = True

    for bid in candidates:
        b = beliefs[bid]
        if bid in supported:
            if b.status == STALE:                                  # support returned
                b.status = PROVISIONAL   # the store re-derives the per-key winner
                if trace is not None:
                    trace.append(f"    revive {bid} (support restored)")
        elif b.status in LIVE:
            b.status = STALE
            if trace is not None:
                trace.append(f"    relabel {bid} -> STALE (no well-founded support)")


__all__ = [
    "AUTHORITY_REQUIRED", "DERIVED_FROM", "REASONING_SUPPORT", "SUPPORTING_EDGES",
    "Edge", "authority_parents", "is_supported", "relabel", "remove_belief",
]
