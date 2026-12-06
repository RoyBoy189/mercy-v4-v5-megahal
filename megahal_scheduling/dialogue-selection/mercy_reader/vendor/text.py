"""Shared text utilities for retrieval (ENA plan section 2.1)."""
import re

STOPWORDS = frozenset(
    "a an and are as at be been but by for from had has have he her his i in "
    "is it its of on or our she that the their them they this to was were "
    "which will with you your about after also because before between during "
    "each even how into more most no not only other over own same so some "
    "such than too under until up very what when where who why".split()
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str):
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in STOPWORDS]
