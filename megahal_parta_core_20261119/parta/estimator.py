"""The scoring estimator and bits per word (BUILD_SPEC S7; S20.1 and S20.2 row `estimator`).

    P(tab, w, ctx, exact=False) -> float | Fraction     S7.1, S7.2
    H(tab, words, cut_fwd=False, cut_bwd=False) -> dict S7.6 to S7.9

S7.1  Blended PPM-C with a uniform floor, for one table `tab` (a parta.tables.Tab):

          p = 1 / (V + 1)                       V = q_0(()) (S5.5); +1 is the unknown bucket
          for k = 0, 1, 2 with k <= len(ctx):
              x = the last k symbols of ctx
              if x is seen at length k (n_k(x) > 0):
                  p = (c_k(x, w) + q_k(x) * p) / (n_k(x) + q_k(x))
          P(w | ctx) = p

S7.2  The exact form uses fractions.Fraction; the float form uses floats with the
      operations in exactly that order, starting from 1.0 / (V + 1).
S7.3  The walk never calls this module (it samples with G, S8).
S7.6  H is taken over the scored sequence z (S10.9) under the forward table of the voice:
      every word and END if it is in z is predicted, from the one or two symbols just
      before it in z (the empty context if none); bits += -log2(float P), left to right;
      bits_per_word = bits / terms.
S7.7  A cut forward end leaves END out of z; a cut backward end leaves START out, and y_1
      is then predicted from the empty context.
S7.8  scope: full, cut_fwd, cut_bwd or cut_both.
S7.9  H of no word with both ends cut has no predicted symbol: ValueError.

Reading a table never changes it (S5.12): every read below uses .get.
"""

import math
from fractions import Fraction

from parta import symbols

SCOPES = {(False, False): "full", (True, False): "cut_fwd", (False, True): "cut_bwd",
          (True, True): "cut_both"}   # (cut_fwd, cut_bwd) -> scope (S7.8)


def P(tab, w, ctx, exact=False):
    """P(w | ctx) under `tab` (S7.1). `ctx` is a sequence of symbols, most recent last; only
    its last two are used. exact=True gives a Fraction, otherwise a float (S7.2)."""
    ctx = tuple(ctx)
    v = len(tab.c[0].get((), {}))                          # V = q_0(()) (S5.5)
    levels = []
    for k in range(min(len(ctx), 2) + 1):
        x = ctx[len(ctx) - k:]
        n = tab.n[k].get(x, 0)
        if n > 0:                                          # x is seen at length k
            row = tab.c[k].get(x, {})
            levels.append((row.get(w, 0), len(row), n))    # c_k(x, w), q_k(x), n_k(x)
    if exact:
        # p = num / den, kept as two integers and reduced once at the end: the same
        # rational number as stepping with Fraction at every level, without a gcd per step.
        num, den = 1, v + 1
        for c, q, n in levels:
            num, den = c * den + q * num, den * (n + q)
        return Fraction(num, den)
    p = 1.0 / (v + 1)
    for c, q, n in levels:
        p = (c + q * p) / (n + q)
    return p


def scored_sequence(words, cut_fwd=False, cut_bwd=False):
    """z of S10.9: START unless cut_bwd, then the words, then END unless cut_fwd."""
    head = () if cut_bwd else (symbols.START,)
    tail = () if cut_fwd else (symbols.END,)
    return head + tuple(words) + tail


def H(tab, words, cut_fwd=False, cut_bwd=False):
    """Bits per word of a reply under `tab`, the forward table of the voice (S7.6 to S7.9).
    Returns {"bits": float, "terms": int, "bits_per_word": float, "scope": str}."""
    if not (isinstance(cut_fwd, bool) and isinstance(cut_bwd, bool)):
        raise ValueError("cut_fwd and cut_bwd are booleans")
    z = scored_sequence(words, cut_fwd, cut_bwd)
    first = 0 if cut_bwd else 1             # START is never predicted (S7.6)
    bits, terms = 0.0, 0
    for i in range(first, len(z)):
        bits += -math.log2(P(tab, z[i], z[max(0, i - 2):i]))
        terms += 1
    if terms == 0:                          # S7.9: nothing is predicted
        raise ValueError("H has no predicted symbol: no word and the forward end cut (S7.9)")
    return {"bits": bits, "terms": terms, "bits_per_word": bits / terms,
            "scope": SCOPES[(cut_fwd, cut_bwd)]}
