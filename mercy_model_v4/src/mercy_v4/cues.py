"""Cue tokenization and the legacy unscoped ranker.

The shipped Agent uses learning.LearningState for attributed, speaker-scoped
examples. Its only reuse here is cue_words. The old predict function remains
available to historical callers, but no Agent path reads legacy cue beliefs.
Neither its old expectation-shaped output nor the new ranking score measures
calibrated correctness. New evidence requires an explicit source/binding pair.
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import List, Optional, Tuple

#: Words that carry no information about WHICH slot is being discussed. Deliberately
#: closed-class only: content words are exactly what this is trying to learn, so the
#: list must not encode a guess about which of them matter.
_SKIP = frozenset("""
a an the and or but if then than that this these those there here
i you your yours we they them it its is are was were be been am
do does did done have has had of to in on at for from with without
about into over under by as no not nor never yet so too very more most
what which who whom whose when where why how can could should would will
now still already once just only my me mine our their his her
im ive id ill youre thats dont doesnt didnt cant wont isnt theres
""".split())

_WORD = re.compile(r"[a-z][a-z'-]{1,}")

#: A cue must have been seen with a key this often before it is allowed to predict.
#: One co-occurrence is a coincidence: every utterance contains words that happen to
#: sit near the value once.
MIN_EVIDENCE = 2.0

#: Predictions below this expectation are not offered. `expectation` is
#: `c(f - 1/2) + 1/2`, so 0.5 is "no information" and this is a modest margin above it.
MIN_EXPECTATION = 0.62


def cue_words(text: str, value: str = "") -> List[str]:
    """Content words of the utterance, minus the value's own tokens.

    The value is excluded because `cue:logs = work` learned from "reading experiment
    logs" would be circular -- it predicts the key for a span from the span itself,
    which is the head-word match that already exists and needs no learning.
    """
    skip = set(_WORD.findall((value or "").lower()))
    out, seen = [], set()
    for w in _WORD.findall((text or "").lower()):
        if w in _SKIP or w in skip or w in seen:
            continue
        seen.add(w)
        out.append(w)
    return out


def predict(lookup, text: str, span: str = "") -> Optional[Tuple[str, float]]:
    """Best (key, expectation) for a novel span from the company it keeps.

    `lookup(cue_key)` returns an iterable of (key, expectation, evidence) for the
    beliefs held under `cue:<word>` -- the caller owns the store, this module owns the
    arithmetic.

    Votes are SUMMED over (expectation - 1/2) rather than maximised: one strong cue is
    weaker evidence than three agreeing ones, and a single word next to a value once is
    exactly the coincidence `MIN_EVIDENCE` exists to reject.
    """
    score = defaultdict(float)
    for w in cue_words(text, span):
        for key, expectation, evidence in lookup("cue:" + w):
            # EPSILON, and it is not cosmetic. Evidence is recovered from confidence
            # by w = c/(1-c), and two observations give c = 2/3 whose round-trip is
            # 1.9999999999999998. Compared strictly, a cue with exactly the required
            # evidence is rejected — which silently made this whole module return
            # None for every input while the stored numbers looked correct.
            if evidence < MIN_EVIDENCE - 1e-9 or expectation <= 0.5:
                continue
            score[key] += expectation - 0.5
    if not score:
        return None
    key = max(score, key=score.get)
    # Back to an expectation-shaped number, saturating rather than exceeding 1.0.
    conf = 0.5 + min(0.5, score[key])
    return (key, conf) if conf >= MIN_EXPECTATION else None


__all__ = ["cue_words", "predict", "MIN_EVIDENCE", "MIN_EXPECTATION"]
