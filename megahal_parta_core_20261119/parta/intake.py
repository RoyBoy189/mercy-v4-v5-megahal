"""Intake: a line's text to words, forms and separators (BUILD_SPEC S4.1 to S4.6, S4.11;
S20.1 and S20.2 row `intake`; terms in S2).

    intake(text)          -> Intake(words, forms, seps)
    rebuild(forms, seps)  -> str
    fold(piece)           -> str

S4.1  The text is split into pieces with the vendored segment(): maximal runs of
      characters that are all alphanumeric (str.isalnum()) or all not. Pieces alternate
      and join back to the text exactly.
S4.2  Each word piece is folded once with str.lower(). The folded pieces are the words.
S4.3  For a line with m words: `words` has the m words, `forms` the m word pieces as
      written, `seps` m + 1 strings. seps[0] stands before the first word, seps[j] between
      word j and word j + 1, seps[m] after the last word. A missing separator at either
      end is "". An inner separator is never empty.
S4.4  rebuild(forms, seps) == text for every string.
S4.5  A line with no word gives words == (), forms == (), seps == (text,).
S4.6  A word is never segmented or folded again. The word of the form U+0130 + "stanbul"
      is "i" + U+0307 + "stanbul": it holds a character segment() would split on, and it
      is kept whole.

CASE and SEP (S4.7 to S4.10) are tables of a class and are kept by `tables`. What intake
gives towards them is these three tuples: CASE pairs words[j-1] with forms[j-1] at index
j (1 to m); SEP pairs slot j (0 to m) with seps[j].

The vendored segment.py is loaded through parta.vendor.load on the first call, which
checks its sha256 first (S20.3). It is loaded once and kept.
"""

from collections import namedtuple

from parta.vendor import load as vendor_load

Intake = namedtuple("Intake", ("words", "forms", "seps"))

_SEGMENT = None  # (the vendored segment function, its kind value for a word piece)


def _segmenter():
    global _SEGMENT
    if _SEGMENT is None:
        module = vendor_load.load("segment")
        _SEGMENT = (module.segment, module.WORD)
    return _SEGMENT


def fold(piece):
    """The word of a word piece: str.lower(), applied once (S4.2)."""
    return piece.lower()


def intake(text):
    """Split `text` into words, forms and separators (S4.1 to S4.5)."""
    if not isinstance(text, str):
        raise TypeError("intake takes a string, not %s" % type(text).__name__)
    segment, word_kind = _segmenter()
    forms = []
    seps = [""]  # one more entry than forms, at every step
    for kind, piece in segment(text):
        if kind == word_kind:
            forms.append(piece)
            seps.append("")
        else:
            seps[-1] = piece
    return Intake(tuple(fold(form) for form in forms), tuple(forms), tuple(seps))


def rebuild(forms, seps):
    """seps[0] + forms[0] + seps[1] + ... + forms[m-1] + seps[m] (S4.4)."""
    if len(seps) != len(forms) + 1:
        raise ValueError("rebuild needs one more separator than forms: %d forms, %d separators"
                         % (len(forms), len(seps)))
    out = [seps[0]]
    for form, sep in zip(forms, seps[1:]):
        out.append(form)
        out.append(sep)
    return "".join(out)
