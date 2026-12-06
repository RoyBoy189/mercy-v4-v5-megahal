"""Transition vocabulary + Mercy-style positional delta derivation.

Transition names (values) match Mercy's `TransitionV3` so the state-mutation
semantics can be conformance-checked against Mercy's frozen truth-table
(validated at test time; not imported).

A *delta* is Mercy's representation of a state change over the ordered binding
list: a list of `(operation, index)` where operation is `"add"` (a new binding
at that index) or `"replace"` (the binding at that index changed). This is
derived by a positional diff of before/after snapshots, matching Mercy's
`derive_delta` and the exact shapes asserted in
`mercy_model_v3/tests/test_replay_transitions.py`:

    commit    -> [("add", 0)]
    supersede -> [("replace", 0), ("add", 1)]
    resolve   -> [("replace", 0), ("replace", 1)]
"""

from __future__ import annotations

from typing import List, Sequence, Tuple

# transition names (identical values to Mercy TransitionV3)
COMMIT_ACTIVE_NEW = "commit_active_new"
NO_WRITE = "no_write"
CREATE_NEEDS_CHECK_PRESERVE_ACTIVE = "create_needs_check_preserve_active"
SUPERSEDE_ACTIVE = "supersede_active"
REMAIN_NEEDS_CHECK = "remain_needs_check"
RESOLVE_NEEDS_CHECK_TO_ACTIVE = "resolve_needs_check_to_active"

#: transitions that change stored state (vs. NO_WRITE / REMAIN_NEEDS_CHECK)
STATE_CHANGING = frozenset({
    COMMIT_ACTIVE_NEW,
    CREATE_NEEDS_CHECK_PRESERVE_ACTIVE,
    SUPERSEDE_ACTIVE,
    RESOLVE_NEEDS_CHECK_TO_ACTIVE,
})

# Stage-3 KERNEL outcomes (v4-specific; NOT part of Mercy's TransitionV3 and
# deliberately outside the Mercy conformance check). CONSTITUTIONAL_HOLD = a
# contradiction to a protected belief was witnessed but not applied;
# CONSTITUTIONAL_AMEND = the core was changed deliberately via amend().
CONSTITUTIONAL_HOLD = "constitutional_hold"
CONSTITUTIONAL_AMEND = "constitutional_amend"

# a positional snapshot element: (subject, key, value, status). Widening this is safe
# for Mercy conformance — `derive_delta` only compares elements for equality, so no
# delta SHAPE changes; it just means a write on `user:roy name` no longer looks like a
# write on `self name`.
Snap = Tuple[str, str, str, str]


def derive_delta(before: Sequence[Snap], after: Sequence[Snap]) -> List[Tuple[str, int]]:
    """Positional diff of two ordered snapshots (Mercy semantics; add/replace only)."""
    delta: List[Tuple[str, int]] = []
    for i, a in enumerate(after):
        if i >= len(before):
            delta.append(("add", i))
        elif a != before[i]:
            delta.append(("replace", i))
    return delta


__all__ = [
    "COMMIT_ACTIVE_NEW", "NO_WRITE", "CREATE_NEEDS_CHECK_PRESERVE_ACTIVE",
    "SUPERSEDE_ACTIVE", "REMAIN_NEEDS_CHECK", "RESOLVE_NEEDS_CHECK_TO_ACTIVE",
    "CONSTITUTIONAL_HOLD", "CONSTITUTIONAL_AMEND",
    "STATE_CHANGING", "Snap", "derive_delta",
]
