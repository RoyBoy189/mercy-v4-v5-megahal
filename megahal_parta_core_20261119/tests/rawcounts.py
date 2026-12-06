"""Counts of one class of RAW (PREREG P4.5), and the generation estimator computed from
them by test code (PREREG C2.2, C2.3, C3.9). Test code, not part of the instrument.

It reads only a tests.rawindex.RawClass, which test code builds straight from the raw
lines with the vendored segment(). It never reads the package's tables and imports nothing
from the package (in particular not parta.walk, which it is used to check).

    rc = RawCounts(raw_class)
    rc.c1[d][(x1,)]      {w: count}  the symbols RAW shows right after x1, read in direction d
    rc.c2[d][(x2, x1)]   {w: count}  the symbols RAW shows right after the pair x2 x1
    rc.s81(d, ctx, a, b)             the formula of BUILD_SPEC S8.1 in fractions (C2.2)
    rc.support(d, ctx, a, b)         the candidate set C2.3 names
    rc.integer_weights(d, ctx, a, b) the integer weights W and the total T of S8.3 (C3.9)

`d` is "fwd" or "bwd"; a backward context is in backward reading order (S5.4, S8.7).
"""

from fractions import Fraction


class S81:
    """G(w | ctx) of S8.1 at one context, as alpha * c_2(ctx, w) + beta * c_1((x1), w), with
    alpha and beta Fractions taken from S8.1 itself:

        G_1(w | x1)     = c_1 / n1                                  -> alpha = 0, beta = 1/n1
        G_2(w | x2 x1)  = (c_2 + tau*q2*G_1) / (n2 + tau*q2)        -> alpha = 1/(n2 + tau*q2),
                                                                       beta  = tau*q2/(n1*(n2 + tau*q2))
    """

    __slots__ = ("row1", "row2", "alpha", "beta")

    def __init__(self, row1, row2, alpha, beta):
        self.row1, self.row2, self.alpha, self.beta = row1, row2, alpha, beta

    def value(self, w):
        """G(w | ctx) as a Fraction."""
        return self.alpha * self.row2.get(w, 0) + self.beta * self.row1.get(w, 0)

    def equals(self, weight, total, w):
        """Whether weight / total == G(w | ctx) exactly. Cross-multiplied integers: the same
        test as Fraction(weight, total) == self.value(w), without a Fraction per symbol."""
        an, ad = self.alpha.numerator, self.alpha.denominator
        bn, bd = self.beta.numerator, self.beta.denominator
        rhs = an * self.row2.get(w, 0) * bd + bn * self.row1.get(w, 0) * ad
        return weight * ad * bd == total * rhs


class RawCounts:
    """c_1 and c_2 of one class of RAW, in both reading directions."""

    def __init__(self, raw_class):
        self.c1 = {"fwd": {}, "bwd": {}}
        self.c2 = {"fwd": {}, "bwd": {}}
        for d in ("fwd", "bwd"):
            for (x1, w), places in raw_class.pairs[d].items():
                self.c1[d].setdefault((x1,), {})[w] = len(places)
            for (x2, x1, w), places in raw_class.windows[d].items():
                self.c2[d].setdefault((x2, x1), {})[w] = len(places)

    def _rows(self, d, ctx):
        ctx = tuple(ctx)
        row1 = self.c1[d].get(ctx[-1:])
        row2 = self.c2[d].get(ctx) if len(ctx) == 2 else None
        return row1, row2

    def s81(self, d, ctx, a, b):
        """S8.1 at `ctx` with tau = a/b, or None when x1 is not seen (S8.3)."""
        row1, row2 = self._rows(d, ctx)
        if not row1:
            return None
        n1 = sum(row1.values())
        if not row2:
            return S81(row1, {}, Fraction(0), Fraction(1, n1))
        n2, q2 = sum(row2.values()), len(row2)
        tq = Fraction(a, b) * q2
        alpha = 1 / (n2 + tq)
        return S81(row1, row2, alpha, tq / (n1 * (n2 + tq)))

    def support(self, d, ctx, a, b):
        """PREREG C2.3: the symbols RAW shows right after the pair for a seen pair at
        tau = 0; otherwise the symbols RAW shows right after x1. None when x1 is unseen."""
        row1, row2 = self._rows(d, ctx)
        if not row1:
            return None
        if row2 and a == 0:
            return set(row2)
        return set(row1)

    def integer_weights(self, d, ctx, a, b):
        """S8.3 from RAW counts: ([(w, W)] with W > 0 sorted by w, T), or None."""
        row1, row2 = self._rows(d, ctx)
        if not row1:
            return None
        n1 = sum(row1.values())
        if row2:
            n2, q2 = sum(row2.values()), len(row2)
            weights = [(w, b * n1 * row2.get(w, 0) + a * q2 * c) for w, c in row1.items()]
            total = n1 * (b * n2 + a * q2)
        else:
            weights, total = list(row1.items()), n1
        return sorted((w, weight) for w, weight in weights if weight > 0), total
