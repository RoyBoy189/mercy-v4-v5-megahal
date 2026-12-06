"""Prompt schemas and deterministic surface normalization."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MOODS = ("preference", "being", "doing", "having")
RELATIONS = ("source", "exact", "equivalent", "unrelated", "ineligible")
EXCLUSIONS = ("none", "past_event", "third_party", "operational_capability")
TOKEN_RE = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)?", re.IGNORECASE)


def tokens(text: str) -> tuple[str, ...]:
    return tuple(match.group(0).lower() for match in TOKEN_RE.finditer(text))


def normalize_option(text: str) -> str:
    return " ".join(tokens(text))


def exact_signature(options: tuple[str, str]) -> str:
    normalized = sorted(normalize_option(item) for item in options)
    return " || ".join(normalized)


def stable_id(*parts: str, prefix: str = "id") -> str:
    raw = "\x1f".join(parts).encode("utf-8")
    return f"{prefix}:{hashlib.sha256(raw).hexdigest()[:20]}"


@dataclass(frozen=True, slots=True)
class Prompt:
    prompt_id: str
    family_id: str
    author: str
    text: str
    eligible: bool
    mood: str
    options: tuple[str, str] | tuple[()]
    relation: str
    alignment: str
    exclusion_reason: str

    @classmethod
    def from_dict(
        cls, family_id: str, author: str, name: str, raw: dict[str, Any]
    ) -> Prompt:
        options = tuple(raw["options"])
        if bool(raw["eligible"]) != (len(options) == 2):
            raise ValueError(f"{family_id}/{name}: eligible prompts require exactly two options")
        if raw["mood"] not in (*MOODS, "none"):
            raise ValueError(f"{family_id}/{name}: invalid mood")
        if raw["relation"] not in RELATIONS or raw["exclusion_reason"] not in EXCLUSIONS:
            raise ValueError(f"{family_id}/{name}: invalid relation or exclusion")
        if raw["alignment"] not in {"straight", "crossed", "none"}:
            raise ValueError(f"{family_id}/{name}: invalid alignment")
        return cls(
            prompt_id=f"{family_id}:{name}",
            family_id=family_id,
            author=author,
            text=str(raw["text"]),
            eligible=bool(raw["eligible"]),
            mood=str(raw["mood"]),
            options=options,  # type: ignore[arg-type]
            relation=str(raw["relation"]),
            alignment=str(raw["alignment"]),
            exclusion_reason=str(raw["exclusion_reason"]),
        )


@dataclass(frozen=True, slots=True)
class PromptFamily:
    family_id: str
    author: str
    mood: str
    prompts: tuple[Prompt, ...]

    def by_relation(self, relation: str) -> Prompt:
        matches = [item for item in self.prompts if item.relation == relation]
        if len(matches) != 1:
            raise ValueError(f"{self.family_id}: expected one {relation} prompt")
        return matches[0]


def load_families(paths: list[Path]) -> list[PromptFamily]:
    families: list[PromptFamily] = []
    seen: set[str] = set()
    for path in paths:
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                raise ValueError(f"{path.name}:{line_number}: blank lines are forbidden")
            raw = json.loads(line)
            family_id = str(raw["family_id"])
            author = str(raw["author"])
            mood = str(raw["mood"])
            if family_id in seen or mood not in MOODS:
                raise ValueError(f"{path.name}:{line_number}: duplicate family or invalid mood")
            seen.add(family_id)
            prompts = tuple(
                Prompt.from_dict(family_id, author, name, raw[name])
                for name in ("adoption", "exact", "equivalent", "unrelated", "ineligible")
            )
            if prompts[0].relation != "source" or any(
                prompt.mood != mood for prompt in prompts[:4]
            ):
                raise ValueError(f"{family_id}: mood/source mismatch")
            if prompts[4].eligible or prompts[4].mood != "none":
                raise ValueError(f"{family_id}: ineligible control is not ineligible")
            families.append(PromptFamily(family_id, author, mood, prompts))
    return families


def split_families(
    families: list[PromptFamily],
) -> tuple[list[PromptFamily], list[PromptFamily]]:
    """Return balanced development and confirmation halves by author and mood."""
    strata: dict[tuple[str, str], list[PromptFamily]] = {}
    for family in families:
        strata.setdefault((family.author, family.mood), []).append(family)
    development: list[PromptFamily] = []
    confirmation: list[PromptFamily] = []
    for key, rows in sorted(strata.items()):
        ordered = sorted(
            rows,
            key=lambda row: hashlib.sha256(row.family_id.encode("utf-8")).hexdigest(),
        )
        if len(ordered) != 10:
            raise ValueError(f"stratum {key} must contain exactly ten families")
        development.extend(ordered[:5])
        confirmation.extend(ordered[5:])
    return sorted(development, key=lambda row: row.family_id), sorted(
        confirmation, key=lambda row: row.family_id
    )

