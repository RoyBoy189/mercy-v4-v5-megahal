"""Strict append-only JSONL storage for level-zero Mercy events."""

from __future__ import annotations

import json
import math
import os
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .contracts import Actor, JsonValue

SCHEMA_VERSION = 1
_EVENT_FIELDS = {
    "schema_version",
    "event_id",
    "kind",
    "session",
    "turn",
    "actor",
    "observed_at",
    "payload",
    "provenance",
    "authorization",
}


def _json_round_trip(value: Any, field_name: str) -> Any:
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
        return json.loads(encoded)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be finite JSON data") from exc


@dataclass(frozen=True, slots=True)
class Event:
    event_id: str
    kind: str
    session: str
    turn: int
    actor: str | Actor
    observed_at: float
    payload: Mapping[str, JsonValue] = field(default_factory=dict)
    provenance: Mapping[str, JsonValue] = field(default_factory=dict)
    authorization: str | None = None
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f"unsupported event schema version: {self.schema_version}")
        if not self.event_id or not self.kind or not self.session:
            raise ValueError("event id, kind, and session are required")
        if isinstance(self.turn, bool) or not isinstance(self.turn, int) or self.turn < 0:
            raise ValueError("turn must be a non-negative integer")
        actor = self.actor.value if isinstance(self.actor, Actor) else self.actor
        if not isinstance(actor, str) or not actor:
            raise ValueError("actor is required")
        if isinstance(self.observed_at, bool) or not isinstance(self.observed_at, (int, float)):
            raise ValueError("observed_at must be a numeric timestamp")
        if not math.isfinite(float(self.observed_at)):
            raise ValueError("observed_at must be finite")
        payload = _json_round_trip(dict(self.payload), "payload")
        provenance = _json_round_trip(dict(self.provenance), "provenance")
        if not isinstance(payload, dict) or not isinstance(provenance, dict):
            raise ValueError("payload and provenance must be JSON objects")
        if self.authorization is not None and (
            not isinstance(self.authorization, str) or not self.authorization
        ):
            raise ValueError("authorization must be a non-empty string or null")
        object.__setattr__(self, "actor", actor)
        object.__setattr__(self, "observed_at", float(self.observed_at))
        object.__setattr__(self, "payload", MappingProxyType(payload))
        object.__setattr__(self, "provenance", MappingProxyType(provenance))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "event_id": self.event_id,
            "kind": self.kind,
            "session": self.session,
            "turn": self.turn,
            "actor": self.actor,
            "observed_at": self.observed_at,
            "payload": dict(self.payload),
            "provenance": dict(self.provenance),
            "authorization": self.authorization,
        }

    @classmethod
    def from_dict(cls, value: object) -> Event:
        if not isinstance(value, dict):
            raise ValueError("event must be a JSON object")
        missing = _EVENT_FIELDS - value.keys()
        extra = value.keys() - _EVENT_FIELDS
        if missing or extra:
            pieces = []
            if missing:
                pieces.append(f"missing fields: {', '.join(sorted(missing))}")
            if extra:
                pieces.append(f"unknown fields: {', '.join(sorted(extra))}")
            raise ValueError("; ".join(pieces))
        return cls(**value)


class EventLog:
    """An append-only event log with eager integrity and duplicate checks."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._event_ids: set[str] = set()
        self._events: dict[str, Event] = {}
        if self.path.exists():
            for event in self._read_file():
                if event.event_id in self._event_ids:
                    raise ValueError(
                        f"{self.path.name} contains duplicate event id {event.event_id!r}"
                    )
                self._event_ids.add(event.event_id)
                self._events[event.event_id] = event

    def _read_file(self) -> Iterator[Event]:
        with self.path.open("r", encoding="utf-8", newline="") as handle:
            for line_number, line in enumerate(handle, 1):
                if not line.strip():
                    raise ValueError(f"{self.path.name} line {line_number} is blank")
                try:
                    raw = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"{self.path.name} line {line_number} is malformed: {exc.msg}"
                    ) from exc
                try:
                    yield Event.from_dict(raw)
                except (TypeError, ValueError) as exc:
                    raise ValueError(
                        f"{self.path.name} line {line_number} has an invalid event: {exc}"
                    ) from exc

    def append(self, event: Event) -> Event:
        if not isinstance(event, Event):
            raise TypeError("EventLog.append accepts only Event instances")
        if event.event_id in self._event_ids:
            raise ValueError(f"duplicate event id: {event.event_id}")
        line = json.dumps(
            event.to_dict(),
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        self._event_ids.add(event.event_id)
        self._events[event.event_id] = event
        return event

    def contains_on_disk(self, event_id: str) -> bool | None:
        """Whether a complete event with that id is visible in the stored file.

        A fresh read of the disk - never the in-memory cache, which is updated
        only after a successful append.  Returns True when the record is
        visible, False when the file is cleanly readable and does not contain
        it, and None when the store cannot be interpreted (uncertain).
        """
        if not self.path.exists():
            return False
        try:
            for event in self.replay():
                if event.event_id == event_id:
                    return True
        except Exception:  # noqa: BLE001 - an unreadable/corrupt store is uncertain
            return None
        return False

    def replay(self) -> Iterator[Event]:
        if not self.path.exists():
            return
        seen: set[str] = set()
        for event in self._read_file():
            if event.event_id in seen:
                raise ValueError(f"{self.path.name} contains duplicate event id {event.event_id!r}")
            seen.add(event.event_id)
            yield event

    def get(self, event_id: str) -> Event | None:
        return self._events.get(event_id)

    def __iter__(self) -> Iterator[Event]:
        return self.replay()

    def __len__(self) -> int:
        return len(self._event_ids)
