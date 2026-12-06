"""The generation estimator, the seed words and the walk (BUILD_SPEC S8, S9, S10; S20.1 and
S20.2 row `walk`).

    G(tab, ctx, tau) -> (list[(symbol, W)], T) | None                       S8.3, S8.4
    seed_candidates(partner_words, tables) -> list[(word, w_int, df)]       S9.1 to S9.3
    walk(tables, partner_words, *, tau, seed_mode, maxlen, chooser) -> WalkResult   S10
    exact_prob(tables, words, seed_word, tau, maxlen) -> Fraction           S10.15

S8.2  tau is a pair of integers (a, b) meaning a/b, with 0 <= a <= b, b >= 1, in lowest
      terms; anything else raises ValueError. It is never reduced here.
S8.3  With x_1 the last symbol of ctx and n1 = n_1((x_1)):
        (x_1) not seen at length 1                 -> None (undefined)
        ctx of two symbols, seen at length 2       -> W(w) = b*n1*c_2(ctx, w) + a*q2*c_1((x_1), w)
                                                      T    = n1*(b*n2 + a*q2)
        otherwise                                  -> W(w) = c_1((x_1), w), T = n1
      for each w with c_1((x_1), w) > 0. W and T are used as written, never divided by a
      common factor.
S8.4  The candidates (w, W) with W > 0, sorted by w with Python's string order, and T.
S9.3  w_int(v) = floor(log((N + 1) / (df(v) + 1)) * 2**32 + 0.5): the one float of sampling.
S10   The walk: the seed (S9), the forward half, then (with a seed) the backward half from
      (f_1, v), f_1 = END when the forward half is empty. The guard tests len == maxlen
      before each draw (S10.7); an undefined step raises WalkInvariantError (S10.8).
S11.6 The walk holds no stream: every choice is one call chooser.choose(weights, total)
      (S11.11), in the order seed, forward, backward (S11.7).

No float enters the generation path except the logarithm of S9.3, which is rounded to an
integer before it is used. Tables are only read, with .get (S5.12). The walk never calls
the scoring estimator (S7.3) and never calls exact_prob (S10.15).
"""

import math
from fractions import Fraction

from parta import symbols
from parta.errors import WalkInvariantError
from parta.tables import voice_vocab

SEED_MODES = ("input_word", "none")                                  # S9.8
SEED_REASONS = ("no_voice", "mode_none", "wordless_partner", "no_voice_word",
                "uniform_all_zero", "drawn")                         # S9.9, in its order
_W_SCALE_FLOAT = float(symbols.W_SCALE)                              # 4294967296.0 (S9.3)


def _whole(value):
    """True for an int that is not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def dial(tau):
    """(a, b) of a dial that S8.2 accepts; ValueError otherwise. Never reduces it."""
    if not isinstance(tau, (tuple, list)) or len(tau) != 2:
        raise ValueError("tau is a pair of integers (a, b) (S8.2): %r" % (tau,))
    a, b = tau
    if not (_whole(a) and _whole(b)):
        raise ValueError("tau is a pair of integers (a, b) (S8.2): %r" % (tau,))
    if not (b >= 1 and 0 <= a <= b):
        raise ValueError("tau = a/b needs 0 <= a <= b and b >= 1 (S8.2): %r" % (tau,))
    if math.gcd(a, b) != 1:
        raise ValueError("tau = a/b must be in lowest terms; it is never reduced (S8.2): %r"
                         % (tau,))
    return a, b


def guard(maxlen):
    """maxlen if it is an integer >= 1 (S10 inputs, S18.16); ValueError otherwise."""
    if not (_whole(maxlen) and maxlen >= 1):
        raise ValueError("maxlen is an integer >= 1 (S10, S18.16): %r" % (maxlen,))
    return maxlen


def _g(tab, ctx, a, b):
    """S8.3 and S8.4 for a checked dial a/b and a context tuple of one or two symbols."""
    x1 = (ctx[-1],)
    n1 = tab.n[1].get(x1, 0)
    if n1 <= 0:
        return None                                   # (x_1) is not seen: undefined
    row1 = tab.c[1].get(x1, {})
    n2 = tab.n[2].get(ctx, 0) if len(ctx) == 2 else 0
    if n2 > 0:                                        # a two-symbol context that is seen
        row2 = tab.c[2].get(ctx, {})
        q2 = sum(1 for count in row2.values() if count > 0)
        weights = {w: b * n1 * row2.get(w, 0) + a * q2 * c1
                   for w, c1 in row1.items() if c1 > 0}
        total = n1 * (b * n2 + a * q2)
    else:
        weights = {w: c1 for w, c1 in row1.items() if c1 > 0}
        total = n1
    return sorted((w, weight) for w, weight in weights.items() if weight > 0), total


def _context(ctx):
    ctx = tuple(ctx)
    if len(ctx) not in (1, 2) or not all(isinstance(s, str) for s in ctx):
        raise ValueError("G takes a context of one or two symbols (S8.3): %r" % (ctx,))
    return ctx


def G(tab, ctx, tau):
    """The generation estimator of S8.3 on one table (forward or backward, S8.7): the
    candidates [(symbol, W)] with W > 0 sorted by symbol, and T; None when the last symbol
    of `ctx` is not seen at length 1."""
    a, b = dial(tau)
    return _g(tab, _context(ctx), a, b)


def seed_candidates(partner_words, tables):
    """[(word, w_int, df)] of S9.1 to S9.3: the distinct words of the partner line that are
    in the voice vocabulary, sorted by word, with N and df of the tables as they are."""
    vocab = voice_vocab(tables)
    n = tables.N
    out = []
    for v in sorted(set(w for w in partner_words if w in vocab)):
        df = tables.df.get(v, 0)
        w_int = math.floor(math.log((n + 1) / (df + 1)) * _W_SCALE_FLOAT + 0.5)
        out.append((v, w_int, df))
    return out


class WalkResult:
    """What one walk produced (S20.2). `rows` are the per-word rows of S12.2 in the order
    of the scored sequence; `draws` is the number of chooser calls (S11.4, S15.8)."""

    __slots__ = ("status", "words", "seed_word", "seed_pos", "seed_reason",
                 "seed_candidates", "N", "cut_fwd", "cut_bwd", "rows", "draws")

    def __init__(self, **fields):
        for name in self.__slots__:
            setattr(self, name, fields[name])

    def as_dict(self):
        return {name: getattr(self, name) for name in self.__slots__}

    def __repr__(self):
        return "WalkResult(%r)" % (self.as_dict(),)


def _support(entries):
    """A source list as rows hold it: a new list of [lid, position] (S12.4)."""
    return [[lid, pos] for lid, pos in entries]


class _Walker:
    """One walk's draws and rows (S10, S11.7, S12.2)."""

    def __init__(self, chooser):
        self.chooser = chooser
        self.draws = 0

    def choose(self, weights, total):
        index = self.chooser.choose(list(weights), total)
        if not (_whole(index) and 0 <= index < len(weights) and weights[index] > 0):
            raise ValueError("the chooser returned %r, not the index of an entry of weight "
                             "above 0 (S11.5)" % (index,))
        draw = self.draws
        self.draws += 1
        return index, draw

    def half(self, tab, ctx, stop, maxlen, a, b, direction):
        """One direction of S10.4 / S10.5 from `ctx`. Returns (words, cut, rows)."""
        got, rows = [], []
        while True:
            if len(got) == maxlen:                     # S10.7: tested before each draw
                return got, True, rows
            step = _g(tab, ctx, a, b)
            if step is None:                           # S10.8: never a cut
                raise WalkInvariantError("undefined step at %r (%s)" % (ctx, direction))
            candidates, total = step
            index, draw = self.choose([w for _s, w in candidates], total)
            w, weight = candidates[index]
            if len(ctx) == 2 and tab.c[2].get(ctx, {}).get(w, 0) > 0:       # S12.3
                depth, src = 2, tab.src[2].get(ctx, {}).get(w, ())
            else:
                depth, src = 1, tab.src[1].get(ctx[-1:], {}).get(w, ())     # S12.4
            rows.append({"i": None, "sym": w, "dir": direction, "table": "voice",
                         "depth": depth, "ctx": list(ctx), "support": _support(src),
                         "p": [weight, total], "draw": draw,
                         "first_fwd": direction == "fwd" and not rows})   # S12.6
            if w == stop:
                return got, False, rows
            got.append(w)
            ctx = (ctx[-1], w)


def walk(tables, partner_words, *, tau, seed_mode, maxlen, chooser):
    """One walk (S10) over the voice tables. `partner_words` are the partner line's words
    (by intake, S4), possibly none; the line is neither logged nor learned here."""
    a, b = dial(tau)
    if seed_mode not in SEED_MODES:
        raise ValueError("seed_mode is input_word or none (S9.8, S18.16): %r" % (seed_mode,))
    guard(maxlen)
    if isinstance(partner_words, str):   # a text would be split into its characters
        raise ValueError("partner_words are the partner line's words (by intake), not its "
                         "text (S10 inputs): %r" % (partner_words,))
    partner_words = tuple(partner_words)
    if not all(isinstance(w, str) for w in partner_words):
        raise ValueError("partner_words are str words (S10 inputs): %r" % (partner_words,))
    voice = tables.by_class["seed"]
    n = tables.N
    if not voice.lines:                               # S10.2: empty voice, no walk
        return WalkResult(status="no_voice", words=(), seed_word=None, seed_pos=None,
                          seed_reason="no_voice", seed_candidates=[], N=n, cut_fwd=False,
                          cut_bwd=False, rows=[], draws=0)
    walker = _Walker(chooser)

    # step 1, the seed (S9, S10.3)
    seed, candidates, seed_row = None, [], None
    if seed_mode == "none":
        reason = "mode_none"
    elif not partner_words:
        reason = "wordless_partner"
    else:
        candidates = seed_candidates(partner_words, tables)
        if not candidates:
            reason = "no_voice_word"
        else:
            weights = [w_int for _v, w_int, _df in candidates]
            if sum(weights) > 0:
                reason = "drawn"                                       # S9.4
            else:
                reason, weights = "uniform_all_zero", [1] * len(candidates)   # S9.5
            index, draw = walker.choose(weights, sum(weights))         # S9.7: always a draw
            seed = candidates[index][0]
            seed_row = {"i": None, "sym": seed, "dir": "seed", "table": "voice", "depth": 0,
                        "ctx": [], "support": _support(voice.fwd.src[0].get((), {}).get(seed, ())),
                        "p": None, "draw": draw, "first_fwd": False}   # S12.5

    # step 2, forward (S10.4)
    start = (seed,) if seed is not None else (symbols.START,)
    fwd, cut_fwd, fwd_rows = walker.half(voice.fwd, start, symbols.END, maxlen, a, b, "fwd")

    # step 3, backward, only with a seed (S10.5)
    bwd, cut_bwd, bwd_rows = [], False, []
    if seed is not None:
        f1 = fwd[0] if fwd else symbols.END
        bwd, cut_bwd, bwd_rows = walker.half(voice.bwd, (f1, seed), symbols.START, maxlen,
                                             a, b, "bwd")

    # the reply (S10.6) and the rows in the order of the scored sequence (S10.9, S12.1)
    if seed is not None:
        words = tuple(reversed(bwd)) + (seed,) + tuple(fwd)
        rows = list(reversed(bwd_rows)) + [seed_row] + fwd_rows
        offset = 0
    else:
        words = tuple(fwd)
        rows = fwd_rows
        offset = 1                       # START is z_0 and has no row (S12.11)
    if cut_bwd:
        offset = 0
    for i, row in enumerate(rows):
        row["i"] = offset + i
    return WalkResult(status="ok", words=words, seed_word=seed,
                      seed_pos=len(bwd) + 1 if seed is not None else None,
                      seed_reason=reason, seed_candidates=candidates, N=n,
                      cut_fwd=cut_fwd, cut_bwd=cut_bwd, rows=rows, draws=walker.draws)


def _path_prob(tab, ctx, path, a, b):
    """The product of the step probabilities W/T of `path` from `ctx`; 0 at a step whose
    symbol is not a candidate or at which G is undefined (S10.15)."""
    num, den = 1, 1
    for w in path:
        step = _g(tab, ctx, a, b)
        if step is None:
            return Fraction(0)
        candidates, total = step
        weight = dict(candidates).get(w, 0)
        if weight == 0:
            return Fraction(0)
        num, den = num * weight, den * total
        ctx = (ctx[-1], w)
    return Fraction(num, den)


def exact_prob(tables, words, seed_word, tau, maxlen):
    """The probability, as a Fraction, that a walk yields exactly `words` cut at neither
    end (S10.15). With a seed word it is given that seed word: the seed draw is not in it.
    It never raises WalkInvariantError. The walk never calls it."""
    a, b = dial(tau)
    guard(maxlen)
    words = tuple(words)
    voice = tables.by_class["seed"]
    if seed_word is None:
        if len(words) >= maxlen:
            return Fraction(0)
        return _path_prob(voice.fwd, (symbols.START,), words + (symbols.END,), a, b)
    total = Fraction(0)
    for j, w in enumerate(words):
        if w != seed_word:
            continue
        after, before = words[j + 1:], words[:j]
        if len(after) >= maxlen or len(before) >= maxlen:
            continue                                   # that split would be a cut walk
        f1 = after[0] if after else symbols.END
        forward = _path_prob(voice.fwd, (seed_word,), after + (symbols.END,), a, b)
        if forward:
            total += forward * _path_prob(voice.bwd, (f1, seed_word),
                                          tuple(reversed(before)) + (symbols.START,), a, b)
    return total
