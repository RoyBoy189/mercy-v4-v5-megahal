"""The letter alphabet (identity prior, step 1).  28 symbols: a-z, space, '#' catch-all.

normalize(text):
  1. Unicode NFKC, then lower case;
  2. every whitespace run -> one space; leading and trailing whitespace removed;
  3. a-z kept; every other character (digits, punctuation, apostrophes, non-Latin letters) -> '#',
     one '#' per character.
Deterministic and idempotent (normalize(normalize(x)) == normalize(x)).  Uniform = log2(28) = 4.807 bits.
"""
from __future__ import annotations

import math
import unicodedata

SYMBOLS = "abcdefghijklmnopqrstuvwxyz #"
CATCH = "#"
SIZE = len(SYMBOLS)                       # 28
UNIFORM_BITS = math.log2(SIZE)            # 4.807...


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "").lower()
    out, space = [], False
    for ch in t:
        if ch.isspace():
            space = True
            continue
        if space and out:
            out.append(" ")
        space = False
        out.append(ch if "a" <= ch <= "z" else CATCH)
    return "".join(out)
