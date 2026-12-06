"""Unvalidated portability diagnostic for witnessed response candidates.

This module is deliberately experiment-local.  Its score cannot enter the
runtime chooser until the frozen ceiling labels satisfy the preregistered AUROC
gate.
"""

from __future__ import annotations

from collections.abc import Sequence

from experiments.ctp_hard_foil.model import CTPModel, tokens
from mercy_v5.text import CLOSED_CLASS


def split_source(source_context: str, current_history: Sequence[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    source = tuple(dict.fromkeys(tokens(source_context)))
    current = {token for text in current_history[-3:] for token in tokens(text)}
    shared = tuple(token for token in source if token in current)
    unshared = tuple(token for token in source if token not in current)
    return shared, unshared


def portability(
    model: CTPModel,
    response: str,
    source_context: str,
    current_history: Sequence[str],
) -> tuple[float, int]:
    shared, unshared = split_source(source_context, current_history)
    values = []
    for target in tokens(response):
        if target in CLOSED_CLASS:
            continue
        unigram = model.p_unigram(target)
        shared_mass = model.align(target, shared, "mean") if shared else unigram
        unshared_mass = model.align(target, unshared, "mean") if unshared else unigram
        if shared_mass == unigram and unshared_mass == unigram:
            continue
        values.append(shared_mass / (shared_mass + unshared_mass))
    return (sum(values) / len(values), len(values)) if values else (0.5, 0)


def plain_overlap(response: str, current_history: Sequence[str]) -> float:
    reply = [token for token in tokens(response) if token not in CLOSED_CLASS]
    if not reply:
        return 0.0
    current = {token for text in current_history[-3:] for token in tokens(text)}
    return sum(token in current for token in reply) / len(reply)


def auroc(labels: Sequence[bool], scores: Sequence[float]) -> float:
    if len(labels) != len(scores) or not labels:
        raise ValueError("labels and scores require equal non-zero length")
    positives = [score for label, score in zip(labels, scores, strict=True) if label]
    negatives = [score for label, score in zip(labels, scores, strict=True) if not label]
    if not positives or not negatives:
        raise ValueError("AUROC requires both classes")
    wins = sum(
        1.0 if positive > negative else 0.5 if positive == negative else 0.0
        for positive in positives
        for negative in negatives
    )
    return wins / (len(positives) * len(negatives))
