"""G2 — Slot Error Rate, the fidelity instrument.

Preregistered in `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` §4.

    SER = (missed + added + value_errors + repetitions) / slots

Why not a round-trip through the parser
---------------------------------------
The original design said "parse the generated text back and compare plans". That
cannot be done here: v4's parser reads USER UTTERANCES ("my favorite color is
blue"), not the being's own replies ("Noted - your favorite color is blue.").
No reply-parser exists, and building one would make the check trivially inverse
to the templates — total co-adaptation, the failure mode the prereg §5 warns of.

So this uses the field-standard construction instead: **slot-presence checking**.
Each plan field is looked for in the text directly. No parser, no co-adaptation,
and it works identically on template output and on model output.

The `added` detector
--------------------
Hallucination is content in the text that the plan does not license. To detect it
without a parser we need to know which words a faithful realizer is ALLOWED to
use. That set is derivable mechanically: it is the union of the literal (non-slot)
fragments of every template in `agent.py`. Any content word outside
    (plan values) u (template literals) u (function words)
is unlicensed content.

This is the instrument's weakest component by construction and its false-positive
rate is measured, never assumed - see `mutations.py`.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set

REPO = Path(__file__).resolve().parents[2]
AGENT = REPO / "src" / "mercy_v4" / "agent.py"

#: Words that carry no content and can never constitute a hallucination.
_FUNCTION_WORDS = frozenset("""
a an the and or but if then than that this these those there here
i you your my me it its is are was were be been am do does did done
of to in on at for from with without about into over under by as
no not nor never yet so too very more most less least much many
what which who whom whose when where why how
have has had can could should would will shall may might must
now still already once again about
""".split())


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s).strip().lower())


#: A token is an alphanumeric run, optionally continued through an internal
#: `.`, `'` or `-` that is FOLLOWED by more alphanumerics. So "0.75" and "you've"
#: stay single tokens while a sentence-final "blue." yields "blue" — the trailing
#: period is not followed by alphanumerics and is therefore not part of the word.
#: (Validated by G2's negative control: getting this wrong produced a 100% false
#: positive rate, because every sentence-final value looked like unlicensed
#: content.)
_TOKEN = re.compile(r"[a-z0-9]+(?:[.'-][a-z0-9]+)*")


def _words(s: str) -> List[str]:
    return _TOKEN.findall(_norm(s))


def _rendered_forms(value) -> List[str]:
    """Every surface form a plan value may legitimately take in the text.

    A float in the plan (0.9) is rendered by the templates at two decimals
    ("0.90"), so both forms license their tokens.
    """
    if isinstance(value, float):
        return [f"{value:.2f}", str(value)]
    return [str(value)]


# ------------------------------------------------------- the licensed lexicon

def template_lexicon() -> Set[str]:
    """Every word appearing as LITERAL text in any f-string in `agent.py`.

    These are the connective words a faithful realizer may emit. Slot values are
    excluded by construction: `ast.JoinedStr` separates literal `Constant` parts
    from `FormattedValue` holes, and only the former are collected.

    Scope note (found by G2's negative control): this must walk **every**
    f-string in the module, not only those syntactically inside a `Reply(...)`
    call. The templates are COMPOSITIONAL — fragments are built in local
    variables and interpolated later, e.g.

        times = f", you've told me {b.confirmations}x" if ... else ""
        return Reply(f"I already believe {whose} {key} is {value}. "
                     f"(confidence now {c:.2f}{times})", transition)

    so "you've" never appears inside the `Reply(` call and a call-scoped lexicon
    scored it as hallucinated content. Restricting to `JoinedStr` literal parts
    keeps docstrings and non-template constants out.
    """
    tree = ast.parse(AGENT.read_text(encoding="utf-8"))
    lex: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            for part in node.values:
                if isinstance(part, ast.Constant) and isinstance(part.value, str):
                    lex.update(_words(part.value))
    return lex


_LEXICON: Set[str] | None = None


def lexicon() -> Set[str]:
    global _LEXICON
    if _LEXICON is None:
        _LEXICON = template_lexicon() | set(_FUNCTION_WORDS)
    return _LEXICON


# ------------------------------------------------------------- the metric

@dataclass
class SERResult:
    slots: int = 0
    missed: int = 0
    added: int = 0
    value_errors: int = 0
    repetitions: int = 0
    missed_fields: List[str] = field(default_factory=list)
    added_words: List[str] = field(default_factory=list)
    repeated_values: List[str] = field(default_factory=list)

    @property
    def errors(self) -> int:
        return self.missed + self.added + self.value_errors + self.repetitions

    @property
    def ser(self) -> float:
        return self.errors / self.slots if self.slots else 0.0

    def __str__(self) -> str:
        return (f"SER={self.ser:.3f} (slots={self.slots} missed={self.missed} "
                f"added={self.added} value_err={self.value_errors} "
                f"rep={self.repetitions})")


def _realized(value, text_norm: str) -> bool:
    """Is this plan value present in the text?

    Numbers are matched on their rendered form so `0.75` finds "confidence 0.75";
    a float is also tried at 2dp, which is how the templates format it.
    """
    if value is None or value == "":
        return True                      # nothing to realize
    if isinstance(value, float):
        return (f"{value:.2f}" in text_norm) or (str(value) in text_norm)
    v = _norm(value)
    return v in text_norm


def _count(value, text_norm: str) -> int:
    v = f"{value:.2f}" if isinstance(value, float) else _norm(value)
    return text_norm.count(v) if v else 0


def score(plan: Dict, text: str, *, distractors: Set[str] | None = None) -> SERResult:
    """Score one (content plan, realization) pair.

    `plan` maps field -> expected value. Fields whose value is None/"" are
    treated as absent rather than as required.

    `distractors` are values that exist in the store but are NOT in this plan;
    if one appears in the text it is a value error (the realizer said the wrong
    thing, as opposed to inventing a new thing).
    """
    r = SERResult()
    t = _norm(text)
    content_fields = {k: v for k, v in plan.items()
                      if k != "act" and v is not None and v != ""}
    r.slots = len(content_fields)

    licensed_words: Set[str] = set()
    for f, v in content_fields.items():
        for form in _rendered_forms(v):
            licensed_words.update(_words(form))
        if not _realized(v, t):
            r.missed += 1
            r.missed_fields.append(f)
        elif _count(v, t) > 1:
            r.repetitions += 1
            r.repeated_values.append(str(v))

    for d in (distractors or set()):
        if _norm(d) not in licensed_words and _realized(d, t):
            r.value_errors += 1

    allowed = lexicon() | licensed_words
    for w in _words(text):
        if w in allowed:
            continue
        if re.fullmatch(r"[0-9.]+", w):          # a number not in the plan
            r.added += 1
            r.added_words.append(w)
        else:
            r.added += 1
            r.added_words.append(w)
    return r


def aggregate(results: List[SERResult]) -> SERResult:
    tot = SERResult()
    for x in results:
        tot.slots += x.slots
        tot.missed += x.missed
        tot.added += x.added
        tot.value_errors += x.value_errors
        tot.repetitions += x.repetitions
        tot.missed_fields += x.missed_fields
        tot.added_words += x.added_words
        tot.repeated_values += x.repeated_values
    return tot


__all__ = ["SERResult", "score", "aggregate", "lexicon", "template_lexicon"]
