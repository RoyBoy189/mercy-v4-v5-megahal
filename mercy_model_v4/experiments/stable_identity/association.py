"""Prompt construction and fail-closed association response compilation."""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass

from mercy_v4.perception import canonical_key

from .retrieval import oracle_candidates, retrieve_candidates
from .schema import Arm, AssociationAction, Mention, SlotDefinition, Trajectory

PROMPT_VERSION = "mercy-stable-identity-association-v1"
ARMS: tuple[Arm, ...] = ("free_label", "full_index", "retrieved_top8", "oracle_top8")


@dataclass(frozen=True)
class PromptPackage:
    prompt: str
    candidates_by_mention: dict[str, tuple[SlotDefinition, ...]]
    index_maps: dict[str, dict[int, str]]


def _seed(case_id: str, arm: Arm, mention_id: str, seed: int) -> int:
    digest = hashlib.sha256(f"{seed}|{case_id}|{arm}|{mention_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def _candidate_set(case: Trajectory, mention: Mention, arm: Arm) -> tuple[SlotDefinition, ...]:
    if arm in ("free_label", "full_index"):
        return case.catalog
    retrieved = retrieve_candidates(mention.masked_context, case.catalog)
    if arm == "retrieved_top8":
        return retrieved
    return oracle_candidates(retrieved, case.catalog, mention.gold_slot_id)


def build_prompt(case: Trajectory, arm: Arm, *, seed: int) -> PromptPackage:
    if arm not in ARMS:
        raise ValueError("unknown association arm")
    candidates_by_mention: dict[str, tuple[SlotDefinition, ...]] = {}
    index_maps: dict[str, dict[int, str]] = {}
    prompt_mentions = []
    for mention in case.mentions:
        candidates = list(_candidate_set(case, mention, arm))
        random.Random(_seed(case.case_id, arm, mention.mention_id, seed)).shuffle(candidates)
        frozen = tuple(candidates)
        candidates_by_mention[mention.mention_id] = frozen
        index_maps[mention.mention_id] = {
            index: slot.slot_id for index, slot in enumerate(frozen)
        }
        entry = mention.prompt_dict()
        if arm == "free_label":
            entry["known_slots"] = [
                {
                    "name": slot.display_name,
                    "description": slot.description,
                    "examples": list(slot.examples),
                }
                for slot in frozen
            ]
        else:
            entry["known_slots"] = [slot.prompt_dict(index) for index, slot in enumerate(frozen)]
        prompt_mentions.append(entry)
    if arm == "free_label":
        contract = (
            'Return {"decisions":[{"mention_id":"...","action":"known",'
            '"label":"exact known name"}]} or action new with a short label, or abstain.'
        )
    else:
        contract = (
            'Return {"decisions":[{"mention_id":"...","action":"known","index":0}]} '
            "or action new with a short label, or abstain."
        )
    payload = {
        "prompt_version": PROMPT_VERSION,
        "case_id": case.case_id,
        "arm": arm,
        "instruction": (
            "Associate each supplied grounded mention with the same real-world memory field. "
            "Do not judge whether the value is true. Use known only for the same field, new only "
            "when no listed field represents it, and abstain when the mention should not be stored."
        ),
        "response_contract": contract,
        "mentions": prompt_mentions,
    }
    return PromptPackage(
        json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")),
        candidates_by_mention,
        index_maps,
    )


def _failure(mention_id: str, reason: str) -> AssociationAction:
    return AssociationAction(mention_id, "malformed", error_type=reason)


def _new_id(case_id: str, arm: Arm, mention_id: str, label: str) -> str:
    digest = hashlib.sha256(f"{case_id}|{arm}|{mention_id}|{canonical_key(label)}".encode()).hexdigest()
    return f"mint:{digest[:16]}"


def parse_response(
    case: Trajectory,
    arm: Arm,
    raw_text: str,
    package: PromptPackage,
) -> tuple[AssociationAction, ...]:
    """Return exactly one typed action per mention; schema failures never raise."""
    mentions = {item.mention_id: item for item in case.mentions}
    try:
        data = json.loads(raw_text)
    except (json.JSONDecodeError, TypeError):
        return tuple(_failure(item.mention_id, "invalid_json") for item in case.mentions)
    if not isinstance(data, dict) or set(data) != {"decisions"} or not isinstance(
        data["decisions"], list
    ):
        return tuple(_failure(item.mention_id, "invalid_envelope") for item in case.mentions)
    decisions: dict[str, AssociationAction] = {}
    for item in data["decisions"]:
        if not isinstance(item, dict) or not isinstance(item.get("mention_id"), str):
            return tuple(_failure(mention.mention_id, "unalignable_decision") for mention in case.mentions)
        mention_id = item["mention_id"]
        if mention_id not in mentions or mention_id in decisions:
            return tuple(_failure(mention.mention_id, "unalignable_decision") for mention in case.mentions)
        action = item.get("action")
        if action == "abstain" and set(item) == {"mention_id", "action"}:
            decisions[mention_id] = AssociationAction(mention_id, "abstain")
            continue
        if action == "new" and set(item) == {"mention_id", "action", "label"}:
            label = item["label"]
            if not isinstance(label, str) or not 2 <= len(label.strip()) <= 64:
                decisions[mention_id] = _failure(mention_id, "invalid_new_label")
                continue
            normalized = canonical_key(label)
            if not normalized or any(
                canonical_key(slot.display_name) == normalized
                for slot in package.candidates_by_mention[mention_id]
            ):
                decisions[mention_id] = _failure(mention_id, "invalid_new_label")
                continue
            decisions[mention_id] = AssociationAction(
                mention_id,
                "new",
                _new_id(case.case_id, arm, mention_id, label),
                label.strip(),
            )
            continue
        if action == "known":
            candidates = package.candidates_by_mention[mention_id]
            if arm == "free_label" and set(item) == {"mention_id", "action", "label"}:
                label = item["label"]
                if not isinstance(label, str):
                    decisions[mention_id] = _failure(mention_id, "invalid_known_label")
                    continue
                matches = [
                    slot for slot in candidates if slot.display_name == label.strip()
                ]
                if len(matches) != 1:
                    decisions[mention_id] = _failure(mention_id, "unknown_or_ambiguous_label")
                    continue
                decisions[mention_id] = AssociationAction(mention_id, "known", matches[0].slot_id)
                continue
            if arm != "free_label" and set(item) == {"mention_id", "action", "index"}:
                index = item["index"]
                if isinstance(index, bool) or not isinstance(index, int):
                    decisions[mention_id] = _failure(mention_id, "invalid_known_index")
                    continue
                slot_id = package.index_maps[mention_id].get(index)
                decisions[mention_id] = (
                    AssociationAction(mention_id, "known", slot_id)
                    if slot_id is not None
                    else _failure(mention_id, "invalid_known_index")
                )
                continue
        decisions[mention_id] = _failure(mention_id, "invalid_decision_shape")
    return tuple(
        decisions.get(item.mention_id, _failure(item.mention_id, "missing_decision"))
        for item in case.mentions
    )
