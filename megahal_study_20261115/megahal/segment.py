"""Alternating word / non-word segmentation, MegaHAL 1998.

A word is a run of alphanumeric characters; a non-word is a run of anything
else. The piece list concatenates back to the input exactly (layer 0).
"""
from __future__ import annotations

from typing import List, Tuple

WORD = "word"
NONWORD = "nonword"

Piece = Tuple[str, str]


def segment(text: str) -> List[Piece]:
    if not text:
        return []
    out: List[Piece] = []
    kind = WORD if text[0].isalnum() else NONWORD
    start = 0
    for i in range(1, len(text)):
        k = WORD if text[i].isalnum() else NONWORD
        if k != kind:
            out.append((kind, text[start:i]))
            kind = k
            start = i
    out.append((kind, text[start:]))
    return out


def join(pieces: List[Piece]) -> str:
    return "".join(p for _, p in pieces)
