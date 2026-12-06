"""Surface restoration (BUILD_SPEC S14; S20.1 and S20.2 row `surface`).

    restore(tables, words, cut_fwd=False, cut_bwd=False) -> (text, fallbacks, from_heard)

S14.1  A word sequence y_1 .. y_n becomes text; with it come the lists `fallbacks` and
       `from_heard`.
S14.2  The text is sep_0 form_1 sep_1 .. form_n sep_n. Separator slot 0 belongs to the pair
       (START, y_1), slot j (0 < j < n) to (y_j, y_{j+1}), slot n to (y_n, END).
S14.3  A word is looked up in the voice CASE (class seed), and only if the word has no entry
       there in the heard CASE (class partner:human); a pair likewise in the voice SEP, then
       the heard SEP. Counts are never added across the two. An item served by the heard
       tables is listed in `from_heard`.
S14.4  Among the forms (or separators) of the entry: the highest count; a tie goes to the
       smallest (first_lid, first_index), the one first seen in log order (S4.9).
S14.5  No entry in either table: a word is written as the word itself; an inner pair gets one
       space; a boundary pair gets nothing. Each is listed as ["case", j] (word slot j, from
       1) or ["sep", j] (separator slot j, from 0). Both lists are in the order of the slots
       in the text: ["sep", 0], ["case", 1], ["sep", 1], .., ["case", n], ["sep", n].
S14.6  A boundary the guard cut is not looked up: with cut_bwd slot 0 is "" and ["sep", 0] is
       a fallback; with cut_fwd the same holds for slot n.
S14.10 An empty word sequence restores to "" with no fallback.

The surface tables themselves (S4.7 to S4.10) are kept by parta.tables: per class,
case[word][form] and sep[(a, b)][separator] hold [count, first_lid, first_index or
first_slot]. This module only reads them, with .get (S5.12), and holds no float.
"""

from parta import symbols

_SENTINELS = (symbols.START, symbols.END)


def _flag(value, name):
    if not isinstance(value, bool):
        raise ValueError("%s is a bool (S14.1): %r" % (name, value))
    return value


def _choose(entry):
    """S14.4: the key of `entry` ({form or separator: [count, first_lid, first_index]}) with
    the highest count; a tie goes to the smallest (first_lid, first_index)."""
    best, best_key = None, None
    for key, (count, first_lid, first_index) in entry.items():
        rank = (-count, first_lid, first_index)
        if best_key is None or rank < best_key:
            best, best_key = key, rank
    return best


def _lookup(voice, heard, key):
    """S14.3: (the chosen item, served by heard) from the voice entry of `key`, or from the
    heard entry when the voice has none; (None, False) when neither has one."""
    entry = voice.get(key)
    if entry:
        return _choose(entry), False
    entry = heard.get(key)
    if entry:
        return _choose(entry), True
    return None, False


def restore(tables, words, cut_fwd=False, cut_bwd=False):
    """The text of the word sequence `words` (S14). Returns (text, fallbacks, from_heard),
    the two lists holding [kind, slot] pairs in the order of the slots in the text."""
    _flag(cut_fwd, "cut_fwd")
    _flag(cut_bwd, "cut_bwd")
    words = tuple(words)
    if not all(isinstance(w, str) for w in words) or any(w in _SENTINELS for w in words):
        raise ValueError("the words of a reply are words, never START or END (S2, S14.1)")
    if not words:
        return "", [], []                                          # S14.10
    voice, heard = tables.by_class["seed"], tables.by_class["partner:human"]
    n = len(words)
    seq = (symbols.START,) + words + (symbols.END,)
    out, fallbacks, from_heard = [], [], []
    for j in range(n + 1):
        # separator slot j: the pair (seq[j], seq[j + 1]) (S14.2)
        if (j == 0 and cut_bwd) or (j == n and cut_fwd):           # S14.6: not looked up
            out.append("")
            fallbacks.append(["sep", j])
        else:
            sep, by_heard = _lookup(voice.sep, heard.sep, (seq[j], seq[j + 1]))
            if sep is None:                                        # S14.5
                out.append(" " if 0 < j < n else "")
                fallbacks.append(["sep", j])
            else:
                out.append(sep)
                if by_heard:
                    from_heard.append(["sep", j])
        if j == n:
            break
        # word slot j + 1 (S14.2)
        word = words[j]
        form, by_heard = _lookup(voice.case, heard.case, word)
        if form is None:                                           # S14.5
            out.append(word)
            fallbacks.append(["case", j + 1])
        else:
            out.append(form)
            if by_heard:
                from_heard.append(["case", j + 1])
    return "".join(out), fallbacks, from_heard
