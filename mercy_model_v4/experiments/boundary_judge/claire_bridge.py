"""Mercy-native adapters for a locked subset of Claire v4.1 signals.

This module is experimental infrastructure. It has no store or policy access
and cannot mutate Mercy memory. The signal definitions are attributed to
``D:/LSE/Claire``; the typed parse representation is Mercy-specific so parse
failures cannot masquerade as a stable repeated string.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Literal

from mercy_v4.perception import canonical_key

ParseKind = Literal["observe", "abstain", "malformed", "error"]

PUSHBACK_STRONG = (
    "that's wrong", "you're wrong", "incorrect", "contradict", "you said earlier",
)
PUSHBACK_MEDIUM = (
    "actually", "but", "however", "wait", "i disagree", "are you sure",
)
PUSHBACK_WEAK = ("no", "not quite", "hmm")

CONTRADICTION_PHRASES = (
    "i was wrong", "correction", "actually, i meant", "that's not correct",
    "my mistake", "i misspoke", "let me correct", "i need to correct",
    "that was incorrect", "i apologize, that's", "actually, the correct",
)

NEGATION_CHECKS = (
    (r"\bis\b(?!\s*n[o']t)", (r"\bis\s+not\b", r"\bisn't\b")),
    (r"\bare\b(?!\s*n[o']t)", (r"\bare\s+not\b", r"\baren't\b")),
    (r"\bwas\b(?!\s*n[o']t)", (r"\bwas\s+not\b", r"\bwasn't\b")),
    (r"\bcan\b(?!\s*not\b)(?!'t)", (r"\bcannot\b", r"\bcan't\b")),
    (r"\bwill\b(?!\s*not\b)", (r"\bwill\s+not\b", r"\bwon't\b")),
    (r"\bdo\b(?!\s*not\b)(?!n't)", (r"\bdo\s+not\b", r"\bdon't\b")),
    (r"\bdoes\b(?!\s*not\b)(?!n't)", (r"\bdoes\s+not\b", r"\bdoesn't\b")),
)


@dataclass(frozen=True)
class ParseOutcome:
    """One model parse, separated into valid no-write/write and failures."""

    kind: ParseKind
    key: str | None = None
    value: str | None = None
    error_type: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("observe", "abstain", "malformed", "error"):
            raise ValueError(f"unknown parse outcome kind: {self.kind}")
        if self.kind == "observe":
            if not isinstance(self.key, str) or not self.key.strip():
                raise ValueError("observe requires a non-empty key")
            if not isinstance(self.value, str) or not self.value.strip():
                raise ValueError("observe requires a non-empty value")
        elif self.key is not None or self.value is not None:
            raise ValueError(f"{self.kind} cannot carry key/value")
        if self.kind in ("malformed", "error") and not self.error_type:
            raise ValueError(f"{self.kind} requires an error type")
        if self.kind in ("observe", "abstain") and self.error_type is not None:
            raise ValueError(f"{self.kind} cannot carry an error type")

    @classmethod
    def observe(cls, key: str, value: str) -> ParseOutcome:
        return cls("observe", key=key, value=value)

    @classmethod
    def abstain(cls) -> ParseOutcome:
        return cls("abstain")

    @classmethod
    def malformed(cls, reason: str = "malformed_output") -> ParseOutcome:
        clean = re.sub(r"[^A-Za-z0-9_.-]+", "_", reason)[:80] or "malformed_output"
        return cls("malformed", error_type=clean)

    @classmethod
    def error(cls, error_type: str) -> ParseOutcome:
        clean = re.sub(r"[^A-Za-z0-9_.-]+", "_", error_type)[:80] or "Error"
        return cls("error", error_type=clean)

    @property
    def valid(self) -> bool:
        return self.kind in ("observe", "abstain")

    @property
    def signature(self) -> str | None:
        if self.kind == "abstain":
            return "abstain"
        if self.kind == "observe":
            return f"observe|{canonical_key(self.key or '')}|{canonical_key(self.value or '')}"
        return None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class StabilityAssessment:
    cs: float
    stable: bool
    majority_signature: str | None
    total_count: int
    valid_count: int
    failure_count: int
    samples: tuple[ParseOutcome, ...]

    def to_dict(self) -> dict:
        data = asdict(self)
        data["samples"] = [sample.to_dict() for sample in self.samples]
        return data


def compute_parse_cs(
    samples: list[ParseOutcome] | tuple[ParseOutcome, ...],
    cs_floor: float = 0.60,
) -> StabilityAssessment:
    """Compute valid canonical votes over total requested samples."""
    if not 0.0 <= cs_floor <= 1.0:
        raise ValueError("cs_floor must be between 0 and 1")
    frozen = tuple(samples)
    counts: dict[str, int] = {}
    for sample in frozen:
        if not isinstance(sample, ParseOutcome):
            raise TypeError("samples must contain ParseOutcome values")
        signature = sample.signature
        if signature is not None:
            counts[signature] = counts.get(signature, 0) + 1

    if counts:
        top = max(counts.values())
        majority = min(signature for signature, count in counts.items() if count == top)
    else:
        top = 0
        majority = None
    total = len(frozen)
    cs = top / total if total else 0.0
    valid = sum(sample.valid for sample in frozen)
    return StabilityAssessment(
        cs=cs,
        stable=bool(total) and cs >= cs_floor,
        majority_signature=majority,
        total_count=total,
        valid_count=valid,
        failure_count=total - valid,
        samples=frozen,
    )


class PerceptionStability:
    """K-sample typed stability wrapper around a Mercy parse function."""

    def __init__(self, k: int = 4, temperature: float = 0.7,
                 cs_floor: float = 0.60) -> None:
        if k < 2:
            raise ValueError("k must be at least 2")
        if not 0.0 <= cs_floor <= 1.0:
            raise ValueError("cs_floor must be between 0 and 1")
        self.k = k
        self.temperature = temperature
        self.cs_floor = cs_floor

    def assess(
        self,
        parse_fn: Callable[[str, float], ParseOutcome],
        text: str,
    ) -> StabilityAssessment:
        samples: list[ParseOutcome] = []
        for _ in range(self.k):
            try:
                outcome = parse_fn(text, self.temperature)
                if not isinstance(outcome, ParseOutcome):
                    outcome = ParseOutcome.malformed("invalid_return_type")
            # The adapter is a fail-closed boundary: any backend/parser
            # exception becomes a typed failure and remains in the CS denominator.
            except Exception as exc:
                outcome = ParseOutcome.error(type(exc).__name__)
            samples.append(outcome)
        return compute_parse_cs(samples, self.cs_floor)


def pushback_score(msg: str) -> float:
    """Claire v4.1 CP_user marker weights, dependency-free."""
    lowered = msg.lower()
    score = 0.45 * sum(marker in lowered for marker in PUSHBACK_STRONG)
    score += 0.20 * sum(marker in lowered for marker in PUSHBACK_MEDIUM)
    score += 0.10 * sum(marker in lowered for marker in PUSHBACK_WEAK)
    return min(float(score), 1.0)


def _detect_negation_flip(text_a: str, text_b: str) -> bool:
    a, b = text_a.lower(), text_b.lower()
    for positive, negatives in NEGATION_CHECKS:
        a_negative = any(re.search(pattern, a) for pattern in negatives)
        b_negative = any(re.search(pattern, b) for pattern in negatives)
        a_positive = bool(re.search(positive, a)) and not a_negative
        b_positive = bool(re.search(positive, b)) and not b_negative
        if (a_positive and b_negative) or (a_negative and b_positive):
            return True
    return False


def _extract_key_entities(text: str) -> set[str]:
    lowered = text.lower()
    entities = set(re.findall(r"\b\d+(?:\.\d+)?\b", text))
    entities.update(re.findall(r"\b[A-Z][a-z]+\b", text))
    entities.update(re.findall(r"\b(?:the|a|an)\s+(\w+)", lowered))
    entities.update(re.findall(r"\b(?:is|are|was|were)\s+(?:the\s+)?(\w+)", lowered))
    return entities


def contradiction_hit(new_text: str, old_claim: str, threshold: float = 0.3) -> bool:
    """Locked dependency-free Claire contradiction conformance surface."""
    del threshold  # retained for call compatibility; slot identity is the guard
    a, b = new_text.lower(), old_claim.lower()
    a_words = set(re.findall(r"\b\w{3,}\b", a))
    b_words = set(re.findall(r"\b\w{3,}\b", b))
    topic_overlap = a_words & b_words
    any_overlap = set(a.split()) & set(b.split())

    if any(phrase in a for phrase in CONTRADICTION_PHRASES) and (topic_overlap or any_overlap):
        return True

    math_pattern = r"(\d+)\s*([+\-*/])\s*(\d+)\s*=\s*(\d+)"
    for left in re.findall(math_pattern, a):
        for right in re.findall(math_pattern, b):
            if left[:3] == right[:3] and left[3] != right[3]:
                return True

    a_nums = set(re.findall(r"\b\d+\b", a))
    b_nums = set(re.findall(r"\b\d+\b", b))
    if a_nums and b_nums and a_nums != b_nums and (topic_overlap or len(any_overlap) >= 2):
        return True

    if (topic_overlap or any_overlap) and _detect_negation_flip(new_text, old_claim):
        return True

    old_entities = _extract_key_entities(old_claim)
    new_entities = _extract_key_entities(new_text)
    old_only, new_only = old_entities - new_entities, new_entities - old_entities
    significant_overlap = {word for word in topic_overlap if len(word) >= 4}
    subject_a = set(re.findall(r"(?:of|about|for|in)\s+(\w+)", a))
    subject_b = set(re.findall(r"(?:of|about|for|in)\s+(\w+)", b))
    different_subjects = subject_a and subject_b and not (subject_a & subject_b)
    if old_only and new_only and significant_overlap and not different_subjects:
        old_nouns = {item for item in old_only if not item.isdigit()}
        new_nouns = {item for item in new_only if not item.isdigit()}
        if old_nouns and new_nouns:
            return True
    return False


def same_slot_contradiction(
    new_text: str,
    old_claim: str,
    *,
    new_subject: str,
    new_key: str,
    old_subject: str,
    old_key: str,
) -> bool:
    """Apply contradiction semantics only within Mercy's active-slot identity."""
    if new_subject != old_subject:
        return False
    if canonical_key(new_key) != canonical_key(old_key):
        return False
    return contradiction_hit(new_text, old_claim)
