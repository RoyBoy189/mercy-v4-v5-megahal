"""The read surface — the half of the seam that did not exist.

The WRITE side has been parser-independent all along: `experiments/pe0_oracle_arm.py`
drives the core with `store.observe(...)` and no `Agent` at all, scoring 92.7% on 3,756
gold turns. The READ side was not. `agent.py` scanned `store.by_id` directly eighteen
times and reached into a private constructor once, so a future Cortex would inherit
that coupling and swapping the parser would mean touching the core.

This module is that missing half: **pure reads, no mutation**. Together with
`observe` / `seed` / `amend` / `retract`, it is the contract a Cortex plugs into.

Every query takes a subject and defaults to `SELF`, so the being's own beliefs stay
the unmarked case.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .beliefs import Belief, LIVE, SUPERSEDED, VALIDATED
from .kernel import Conflict
from .store import BeliefStore
from .subject import SELF

# -- beliefs ---------------------------------------------------------------


def active(store: BeliefStore, key: str, subject: str = SELF) -> Optional[Belief]:
    """The belief holding the active slot on `(subject, key)`."""
    return store.active_for(key, subject)


def live(store: BeliefStore, key: str, subject: str = SELF) -> List[Belief]:
    """Every live belief on `(subject, key)` — the active one and its challengers."""
    return [b for b in store.by_id.values()
            if b.subject == subject and b.key == key and b.status in LIVE]


def beliefs_about(store: BeliefStore, subject: str = SELF,
                  status: Optional[str] = None) -> List[Belief]:
    """Everything held about a subject, optionally filtered by status."""
    return [b for b in store.by_id.values()
            if b.subject == subject and (status is None or b.status == status)]


def all_subjects(store: BeliefStore) -> List[str]:
    """Every subject the store knows anything about — who this being has a
    relationship with, read off the record rather than configured."""
    return sorted({b.subject for b in store.by_id.values()})


def keys_for(store: BeliefStore, subject: str = SELF) -> List[str]:
    return sorted({b.key for b in store.by_id.values() if b.subject == subject})


def by_status(store: BeliefStore, status: str,
              subject: Optional[str] = None) -> List[Belief]:
    """All beliefs in a status; `subject=None` means across all subjects."""
    return [b for b in store.by_id.values()
            if b.status == status and (subject is None or b.subject == subject)]


def get(store: BeliefStore, bid: str) -> Optional[Belief]:
    return store.by_id.get(bid)


# -- confirmations ---------------------------------------------------------


def confirmations(store: BeliefStore, key: str, value: str,
                  subject: str = SELF) -> int:
    """How many times `(subject, key, value)` has been asserted, **across the whole
    history** rather than on one belief object.

    An audit found that `Belief.confirmations` dies with supersession: assert `blue`
    4x, supersede with `green`, assert `blue` 3x more, and you get two objects reading
    4 and 3 — "you have told me this seven times" was unrecoverable. Summing over every
    belief for the triple restores it with no new state. This matters more now that
    beliefs have subjects, because that sentence is a relational one.
    """
    return sum(b.confirmations for b in store.by_id.values()
               if b.subject == subject and b.key == key and b.value == value)


# -- the constitution ------------------------------------------------------


def is_core(store: BeliefStore, key: str, subject: str = SELF) -> bool:
    """Is `(subject, key)` a constitutional slot?  NOTE this is about the SLOT, not
    about any particular belief in it — a challenger parked on a protected key is
    not itself core. Use `is_core_belief` when labelling a specific belief."""
    return store.constitution.is_protected_pair(key, subject)


def is_core_belief(store: BeliefStore, belief: Belief) -> bool:
    """Is THIS belief the protected one? Only the active belief on a constitutional
    slot is; a PROVISIONAL rival sitting on the same key is precisely what the
    kernel is holding *against*."""
    return store.constitution.is_protected(belief)


def held_by_constitution(store: BeliefStore,
                         subject: Optional[str] = None) -> List[Belief]:
    """The beliefs this being actually holds as core."""
    return [b for b in store.by_id.values()
            if b.status == VALIDATED
            and (subject is None or b.subject == subject)
            and store.constitution.is_protected_pair(b.key, b.subject)]


def conflicts(store: BeliefStore, key: Optional[str] = None,
              subject: str = SELF) -> List[Conflict]:
    """Unresolved challenges — to one key, or to everything about a subject."""
    if key is not None:
        return store.constitution.conflicts_for(key, subject)
    return [c for c in store.constitution.conflicts if c.subject == subject]


def pressure(store: BeliefStore, key: Optional[str] = None,
             subject: str = SELF) -> Tuple[int, int]:
    """`(distinct challengers, total attempts)` — two different numbers since the
    ledger aggregates repeats, and both are worth reporting."""
    rows = conflicts(store, key, subject)
    return len(rows), sum(c.count for c in rows)


def contested(store: BeliefStore, subject: str,
              key: Optional[str] = None) -> List[Tuple[str, List[Belief]]]:
    """Keys carrying more than one LIVE belief — the being holds rivals and cannot
    say which is right.

    Distinct from `conflicts`, which reads the CONSTITUTIONAL ledger only. That
    ledger is written from one place (`store._hold_conflict`) and only when
    `constitution.is_protected` passes, so an ordinary contested key never enters
    it: rivalry on a non-core key produces `CREATE_NEEDS_CHECK_PRESERVE_ACTIVE`
    and leaves no trace there. The two mean different things and must not be
    merged — a constitutional conflict is "I won't change this on evidence
    alone", this is "I don't know which of these is right".

    `subject` is REQUIRED, breaking this module's `SELF` default deliberately:
    contested keys are overwhelmingly the user's (a mis-extracted `city`), and a
    `SELF` default would return empty for the calling pattern that matters while
    looking like it had checked.

    Incumbent first within each key, so callers can name what is currently held
    without re-querying. Keys sorted, so output is stable for tests and reports.
    """
    grouped: Dict[str, List[Belief]] = {}
    for b in store.by_id.values():
        if b.subject != subject or b.status not in LIVE:
            continue
        if key is not None and b.key != key:
            continue
        grouped.setdefault(b.key, []).append(b)

    out: List[Tuple[str, List[Belief]]] = []
    for k in sorted(grouped):
        rivals = grouped[k]
        if len(rivals) < 2:
            continue
        rivals.sort(key=lambda b: (b.status != VALIDATED, b.value))
        out.append((k, rivals))
    return out


# -- history ---------------------------------------------------------------


def revisions(store: BeliefStore, subject: Optional[str] = None) -> List[Belief]:
    """What this being has changed its mind about (SUPERSEDED = was true, the world
    moved; distinct from REJECTED = should never have been held)."""
    return by_status(store, SUPERSEDED, subject)


def counts(store: BeliefStore) -> Dict[str, int]:
    """Status histogram — for status lines and instruments."""
    out: Dict[str, int] = {}
    for b in store.by_id.values():
        out[b.status] = out.get(b.status, 0) + 1
    return out


__all__ = ["active", "live", "beliefs_about", "all_subjects", "keys_for", "by_status",
           "get", "confirmations", "is_core", "held_by_constitution", "conflicts",
           "pressure", "contested", "revisions", "counts", "is_core_belief"]
