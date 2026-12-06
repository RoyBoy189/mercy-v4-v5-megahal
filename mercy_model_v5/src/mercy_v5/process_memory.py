"""No-facts process memory and bounded idle consolidation.

Only witnessed events may enter L0.  L1 records recurrence, unfinished
directions, move use and prepared *candidates*.  It contains no propositions,
truth values, entity attributes, or self-generated outcomes.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from .choice import Candidate, ConversationContext
from .events import Event
from .text import content_anchors, normalize, response_family

PROCESS_VERSION = "process-memory-v1"
PARTNER_KINDS = frozenset({"partner_turn", "heard", "next_partner_turn"})
MERCY_KINDS = frozenset({"mercy_turn", "said", "emission"})
STOP_CUES = (
    "stop repeating",
    "stop asking",
    "same question",
    "don't ask",
    "do not ask",
    "going in circles",
    "keep repeating",
)

#: Provenance route of an ENA source-bound quote event.  Such a turn is kept for
#: audit but is never an ordinary conversational response candidate.
ENA_ROUTE = "ena_source_quote"


class QuoteIntegrityError(ValueError):
    """Quote indicators fail verification; never reinterpreted as witnessed history."""


def _is_quote_event(event: Event) -> bool:
    """Detect ENA quote events by *indicators*, not only the route string.

    A quote whose route field was altered to an ordinary route still carries its
    receipt, candidate envelope, ``enaq:`` move identity, and family identity;
    any of these require quote treatment and verification.
    """
    provenance = getattr(event, "provenance", None)
    if isinstance(provenance, Mapping) and provenance.get("route") == ENA_ROUTE:
        return True
    payload = getattr(event, "payload", None)
    if not isinstance(payload, Mapping):
        return False
    if "quote_receipt" in payload or "quote_public_candidate" in payload:
        return True
    move = payload.get("move_identity")
    if isinstance(move, str) and move.startswith("enaq:"):
        return True
    return payload.get("family_identity") == "ena_quote:v1"


def event_text(event: Event) -> str:
    value = event.payload.get("text", "")
    return value if isinstance(value, str) else ""


def surface_move_identity(text: str) -> str:
    return "surface:" + hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()[:20]


@dataclass(frozen=True, slots=True)
class WorkItem:
    work_id: str
    kind: str
    source_event_id: str


@dataclass(frozen=True, slots=True)
class WorkReceipt:
    work_id: str | None
    kind: str | None
    source_event_id: str | None
    elapsed_ms: float
    pending: int
    changed: bool
    version: str = PROCESS_VERSION


@dataclass(slots=True)
class ThreadState:
    anchor: str
    session: str
    strength: float
    source_event_ids: tuple[str, ...]
    last_partner_index: int
    witnessed_windows: tuple[str, ...]


@dataclass(slots=True)
class MoveHistory:
    move_identity: str
    family_identity: str
    source_event_ids: list[str] = field(default_factory=list)
    mercy_indices: list[int] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class PreparedCandidate:
    candidate: Candidate
    prepared_from_event_ids: tuple[str, ...]
    origin: str = "prepared_not_evidence"


@dataclass(slots=True)
class ProcessState:
    version: str = PROCESS_VERSION
    observed_event_ids: list[str] = field(default_factory=list)
    threads: dict[tuple[str, str], ThreadState] = field(default_factory=dict)
    unfinished: dict[str, tuple[str, ...]] = field(default_factory=dict)
    moves: dict[str, MoveHistory] = field(default_factory=dict)
    retired_identities: set[str] = field(default_factory=set)
    prepared: dict[str, PreparedCandidate] = field(default_factory=dict)
    ena_quote_events: dict[str, Mapping[str, object]] = field(default_factory=dict)
    pending: deque[WorkItem] = field(default_factory=deque)
    partner_turns: dict[str, list[tuple[int, str, str]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    mercy_turns: dict[str, list[tuple[int, str, str, str]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    #: session -> explicit partner identity, recorded only from an event payload's
    #: ``partner`` field.  Never inferred from session names or text.
    session_partner: dict[str, str] = field(default_factory=dict)

    def partner_mercy_texts(self, partner: str, exclude_session: str = "") -> tuple[str, ...]:
        """Mercy's own lines said to ``partner`` in its other sessions."""
        if not partner:
            return ()
        return tuple(
            row[2]
            for session, owner in self.session_partner.items()
            if owner == partner and session != exclude_session
            for row in self.mercy_turns.get(session, ())
        )

    def active_threads(self, session: str) -> tuple[ThreadState, ...]:
        return tuple(
            sorted(
                (thread for (owner, _anchor), thread in self.threads.items() if owner == session),
                key=lambda item: (-item.strength, item.anchor),
            )
        )

    def fatigue(self, candidate: Candidate, session: str, window: int = 20) -> float:
        history = self.moves.get(candidate.move_identity)
        current_index = sum(len(turns) for turns in self.mercy_turns.values()) - 1
        cutoff = max(0, current_index - window + 1)
        family_uses = sum(
            1
            for move in self.moves.values()
            if move.family_identity == candidate.family_identity
            for index in move.mercy_indices
            if index >= cutoff
        )
        exact_uses = sum(index >= cutoff for index in history.mercy_indices) if history else 0
        return min(1.0, exact_uses / 2.0 + family_uses / 10.0)


class ProcessMemory:
    def __init__(self, state: ProcessState | None = None, quote_verifier: Callable[[Event], None] | None = None):
        self.state = state or ProcessState()
        self.quote_verifier = quote_verifier
        self._events: dict[str, Event] = {}
        self._lock = threading.RLock()

    def observe(self, event: Event) -> tuple[WorkItem, ...]:
        if not isinstance(event, Event):
            raise TypeError("ProcessMemory.observe accepts only Event instances")
        with self._lock:
            if event.event_id in self._events:
                raise ValueError(f"duplicate process-memory event: {event.event_id}")
            if event.kind not in PARTNER_KINDS | MERCY_KINDS:
                return ()
            if not event_text(event).strip():
                raise ValueError("conversation events require payload.text")
            self._events[event.event_id] = event
            self.state.observed_event_ids.append(event.event_id)
            work = WorkItem(
                work_id=f"work:{len(self.state.observed_event_ids):08d}:{event.event_id}",
                kind="partner_surface" if event.kind in PARTNER_KINDS else "mercy_surface",
                source_event_id=event.event_id,
            )
            self.state.pending.append(work)
            return (work,)

    def rebuild(self, events: Iterable[Event]) -> ProcessState:
        rebuilt = ProcessMemory(quote_verifier=self.quote_verifier)
        for event in events:
            if _is_quote_event(event):
                # Quote indicators must be verified before they are admitted to
                # reconstructed memory; a missing validity means the history is
                # not whole, never that its text becomes witnessed conversation.
                if rebuilt.quote_verifier is None:
                    raise QuoteIntegrityError(
                        f"quote event {event.event_id} requires verification but "
                        "no public-snapshot verifier is available; refusing to "
                        "treat it as ordinary history"
                    )
                try:
                    rebuilt.quote_verifier(event)
                except Exception as error:
                    if isinstance(error, QuoteIntegrityError):
                        raise
                    raise QuoteIntegrityError(
                        f"quote event {event.event_id} failed verification: {error}"
                    ) from error
            rebuilt.observe(event)
            while rebuilt.state.pending:
                rebuilt.process_one()
        self.state = rebuilt.state
        self._events = rebuilt._events
        return self.state

    def process_one(self) -> bool:
        with self._lock:
            if not self.state.pending:
                return False
            work = self.state.pending.popleft()
            event = self._events[work.source_event_id]
            if work.kind == "partner_surface":
                self._process_partner(event)
            else:
                self._process_mercy(event)
            return True

    def _record_partner(self, event: Event) -> None:
        partner = event.payload.get("partner") if isinstance(event.payload, Mapping) else None
        if isinstance(partner, str) and partner:
            self.state.session_partner.setdefault(event.session, partner)

    def _process_partner(self, event: Event) -> None:
        self._record_partner(event)
        session_turns = self.state.partner_turns[event.session]
        partner_index = len(session_turns)
        text = event_text(event)
        session_turns.append((event.turn, event.event_id, text))
        cutoff = max(0, partner_index - 19)
        recent = session_turns[cutoff:]
        anchors_by_event = [(index + cutoff, event_id, value, content_anchors(value)) for index, (_turn, event_id, value) in enumerate(recent)]
        occurrences: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
        for index, event_id, value, anchors in anchors_by_event:
            for anchor in anchors:
                occurrences[anchor].append((index, event_id, value))
        for anchor, seen in occurrences.items():
            if len(seen) < 2:
                self.state.threads.pop((event.session, anchor), None)
                continue
            strength = sum(math.exp(-math.log(2) * (partner_index - index) / 8.0) for index, _, _ in seen)
            self.state.threads[(event.session, anchor)] = ThreadState(
                anchor=anchor,
                session=event.session,
                strength=strength,
                source_event_ids=tuple(event_id for _, event_id, _ in seen),
                last_partner_index=seen[-1][0],
                witnessed_windows=tuple(value for _, _, value in seen[-4:]),
            )
        normalized = normalize(text)
        if any(cue in normalized for cue in STOP_CUES):
            mercy = self.state.mercy_turns.get(event.session, [])
            if mercy:
                self.state.retired_identities.add(mercy[-1][3])

    def _process_mercy(self, event: Event) -> None:
        self._record_partner(event)
        text = event_text(event)
        move_identity = event.payload.get("move_identity")
        if not isinstance(move_identity, str) or not move_identity:
            move_identity = surface_move_identity(text)
        family = event.payload.get("family_identity")
        if not isinstance(family, str) or not family:
            family = response_family(text)
        if _is_quote_event(event):
            receipt = event.payload.get("quote_receipt") if isinstance(event.payload, Mapping) else None
            self.state.ena_quote_events[event.event_id] = (
                dict(receipt) if isinstance(receipt, Mapping) else {}
            )
        session_turns = self.state.mercy_turns[event.session]
        mercy_index = sum(len(turns) for turns in self.state.mercy_turns.values())
        session_turns.append((event.turn, event.event_id, text, move_identity))
        history = self.state.moves.setdefault(move_identity, MoveHistory(move_identity, family))
        history.source_event_ids.append(event.event_id)
        history.mercy_indices.append(mercy_index)
        recent_uses = [index for index in history.mercy_indices if index >= mercy_index - 19]
        if len(recent_uses) >= 2:
            self.state.retired_identities.add(move_identity)
        partner = self.state.partner_turns.get(event.session, [])
        if partner:
            _turn, partner_event_id, partner_text = partner[-1]
            anchors = set(content_anchors(partner_text))
            touched = anchors & set(content_anchors(text))
            if ("?" in partner_text or anchors) and not touched:
                self.state.unfinished[partner_event_id] = tuple(sorted(anchors))
            else:
                self.state.unfinished.pop(partner_event_id, None)

    def prepare(self, prepared: PreparedCandidate) -> None:
        if prepared.candidate.source_kind == "self_history":
            raise ValueError("self-history reply replay has been removed")
        if prepared.origin != "prepared_not_evidence":
            raise ValueError("prepared candidates require the non-evidence origin tag")
        if not prepared.prepared_from_event_ids:
            raise ValueError("prepared candidates require witnessed source events")
        if any(
            event_id in self.state.ena_quote_events
            for event_id in prepared.prepared_from_event_ids
        ):
            raise ValueError("prepared candidates must not derive from an ENA quote event")
        with self._lock:
            self.state.prepared[prepared.candidate.candidate_id] = prepared

    def self_history(self, context: ConversationContext, limit: int = 10) -> list[Candidate]:
        """Retired compatibility API: recorded speech is never reply supply.

        Keep the events and their context for reconstruction and analysis.
        Older callers receive no replay candidates.
        """
        return []


class IdleWorker:
    def __init__(
        self,
        memory: ProcessMemory,
        prepare: Callable[[ProcessState, Event], Iterable[PreparedCandidate]] | None = None,
        checkpoint_path: str | Path | None = None,
        checkpoint_every_jobs: int = 50,
        checkpoint_every_seconds: float = 30.0,
    ):
        self.memory = memory
        self.prepare_callback = prepare
        self.checkpoint_path = Path(checkpoint_path) if checkpoint_path is not None else None
        self.checkpoint_every_jobs = checkpoint_every_jobs
        self.checkpoint_every_seconds = checkpoint_every_seconds
        self.jobs_since_checkpoint = 0
        self.last_checkpoint_at = time.monotonic()

    def tick(self, budget_ms: float = 100.0) -> WorkReceipt:
        if budget_ms <= 0:
            raise ValueError("budget_ms must be positive")
        started = time.perf_counter()
        work = self.memory.state.pending[0] if self.memory.state.pending else None
        changed = self.memory.process_one()
        if changed:
            self.jobs_since_checkpoint += 1
            if self.prepare_callback and work is not None:
                event = self.memory._events[work.source_event_id]
                for prepared in self.prepare_callback(self.memory.state, event):
                    self.memory.prepare(prepared)
            now = time.monotonic()
            if self.checkpoint_path is not None and (
                self.jobs_since_checkpoint >= self.checkpoint_every_jobs
                or now - self.last_checkpoint_at >= self.checkpoint_every_seconds
            ):
                self._checkpoint()
        elapsed = (time.perf_counter() - started) * 1000.0
        return WorkReceipt(
            work_id=work.work_id if work else None,
            kind=work.kind if work else None,
            source_event_id=work.source_event_id if work else None,
            elapsed_ms=elapsed,
            pending=len(self.memory.state.pending),
            changed=changed,
        )

    def _checkpoint(self) -> None:
        assert self.checkpoint_path is not None
        self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(state_receipt(self.memory.state), sort_keys=True, separators=(",", ":"))
        with self.checkpoint_path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        self.jobs_since_checkpoint = 0
        self.last_checkpoint_at = time.monotonic()


def state_receipt(state: ProcessState) -> Mapping[str, object]:
    return {
        "version": state.version,
        "observed_event_ids": tuple(state.observed_event_ids),
        "threads": tuple(
            (owner, anchor, round(thread.strength, 12), thread.source_event_ids)
            for (owner, anchor), thread in sorted(state.threads.items())
        ),
        "unfinished": tuple(sorted(state.unfinished.items())),
        "moves": tuple(
            (identity, move.family_identity, tuple(move.source_event_ids), tuple(move.mercy_indices))
            for identity, move in sorted(state.moves.items())
        ),
        "retired": tuple(sorted(state.retired_identities)),
        "prepared": tuple(sorted(state.prepared)),
        "ena_quote_events": tuple(sorted(state.ena_quote_events)),
        "session_partner": tuple(sorted(state.session_partner.items())),
        "pending": tuple((item.work_id, item.kind, item.source_event_id) for item in state.pending),
    }

