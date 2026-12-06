"""Experiment-local CTP model with frozen hard-foil scoring forms."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence

TOKEN_RE = re.compile(r"[a-z']+")
LOG2 = math.log(2.0)


def tokens(text: str) -> tuple[str, ...]:
    out: list[str] = []
    for token in TOKEN_RE.findall((text or "").lower()):
        if token.endswith("'s") and len(token) > 2:
            out.extend((token[:-2], "'s"))
        else:
            out.append(token)
    return tuple(out)


def last_sentence_tokens(text: str) -> tuple[str, ...]:
    boundary = max(text.rfind("."), text.rfind("!"), text.rfind("?"))
    if boundary < 0 or boundary == len(text) - 1:
        pieces = re.split(r"[.!?]", text)
        value = next((piece for piece in reversed(pieces) if piece.strip()), text)
    else:
        value = text[boundary + 1 :]
    result = tokens(value)
    return result or tokens(text)


class CTPModel:
    def __init__(self, concentration: float = 1.0, discount: float = 0.5):
        self.concentration = concentration
        self.discount = discount
        self.counts: dict[str, Counter[str]] = defaultdict(Counter)
        self.row_total: Counter[str] = Counter()
        self.row_types: Counter[str] = Counter()
        self.unigram: Counter[str] = Counter()
        self.unigram_total = 0
        self.vocabulary: set[str] = set()

    def fit(self, pairs: Iterable[tuple[str, str]]) -> CTPModel:
        for context, response in pairs:
            source = set(tokens(context))
            reply = Counter(tokens(response))
            for target, count in reply.items():
                self.unigram[target] += count
                self.unigram_total += count
            self.vocabulary.update(source)
            self.vocabulary.update(reply)
            for source_token in source:
                row = self.counts[source_token]
                for target, count in reply.items():
                    if row[target] == 0:
                        self.row_types[source_token] += 1
                    row[target] += count
                    self.row_total[source_token] += count
        self.unigram_types = len(self.unigram)
        self.uniform = 1.0 / (len(self.vocabulary) + 1)
        return self

    def p_unigram(self, token: str) -> float:
        count = self.unigram.get(token, 0)
        backoff = (
            self.concentration + self.discount * self.unigram_types
        ) / (self.unigram_total + self.concentration)
        return max(count - self.discount, 0) / (
            self.unigram_total + self.concentration
        ) + backoff * self.uniform

    def p_conditional(self, target: str, source: str) -> float:
        row = self.counts.get(source)
        if not row:
            return self.p_unigram(target)
        total = self.row_total[source]
        kinds = self.row_types[source]
        backoff = (self.concentration + self.discount * kinds) / (
            total + self.concentration
        )
        return max(row.get(target, 0) - self.discount, 0) / (
            total + self.concentration
        ) + backoff * self.p_unigram(target)

    def align(self, target: str, context: Sequence[str], alignment: str) -> float:
        source = tuple(dict.fromkeys(context))
        if not source:
            return self.p_unigram(target)
        probabilities = [self.p_conditional(target, token) for token in source]
        if alignment == "mean" or alignment == "last_sentence":
            return sum(probabilities) / len(probabilities)
        if alignment == "max":
            return max(probabilities)
        if alignment == "softmax":
            logs = [math.log(max(value, 1e-300)) for value in probabilities]
            maximum = max(logs)
            weights = [math.exp(value - maximum) for value in logs]
            return sum(weight * probability for weight, probability in zip(weights, probabilities, strict=True)) / sum(weights)
        raise ValueError(f"unknown alignment: {alignment}")

    def score_components(self, response: str, context: str) -> tuple[dict[str, float], float, int]:
        """Calculate all four alignment fits while sharing conditional lookups."""
        reply = tokens(response)
        alignments = ("mean", "max", "softmax", "last_sentence")
        if not reply:
            return ({alignment: float("-inf") for alignment in alignments}, float("-inf"), 0)
        full = tuple(dict.fromkeys(tokens(context)))
        last = tuple(dict.fromkeys(last_sentence_tokens(context)))
        totals = dict.fromkeys(alignments, 0.0)
        unigram_total = 0.0
        for target in reply:
            unigram_total += math.log(self.p_unigram(target), 2)
            full_probabilities = [self.p_conditional(target, source) for source in full]
            last_probabilities = (
                full_probabilities
                if last == full
                else [self.p_conditional(target, source) for source in last]
            )
            if not full_probabilities:
                full_probabilities = [self.p_unigram(target)]
            if not last_probabilities:
                last_probabilities = [self.p_unigram(target)]
            totals["mean"] += math.log(sum(full_probabilities) / len(full_probabilities), 2)
            totals["max"] += math.log(max(full_probabilities), 2)
            logs = [math.log(max(value, 1e-300)) for value in full_probabilities]
            maximum = max(logs)
            weights = [math.exp(value - maximum) for value in logs]
            softmax = sum(
                weight * probability
                for weight, probability in zip(weights, full_probabilities, strict=True)
            ) / sum(weights)
            totals["softmax"] += math.log(softmax, 2)
            totals["last_sentence"] += math.log(
                sum(last_probabilities) / len(last_probabilities), 2
            )
        count = len(reply)
        return (
            {alignment: value / count for alignment, value in totals.items()},
            unigram_total / count,
            count,
        )

    def contingency_series(
        self,
        response: str,
        context: str,
        references: Sequence[str],
        k_values: Sequence[int],
    ) -> dict[int, dict[str, float]]:
        direct, _unigram, _count = self.score_components(response, context)
        cumulative = dict.fromkeys(direct, 0.0)
        output: dict[int, dict[str, float]] = {}
        wanted = set(k_values)
        for index, reference in enumerate(references, 1):
            background, _background_unigram, _background_count = self.score_components(
                response, reference
            )
            for alignment, value in background.items():
                cumulative[alignment] += value
            if index in wanted:
                output[index] = {
                    alignment: direct[alignment] - cumulative[alignment] / index
                    for alignment in direct
                }
        if set(output) != wanted:
            raise ValueError("reference bank is shorter than a requested K")
        return output

    def score(
        self,
        response: str,
        context: str,
        *,
        alignment: str = "mean",
        alpha: float = 1.0,
        reduce: str = "mean",
    ) -> float:
        fits, unigram, count = self.score_components(response, context)
        if not count:
            return float("-inf")
        value = fits[alignment] - alpha * unigram
        return value * count if reduce == "sum" else value

    def contingency(
        self,
        response: str,
        context: str,
        references: Sequence[str],
        *,
        alignment: str,
    ) -> float:
        direct = self.score(response, context, alignment=alignment, alpha=1.0)
        background = sum(
            self.score(response, reference, alignment=alignment, alpha=1.0)
            for reference in references
        ) / len(references)
        return direct - background

