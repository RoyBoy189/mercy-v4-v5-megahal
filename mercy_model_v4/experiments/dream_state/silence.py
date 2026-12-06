"""Silence-origin stamps, set at staging time and never recomputed.

Vocabulary and precedence are frozen in the registry (§Registry-level
definitions): the most severe applicable stamp wins; exactly one stamp per
candidate contribution.

    1  HOLD_CONTRADICTION   contrary mass already on the slot
    2  VERIFY_EXACT         provenance != input, or frequency < 1.0
    3  ALLOW                otherwise

Text-stream turns (Group 2) additionally use DEFER_UNKNOWN for rule
abstentions — the parser produced nothing to anchor, so the turn stages as
unresolved material rather than vanishing.
"""
from __future__ import annotations

HOLD = "HOLD_CONTRADICTION"
VERIFY = "VERIFY_EXACT"
ALLOW = "ALLOW"
DEFER = "DEFER_UNKNOWN"
CLARIFY = "CLARIFY_SCOPE"


def stamp_for_op(subject: str, key: str, value_canon: str,
                 provenance: str, frequency: float,
                 masses_fn) -> str:
    """Deterministic function of the op and the stream state preceding it."""
    slot = masses_fn(subject, key)
    contrary = any(m > 0.0 for v, m in slot.items() if v != value_canon)
    if contrary:
        return HOLD
    if provenance != "input" or frequency < 1.0:
        return VERIFY
    return ALLOW


def stamp_for_text(rule_verdict: str) -> str:
    """Parsed turns resolve through stamp_for_op downstream; abstentions
    stage explicitly rather than disappearing."""
    if rule_verdict == "abstain":
        return DEFER
    return ALLOW
