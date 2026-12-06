"""Dependency-free deterministic candidate retrieval for identity association."""

from __future__ import annotations

import math
import re
from collections import Counter

from .schema import SlotDefinition

TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> tuple[str, ...]:
    return tuple(TOKEN_RE.findall(text.casefold()))


def _document(slot: SlotDefinition) -> tuple[str, ...]:
    return tokens(" ".join((slot.display_name, slot.description, *slot.examples)))


def retrieve_candidates(
    query: str,
    catalog: tuple[SlotDefinition, ...],
    *,
    limit: int = 8,
) -> tuple[SlotDefinition, ...]:
    """Rank slots with a small BM25-style scorer and stable-ID tie breaks."""
    if limit <= 0:
        raise ValueError("retrieval limit must be positive")
    if not catalog:
        return ()
    documents = {slot.slot_id: _document(slot) for slot in catalog}
    lengths = [len(item) for item in documents.values()]
    average_length = sum(lengths) / max(1, len(lengths))
    query_terms = Counter(tokens(query))
    document_frequency = Counter(
        term for document in documents.values() for term in set(document)
    )
    scored: list[tuple[float, str, SlotDefinition]] = []
    for slot in catalog:
        document = documents[slot.slot_id]
        term_frequency = Counter(document)
        score = 0.0
        for term, query_count in query_terms.items():
            frequency = term_frequency[term]
            if not frequency:
                continue
            inverse_frequency = math.log(
                1 + (len(catalog) - document_frequency[term] + 0.5)
                / (document_frequency[term] + 0.5)
            )
            denominator = frequency + 1.2 * (
                0.25 + 0.75 * len(document) / max(1.0, average_length)
            )
            score += query_count * inverse_frequency * frequency * 2.2 / denominator
        scored.append((-score, slot.slot_id, slot))
    return tuple(item[2] for item in sorted(scored)[: min(limit, len(scored))])


def oracle_candidates(
    retrieved: tuple[SlotDefinition, ...],
    catalog: tuple[SlotDefinition, ...],
    gold_slot_id: str | None,
    *,
    limit: int = 8,
) -> tuple[SlotDefinition, ...]:
    """Inject a known gold candidate only in the explicitly diagnostic oracle arm."""
    if gold_slot_id is None or any(item.slot_id == gold_slot_id for item in retrieved):
        return retrieved
    gold = next((item for item in catalog if item.slot_id == gold_slot_id), None)
    if gold is None:
        return retrieved
    retained = list(retrieved[: max(0, limit - 1)])
    retained.append(gold)
    return tuple(sorted(retained, key=lambda item: item.slot_id))


def retrieval_recall_at_8(trajectories: tuple, shortlists: dict[str, dict[str, tuple]]) -> float:
    hits = total = 0
    for case in trajectories:
        for mention in case.mentions:
            if mention.expected_action != "known":
                continue
            total += 1
            candidates = shortlists[case.case_id][mention.mention_id]
            hits += int(any(item.slot_id == mention.gold_slot_id for item in candidates))
    return hits / max(1, total)
