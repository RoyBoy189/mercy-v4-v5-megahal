"""RAW(corpus): the raw index of PREREG P4.5 (L T4). Test code, not part of the instrument.

RAW is built straight from the raw lines of a corpus, the (lid, class, text) of each line.
It splits each text with the vendored segment() and folds each word piece with
str.lower(). It never reads the package's tables, `intake` or `learn_line`: of the package
it imports only parta.symbols and parta.vendor.load (PREREG C10.6).

    raw = Raw(lines)            lines: (lid, class, text) in the order they were learned.
                                For a corpus logged with learn "now" that is log order.
    raw.N, raw.df               P4.5.2 (BUILD_SPEC S5.7)
    raw.learned                 the ids of the lines with a word, in the order given
    raw.wordless                the ids of the lines with no word
    raw.classes[cls]            a RawClass for each of seed and partner:human

A RawClass holds, over the sequences START, w_1 .. w_m, END of its lines with a word:

    lines      {lid: word tuple}
    positions  {symbol: [(lid, position), ...]}                 every position of every symbol
    pairs      {"fwd": {(a, b): [(lid, position of b)]},        every adjacent pair, read left
                "bwd": {(b, a): [(lid, position of a)]}}        to right and right to left
    windows    {"fwd": {(a, b, c): [(lid, position of c)]},     every window of three symbols
                "bwd": {(c, b, a): [(lid, position of a)]}}
    forms      {word: {form: [count, lid, index]}}              the smallest (lid, index)
    seps       {(a, b): {separator: [count, lid, slot]}}        the smallest (lid, slot)

Positions are those of the line as written (START is 0). A key read right to left is in
backward reading order, and its positions are those of the symbol it ends with.

    restore(raw, words, cut_fwd, cut_bwd) -> (text, fallbacks, from_heard, slots)

is the restoration of BUILD_SPEC S14 written again from its text over RAW's `forms` and
`seps` (PREREG C7.4). `slots` lists, in the order of the text, each written piece as
[kind, slot, piece, how], `how` one of "seed", "partner:human", "fallback", "cut".
"""

from parta import symbols
from parta.vendor import load as vendor_load

CLASSES = ("seed", "partner:human")


def split(text):
    """(words, forms, seps) of a text from the vendored segment() and str.lower()."""
    module = vendor_load.load("segment")
    forms, seps = [], [""]
    for kind, piece in module.segment(text):
        if kind == module.WORD:
            forms.append(piece)
            seps.append("")
        else:
            seps[-1] = piece
    return tuple(form.lower() for form in forms), tuple(forms), tuple(seps)


def _smallest(entries, key, lid, index):
    entry = entries.setdefault(key, [0, lid, index])
    entry[0] += 1
    if (lid, index) < (entry[1], entry[2]):
        entry[1], entry[2] = lid, index


class RawClass:
    """The index of one class (P4.5.2)."""

    def __init__(self):
        self.lines = {}
        self.positions = {}
        self.pairs = {"fwd": {}, "bwd": {}}
        self.windows = {"fwd": {}, "bwd": {}}
        self.forms = {}
        self.seps = {}

    def add(self, lid, words, forms, seps):
        s = (symbols.START,) + words + (symbols.END,)
        self.lines[lid] = words
        for i, sym in enumerate(s):
            self.positions.setdefault(sym, []).append((lid, i))
        for i in range(1, len(s)):
            self.pairs["fwd"].setdefault((s[i - 1], s[i]), []).append((lid, i))
        for i in range(len(s) - 2, -1, -1):
            self.pairs["bwd"].setdefault((s[i + 1], s[i]), []).append((lid, i))
        for i in range(2, len(s)):
            self.windows["fwd"].setdefault((s[i - 2], s[i - 1], s[i]), []).append((lid, i))
        for i in range(len(s) - 3, -1, -1):
            self.windows["bwd"].setdefault((s[i + 2], s[i + 1], s[i]), []).append((lid, i))
        for j, (word, form) in enumerate(zip(words, forms), 1):
            _smallest(self.forms.setdefault(word, {}), form, lid, j)
        for j, sep in enumerate(seps):
            _smallest(self.seps.setdefault((s[j], s[j + 1]), {}), sep, lid, j)


def _most_frequent(entries):
    """S14.4: the highest count; on a tie the smallest (lid, index), first seen in log order."""
    ranked = sorted(entries.items(), key=lambda item: (-item[1][0], item[1][1], item[1][2]))
    return ranked[0][0]


def restore(raw, words, cut_fwd=False, cut_bwd=False):
    """S14 over RAW: (text, fallbacks, from_heard, slots). Slot j of the separators belongs
    to (START, y_1) when j = 0, (y_j, y_j+1) inside, (y_n, END) when j = n (S14.2). Voice
    (seed) first, then heard (partner:human), never added (S14.3); a cut boundary is not
    looked up (S14.6); with no entry a word is itself, an inner pair one space, a boundary
    nothing (S14.5); no word gives "" (S14.10)."""
    words = tuple(words)
    if not words:
        return "", [], [], []
    n = len(words)
    seq = (symbols.START,) + words + (symbols.END,)
    slots = []
    for j in range(n + 1):
        if (cut_bwd and j == 0) or (cut_fwd and j == n):
            slots.append(["sep", j, "", "cut"])
        else:
            pair = (seq[j], seq[j + 1])
            found = [(cls, raw.classes[cls].seps[pair]) for cls in CLASSES
                     if pair in raw.classes[cls].seps]
            if found:
                slots.append(["sep", j, _most_frequent(found[0][1]), found[0][0]])
            else:
                slots.append(["sep", j, " " if 0 < j < n else "", "fallback"])
        if j < n:
            word = words[j]
            found = [(cls, raw.classes[cls].forms[word]) for cls in CLASSES
                     if word in raw.classes[cls].forms]
            if found:
                slots.append(["case", j + 1, _most_frequent(found[0][1]), found[0][0]])
            else:
                slots.append(["case", j + 1, word, "fallback"])
    text = "".join(piece for _kind, _slot, piece, _how in slots)
    fallbacks = [[kind, slot] for kind, slot, _p, how in slots if how in ("fallback", "cut")]
    from_heard = [[kind, slot] for kind, slot, _p, how in slots if how == "partner:human"]
    return text, fallbacks, from_heard, slots


class Raw:
    """RAW of the lines (lid, class, text), given in the order they were learned."""

    def __init__(self, lines):
        self.classes = {cls: RawClass() for cls in CLASSES}
        self.N = 0
        self.df = {}
        self.learned = []
        self.wordless = []
        for lid, cls, text in lines:
            if cls not in self.classes:
                raise ValueError("RAW indexes lines of class seed and partner:human only: %r"
                                 % (cls,))
            words, forms, seps = split(text)
            if not words:
                self.wordless.append(lid)
                continue
            self.classes[cls].add(lid, words, forms, seps)
            self.N += 1
            for word in sorted(set(words)):
                self.df[word] = self.df.get(word, 0) + 1
            self.learned.append(lid)
