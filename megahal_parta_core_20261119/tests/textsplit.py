"""The test-side split of PREREG C0.3 (DP 4). Test code, not part of the instrument.

It splits a text with itertools.groupby(text, key=str.isalnum) and nothing else. It does
not use the vendored segment() and imports nothing from the package, so a comparison
with it is independent of both. C3 and C7 also use it ("the test-side split of C0.3").

    pieces(text)        -> [(is_word, piece), ...]   the maximal runs, in order
    split_intake(text)  -> (words, forms, seps)      laid out as BUILD_SPEC S4.3 says
"""

import itertools


def pieces(text):
    """The maximal runs of characters that are all alphanumeric or all not, in order."""
    return [(is_word, "".join(run)) for is_word, run in itertools.groupby(text, key=str.isalnum)]


def split_intake(text):
    """(words, forms, seps) of `text`, built from pieces() by the layout of S4.3:
    one separator slot before each word and one after the last, "" where the text has
    none. Each word is its form after str.lower()."""
    forms = []
    seps = [""]
    for is_word, piece in pieces(text):
        if is_word:
            forms.append(piece)
            seps.append("")
        else:
            seps[-1] += piece
    return tuple(form.lower() for form in forms), tuple(forms), tuple(seps)
