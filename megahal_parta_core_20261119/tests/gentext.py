"""GENTEXT(j): the random text corpora of PREREG P4.4.2 (DP 1). Test code.

GENTEXT makes text with mixed case, varied separators and wordless lines. C0 uses it for
intake at scale; C1b and C7 use it for the tables and the surface tables.

    gentext(base, j) -> [(class, text), ...]   the lines of corpus j, in order

The draws are made with the package's own stream, Stream.labelled(base, "gentext|" + str(j))
(P4.3.6), in exactly the order P4.4.2 gives, and no other draw is made on that stream:

    A = 2 + below(7)                        the alphabet is the first A letters of "abcdefgh"
    L = 2 + below(7)                        lines
    for each line:
        c = below(4)                        class partner:human if c == 0, else seed
        m = below(7)                        words; 0 gives a wordless line
        lead = pick(LEADS)
        for each word:
            letter = pick(alphabet)
            word = letter * (1 + below(2))
            form = pick([word, word.upper(), word.capitalize()])
            if it is not the last word:  sep = pick(SEPS)
        trail = pick(TRAILS)
        text = lead + the forms and separators in order + trail

`base` is BASE of P4.3.4. The 300 corpora are j = 0 to 299.
"""

LETTERS = "abcdefgh"
LEADS = ["", " ", "\u00bf"]
SEPS = [" ", ", ", "  ", "-", "'", " \u2014 "]
TRAILS = ["", ".", "!", " ?"]
CORPORA = 300


def labelled(base, label):
    """The package's stream for a test input (P4.3.6)."""
    from parta import rng
    return rng.Stream.labelled(base, label)


def pick(st, xs):
    """`pick(st, xs)` of P4.3.6."""
    return xs[st.below(len(xs))]


CASE_FORMS = ("lower", "upper", "capitalize")  # the three entries of the form pick, in order


def new_coverage():
    """An empty coverage tally for gentext(..., coverage=...) (lead's ruling B5)."""
    return {"corpora": 0, "lines": 0, "wordless_lines": 0,
            "classes": {"seed": 0, "partner:human": 0},
            "words_per_line": {str(m): 0 for m in range(7)},
            "case_forms": dict.fromkeys(CASE_FORMS, 0),
            "mixed_case_forms": 0,
            "leads": dict.fromkeys(LEADS, 0), "separators": dict.fromkeys(SEPS, 0),
            "trails": dict.fromkeys(TRAILS, 0)}


def gentext(base, j, coverage=None):
    """The lines of GENTEXT(j) as (class, text), in order. When `coverage` (a dict made by
    new_coverage) is given, what was drawn is counted in it: lines, wordless lines,
    classes, words per line, each case form, each lead, separator and trail (B5). Counting
    makes no draw, so the lines are the same with or without it."""
    st = labelled(base, "gentext|" + str(j))
    alphabet = LETTERS[:2 + st.below(7)]
    n_lines = 2 + st.below(7)
    lines = []
    tally = coverage if coverage is not None else new_coverage()
    tally["corpora"] += 1
    for _ in range(n_lines):
        c = st.below(4)
        cls = "partner:human" if c == 0 else "seed"
        m = st.below(7)
        lead = pick(st, LEADS)
        parts = [lead]
        tally["lines"] += 1
        tally["wordless_lines"] += m == 0
        tally["classes"][cls] += 1
        tally["words_per_line"][str(m)] += 1
        tally["leads"][lead] += 1
        for i in range(m):
            letter = pick(st, alphabet)
            word = letter * (1 + st.below(2))
            which = st.below(3)                       # pick(st, [word, upper, capitalize])
            form = [word, word.upper(), word.capitalize()][which]
            parts.append(form)
            tally["case_forms"][CASE_FORMS[which]] += 1
            tally["mixed_case_forms"] += form not in (form.lower(), form.upper())
            if i != m - 1:
                sep = pick(st, SEPS)
                parts.append(sep)
                tally["separators"][sep] += 1
        trail = pick(st, TRAILS)
        parts.append(trail)
        tally["trails"][trail] += 1
        lines.append((cls, "".join(parts)))
    return lines
