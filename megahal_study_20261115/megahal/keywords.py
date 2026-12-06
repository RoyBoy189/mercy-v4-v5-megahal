"""Keyword extraction: Hutchens' Ruby `extract` plus the auxiliary rule (D7).

A word becomes a keyword only if it exists in the model, does not start with a
digit, is not banned, and is replaced by its swap partner when one exists.
Auxiliary words are kept in a second bucket and used only when no ordinary
keyword exists.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from . import fixtures
from .model import END_ID, Model


@dataclass(frozen=True)
class Lexicon:
    banned: frozenset[str]
    auxiliary: frozenset[str]
    swap: dict[str, str]


@lru_cache(maxsize=1)
def lexicon() -> Lexicon:
    data = fixtures.keywords()
    return Lexicon(
        banned=frozenset(data["banned"]),
        auxiliary=frozenset(data["auxiliary"]),
        swap=dict(data["swap"]),
    )


def extract(model: Model, input_ids: list[int], lex: Lexicon | None = None) -> tuple[list[int], list[int]]:
    """Return (ordinary, auxiliary) keyword ids, in input order, de-duplicated."""
    lex = lex or lexicon()
    ordinary: list[int] = []
    auxiliary: list[int] = []
    seen: set[int] = set()
    for sid in input_ids:
        if sid == END_ID:
            continue
        word = model.text(sid)
        if not word or not word[0].isalnum():
            continue
        upper = word.upper()
        if upper[0].isdigit():
            continue
        if upper in lex.banned:
            continue
        target = lex.swap.get(upper)
        if target is not None:
            sid = model.resolve_ci(target)
            if sid is None:
                continue
        if sid in seen:
            continue
        seen.add(sid)
        (auxiliary if upper in lex.auxiliary else ordinary).append(sid)
    return ordinary, auxiliary
