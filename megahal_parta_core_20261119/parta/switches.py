"""Minimum source switches X (BUILD_SPEC S13; S20.1 and S20.2 row `switches`).

    SourceIndex(lines, classes)                                              S13.2
    min_switches(words, index, open_start=False, open_end=False) -> dict     S13.1, S13.3 to S13.8

S13.1  The sequence measured is z = [START unless open_start] + words + [END unless open_end].
S13.2  A source set is any set of lines, lid -> words with lid -> class. Each source line is
       START, w_1 .. w_m, END at positions 0 .. m+1. A source line has at least one word:
       SourceIndex raises ValueError for a line with none. Own lines are never source lines.
S13.3  A run is a stretch of z that is a contiguous stretch of one source line;
       X = (the fewest runs that cover z) - 1.
S13.4  The domain check comes before the pass. X is undefined (defined false, value null, no
       runs) with the first reason that applies: empty_source_set; empty_sequence (z is
       empty); missing_symbols (some word of z is in no source line; `missing` lists those
       words, distinct and sorted). The reference greedy passes return a count there; that is
       not copied.
S13.5  The left-to-right pass carries the compatible (lid, position) set `active`; when no
       position continues the run, X grows by one, the run is closed and a new run starts at
       every place that holds the symbol. With open_start the first run starts at every
       place that holds z_0; otherwise at every (lid, 0).
S13.6  For a walked reply the caller passes open_start = cut_bwd and open_end = cut_fwd.
S13.7  Each run is {"symbols": [...], "holders": [[lid, start_pos, class], ...]}: for every
       (l, p) active when the run closed, start_pos = p - (length of the run - 1); sorted.
S13.8  Result fields: defined, value, reason, missing, open_start, open_end, runs.

Nothing here depends on dictionary or set order: the active sets are sets, and every list a
result holds is sorted or follows z (S11.8). The index is only read, with .get or a
membership test. No float is used.
"""

from parta import symbols

EMPTY_SOURCE_SET = "empty_source_set"
EMPTY_SEQUENCE = "empty_sequence"
MISSING_SYMBOLS = "missing_symbols"
_SENTINELS = (symbols.START, symbols.END)


def _words_of(words, what):
    """`words` as a tuple of word strings. A str (which would be split into characters), an
    element that is not a non-empty str, and START or END among the words are refused."""
    if isinstance(words, (str, bytes)) or not hasattr(words, "__iter__"):
        raise ValueError("%s are a sequence of words, not %r (S13.1, S13.2)" % (what, type(words)))
    words = tuple(words)
    for w in words:
        if not isinstance(w, str) or not w or w in _SENTINELS:
            raise ValueError("%s are words: non-empty strings other than START and END "
                             "(S2, S13.2): %r" % (what, w))
    return words


class SourceIndex:
    """The source set of S13.2 and the place index of S13.5.

    lines    {lid: tuple of words}, in the order given
    classes  {lid: class}
    hold     {symbol: frozenset of (lid, position)}: every place a source line holds it
    starts   frozenset of every (lid, 0)
    """

    __slots__ = ("lines", "classes", "hold", "starts")

    def __init__(self, lines, classes):
        if not isinstance(lines, dict) or not isinstance(classes, dict):     # S5.11: plain dicts
            raise ValueError("a source set is given as lid -> words and lid -> class (S13.2)")
        if set(lines) != set(classes):
            raise ValueError("every source line has exactly one class (S13.2)")
        self.lines = {}
        self.classes = {}
        hold = {}
        for lid, words in lines.items():
            if not isinstance(lid, str):
                raise ValueError("a line id is an event id string (S2, S3.5): %r" % (lid,))
            cls = classes[lid]
            if cls not in symbols.CLASSES:
                raise ValueError("unknown class %r (S2)" % (cls,))
            if cls == "self":
                raise ValueError("own lines are never source lines (S13.2)")
            words = _words_of(words, "the words of a source line")
            if not words:
                raise ValueError("a source line must have at least one word (S13.2): %r" % (lid,))
            self.lines[lid] = words
            self.classes[lid] = cls
            seq = (symbols.START,) + words + (symbols.END,)
            for p, sym in enumerate(seq):
                places = hold.get(sym)
                if places is None:
                    places = hold[sym] = []
                places.append((lid, p))
        self.hold = {sym: frozenset(places) for sym, places in hold.items()}
        self.starts = frozenset((lid, 0) for lid in self.lines)


def _scored(words, open_start, open_end):
    """z of S13.1."""
    return (([] if open_start else [symbols.START]) + list(words)
            + ([] if open_end else [symbols.END]))


def _undefined(reason, missing, open_start, open_end):
    return {"defined": False, "value": None, "reason": reason, "missing": missing,
            "open_start": open_start, "open_end": open_end, "runs": []}


def _close(index, current, active):
    """One run of S13.7: its symbols and every holder (lid, start position, class), sorted."""
    back = len(current) - 1
    holders = sorted([lid, p - back, index.classes[lid]] for lid, p in active)
    return {"symbols": list(current), "holders": holders}


def _continue(active, places):
    """{(l, p) in places with (l, p - 1) in active} (S13.5), by the smaller of the two sets."""
    if len(active) < len(places):
        return {(lid, p + 1) for lid, p in active if (lid, p + 1) in places}
    return {(lid, p) for lid, p in places if (lid, p - 1) in active}


def min_switches(words, index, open_start=False, open_end=False):
    """X of `words` over the source set of `index` (S13), with the domain check first."""
    if not isinstance(index, SourceIndex):
        raise ValueError("the source set is a SourceIndex (S13.2, S20.2)")
    for flag, name in ((open_start, "open_start"), (open_end, "open_end")):
        if not isinstance(flag, bool):
            raise ValueError("%s is a bool (S13.1): %r" % (name, flag))
    words = _words_of(words, "the words measured")
    z = _scored(words, open_start, open_end)

    # S13.4: the domain check, before the pass, the first reason that applies
    if not index.lines:
        return _undefined(EMPTY_SOURCE_SET, [], open_start, open_end)
    if not z:
        return _undefined(EMPTY_SEQUENCE, [], open_start, open_end)
    missing = sorted({w for w in words if w not in index.hold})
    if missing:
        return _undefined(MISSING_SYMBOLS, missing, open_start, open_end)

    # S13.5: the pass, left to right
    hold = index.hold
    active = hold[z[0]] if open_start else index.starts     # read only, never changed
    current, x, runs = [z[0]], 0, []
    for s in z[1:]:
        places = hold[s]
        nxt = _continue(active, places)
        if not nxt:
            x += 1
            runs.append(_close(index, current, active))
            current = []
            nxt = places
        active = nxt
        current.append(s)
    runs.append(_close(index, current, active))
    return {"defined": True, "value": x, "reason": None, "missing": [],
            "open_start": open_start, "open_end": open_end, "runs": runs}
