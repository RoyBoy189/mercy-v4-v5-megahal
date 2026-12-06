"""L0-backed compatibility adapter for the v4 heard-turn record."""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterator
from pathlib import Path

from .events import Event, EventLog

TURN_KIND = "heard_turn"
RETENTION_KIND = "retention_cutoff"


class TurnRecord:
    def __init__(self, directory: str | Path):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "events.jsonl"
        self.log = EventLog(self.path)

    def add(
        self,
        text: str,
        *,
        session: str,
        turn: int,
        speaker: str,
        prev_mercy: str = "",
        source: str = "live",
        t: float | None = None,
    ) -> dict:
        observed_at = time.time() if t is None else float(t)
        event = Event(
            event_id=f"turn-{uuid.uuid4().hex}",
            kind=TURN_KIND,
            session=session,
            turn=turn,
            actor=speaker,
            observed_at=observed_at,
            payload={"text": text, "prev_mercy": prev_mercy, "source": source},
            provenance={"adapter": "turn-record-v1"},
        )
        self.log.append(event)
        return self._entry(event)

    @staticmethod
    def _entry(event: Event) -> dict:
        return {
            "t": event.observed_at,
            "session": event.session,
            "turn": event.turn,
            "speaker": event.actor,
            "text": event.payload["text"],
            "prev_mercy": event.payload["prev_mercy"],
            "source": event.payload["source"],
        }

    def _events_and_cutoff(self) -> tuple[list[Event], float | None]:
        events = list(self.log.replay())
        cutoffs = [
            float(event.payload["cutoff"]) for event in events if event.kind == RETENTION_KIND
        ]
        return events, max(cutoffs, default=None)

    def replay(self, since: float | None = None, speaker: str | None = None) -> Iterator[dict]:
        events, retention_cutoff = self._events_and_cutoff()
        effective_since = (
            max(value for value in (since, retention_cutoff) if value is not None)
            if since is not None or retention_cutoff is not None
            else None
        )
        for event in events:
            if event.kind != TURN_KIND:
                continue
            if effective_since is not None and event.observed_at < effective_since:
                continue
            if speaker is not None and event.actor != speaker:
                continue
            yield self._entry(event)

    def sessions(self) -> list[str]:
        seen: list[str] = []
        for entry in self.replay():
            if entry["session"] not in seen:
                seen.append(entry["session"])
        return seen

    def prune(self, max_age_days: float, now: float | None = None) -> int:
        """Append a logical age cutoff; never rewrite historical turn bytes."""
        if max_age_days < 0:
            raise ValueError("max_age_days cannot be negative")
        current_time = time.time() if now is None else float(now)
        cutoff = current_time - max_age_days * 86400
        removed = sum(1 for entry in self.replay() if entry["t"] < cutoff)
        self.log.append(
            Event(
                event_id=f"retention-{uuid.uuid4().hex}",
                kind=RETENTION_KIND,
                session="retention",
                turn=0,
                actor="system",
                observed_at=current_time,
                payload={"cutoff": cutoff, "max_age_days": max_age_days},
                provenance={"adapter": "turn-record-v1"},
            )
        )
        return removed


HeardRecord = TurnRecord
