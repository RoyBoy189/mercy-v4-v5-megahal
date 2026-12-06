"""Exact-anchor and learned option-pair equivalence."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .schema import Prompt, exact_signature, normalize_option, tokens


def _ngrams(value: str, low: int, high: int) -> set[str]:
    compact = f" {normalize_option(value)} "
    return {
        compact[index : index + size]
        for size in range(low, high + 1)
        for index in range(max(0, len(compact) - size + 1))
    }


def _jaccard(left: set[str], right: set[str]) -> float:
    return len(left & right) / len(left | right) if left or right else 1.0


def _counter_cosine(left: Counter[str], right: Counter[str]) -> float:
    if not left or not right:
        return 0.0
    dot = sum(value * right.get(key, 0) for key, value in left.items())
    l2 = math.sqrt(sum(value * value for value in left.values()))
    r2 = math.sqrt(sum(value * value for value in right.values()))
    return dot / (l2 * r2) if l2 and r2 else 0.0


class BootPoolContexts:
    """Train-split context bags for prompt option phrases."""

    def __init__(self, contexts: dict[str, Counter[str]] | None = None):
        self.contexts = contexts or {}

    @classmethod
    def build(cls, pool_dir: Path, phrases: Iterable[str]) -> BootPoolContexts:
        import json

        wanted = {normalize_option(value) for value in phrases if normalize_option(value)}
        contexts: dict[str, Counter[str]] = defaultdict(Counter)
        for name in ("pc.jsonl", "ed.jsonl"):
            path = pool_dir / name
            for line in path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                if row.get("split") != "train":
                    continue
                for turn in row["turns"]:
                    normalized = " ".join(tokens(turn["text"]))
                    turn_tokens = tokens(turn["text"])
                    for phrase in wanted:
                        if phrase and phrase in normalized:
                            contexts[phrase].update(turn_tokens)
        return cls(dict(contexts))

    def similarity(self, left: str, right: str) -> float:
        return _counter_cosine(
            self.contexts.get(normalize_option(left), Counter()),
            self.contexts.get(normalize_option(right), Counter()),
        )


@dataclass(frozen=True, slots=True)
class PairExample:
    pair_id: str
    family_id: str
    source: Prompt
    candidate: Prompt
    equivalent: bool
    alignment: str


@dataclass(frozen=True, slots=True)
class PairPrediction:
    pair_id: str
    probability: float
    equivalent: bool
    alignment: str


def exact_match(left: Prompt, right: Prompt) -> bool:
    if len(left.options) != 2 or len(right.options) != 2:
        return False
    return exact_signature(left.options) == exact_signature(right.options)


def _option_features(left: str, right: str, pool: BootPoolContexts) -> tuple[float, ...]:
    word = _jaccard(set(tokens(left)), set(tokens(right)))
    char = _jaccard(_ngrams(left, 3, 5), _ngrams(right, 3, 5))
    distributional = pool.similarity(left, right)
    length_ratio = min(len(tokens(left)), len(tokens(right))) / max(
        1, len(tokens(left)), len(tokens(right))
    )
    return word, char, distributional, length_ratio


def pair_features(left: Prompt, right: Prompt, pool: BootPoolContexts) -> np.ndarray:
    if len(left.options) != 2 or len(right.options) != 2:
        return np.zeros(15, dtype=float)
    matrix = [
        _option_features(left.options[i], right.options[j], pool)
        for i, j in ((0, 0), (1, 1), (0, 1), (1, 0))
    ]
    straight = tuple((matrix[0][k] + matrix[1][k]) / 2 for k in range(4))
    crossed = tuple((matrix[2][k] + matrix[3][k]) / 2 for k in range(4))
    straight_score = sum(straight[:3])
    crossed_score = sum(crossed[:3])
    context_left = left.text
    context_right = right.text
    for option in (*left.options, *right.options):
        context_left = context_left.lower().replace(option.lower(), " <option> ")
        context_right = context_right.lower().replace(option.lower(), " <option> ")
    context_word = _jaccard(set(tokens(context_left)), set(tokens(context_right)))
    context_char = _jaccard(_ngrams(context_left, 3, 5), _ngrams(context_right, 3, 5))
    return np.asarray(
        [
            *straight,
            *crossed,
            straight_score,
            crossed_score,
            abs(straight_score - crossed_score),
            context_word,
            context_char,
            float(left.mood == right.mood),
            float(exact_match(left, right)),
        ],
        dtype=float,
    )


class LearnedEquivalence:
    def __init__(self, pool: BootPoolContexts):
        self.pool = pool
        self.model = None
        self.threshold: float | None = None
        self.development_predictions: list[PairPrediction] = []

    @staticmethod
    def _new_model():
        from sklearn.linear_model import LogisticRegression

        return LogisticRegression(
            C=1.0,
            class_weight="balanced",
            max_iter=2000,
            random_state=20261002,
        )

    def fit(self, examples: list[PairExample]) -> LearnedEquivalence:
        from sklearn.model_selection import GroupKFold, cross_val_predict

        x = np.stack([pair_features(row.source, row.candidate, self.pool) for row in examples])
        y = np.asarray([int(row.equivalent) for row in examples])
        groups = np.asarray([row.family_id for row in examples])
        folds = GroupKFold(n_splits=5)
        probabilities = cross_val_predict(
            self._new_model(), x, y, groups=groups, cv=folds, method="predict_proba"
        )[:, 1]
        candidates = sorted({0.0, 1.0, *map(float, probabilities)})
        choices: list[tuple[float, float, float]] = []
        for threshold in candidates:
            predicted = probabilities >= threshold
            tp = int(np.sum(predicted & (y == 1)))
            fn = int(np.sum(~predicted & (y == 1)))
            fp = int(np.sum(predicted & (y == 0)))
            tn = int(np.sum(~predicted & (y == 0)))
            recall = tp / (tp + fn) if tp + fn else 0.0
            fpr = fp / (fp + tn) if fp + tn else 0.0
            if fpr <= 0.05:
                choices.append((recall, -fpr, threshold))
        if not choices:
            self.threshold = 1.0
        else:
            self.threshold = max(choices)[2]
        self.development_predictions = [
            self._prediction(row, float(probability))
            for row, probability in zip(examples, probabilities, strict=True)
        ]
        self.model = self._new_model().fit(x, y)
        return self

    def _alignment(self, source: Prompt, candidate: Prompt) -> str:
        features = pair_features(source, candidate, self.pool)
        return "straight" if features[8] >= features[9] else "crossed"

    def _prediction(self, row: PairExample, probability: float) -> PairPrediction:
        threshold = 1.0 if self.threshold is None else self.threshold
        return PairPrediction(
            row.pair_id,
            probability,
            probability >= threshold,
            self._alignment(row.source, row.candidate),
        )

    def predict(self, row: PairExample) -> PairPrediction:
        if self.model is None or self.threshold is None:
            raise RuntimeError("equivalence model has not been fitted")
        features = pair_features(row.source, row.candidate, self.pool).reshape(1, -1)
        probability = float(self.model.predict_proba(features)[0, 1])
        return self._prediction(row, probability)

