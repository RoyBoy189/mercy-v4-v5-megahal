"""Re-implementation from the proposal text alone (sections 3.3-3.8, 4.3-4.5)."""
import math, re
from collections import defaultdict

START, END = "<START>", "<END>"
WORD = re.compile(r"[a-z0-9]+")


def words(text):
    return WORD.findall(text.lower())


class Tables:
    """Section 3.3 count tables for one class, forward or backward.
    Positions stored in src are positions in the ORIGINAL sequence s (guess for backward)."""

    def __init__(self, backward=False):
        self.backward = backward
        self.c = [defaultdict(lambda: defaultdict(int)) for _ in range(3)]
        self.src = [defaultdict(lambda: defaultdict(list)) for _ in range(3)]
        self.src_literal = [defaultdict(lambda: defaultdict(list)) for _ in range(3)]

    def learn(self, line_id, ws):
        s = [START] + list(ws) + [END]
        L = len(s)  # m+2
        if self.backward:
            seq = s[::-1]
        else:
            seq = s
        for i in range(1, L):
            for k in (0, 1, 2):
                if k <= i:
                    ctx = tuple(seq[i - k:i])
                    self.c[k][ctx][seq[i]] += 1
                    orig = (L - 1 - i) if self.backward else i
                    self.src[k][ctx][seq[i]].append((line_id, orig))
                    self.src_literal[k][ctx][seq[i]].append((line_id, i))

    def n(self, k, ctx):
        return sum(self.c[k][ctx].values()) if ctx in self.c[k] else 0

    def q(self, k, ctx):
        return len(self.c[k][ctx]) if ctx in self.c[k] else 0

    def seen(self, k, ctx):
        return ctx in self.c[k] and len(self.c[k][ctx]) > 0

    @property
    def V(self):
        return len(self.c[0][()])

    # ---- section 3.4 scoring estimator
    def P(self, w, ctx):
        ctx = tuple(ctx)[-2:]
        return self._P(len(ctx), w, ctx)

    def _P(self, k, w, ctx):
        if k == -1:
            return 1.0 / (self.V + 1)
        lower = self._P(k - 1, w, ctx[1:] if k > 0 else ())
        if self.seen(k, ctx):
            n = self.n(k, ctx)
            q = self.q(k, ctx)
            return (self.c[k][ctx].get(w, 0) + q * lower) / (n + q)
        return lower

    def H(self, ws):
        s = [START] + list(ws) + [END]
        tot = 0.0
        for i in range(1, len(s)):
            ctx = tuple(s[max(0, i - 2):i])
            tot += -math.log2(self.P(s[i], ctx))
        return tot / (len(s) - 1)

    # ---- section 3.6 generation estimator
    def G1(self, x1):
        d = self.c[1].get((x1,))
        if not d:
            return None
        n = sum(d.values())
        return {w: c / n for w, c in d.items()}

    def G(self, ctx, tau):
        """ctx: tuple of 1 or 2 symbols, oldest first. Returns dict or None if undefined."""
        ctx = tuple(ctx)
        g1 = self.G1(ctx[-1])
        if len(ctx) == 2 and self.seen(2, ctx):
            d = self.c[2][ctx]
            n2 = sum(d.values())
            q2 = len(d)
            den = n2 + tau * q2
            out = {}
            keys = set(d) | (set(g1) if g1 else set())
            for w in keys:
                v = (d.get(w, 0) + tau * q2 * (g1.get(w, 0.0) if g1 else 0.0)) / den
                if v > 0:
                    out[w] = v
            return out
        return g1
