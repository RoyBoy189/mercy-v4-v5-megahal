"""Versioned, abstaining readers ported from the v4 evidence base."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

from .contracts import EvidenceSpan, JsonValue, ReaderResult
from .probability import binary_probability

QUESTION_MARK_VERSION = "question-mark/v1"
SELF_QUERY_VERSION = "self-query/v4-patterns-1"
YOU_SHARE_VERSION = "you-share/v4-thresholds-1"
NAMED_MOVE_VERSION = "named-move/v4-bigram-1"
CAUSAL_ENDER_VERSION = "causal-ender/n4-1"

GIVING = 0.0526
COMPLAIN = 0.0667
_WORDS = re.compile(r"[a-z']+")
_YOU = frozenset({"you", "your", "you're", "youre"})
_CLOSED = frozenset(
    "a an and are as at be been being but by for from i if in is it of on or the "
    "that this to was were with you your".split()
)


def _result(
    reader: str,
    version: str,
    source_event_id: str | None,
    *,
    labels: tuple[str, ...] = (),
    evidence: tuple[str, ...] = (),
    source_text: str = "",
    metadata: dict[str, JsonValue] | None = None,
) -> ReaderResult:
    lowered = source_text.lower()
    spans = []
    cursor = 0
    for item in evidence:
        start = lowered.find(item.lower(), cursor)
        if start < 0:
            start = lowered.find(item.lower())
        if start < 0:
            continue
        end = start + len(item)
        spans.append(EvidenceSpan(start, end, source_text[start:end]))
        cursor = end
    return ReaderResult(
        reader_name=reader,
        version=version,
        source_event_id=source_event_id or "unbound",
        labels=labels,
        evidence_spans=tuple(spans),
        abstained=not labels,
        metadata={} if metadata is None else metadata,
    )


def question_mark(text: str, *, source_event_id: str | None = None) -> ReaderResult:
    indexes = tuple(index for index, char in enumerate(text or "") if char == "?")
    return _result(
        "question_mark",
        QUESTION_MARK_VERSION,
        source_event_id,
        labels=("question",) if indexes else (),
        evidence=("?",) if indexes else (),
        source_text=text,
        metadata={"count": len(indexes)},
    )


_SELF_QUERY_PATTERNS = (
    ("known", r"^what do you (?:know|remember)(?: about me| so far)?$"),
    ("known", r"^what do you believe(?: about me)?$"),
    ("known", r"^(?:tell me )?what you know(?: about me)?$"),
    ("changed", r"^what (?:have|did) you changed? your mind about$"),
    ("changed", r"^what have you (?:revised|corrected|retracted)$"),
    ("changed", r"^what did you (?:get wrong|used to (?:think|believe))$"),
    ("unsure", r"^what are you (?:unsure|uncertain|not sure) about$"),
    ("unsure", r"^what do you (?:doubt|hold loosely)$"),
    ("conflicts", r"^what (?:conflicts|tensions) (?:do you have|are you holding)$"),
    ("conflicts", r"^what are you holding against your core$"),
    ("self", r"^who are you$"),
    ("self", r"^what do you (?:believe about|know about) yourself$"),
    ("self", r"^what is your core$"),
)


def self_query(text: str, *, source_event_id: str | None = None) -> ReaderResult:
    normalized = re.sub(r"[?.!]+$", "", (text or "").strip().lower())
    for kind, pattern in _SELF_QUERY_PATTERNS:
        if re.search(pattern, normalized):
            return _result(
                "self_query",
                SELF_QUERY_VERSION,
                source_event_id,
                labels=("self_query", kind),
                evidence=(text,),
                source_text=text,
                metadata={"kind": kind},
            )
    return _result("self_query", SELF_QUERY_VERSION, source_event_id)


def you_share(text: str, *, source_event_id: str | None = None) -> ReaderResult:
    words = _WORDS.findall((text or "").lower())
    share = sum(word in _YOU for word in words) / len(words) if words else 0.0
    if share >= COMPLAIN:
        label = "complaint_shaped"
    elif share <= GIVING:
        label = "giving_shaped"
    else:
        label = "neutral_share"
    # The reader always supplies a band for non-empty input; empty input is an abstention.
    return _result(
        "you_share",
        YOU_SHARE_VERSION,
        source_event_id,
        labels=(label,) if words else (),
        evidence=tuple(word for word in words if word in _YOU),
        source_text=text,
        metadata={"share": share, "tokens": len(words)},
    )


class NamedMoveReader:
    """Detect reproduction of a prior Mercy-line bigram, causally."""

    version = NAMED_MOVE_VERSION

    def __init__(self) -> None:
        self._lines: list[tuple[str, tuple[str, ...], set[tuple[str, str]]]] = []

    def add_mercy_line(self, identity: str, line: str) -> None:
        words = tuple(_WORDS.findall((line or "").lower().replace("hi! ", "", 1)))
        grams = set(zip(words, words[1:], strict=False))
        self._lines.append((identity, words, grams))

    def read(self, text: str, *, source_event_id: str | None = None) -> ReaderResult:
        words = tuple(_WORDS.findall((text or "").lower()))
        partner_grams = list(zip(words, words[1:], strict=False))
        for identity, _line, grams in reversed(self._lines):
            match = next((gram for gram in partner_grams if gram in grams), None)
            if match is not None:
                phrase = " ".join(match)
                return _result(
                    "named_move",
                    self.version,
                    source_event_id,
                    labels=("named_move", identity),
                    evidence=(phrase,),
                    source_text=text,
                    metadata={"move_identity": identity},
                )
        return _result("named_move", self.version, source_event_id)


class CausalEnderReader:
    """N4 ending-risk reader whose observation update is always explicit.

    Call :meth:`read` before :meth:`observe`; this API makes the causal order
    visible and prevents a turn's label leaking into its own prediction.
    """

    version = CAUSAL_ENDER_VERSION

    def __init__(self) -> None:
        self.row: dict[tuple[str, str], Counter] = defaultdict(Counter)
        self.glob: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))

    @staticmethod
    def _tokens(text: str) -> set[str]:
        return {
            word
            for word in _WORDS.findall((text or "").lower())
            if word.isalpha() and len(word) >= 2 and word not in _CLOSED
        }

    def observe(self, persona: str, text: str, *, ended_next: bool) -> None:
        label = "end" if ended_next else "cont"
        for word in self._tokens(text):
            self.row[(persona, word)][label] += 1
            self.glob[word][label].add(persona)

    def p_end(self, persona: str, word: str, *, use_partner: bool = True) -> float:
        global_counts = {
            label: len({other for other in personas if other != persona})
            for label, personas in self.glob.get(word, {}).items()
        }
        global_probability = binary_probability(global_counts, 0.5)
        if not use_partner:
            return global_probability
        return binary_probability(self.row.get((persona, word), {}), global_probability)

    def read(
        self,
        persona: str,
        text: str,
        *,
        source_event_id: str | None = None,
        use_partner: bool = True,
    ) -> ReaderResult:
        words = self._tokens(text)
        if not words:
            score = 0.5
        else:
            log_odds = 0.0
            for word in words:
                probability = self.p_end(persona, word, use_partner=use_partner)
                log_odds += math.log(max(probability, 1e-9)) - math.log(
                    max(1.0 - probability, 1e-9)
                )
            score = 1.0 / (1.0 + math.exp(-log_odds / len(words)))
        return _result(
            "causal_ender",
            self.version,
            source_event_id,
            labels=("ending_risk",),
            evidence=tuple(sorted(words)),
            source_text=text,
            metadata={"p_end": score, "use_partner": use_partner},
        )


__all__ = [
    "CAUSAL_ENDER_VERSION",
    "CausalEnderReader",
    "NAMED_MOVE_VERSION",
    "NamedMoveReader",
    "QUESTION_MARK_VERSION",
    "ReaderResult",
    "SELF_QUERY_VERSION",
    "YOU_SHARE_VERSION",
    "question_mark",
    "self_query",
    "you_share",
]
