"""Optional offline linear fallback; never a text generator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

FEATURE_NAMES = (
    "word_current",
    "char_current",
    "word_previous_partner",
    "char_previous_partner",
    "word_previous_mercy",
    "char_previous_mercy",
    "retrieval_rank",
    "ctp",
    "portability",
    "reply_overlap",
    "generic_frequency",
    "response_length",
    "thread_connection",
    "self_history_connection",
    "fatigue",
)


@dataclass(frozen=True, slots=True)
class PairwiseExample:
    positive: tuple[float, ...]
    negative: tuple[float, ...]
    group_id: str

    def __post_init__(self) -> None:
        if len(self.positive) != len(FEATURE_NAMES) or len(self.negative) != len(FEATURE_NAMES):
            raise ValueError(f"feature vectors must have {len(FEATURE_NAMES)} values")
        if not self.group_id:
            raise ValueError("whole-dialogue group id is required")


class LinearPairwiseRanker:
    """L2 logistic regression over positive-minus-negative feature vectors."""

    def __init__(self) -> None:
        self._model: Any | None = None

    def fit(self, examples: list[PairwiseExample]) -> LinearPairwiseRanker:
        if not examples:
            raise ValueError("at least one pairwise example is required")
        try:
            from sklearn.linear_model import LogisticRegression
        except ImportError as exc:  # pragma: no cover - depends on optional extra
            raise RuntimeError("install mercy-model-v5[research] for the offline ranker") from exc
        features: list[list[float]] = []
        labels: list[int] = []
        for example in examples:
            delta = [
                left - right
                for left, right in zip(example.positive, example.negative, strict=True)
            ]
            features.extend((delta, [-value for value in delta]))
            labels.extend((1, 0))
        self._model = LogisticRegression(
            C=1.0,
            class_weight="balanced",
            random_state=20260930,
        ).fit(features, labels)
        return self

    def score(self, features: tuple[float, ...]) -> float:
        if self._model is None:
            raise RuntimeError("ranker has not been fitted")
        if len(features) != len(FEATURE_NAMES):
            raise ValueError(f"feature vector must have {len(FEATURE_NAMES)} values")
        return float(self._model.decision_function([features])[0])

    @property
    def coefficients(self) -> dict[str, float]:
        if self._model is None:
            raise RuntimeError("ranker has not been fitted")
        return dict(
            zip(
                FEATURE_NAMES,
                (float(value) for value in self._model.coef_[0]),
                strict=True,
            )
        )

