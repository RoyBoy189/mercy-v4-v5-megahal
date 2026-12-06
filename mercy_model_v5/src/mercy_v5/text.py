"""Deterministic text primitives for the no-facts runtime.

These functions identify surface recurrence only.  They never turn a token or
phrase into a proposition, entity type, or truth-bearing record.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

TOKEN_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")

# Frozen closed-class resource for thread and family signatures.  Omissions
# are intentional: expanding this list is an experiment, not runtime learning.
CLOSED_CLASS = frozenset(
    {
        "a", "about", "after", "again", "all", "am", "an", "and", "any",
        "are", "as", "at", "be", "because", "been", "before", "being", "but",
        "by", "can", "could", "did", "do", "does", "doing", "for", "from",
        "had", "has", "have", "he", "her", "here", "hers", "him", "his",
        "how", "i", "if", "in", "into", "is", "it", "its", "just", "me",
        "mine", "more", "most", "my", "no", "not", "of", "on", "or", "our",
        "ours", "she", "so", "some", "than", "that", "the", "their", "them",
        "then", "there", "these", "they", "this", "those", "to", "too", "up",
        "us", "was", "we", "were", "what", "when", "where", "which", "who",
        "why", "will", "with", "would", "you", "your", "yours",
    }
)


def tokens(text: str) -> tuple[str, ...]:
    return tuple(TOKEN_RE.findall((text or "").lower()))


def normalize(text: str) -> str:
    return " ".join(tokens(text))


def content_tokens(text: str) -> tuple[str, ...]:
    return tuple(token for token in tokens(text) if token not in CLOSED_CLASS)


def content_anchors(text: str) -> tuple[str, ...]:
    content = content_tokens(text)
    anchors = list(content)
    anchors.extend(
        f"{left} {right}" for left, right in zip(content, content[1:], strict=False)
    )
    return tuple(dict.fromkeys(anchors))


def char_ngrams(text: str, sizes: Iterable[int] = range(3, 6)) -> tuple[str, ...]:
    value = f" {normalize(text)} "
    return tuple(
        value[index : index + size]
        for size in sizes
        if len(value) >= size
        for index in range(len(value) - size + 1)
    )


def response_family(text: str) -> str:
    parts: list[str] = []
    for token in tokens(text):
        part = token if token in CLOSED_CLASS else "_"
        if part == "_" and parts and parts[-1] == "_":
            continue
        parts.append(part)
    return " ".join(parts) or "_"


def overlap_share(left: str, right: str) -> float:
    left_tokens = content_tokens(left)
    if not left_tokens:
        return 0.0
    right_set = set(content_tokens(right))
    return sum(token in right_set for token in left_tokens) / len(left_tokens)

