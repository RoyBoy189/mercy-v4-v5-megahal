"""Whose belief is this?

The store could not previously say. `/seed name = Mercy` (the being's own identity)
and `"my name is Roy"` (the user stating theirs) landed on the SAME key and were
treated as rival claims — as if the being and its user were one subject.

Three subjects, not two:

    self             Mercy's own beliefs about itself
    user:roy         what Mercy believes about a person
    rel:mercy+roy    facts about the PAIR

The third is not derivable from the other two. "we agreed the parser is the Cortex's
job", "you corrected me on this", "I promised to hold X" are facts about the relation
and do not decompose into a fact about Mercy plus a fact about Roy. It is a genuine
slot, not a factored one.

Subjects are **canonical strings** rather than a structured type: hashable, trivially
JSON-serialisable, readable in a saved state file, and usable directly as set members
in `Constitution.protected_keys` without a codec.
"""

from __future__ import annotations

from typing import Tuple

SELF = "self"

_USER_PREFIX = "user:"
_REL_PREFIX = "rel:"
_REL_JOIN = "+"

#: characters that carry structure in a subject string; a party name may not contain
#: them, or a crafted value could forge a subject (`user:a+b` reading as a relation)
_RESERVED = (":", _REL_JOIN, "|", " ")

SELF_PARTY = "mercy"


class SubjectError(ValueError):
    """A malformed subject or party name."""


def _party(name: str) -> str:
    n = (name or "").strip().lower()
    if not n:
        raise SubjectError("party name must be non-empty")
    for ch in _RESERVED:
        if ch in n:
            raise SubjectError(f"party name may not contain {ch!r}: {name!r}")
    return n


def user(name: str) -> str:
    """`user("Roy")` -> `'user:roy'`."""
    return _USER_PREFIX + _party(name)


def relation(a: str, b: str) -> str:
    """`relation("roy", "mercy")` -> `'rel:mercy+roy'`.

    Parties are SORTED, which is what makes the relation symmetric: the relation
    between Mercy and Roy is one subject however it is written.
    """
    x, y = _party(a), _party(b)
    if x == y:
        raise SubjectError(f"a relation needs two distinct parties, got {x!r} twice")
    lo, hi = sorted((x, y))
    return f"{_REL_PREFIX}{lo}{_REL_JOIN}{hi}"


def kind(subject: str) -> str:
    """`'self'` | `'user'` | `'relation'`."""
    if subject == SELF:
        return "self"
    if subject.startswith(_USER_PREFIX):
        return "user"
    if subject.startswith(_REL_PREFIX):
        return "relation"
    raise SubjectError(f"not a subject: {subject!r}")


def parties(subject: str) -> Tuple[str, ...]:
    """Who this subject is about. `self` is about Mercy; a relation about both."""
    k = kind(subject)
    if k == "self":
        return (SELF_PARTY,)
    if k == "user":
        return (subject[len(_USER_PREFIX):],)
    return tuple(subject[len(_REL_PREFIX):].split(_REL_JOIN))


def is_subject(value: str) -> bool:
    try:
        kind(value)
        return True
    except SubjectError:
        return False


def qualify(subject: str, key: str) -> str:
    """`(subject, key)` as one string, for `Constitution.protected_keys`.

    Uses `|`, which is reserved in party names, so the pair cannot be forged.
    """
    return f"{subject}|{key}"


__all__ = ["SELF", "SELF_PARTY", "SubjectError", "user", "relation", "kind",
           "parties", "is_subject", "qualify"]
