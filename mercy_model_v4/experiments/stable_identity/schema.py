"""Typed, serializable boundaries for the stable-identity association study."""

from __future__ import annotations

import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

_REPO = Path(__file__).resolve().parents[2]
_SRC = str(_REPO / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from mercy_v4.perception import canonical_key  # noqa: E402

Arm = Literal["free_label", "full_index", "retrieved_top8", "oracle_top8"]
ActionKind = Literal["known", "new", "abstain", "malformed", "error"]
Category = Literal[
    "paraphrased_repetition",
    "confusable_sibling",
    "new_nil",
    "identity_switch",
    "multi_fact_distractor",
]
SchemaStyle = Literal["canonical", "sgdx_v5"]


@dataclass(frozen=True, order=True)
class SlotDefinition:
    slot_id: str
    display_name: str
    description: str
    examples: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.slot_id or not self.display_name or not self.description:
            raise ValueError("slot definitions require identity, name, and description")
        if not canonical_key(self.display_name):
            raise ValueError("slot display name must canonicalize")
        if any(not item for item in self.examples):
            raise ValueError("slot examples must be non-empty")

    def prompt_dict(self, index: int) -> dict:
        return {
            "index": index,
            "name": self.display_name,
            "description": self.description,
            "examples": list(self.examples),
        }


@dataclass(frozen=True, order=True)
class Mention:
    mention_id: str
    order: int
    source_text: str
    literal_value: str
    masked_context: str
    gold_slot_id: str | None
    expected_action: Literal["known", "new", "abstain"]

    def __post_init__(self) -> None:
        if not self.mention_id or isinstance(self.order, bool) or self.order < 0:
            raise ValueError("mention identity and order are required")
        if self.literal_value and self.literal_value not in self.source_text:
            raise ValueError("mention value must be a literal source span")
        if self.expected_action == "known" and not self.gold_slot_id:
            raise ValueError("known mentions require a gold slot")
        if self.expected_action == "new" and not self.gold_slot_id:
            raise ValueError("new mentions require a latent gold slot")
        if self.expected_action == "abstain" and (self.literal_value or self.gold_slot_id):
            raise ValueError("abstentions cannot carry a value or slot")

    def prompt_dict(self) -> dict:
        return {
            "mention_id": self.mention_id,
            "order": self.order,
            "literal_value": self.literal_value,
            "masked_context": self.masked_context,
        }


@dataclass(frozen=True)
class Trajectory:
    case_id: str
    source: Literal["mercy_v6_development", "sgd_development"]
    category: Category
    catalog_size: Literal[8, 64]
    schema_style: SchemaStyle
    catalog: tuple[SlotDefinition, ...]
    mentions: tuple[Mention, ...]
    source_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.case_id or len(self.catalog) != self.catalog_size:
            raise ValueError("trajectory catalog size mismatch")
        if len({item.slot_id for item in self.catalog}) != len(self.catalog):
            raise ValueError("trajectory slot ids must be unique")
        if len({item.mention_id for item in self.mentions}) != len(self.mentions):
            raise ValueError("trajectory mention ids must be unique")
        if tuple(sorted(self.mentions, key=lambda item: item.order)) != self.mentions:
            raise ValueError("trajectory mentions must be chronological")
        catalog_ids = {item.slot_id for item in self.catalog}
        if any(
            item.expected_action == "known" and item.gold_slot_id not in catalog_ids
            for item in self.mentions
        ):
            raise ValueError("known gold slot missing from catalog")
        if any(
            item.expected_action == "new" and item.gold_slot_id in catalog_ids
            for item in self.mentions
        ):
            raise ValueError("new gold slot must be absent from catalog")

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True, order=True)
class AssociationAction:
    mention_id: str
    kind: ActionKind
    slot_id: str | None = None
    new_label: str | None = None
    error_type: str | None = None

    def __post_init__(self) -> None:
        if not self.mention_id:
            raise ValueError("association action needs a mention id")
        if self.kind == "known" and (not self.slot_id or self.new_label or self.error_type):
            raise ValueError("known action requires only a slot id")
        if self.kind == "new" and (not self.slot_id or not self.new_label or self.error_type):
            raise ValueError("new action requires assigned id and label")
        if self.kind == "abstain" and (self.slot_id or self.new_label or self.error_type):
            raise ValueError("abstain action carries no payload")
        if self.kind in ("malformed", "error") and (
            self.slot_id or self.new_label or not self.error_type
        ):
            raise ValueError("failure action requires only an error type")

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ArmOutcome:
    case_id: str
    arm: Arm
    actions: tuple[AssociationAction, ...]
    requested_model: str
    observed_model: str
    completion_reason: str | None
    prompt_tokens: int | None
    latency_ms: int | None
    raw_response_sha256: str

    def to_dict(self) -> dict:
        return asdict(self)


def slot_from_dict(data: dict) -> SlotDefinition:
    if set(data) != {"slot_id", "display_name", "description", "examples"}:
        raise ValueError("unexpected slot fields")
    return SlotDefinition(
        str(data["slot_id"]),
        str(data["display_name"]),
        str(data["description"]),
        tuple(str(item) for item in data["examples"]),
    )


def mention_from_dict(data: dict) -> Mention:
    expected = {
        "mention_id",
        "order",
        "source_text",
        "literal_value",
        "masked_context",
        "gold_slot_id",
        "expected_action",
    }
    if set(data) != expected:
        raise ValueError("unexpected mention fields")
    return Mention(
        str(data["mention_id"]),
        data["order"],
        str(data["source_text"]),
        str(data["literal_value"]),
        str(data["masked_context"]),
        None if data["gold_slot_id"] is None else str(data["gold_slot_id"]),
        data["expected_action"],
    )


def trajectory_from_dict(data: dict) -> Trajectory:
    expected = {
        "case_id",
        "source",
        "category",
        "catalog_size",
        "schema_style",
        "catalog",
        "mentions",
        "source_ids",
    }
    if set(data) != expected:
        raise ValueError("unexpected trajectory fields")
    return Trajectory(
        str(data["case_id"]),
        data["source"],
        data["category"],
        data["catalog_size"],
        data["schema_style"],
        tuple(slot_from_dict(item) for item in data["catalog"]),
        tuple(mention_from_dict(item) for item in data["mentions"]),
        tuple(str(item) for item in data["source_ids"]),
    )
