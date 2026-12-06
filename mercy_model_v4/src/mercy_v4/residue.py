"""Residue: the held-but-not-dominant record.

The residue framework (residue_experiments, 2026-03) defines it rigorously:
what was *available* and was suppressed — parked rivals, held challenges,
retracted-but-restorable beliefs. A log of these is not residue; residue is
SUPPOSED to change later behavior. mercy v4 already writes the record
everywhere (PROVISIONAL challengers, the conflict ledger, SUPERSEDED lineage)
— and until now NOTHING read it with intent.

This module is the read channel. Pure queries over the store, same contract
as view.py. Nothing here mutates; influence is the caller's job.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .beliefs import LIVE, PROVISIONAL, SUPERSEDED, VALIDATED
from .store import BeliefStore
from .subject import SELF


def parked(store: BeliefStore, subject: Optional[str] = None) -> Dict[str, List]:
    """Keys carrying a live but non-dominant challenger: 'I was also told X'.

    These are the answers a user is owed when the active belief isn't the
    whole story — every supersession without a park is a ruling; every park
    is still live.
    """
    out: Dict[str, List] = {}
    for b in store.by_id.values():
        if b.status != PROVISIONAL:
            continue
        if subject is not None and b.subject != subject:
            continue
        out.setdefault(b.key, []).append(b)
    return out


def held_residue(store: BeliefStore, subject: str = SELF) -> List[dict]:
    """Constitutional pressure: every conflict the ledger keeps.

    Reads from the kernel's Conflict rows (never rebuilt — the ledger is the
    record of record). One row per distinct challenger, with count.
    """
    out = []
    for c in store.constitution.conflicts:
        if c.subject != subject:
            continue
        out.append({"key": c.key, "held_value": c.held_value,
                    "incoming": c.incoming_value, "challenges": c.count,
                    "since_step": c.at_step, "strongest": c.incoming_confidence})
    return out


def restless(store: BeliefStore) -> List[Tuple[str, str, int]]:
    """(key, value, confirmations) ordered by how much evidence has been
    parked against their active rivals, largest first. The measure of how
    suppressed something is."""
    out = []
    for b in store.by_id.values():
        if b.status != PROVISIONAL:
            continue
        act = store.active_for(b.key, b.subject)
        if act is None:
            continue
        out.append((b.key, b.value, b.confirmations))
    out.sort(key=lambda r: -r[2])
    return out


def pressure_report(store: BeliefStore) -> str:
    """The one-line summary: what is being contested hardest right now."""
    rows = restless(store)
    cons = held_residue(store)
    if not rows and not cons:
        return "Nothing is contested."
    bits = []
    if rows:
        bits.append(f"most-parked key: {rows[0][0]}")
    if cons:
        top = sorted(cons, key=lambda c: -c["challenges"])
        bits.append(f"most-challenged core: {top[0]['key']} "
                    f"({top[0]['challenges']} challenges)")
    return "; ".join(bits)


__all__ = ["parked", "held_residue", "restless", "pressure_report"]
