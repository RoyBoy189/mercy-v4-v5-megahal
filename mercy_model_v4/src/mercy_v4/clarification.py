"""Narrow answer syntax for a pending value-to-relation question.

This is an Agent boundary, not an extension of the frozen rule parser. An answer
must name the pending value and a known relation; a guessed key or agreement is
never a binding. The caller still checks ownership, source scope and admission.
"""
from __future__ import annotations

import re

from . import perception


def named_relation(text: str, value: str, known_keys) -> str | None:
    low = text.strip().lower().rstrip('.!')
    if ('?' in low or re.search(
            r"\b(?:no|not|never|isn't|aren't|don't|doesn't|didn't|was|were|used|"
            r"yesterday|formerly|tomorrow|maybe|perhaps|or|his|her|their|your)\b|\b\w+'s\b", low)):
        return None
    literal = re.escape(value.lower())
    copula = re.fullmatch(
        literal + r" (?:is|are) (?:my )?([a-z ]+?)(?:, and (?:i |i've |i have ).+)?", low)
    filing = re.fullmatch(
        r"(?:you should |please )?(?:put down|file) "
        + r"(?:" + literal + r'|"' + literal + r'"|' + "'" + literal + "')"
        + r" (?:as|under) (?:my )?([a-z ]+)", low)
    match = copula or filing
    if match is None:
        return None
    key = perception.canonical_key(match[1])
    return key if key in known_keys else None
