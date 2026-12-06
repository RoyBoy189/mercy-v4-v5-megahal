"""Bits per character under the model, using the estimator fixed in prereg §5.

The END sentinel appears in context but is never scored; character-bearing
symbols are scored in order; a symbol absent from the vocabulary receives the
unigram unknown bucket.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .model import END_ID, Model
from .segment import segment


@dataclass(frozen=True)
class Score:
    bits: float
    chars: int

    @property
    def bpc(self) -> float:
        return self.bits / self.chars if self.chars else float("nan")


def bits_per_char(model: Model, text: str) -> Score | None:
    pieces = segment(text)
    if not pieces:
        return None
    chars = sum(len(piece) for _, piece in pieces)
    floor = 1.0 / (model.total + model.vocab_size + 1)
    syms = [END_ID] + [model.lookup(piece) for _, piece in pieces] + [END_ID]
    bits = 0.0
    for i in range(1, len(syms) - 1):
        sid = syms[i]
        if sid is None:
            p = floor
        else:
            p = model.prob(sid, syms[max(0, i - model.order):i])
        bits += -math.log2(p)
    return Score(bits=bits, chars=chars)
