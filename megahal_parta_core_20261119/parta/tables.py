"""The count tables, the learning schedule and the canonical bytes (BUILD_SPEC S3.9 to
S3.11, S4.7 to S4.10, S5, S6; S20.1 and S20.2 row `tables`).

    Tab, ClassTables, Tables                    the shapes of S5.11, declared with __slots__
    learn_line(tables, lid, cls, text) -> None  S5.9
    Replayer(); .tables; .pending; .apply(event) -> None      S3.9, the one implementation
    build_tables(events) -> Tables              S3.11: the schedule from an empty state
    voice_vocab(tables) -> frozenset[str]       S5.14
    canonical_bytes(tables) -> bytes;  tables_sha256(tables) -> str;  from_canonical(b) -> Tables

S5.3   Forward table: for a line START, w_1 .. w_m, END every symbol at position i >= 1 is
       counted after its 0, 1 and 2 symbol contexts, with the source (lid, i).
S5.4   Backward table: the same over the line read right to left. The stored position is
       the predicted symbol's position in the ORIGINAL line; the context is in backward
       reading order.
S5.13  A source list is in the order the lines were learned and is never sorted.
S4.9   CASE and SEP keep, with each count, the smallest (lid, index) of the form or
       separator: first seen in log order, whatever the order of learning.
S5.12  Reading a table never changes it: every read here uses .get or iterates.
S5.15  No float enters a table. All containers are plain dict, list and tuple.

Only learn_line changes a table, and only Replayer.apply calls it (S3.10).
"""

import hashlib
import json

from parta import symbols
from parta.intake import intake

DIRECTIONS = ("fwd", "bwd")
CANONICAL_KEYS = ("format", "N", "learned", "df", "said", "lines", "cells", "totals",
                  "case", "sep")                                           # S6.2


class Tab:
    """One reading direction: c[k], src[k] and n[k] for k = 0, 1, 2 (S5.11)."""

    __slots__ = ("c", "src", "n")

    def __init__(self):
        self.c = ({}, {}, {})
        self.src = ({}, {}, {})
        self.n = ({}, {}, {})


class ClassTables:
    """The tables of one class (S5.11)."""

    __slots__ = ("cls", "fwd", "bwd", "lines", "case", "sep")

    def __init__(self, cls):
        self.cls = cls
        self.fwd = Tab()
        self.bwd = Tab()
        self.lines = {}
        self.case = {}
        self.sep = {}


class Tables:
    """Everything a log has taught (S5.11). Both learned classes are always present."""

    __slots__ = ("by_class", "N", "df", "learned", "said")

    def __init__(self):
        self.by_class = {cls: ClassTables(cls) for cls in symbols.LEARNED_CLASSES}
        self.N = 0
        self.df = {}
        self.learned = []
        self.said = []


def _count(tab, seq, lid, positions):
    """Count seq[i], i >= 1, after its 0, 1 and 2 symbol contexts (S5.3, S5.4).
    positions[i] is the position stored with seq[i]. c, src and n are written together,
    so a context or a cell is in all of them or in none."""
    for i in range(1, len(seq)):
        w = seq[i]
        entry = (lid, positions[i])
        for k in range(min(i, 2) + 1):
            ctx = seq[i - k:i]
            c, src, n = tab.c[k], tab.src[k], tab.n[k]
            cells = c.get(ctx)
            if cells is None:
                cells = c[ctx] = {}
                src[ctx] = {}
                n[ctx] = 0
            if w in cells:
                cells[w] += 1
                src[ctx][w].append(entry)
            else:
                cells[w] = 1
                src[ctx][w] = [entry]
            n[ctx] += 1


def _note(entries, key, lid, index):
    """Count one occurrence of a form or separator; keep the smallest (lid, index) (S4.9)."""
    entry = entries.get(key)
    if entry is None:
        entries[key] = [1, lid, index]
        return
    entry[0] += 1
    if (lid, index) < (entry[1], entry[2]):
        entry[1], entry[2] = lid, index


def learn_line(tables, lid, cls, text):
    """Learn one line of class seed or partner:human, in the order of S5.9."""
    if cls not in symbols.LEARNED_CLASSES:
        raise ValueError("a %r line is counted in no table (S5.1)" % (cls,))
    words, forms, seps = intake(text)
    m = len(words)
    if m == 0:
        return                                                   # step 1: nothing changes
    ct = tables.by_class[cls]
    s = (symbols.START,) + words + (symbols.END,)
    _count(ct.fwd, s, lid, range(m + 2))                         # step 2 (S5.3)
    _count(ct.bwd, s[::-1], lid, range(m + 1, -1, -1))           # step 3 (S5.4)
    ct.lines[lid] = words                                        # step 4
    for j in range(m):                                           # step 5: CASE (S4.7)
        _note(ct.case.setdefault(words[j], {}), forms[j], lid, j + 1)
    for j in range(m + 1):                                       # step 5: SEP (S4.8)
        _note(ct.sep.setdefault((s[j], s[j + 1]), {}), seps[j], lid, j)
    tables.N += 1                                                # step 6
    for v in dict.fromkeys(words):                               # each distinct word once
        tables.df[v] = tables.df.get(v, 0) + 1
    tables.learned.append(lid)


class Replayer:
    """The learning schedule of S3.9. The driver and replay both call apply (S3.10)."""

    __slots__ = ("tables", "pending")

    def __init__(self):
        self.tables = Tables()
        self.pending = {}   # line id -> (class, text); not part of the tables

    def apply(self, event):
        """Apply the next event of a log, in file order (S3.9 steps 1 to 4)."""
        payload = event.payload
        cls, learn, text = payload["class"], payload["learn"], payload["text"]
        if cls not in symbols.CLASSES:
            raise ValueError("unknown class: %r" % (cls,))
        if learn == "now":
            learn_line(self.tables, event.event_id, cls, text)
        elif learn == "on_answer":
            self.pending[event.event_id] = (cls, text)
        elif learn != "never":
            raise ValueError("unknown learn: %r" % (learn,))
        elif cls == "self":
            words = intake(text).words
            if words:
                self.tables.said.append((event.event_id, words))
            answered = self.pending.pop(payload["answers"], None)
            if answered is not None:
                learn_line(self.tables, payload["answers"], answered[0], answered[1])


def build_tables(events):
    """The tables that the events give from an empty state (S3.11)."""
    replayer = Replayer()
    for event in events:
        replayer.apply(event)
    return replayer.tables


def voice_vocab(tables):
    """The words with a count in the forward table of class seed; END is not one (S5.14)."""
    cells = tables.by_class["seed"].fwd.c[0].get((), {})
    return frozenset(w for w, count in cells.items() if count > 0 and w != symbols.END)


def _canonical_object(tables):
    """The ten-key object of S6.2, every row list sorted by its stated key. Rows and
    contexts are tuples here and source lists are the tables' own lists; json writes a
    tuple as an array, and tuples sort element by element as lists do."""
    lines, cells, totals, case, sep = [], [], [], [], []
    for ct in tables.by_class.values():
        cls = ct.cls
        lines.extend((cls, lid, words) for lid, words in ct.lines.items())
        for direction in DIRECTIONS:
            tab = getattr(ct, direction)
            for k in (0, 1, 2):
                for ctx, row in tab.c[k].items():
                    src = tab.src[k].get(ctx, {})
                    cells.extend((cls, direction, k, ctx, w, count, src.get(w, ()))
                                 for w, count in row.items() if count > 0)
                totals.extend((cls, direction, k, ctx, n, len(tab.c[k].get(ctx, ())))
                              for ctx, n in tab.n[k].items() if n > 0)
        for word, forms in ct.case.items():
            case.extend((cls, word, form) + tuple(entry) for form, entry in forms.items())
        for (a, b), separators in ct.sep.items():
            sep.extend((cls, a, b, s) + tuple(entry) for s, entry in separators.items())
    return {
        "format": symbols.TABLES_FORMAT,
        "N": tables.N,
        "learned": list(enumerate(tables.learned)),
        "df": sorted(tables.df.items(), key=lambda r: r[0]),
        "said": sorted(tables.said, key=lambda r: r[0]),
        "lines": sorted(lines, key=lambda r: r[:2]),
        "cells": sorted(cells, key=lambda r: r[:5]),
        "totals": sorted(totals, key=lambda r: r[:4]),
        "case": sorted(case, key=lambda r: r[:3]),
        "sep": sorted(sep, key=lambda r: r[:4]),
    }


def canonical_bytes(tables):
    """The one byte form of the tables (S6.1): no trailing newline."""
    return json.dumps(_canonical_object(tables), sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def tables_sha256(tables):
    """The sha256 hex digest of the canonical bytes (S6.5)."""
    return hashlib.sha256(canonical_bytes(tables)).hexdigest()


ROW_LENGTHS = {"learned": 2, "df": 2, "said": 2, "lines": 3, "cells": 7, "totals": 6,
               "case": 6, "sep": 7}                                        # S6.2 row layouts


def _rows(obj, key):
    """The row list of `key`, each row a list of the length S6.2 gives it."""
    rows = obj[key]
    width = ROW_LENGTHS[key]
    if not isinstance(rows, list) or not all(isinstance(r, list) and len(r) == width
                                             for r in rows):
        raise ValueError("every %r row of canonical tables is a list of %d elements (S6.2)"
                         % (key, width))
    return rows


def _k_ctx(k, ctx):
    """k and the context of a cells or totals row: k an int (not a bool) in 0 .. 2, the
    context a list of exactly k symbols (S5.3, S6.2)."""
    if not (isinstance(k, int) and not isinstance(k, bool) and 0 <= k <= 2):
        raise ValueError("k of a canonical row is 0, 1 or 2: %r" % (k,))
    if not isinstance(ctx, list) or len(ctx) != k:
        raise ValueError("the context of a canonical row has k = %d symbols: %r" % (k, ctx))
    return k, tuple(ctx)


def from_canonical(b):
    """The Tables object of canonical bytes `b` (S6.5). Another format is refused, and so
    are rows whose length, k or context length is not that of S6.2 (ValueError)."""
    obj = json.loads(b.decode("utf-8"))
    if not isinstance(obj, dict) or obj.get("format") != symbols.TABLES_FORMAT:
        raise ValueError("not canonical tables of the format %s" % symbols.TABLES_FORMAT)
    if set(obj) != set(CANONICAL_KEYS):
        raise ValueError("canonical tables have exactly the ten keys of S6.2")
    for key in ROW_LENGTHS:
        _rows(obj, key)
    tables = Tables()

    def of(cls):
        if cls not in tables.by_class:
            raise ValueError("unknown class in canonical tables: %r" % (cls,))
        return tables.by_class[cls]

    def tab(cls, direction):
        if direction not in DIRECTIONS:
            raise ValueError("unknown direction in canonical tables: %r" % (direction,))
        return getattr(of(cls), direction)

    tables.N = obj["N"]
    tables.learned = [lid for _index, lid in obj["learned"]]
    tables.df = {w: count for w, count in obj["df"]}
    tables.said = [(lid, tuple(words)) for lid, words in obj["said"]]
    for cls, lid, words in obj["lines"]:
        of(cls).lines[lid] = tuple(words)
    for cls, direction, k, ctx, w, count, src in obj["cells"]:
        k, ctx = _k_ctx(k, ctx)
        t = tab(cls, direction)
        t.c[k].setdefault(ctx, {})[w] = count
        t.src[k].setdefault(ctx, {})[w] = [(lid, pos) for lid, pos in src]
    for cls, direction, k, ctx, n, _q in obj["totals"]:
        k, ctx = _k_ctx(k, ctx)
        tab(cls, direction).n[k][ctx] = n
    for cls, word, form, count, lid, index in obj["case"]:
        of(cls).case.setdefault(word, {})[form] = [count, lid, index]
    for cls, a, b, s, count, lid, slot in obj["sep"]:
        of(cls).sep.setdefault((a, b), {})[s] = [count, lid, slot]
    return tables
