"""Offered-self intake and deterministic option extraction."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from .schema import MOODS, Prompt, normalize_option, tokens

OR_RE = re.compile(r"\s+or\s+", re.IGNORECASE)
TRAILING_RE = re.compile(r"[?!.]+\s*$")
LEFT_MARKERS = (
    ":",
    " rather ",
    " prefer ",
    " choose ",
    " between ",
    " whether ",
    " like ",
    " enjoy ",
    " have ",
    " being ",
    " doing ",
    " be ",
)


@dataclass(frozen=True, slots=True)
class OptionExtraction:
    options: tuple[str, str] | None
    reason: str


def _clean(value: str) -> str:
    value = value.strip(" \t\r\n,;:?!.")
    return " ".join(value.split())


class OptionSpanExtractor:
    """A finite question-prefix boundary learned from development gold."""

    def __init__(self, prefixes: tuple[tuple[str, ...], ...] = ()):
        self.prefixes = prefixes

    @classmethod
    def fit(cls, prompts: Iterable[Prompt]) -> OptionSpanExtractor:
        prefixes: set[tuple[str, ...]] = set()
        for prompt in prompts:
            if not prompt.eligible or len(prompt.options) != 2:
                continue
            lowered = prompt.text.lower()
            left = prompt.options[0].lower()
            position = lowered.find(left)
            if position < 0:
                continue
            prefix = tokens(prompt.text[:position])
            if prefix:
                prefixes.add(prefix)
        return cls(tuple(sorted(prefixes, key=lambda item: (-len(item), item))))

    def extract(self, text: str) -> OptionExtraction:
        return extract_options(text, self.prefixes)


def _common_prefix_length(left: tuple[str, ...], right: tuple[str, ...]) -> int:
    count = 0
    for one, two in zip(left, right, strict=False):
        if one != two:
            break
        count += 1
    return count


def extract_options(
    text: str, prefixes: tuple[tuple[str, ...], ...] = ()
) -> OptionExtraction:
    """Split a final binary ``or`` question without semantic resources.

    The left boundary is the nearest frozen surface marker. Ambiguous multiple-or
    questions and overlapping/empty spans are rejected rather than patched.
    """
    question = text.strip()
    if "?" in question:
        question = question[: question.rfind("?") + 1]
        start = max(question.rfind("."), question.rfind("!"))
        if start >= 0:
            question = question[start + 1 :]
    pieces = OR_RE.split(TRAILING_RE.sub("", question))
    if len(pieces) != 2:
        return OptionExtraction(None, "requires_exactly_one_or")
    left_context, right = pieces
    left_context_tokens = tokens(left_context)
    right_tokens = tokens(right)
    learned_candidates: list[tuple[int, int, tuple[str, ...]]] = []
    for prefix in prefixes:
        if len(left_context_tokens) > len(prefix) and left_context_tokens[: len(prefix)] == prefix:
            remainder = left_context_tokens[len(prefix) :]
            learned_candidates.append(
                (_common_prefix_length(remainder, right_tokens), len(prefix), remainder)
            )
    if learned_candidates:
        _, _, remainder = max(learned_candidates)
        left = " ".join(remainder)
        right = _clean(right)
        if not left or not right or normalize_option(left) == normalize_option(right):
            return OptionExtraction(None, "empty_or_identical_option")
        return OptionExtraction((left, right), "learned_prefix")
    lowered = f" {left_context.lower()} "
    boundary = -1
    marker_length = 0
    for marker in LEFT_MARKERS:
        position = lowered.rfind(marker)
        if position > boundary:
            boundary = position
            marker_length = len(marker)
    if boundary < 0:
        # A short final token/phrase is still a reversible anchor.
        left_tokens = left_context.split()
        left = " ".join(left_tokens[-1:])
    else:
        left = left_context[boundary + marker_length - 1 :]
    left = _clean(left)
    right = _clean(right)
    if not left or not right:
        return OptionExtraction(None, "empty_option")
    if normalize_option(left) == normalize_option(right):
        return OptionExtraction(None, "identical_options")
    return OptionExtraction((left, right), "ok")


@dataclass(frozen=True, slots=True)
class IntakePrediction:
    prompt_id: str
    eligible: bool
    eligibility_probability: float
    mood: str
    options: tuple[str, str] | None
    extraction_reason: str


class OfferedSelfDetector:
    def __init__(self) -> None:
        self._eligibility = None
        self._mood = None
        self._extractor = OptionSpanExtractor()

    @staticmethod
    def _pipeline():
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import FeatureUnion, Pipeline

        features = FeatureUnion(
            [
                ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, lowercase=True)),
                (
                    "char",
                    TfidfVectorizer(
                        analyzer="char_wb", ngram_range=(3, 5), min_df=1, lowercase=True
                    ),
                ),
            ]
        )
        model = LogisticRegression(
            C=1.0,
            class_weight="balanced",
            max_iter=2000,
            random_state=20261002,
        )
        return Pipeline([("features", features), ("model", model)])

    def fit(self, prompts: Iterable[Prompt]) -> OfferedSelfDetector:
        rows = list(prompts)
        self._extractor = OptionSpanExtractor.fit(rows)
        self._eligibility = self._pipeline().fit(
            [item.text for item in rows], [int(item.eligible) for item in rows]
        )
        eligible = [item for item in rows if item.eligible]
        self._mood = self._pipeline().fit(
            [item.text for item in eligible], [item.mood for item in eligible]
        )
        return self

    def predict(self, prompt_id: str, text: str) -> IntakePrediction:
        if self._eligibility is None or self._mood is None:
            raise RuntimeError("detector has not been fitted")
        probability = float(self._eligibility.predict_proba([text])[0][1])
        eligible = probability >= 0.5
        mood = str(self._mood.predict([text])[0]) if eligible else "none"
        if mood not in (*MOODS, "none"):
            raise RuntimeError(f"unexpected mood prediction: {mood}")
        extraction = self._extractor.extract(text)
        if extraction.options is None:
            eligible = False
            mood = "none"
        return IntakePrediction(
            prompt_id,
            eligible,
            probability,
            mood,
            extraction.options,
            extraction.reason,
        )

