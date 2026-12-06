"""Deterministic conformal association responder (conformal@0.1 / responder@0.1).

Two layers, per the frozen preregistration (CONFORMAL_ASSOCIATION_PREREG_V1):

- ADMISSION is deterministic: scorer@0.1 features per (mention, slot), a
  severity gate on the epistemic lower bound, and a 1:1-per-case collision
  rule. Nothing here samples, nothing here is a model.
- RESPONSE is seeded-bounded: the conformal prediction set over the catalog
  decides the rung (claim / hedged / unknown / new_record); seeded randomness
  only selects hedge templates and the presentation order of hedged members.
  Nothing outside the retrieved catalog is ever presented.

The responder never writes to a belief store and never calls a model.
"""
from __future__ import annotations

import hashlib
import math
import random
from collections import Counter
from typing import Optional

from mercy_v4.perception import canonical_key

from .retrieval import retrieve_candidates, tokens
from .schema import AssociationAction, Mention, SlotDefinition, Trajectory

SCORER = "scorer@0.1"
CONFORMAL = "conformal@0.1"
RESPONDER = "responder@0.1"

TAU_MERGE = 10.0 / 11.0          # merge severity (policy 10:1)
TAU_ROUTING = 2.0 / 3.0          # comparison-routing severity (2:1)
NOVELTY_FLOOR = 0.25             # novelty_floor@1: max raw score below this -> "new"
ALPHA = 0.10
PRESENT_CAP = 8

#: frozen phrasing choices for the hedged rung; index chosen by seeded RNG
HEDGE_TEMPLATES = (
    "I think it might be one of: {items}.",
    "It could be {items} — which one?",
    "I have a few candidates: {items}.",
)


def _rng_seed(run_seed: int, case_id: str, mention_id: str) -> int:
    digest = hashlib.sha256(f"{run_seed}|{case_id}|{mention_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def _slot_tokens(slot: SlotDefinition) -> tuple[str, ...]:
    return tokens(" ".join((slot.display_name, slot.description, *slot.examples)))


def _bm25(query_terms: Counter, doc: tuple[str, ...], df: Counter,
          n_docs: int, avg_len: float) -> float:
    """Identical weights/formula to retrieval.retrieve_candidates (parity is a
    frozen check); needed here because the retrieval module returns only the
    shortlist, not raw scores."""
    term_frequency = Counter(doc)
    score = 0.0
    for term, query_count in query_terms.items():
        frequency = term_frequency[term]
        if not frequency:
            continue
        inverse = math.log(1 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
        denom = frequency + 1.2 * (0.25 + 0.75 * len(doc) / max(1.0, avg_len))
        score += query_count * inverse * frequency * 2.2 / denom
    return score


def score_mention(mention: Mention, catalog: tuple[SlotDefinition, ...]
                  ) -> list[tuple[SlotDefinition, float, tuple[float, float, float]]]:
    """Deterministic per-slot raw scores + feature triples, ordered best-first."""
    context_tokens = tuple(t for t in tokens(mention.masked_context.replace("<VALUE>", " ")))
    literal_tokens = tokens(mention.literal_value)
    query_counts = Counter(context_tokens)
    docs = {slot.slot_id: _slot_tokens(slot) for slot in catalog}
    lengths = [len(d) for d in docs.values()]
    avg_len = sum(lengths) / max(1, len(lengths))
    df = Counter(t for d in docs.values() for t in set(d))
    raw = {slot.slot_id: _bm25(query_counts, docs[slot.slot_id], df, len(docs), avg_len)
           for slot in catalog}
    s_max = max(raw.values(), default=0.0)

    lit_set, ctx_set = set(literal_tokens), set(context_tokens)
    out = []
    for slot in catalog:
        f1 = (raw[slot.slot_id] / s_max) if s_max > 0 else 0.0
        name_tokens = set(tokens(slot.display_name))
        f2 = len(name_tokens & ctx_set) / max(1, len(name_tokens))
        union = lit_set | set(_slot_tokens(slot))
        f3 = (len(lit_set & set(_slot_tokens(slot))) / len(union)) if union else 0.0
        s = 0.5 * f1 + 0.3 * f2 + 0.2 * f3
        out.append((slot, round(s, 12), (round(f1, 12), round(f2, 12), round(f3, 12))))
    out.sort(key=lambda item: (-item[1], item[0].slot_id))
    return out


def parity_order(mention: Mention, catalog: tuple[SlotDefinition, ...]) -> bool:
    """The BM25 component (f1) of my scoring must order exactly as
    retrieval.retrieve_candidates does — drift detection on the shared
    formula, not on the mixed score (whose f2/f3 terms legitimately
    re-rank on ties)."""
    scored = score_mention(mention, catalog)
    mine = [s.slot_id for s, _, feats in sorted(
        scored, key=lambda item: (-item[2][0], item[0].slot_id))[:8]]
    theirs = [s.slot_id for s in retrieve_candidates(mention.masked_context, catalog)]
    return mine == theirs


def conformal_qhat(nonconformity: list[float], alpha: float = ALPHA) -> dict:
    """Finite-sample split-conformal threshold (Angelopoulos & Bates 2021)."""
    m = len(nonconformity)
    ordered = sorted(nonconformity)
    index = math.ceil((m + 1) * (1 - alpha))          # 1-based rank
    qhat = ordered[min(m - 1, index - 1)] if m else 1.0
    return {"qhat": qhat, "m": m, "index": index, "alpha": alpha}


def respond(mention: Mention, slot_scores: list, catalog_ids: set, p_lower,
            qhat: float, tau: float, run_seed: int, case_id: str) -> dict:
    """One mention: admission action + response record. Pure function of inputs."""
    accepted = [(slot, s, pl) for slot, s, _feats in slot_scores
                if (pl := p_lower(s)) >= tau]
    conformal_set = [slot for slot, s, _feats in slot_scores
                     if (1.0 - p_lower(s)) <= qhat]
    conformal_ids = [s.slot_id for s in conformal_set]
    max_raw = slot_scores[0][1] if slot_scores else 0.0

    new_label = None
    minted_id = None
    if len(accepted) == 1:
        kind, slot_id = "known", accepted[0][0].slot_id
        rung, rung_reason = "claim", "singleton_accepted"
    elif len(accepted) > 1:
        kind, slot_id = "abstain", None
        rung = "hedged" if conformal_set else "unknown"
        rung_reason = "mention_collision"
    elif max_raw < NOVELTY_FLOOR:
        kind = "new"
        label = canonical_key(mention.literal_value) or mention.literal_value.strip()
        minted_id = f"new:{label or 'unknown'}"
        slot_id = minted_id
        new_label = label
        rung, rung_reason = "new_record", "novelty_floor"
    else:
        kind, slot_id = "abstain", None
        rung = "hedged" if conformal_set else "unknown"
        rung_reason = "no_accepted_below_floor" if not conformal_set else "uncertain"

    presented = conformal_ids[:PRESENT_CAP]
    overflow = max(0, len(conformal_ids) - len(presented))
    rng = random.Random(_rng_seed(run_seed, case_id, mention.mention_id))
    presented_order = list(presented)
    rng.shuffle(presented_order)
    template_index = rng.randrange(len(HEDGE_TEMPLATES))
    return {
        "mention_id": mention.mention_id,
        "expected_action": mention.expected_action,
        "gold_slot_id": mention.gold_slot_id,
        "action_kind": kind,
        "action_slot_id": slot_id,
        "new_label": new_label,
        "accepted_ids": [s.slot_id for s, _, _ in accepted],
        "conformal_set_ids": conformal_ids,
        "presented_order": presented_order,
        "presentation_overflow": overflow,
        "hedge_template_index": template_index,
        "rung": rung,
        "rung_reason": rung_reason,
        "seed": run_seed,
        "top_raw_score": max_raw,
        "versions": {"scorer": SCORER, "conformal": CONFORMAL, "responder": RESPONDER},
        "in_catalog": all(i in catalog_ids for i in presented_order),
    }


def apply_case_collisions(cases_actions: dict[str, list[dict]]) -> None:
    """Per-case post-pass: if two mentions accepted the same slot, both fall to
    abstain (identity allocation is 1:1 per case; merges are forbidden)."""
    for actions in cases_actions.values():
        by_slot: dict[str, list[dict]] = {}
        for rec in actions:
            if rec["action_kind"] == "known":
                by_slot.setdefault(rec["action_slot_id"], []).append(rec)
        for slot_id, recs in by_slot.items():
            if len(recs) > 1:
                for rec in recs:
                    rec["action_kind"] = "abstain"
                    rec["action_slot_id"] = None
                    if rec["rung"] == "claim":
                        rec["rung"] = "hedged" if rec["conformal_set_ids"] else "unknown"
                        rec["rung_reason"] = "case_collision"


def to_action(rec: dict) -> AssociationAction:
    return AssociationAction(
        mention_id=rec["mention_id"],
        kind=rec["action_kind"],
        slot_id=rec["action_slot_id"],
        new_label=rec["new_label"],
    )


__all__ = [
    "SCORER", "CONFORMAL", "RESPONDER", "TAU_MERGE", "TAU_ROUTING",
    "NOVELTY_FLOOR", "ALPHA", "PRESENT_CAP", "HEDGE_TEMPLATES",
    "score_mention", "parity_order", "conformal_qhat", "respond",
    "apply_case_collisions", "to_action",
]
