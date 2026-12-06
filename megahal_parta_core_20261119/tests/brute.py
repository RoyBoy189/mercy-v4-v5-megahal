"""The exact test-side searches for X of PREREG C5 (BUILD_SPEC S20.6; L T3). Test code.

They are written from the definition of S13.3, never from the left-to-right pass of S13.5,
and import nothing from the package except parta.symbols (PREREG C10.6). The source lines
are handed in by test code, which takes them from RAW (tests/rawindex.py), never from the
package's tables.

    src = Sources([(lid, class, words), ...])     a source set
    domain(words, src, open_start, open_end)      (reason or None, missing): S13.4, by test code
    cuts(words, src, open_start, open_end)        CUTS: the smallest number of cut points of z
                                                  that leaves every piece a contiguous stretch of
                                                  one source line, looked up in the set of all
                                                  such stretches
    path(words, src, open_start, open_end)        PATH: a best-path (Viterbi) minimum over the
                                                  assignments of a (line, position) to every
                                                  symbol of z; a step costs 0 when it moves to
                                                  the next position of the same line, else 1
    assign(words, src, open_start, open_end)      ASSIGN: every such assignment listed, only
                                                  where the product of the holder counts is at
                                                  most `cap` (20,000); SKIPPED otherwise
    holders(run, src)                             every [lid, start, class] at which a source
                                                  line holds the whole run, by direct search
    unattested_windows(z, src)                    windows of three symbols of z in no source line
    whole_line(words, src)                        the words equal those of a source line

All three searches take open ends, never skip a case they are asked about (ASSIGN says when
it was not run), and return None when X is undefined: the source set is empty, z is empty,
or a word is in no source line.

CUTS tries the subsets of cut points in order of size, so the first size at which a subset
works is the minimum: every smaller subset has been tried. With every word held, the subset
of all cut points always works, so the search always ends.
"""

import itertools

from parta import symbols

SKIPPED = "skipped"          # ASSIGN was not run: the product of holder counts is above the cap
ASSIGN_CAP = 20000           # PREREG C5 (ASSIGN); generators.c5_extras.literal_enumeration_cap


def scored(words, open_start=False, open_end=False):
    """z: START unless open_start, the words, END unless open_end (S13.1)."""
    return (() if open_start else (symbols.START,)) + tuple(words) + (
        () if open_end else (symbols.END,))


class Sources:
    """A source set: [(lid, class, words)], each line read as START, w_1 .. w_m, END."""

    def __init__(self, lines, longest=None):
        self.lines = [(lid, cls, tuple(words)) for lid, cls, words in lines]
        if any(not words for _lid, _cls, words in self.lines):
            raise ValueError("a source line has at least one word")
        self.seqs = [(lid, cls, (symbols.START,) + words + (symbols.END,))
                     for lid, cls, words in self.lines]
        self.places = {}                  # symbol -> [(lid, position)]
        self.steps = {}                   # symbol -> [((lid, position), (lid, position - 1))]
        self.by_lid = {}                  # lid -> (class, sequence)
        for lid, cls, seq in self.seqs:
            self.by_lid[lid] = (cls, seq)
            for p, sym in enumerate(seq):
                self.places.setdefault(sym, []).append((lid, p))
                self.steps.setdefault(sym, []).append(((lid, p), (lid, p - 1)))
        self.words = {w for _lid, _cls, words in self.lines for w in words}
        self.wholes = {words for _lid, _cls, words in self.lines}
        self.windows = {seq[i:i + 3] for _lid, _cls, seq in self.seqs for i in range(len(seq) - 2)}
        self.longest = longest            # the stretch set holds stretches up to this length
        self._stretches = None

    def stretches(self):
        """Every contiguous stretch of every source line (up to `longest` symbols if set)."""
        if self._stretches is None:
            out = set()
            for _lid, _cls, seq in self.seqs:
                n = len(seq)
                for i in range(n):
                    top = n if self.longest is None else min(n, i + self.longest)
                    for j in range(i + 1, top + 1):
                        out.add(seq[i:j])
            self._stretches = out
        return self._stretches


def domain(words, src, open_start=False, open_end=False):
    """(reason, missing) of S13.4 by test code: the first reason that applies, or None."""
    z = scored(words, open_start, open_end)
    if not src.lines:
        return "empty_source_set", []
    if not z:
        return "empty_sequence", []
    missing = sorted({w for w in words if w not in src.words})
    if missing:
        return "missing_symbols", missing
    return None, []


def cuts(words, src, open_start=False, open_end=False):
    """CUTS: the size of the smallest set of cut points of z whose pieces are all stretches
    of one source line; None when X is undefined."""
    if domain(words, src, open_start, open_end)[0] is not None:
        return None
    z = scored(words, open_start, open_end)
    n = len(z)
    if src.longest is not None and n > src.longest:
        raise ValueError("z has %d symbols; the stretch set holds stretches up to %d" % (n, src.longest))
    stretches = src.stretches()
    piece = {(i, j): z[i:j] in stretches for i in range(n) for j in range(i + 1, n + 1)}
    for k in range(n):
        for chosen in itertools.combinations(range(1, n), k):
            bounds = (0,) + chosen + (n,)
            if all(piece[(a, b)] for a, b in zip(bounds, bounds[1:])):
                return k
    raise AssertionError("no subset of cut points works, although every symbol is held")


def path(words, src, open_start=False, open_end=False):
    """PATH: the least cost of an assignment of a (line, position) holding each symbol of z,
    where a step to the next position of the same line costs 0 and any other step 1."""
    if domain(words, src, open_start, open_end)[0] is not None:
        return None
    z = scored(words, open_start, open_end)
    cost = dict.fromkeys(src.places[z[0]], 0)     # every place that holds z_0, at cost 0
    for sym in z[1:]:
        jump = min(cost.values()) + 1             # from the best place, to any place: cost 1
        get = cost.get
        new = {}
        for here, before in src.steps[sym]:       # before = the previous position of the line
            stay = get(before, jump)              # to the next position of that line: cost 0
            new[here] = stay if stay < jump else jump
        cost = new
    return min(cost.values())


def assign(words, src, open_start=False, open_end=False, cap=ASSIGN_CAP):
    """ASSIGN: every assignment listed and its cost counted; SKIPPED when the product of
    the holder counts of the symbols of z is above `cap`; None when X is undefined."""
    if domain(words, src, open_start, open_end)[0] is not None:
        return None
    z = scored(words, open_start, open_end)
    options = [src.places[sym] for sym in z]
    size = 1
    for opts in options:
        size *= len(opts)
    if size > cap:
        return SKIPPED
    best = None
    for choice in itertools.product(*options):
        steps = sum(1 for (l1, p1), (l2, p2) in zip(choice, choice[1:])
                    if not (l2 == l1 and p2 == p1 + 1))
        best = steps if best is None or steps < best else best
    return best


def holders(run, src):
    """Every [lid, start position, class] at which a source line holds the whole run, found
    by direct search in the line: the run is compared with the line at every place where
    the line holds the run's first symbol (a place where it does not cannot start the run).
    Sorted."""
    run = tuple(run)
    if not run:
        raise ValueError("a run has at least one symbol")
    out = []
    for lid, i in src.places.get(run[0], ()):
        cls, seq = src.by_lid[lid]
        if seq[i:i + len(run)] == run:
            out.append([lid, i, cls])
    return sorted(out)


def unattested_windows(z, src):
    """How many of the windows of three consecutive symbols of z are in no source line."""
    z = tuple(z)
    return sum(1 for i in range(len(z) - 2) if z[i:i + 3] not in src.windows)


def whole_line(words, src):
    """True when the words are the whole word sequence of some source line."""
    return tuple(words) in src.wholes
