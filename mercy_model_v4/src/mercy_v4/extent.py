"""Extent repair at the agent layer — the value-string seam.

The extraction defect IS the `(.+)$` captures in `perception.py` (a greedy
value capture swallows any trailing clause), but repairing them there would
move gold-scored parser output and the frozen battery hashes. Repair therefore
sits here, on the agent side of the seam, where `_assert` still holds the
original cased text. `perception.py`, `parser/` and `parser_corpus/` stay
untouched; the frozen parser gate must remain byte-identical across any change
to this module.

Everything here is pure: text/value in, value out. No store, no state.

Measured context (metamorphic instrument, 2026-09-09, cloud-corpus-v1):
raw invariance under an appended clause is 0.0% — every append lands in the
value — while clause-cut reaches ~61% at 97.7% content kept. The remaining
violations are appends with no comma and no but/though/although (" and I love
it", " which is nice"); extending the stop to `and`/`which` is a measurement
to run, not an obvious win, because values legitimately contain "and".

Known limit, recorded not hidden: `cascade.rule_predict` called directly still
returns the overlong value. Repair happens where beliefs are written, not
where ops are parsed.
"""

from __future__ import annotations

import re

#: The conservative clause stop, taken verbatim from the boundary `try_learned`
#: already carries (perception.py:344) so the keyed-assertion paths stop behaving
#: differently from the taught-rule path. Comma-first: "rufus, but i might move"
#: cuts at the comma; "seoul though it rains" cuts at the conjunction.
CLAUSE_STOP = re.compile(r"(?:[,;.!?]|\s+(?:but|though|although)\b)")

#: Words that open a value span only as FRAGMENTS — a capture that starts with
#: one of these has swallowed a clause lead, so the payload is the tail.
FRAGMENT_LEADS = {
    "a", "an", "the", "some", "and", "but", "or", "so", "which", "that",
    "because", "with",
}

#: Prepositions tail-cut may hang the payload on. If none is present the value
#: is returned unchanged — the rule has one shot, never two.
TAIL_PREPOSITIONS = ("in", "on", "at", "near", "by", "from", "with", "of", "to")

#: A capitalized word inside the (cased) span: the only signal cap_cut uses.
_CAP_RUN = re.compile(r"[A-Z][A-Za-z'’-]*(?:\s+[A-Z][A-Za-z'’-]*)*")


def clause_cut(value: str) -> str:
    """Truncate the value at its first clause boundary.

    "a ginger named rufus, but i might move" -> "a ginger named rufus".
    A value with no boundary is returned unchanged. Measured gate-neutral:
    changes 0 values on b1 (530), b2 (3,151) and b4 (385 observed) battery rows.
    """
    m = CLAUSE_STOP.search(value)
    if not m:
        return value
    return value[:m.start()].rstrip(" ,;:.!?").strip()


def tail_cut(value: str) -> str:
    """Casing-free repair for junk at the FRONT of the span.

    Fires only when the value opens with a fragment word; the payload is the
    tail after the LAST preposition ("a small studio in seoul" -> "seoul").
    Returns the value unchanged when there is no preposition to hang on —
    "a ginger named rufus" is cut by nothing.
    """
    words = value.split()
    if not words or words[0] not in FRAGMENT_LEADS:
        return value
    best = None
    for prep in TAIL_PREPOSITIONS:
        for m in re.finditer(rf"\s+{prep}\s+", value):
            best = m
    if best is None:
        return value
    tail = value[best.end():].strip()
    return tail if tail else value


def cap_cut(text: str, value: str) -> str:
    """Opportunistic repair using casing in the ORIGINAL sentence.

    Locates the (lowercased) value's span in the cased text and fires only when
    the cased span carries TWO OR MORE separate capitalized runs, keeping the
    last. Known to produce clean-but-wrong results (recorded: `city` ->
    "Royal Armouries" when the city is Leeds); present as a measured candidate,
    NOT wired into repair. Mostly uncased input means this rarely fires — real
    typing is messier than the corpus, which is one reason it ranks last.
    """
    low_text, low_value = text.lower(), value.lower().strip()
    if not low_value:
        return value
    start = low_text.find(low_value)
    if start < 0:
        return value
    span = text[start:start + len(low_value)]
    runs: list[str] = [m.group(0) for m in _CAP_RUN.finditer(span)]
    if len(runs) < 2:
        return value
    last = runs[-1].strip()
    return last if last else value


#: The SHIPPED rule set. clause_cut only, per the evidence order in
#: EXTRACTION_INSTRUMENT_HANDOFF_20260909.md §3.2: biggest measured win,
#: proven gate-neutral; tail_cut and cap_cut stay instrument-side candidates
#: until scored against adjudicated gold, not shape proxies.
def repair(text: str, value: str) -> str:
    """The extent repair `_assert` applies to a freshly captured value.

    `text` is the original cased utterance (some candidates need it); the
    shipped set currently uses only the value itself.
    """
    return clause_cut(value)


__all__ = ["CLAUSE_STOP", "FRAGMENT_LEADS", "TAIL_PREPOSITIONS",
           "clause_cut", "tail_cut", "cap_cut", "repair"]
