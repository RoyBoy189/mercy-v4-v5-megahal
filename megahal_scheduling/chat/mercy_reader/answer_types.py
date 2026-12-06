"""Which kind of answer a question asks for, and where values of that kind sit in a text.

Rules only: a wh-word / head-noun table and regex grammars (AskMSR / Aranea style, fable's V3 report rank 1).
The type is used as a score term, never as a filter. Normalisation is for matching values against each
other; quoted text is always the exact source slice.
"""
from __future__ import annotations

import re

from .config import PARTIAL_TYPE
from .vendor.text import tokenize

DATE, YEAR, NUMBER, EXPANSION, PLACE, PERSON = "date", "year", "number", "expansion", "place", "person"

# (pattern on the lower-cased question, type); first match wins
_QUESTION_RULES = [
    (r"\b(what|which|on what) (date|day)\b", DATE),
    (r"\b(what|which|in what) year\b|\byear (was|did|is)\b", YEAR),
    (r"\bwhen\b", DATE),
    (r"\bhow (many|much|long|far|old|tall|big|high|deep|heavy|fast)\b|\bwhat (percentage|percent|number)\b", NUMBER),
    (r"\bwhat(?:'s| is| was| are) the (speed|distance|population|height|temperature|boiling point|melting point|"
     r"mass|weight|length|price|cost|age|area|depth|diameter|size|radius|altitude|elevation)\b", NUMBER),
    (r"\bstands? for\b|\b(acronym|abbreviation|short for)\b", EXPANSION),
    (r"\bwhere\b|\b(which|what) (city|country|state|town|place|continent|island)\b|\bcapital (city )?of\b", PLACE),
    (r"\bwho\b|\bwhom\b|\b(which|what) (person|scientist|author|president|actor|player)\b", PERSON),
]
# words that name the answer type; not anchors for proximity
TYPE_WORDS = frozenset(
    "date day year many much long far old tall big high deep heavy fast percentage percent number "
    "stand stands acronym abbreviation short city country state town place continent island person "
    "scientist author president actor player speed distance population height temperature boiling melting point "
    "mass weight length price cost age area depth diameter size radius altitude elevation capital".split())

_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
           "october", "november", "december"]
_MON_ABBR = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9,
             "oct": 10, "nov": 11, "dec": 12}
MONTH_NUM = {m: i + 1 for i, m in enumerate(_MONTHS)} | _MON_ABBR
_M = r"(?P<m>" + "|".join(sorted(MONTH_NUM, key=len, reverse=True)) + r")\.?"
_D = r"(?P<d>3[01]|[12]\d|0?[1-9])(?:st|nd|rd|th)?"
_Y = r"(?P<y>1\d{3}|20\d{2})"
_DATE_PATTERNS = [re.compile(p, re.IGNORECASE) for p in (
    rf"\b{_M}\s+{_D},?\s+{_Y}\b",
    rf"\b{_D}\s+(?:of\s+)?{_M},?\s+{_Y}\b",
    r"\b(?P<y>1\d{3}|20\d{2})-(?P<mn>0[1-9]|1[0-2])-(?P<d>0[1-9]|[12]\d|3[01])\b",
    rf"\b{_M}\s+{_D}\b(?!\d)",
    rf"\b{_D}\s+(?:of\s+)?{_M}\b",
    rf"\b{_M},?\s+{_Y}\b",
)]
_YEAR = re.compile(r"(?<![\d.])(?<!\d,)(1\d{3}|20\d{2})(?!\d)(?!,\d)")   # "1991," yes; "1,991" no
_NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                 "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
                 "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
                 "twenty": 20, "dozen": 12, "hundred": 100, "thousand": 1000, "million": 1_000_000}
_NUMBER = re.compile(r"(?<![\w.\[])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?!\])(?:\s?(%|percent\b))?")
_IDIOM_BEFORE = frozenset("no any every some the this that each which no-one someone".split())
_IDIOM_AFTER = frozenset("of or another day time way thing hand such more less another's".split())
_NUMBER_WORD = re.compile(r"\b(" + "|".join(_NUMBER_WORDS) + r")\b", re.IGNORECASE)
_ACRONYM = re.compile(r"\b([A-Z][A-Z0-9]{1,9})(?:-\d+)?\b")
_WORD = re.compile(r"[A-Za-z][A-Za-z'’]*")
_SMALL = frozenset("of and the for to a an in on de la".split())
_CAP_RUN = re.compile(r"\b[A-Z][a-zA-Z'’.\-]+(?:\s+(?:of|de|da|van|von|al|[A-Z][a-zA-Z'’.\-]+)){0,3}")
_NOT_NAMES = frozenset(
    "the a an in on at it this that these those there he she they we i you his her its our their "
    "but and or if when while after before however also monday tuesday wednesday thursday friday "
    "saturday sunday what how why who where which is are was were do does did about all list "
    "see read more related questions answer".split()) | frozenset(MONTH_NUM)
_LIST_ORDINAL = re.compile(r"^\s*\d{1,4}\.\s")          # "107. ↑ ..." is a list index, not a value


# question-form words: they shape the question but name nothing ("What DOES NATO stand for?")
QUESTION_FORM = frozenset("do does did is are was were can could would will shall should may might "
                          "has have had".split())


def classify(question: str):
    """(answer type or None, anchor tokens). Anchors are the question's own content words."""
    q = question.lower()
    qtype = next((t for pat, t in _QUESTION_RULES if re.search(pat, q)), None)
    anchors = [t for t in tokenize(question) if t not in TYPE_WORDS and t not in QUESTION_FORM]
    return qtype, anchors


def _date_norm(m) -> str:
    g = m.groupdict()
    month = int(g["mn"]) if g.get("mn") else MONTH_NUM[g["m"].lower().rstrip(".")] if g.get("m") else None
    day = int(g["d"]) if g.get("d") else None
    year = int(g["y"]) if g.get("y") else None
    return f"{year or '?'}-{month or '?'}-{day or '?'}"


def _spans_free(taken, start, end):
    return all(end <= a or start >= b for a, b in taken)


def find_dates(text):
    out, taken = [], []
    for pat in _DATE_PATTERNS:              # most specific patterns first; no overlaps
        for m in pat.finditer(text):
            if _spans_free(taken, m.start(), m.end()):
                taken.append((m.start(), m.end()))
                out.append({"start": m.start(), "end": m.end(), "text": m.group(0), "norm": _date_norm(m)})
    return sorted(out, key=lambda v: v["start"])


def find_years(text):
    return [{"start": m.start(), "end": m.end(), "text": m.group(0), "norm": m.group(1)} for m in _YEAR.finditer(text)]


def find_numbers(text):
    out = []
    ordinal = _LIST_ORDINAL.match(text)
    for m in _NUMBER.finditer(text):
        if ordinal and m.start() < ordinal.end():
            continue
        whole = m.group(1).replace(",", "") + (m.group(2) or "")
        out.append({"start": m.start(), "end": m.end(), "text": m.group(0).strip(),
                    "norm": str(float(whole)).rstrip("0").rstrip(".") + ("%" if m.group(3) else "")})
    for m in _NUMBER_WORD.finditer(text):
        before = text[:m.start()].split()[-1:]
        after = text[m.end():].split()[:1]
        if (before and _bare(before[0]) in _IDIOM_BEFORE) or (after and _bare(after[0]) in _IDIOM_AFTER):
            continue                      # "one of the most…", "no one", "the one", "one day" are not counts
        out.append({"start": m.start(), "end": m.end(), "text": m.group(0), "spelled": True,
                    "norm": str(_NUMBER_WORDS[m.group(1).lower()])})
    return sorted(out, key=lambda v: v["start"])


def question_acronyms(question: str):
    return [m.group(1) for m in _ACRONYM.finditer(question)]


def find_expansions(text, acronyms):
    """Word runs whose initials spell one of the question's acronyms (small words skipped)."""
    words = list(_WORD.finditer(text))
    out = []
    for acro in acronyms:
        letters = re.sub(r"[^A-Z]", "", acro)
        for i in range(len(words)):
            if words[i].group(0).lower() in _SMALL or words[i].group(0)[0].upper() != letters[0]:
                continue
            initials, j = "", i
            while j < len(words) and len(initials) < len(letters) and j - i <= len(letters) + 3:
                w = words[j].group(0)
                if w.lower() not in _SMALL:
                    initials += w[0].upper()
                j += 1
            if initials == letters:
                span = (words[i].start(), words[j - 1].end())
                out.append({"start": span[0], "end": span[1], "text": text[span[0]:span[1]],
                            "norm": " ".join(text[span[0]:span[1]].lower().split())})
    return out


def _bare(word: str) -> str:
    """'Canada’s' -> 'canada': possessives and edge punctuation do not make a new name."""
    w = word.lower().strip(".,;:'’\"“”()")
    for suffix in ("’s", "'s"):
        if w.endswith(suffix):
            w = w[:-len(suffix)]
    return w


def find_names(text, question, min_words=1):
    """Capitalised word runs not already in the question (weak; place and person typing)."""
    qtok = set(re.findall(r"[a-z0-9']+", question.lower()))
    out = []
    for m in _CAP_RUN.finditer(text):
        words = m.group(0).split()
        while words and (words[0].lower() in _NOT_NAMES or _bare(words[0]) in TYPE_WORDS):
            words = words[1:]          # "Country", "City" name the answer's type; they are not answers
        if len(words) < min_words or all(_bare(w) in qtok for w in words):
            continue
        phrase = " ".join(words)
        start = m.start() + m.group(0).index(words[0])
        out.append({"start": start, "end": start + len(phrase), "text": phrase, "norm": phrase.lower().rstrip(".")})
    return out


def find_values(text: str, qtype, question: str):
    """Values of the asked type in `text`: list of {start, end, text, norm, weight}."""
    if qtype == DATE:
        full = [dict(v, weight=1.0) for v in find_dates(text)]
        taken = [(v["start"], v["end"]) for v in full]
        bare = [dict(v, weight=PARTIAL_TYPE, norm=f"{v['norm']}-?-?") for v in find_years(text)
                if _spans_free(taken, v["start"], v["end"])]
        return full + bare
    if qtype == YEAR:
        return [dict(v, weight=1.0) for v in find_years(text)]
    if qtype == NUMBER:
        years = {(v["start"], v["end"]) for v in find_years(text)}
        return [dict(v, weight=PARTIAL_TYPE if v.get("spelled") else 1.0) for v in find_numbers(text)
                if (v["start"], v["end"]) not in years]          # "one", "seven" count half; digits count fully
    if qtype == EXPANSION:
        return [dict(v, weight=1.0) for v in find_expansions(text, question_acronyms(question))]
    if qtype in (PLACE, PERSON):
        # a name holding the question's own word ("Canada West" for "capital of Canada") counts half:
        # the answer is usually a different entity from the one asked about
        qtok = {_bare(w) for w in re.findall(r"[A-Za-z0-9'’]+", question)} - _NOT_NAMES
        names = find_names(text, question, 1 if qtype == PLACE else 2)
        return [dict(v, weight=PARTIAL_TYPE if any(_bare(w) in qtok for w in v["text"].split()) else 1.0)
                for v in names]
    return []


def same_value(qtype, a: str, b: str) -> bool:
    """Do two normalised values agree? Dates agree when every field both sides state is equal."""
    if qtype == DATE:
        pa, pb = a.split("-"), b.split("-")
        return all(x == y or "?" in (x, y) for x, y in zip(pa, pb)) and any(
            x == y and x != "?" for x, y in zip(pa, pb))
    return a == b
