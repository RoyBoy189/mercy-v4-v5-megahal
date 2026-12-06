"""Explicit ENA quotation session: select one frozen candidate, render its exact
source sentence, persist one verifiable quote event, and deliver it.

This is an opt-in route.  It never infers ENA mode from conversation text, it
never merges ENA candidates with witnessed candidates, and it never appends an
ordinary Mercy reply for a failed rendering.  Technical failures raise an
operational error that states whether an event was already committed.
"""

from __future__ import annotations

import copy
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from .events import Event, EventLog
from .process_memory import ProcessMemory, QuoteIntegrityError

ROUTE = "ena_source_quote"
# Training mode was removed on 2026-10-25: on real data the host's training
# feedback is gold, and Roy ruled "don't use gold at all, figure out an
# alternative."  See the note at step 6 below.
MODES = ("evaluation",)


def next_automatic_turn(state: Any, session: str) -> int:
    """Derive the next automatic ENA turn from admitted history.

    Automatic allocation follows the highest turn already recorded for the
    session by any actor: ordinary conversation and ENA quotes share one
    numbering space.  This never collides with a previously used turn and
    never moves backward, including after an explicit caller-supplied turn
    (explicit 2, explicit 10 -> automatic 3, 11).  Explicit turns remain
    caller-owned and are used unchanged.
    """
    highest = 0
    for row in state.mercy_turns.get(session, ()):
        highest = max(highest, row[0])
    for row in state.partner_turns.get(session, ()):
        highest = max(highest, row[0])
    return highest + 1


class ENASessionError(RuntimeError):
    """An operational failure of the quotation route.

    ``event_committed`` distinguishes a failure before the durable append from
    a failure after it, so a committed-but-undelivered quote is never replayed
    as a second emission.  It is ``None`` — and ``durability`` is
    ``"uncertain"`` — when the write outcome could not be determined; an
    uncertain write state is never forced into a Boolean.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        event_committed: bool | None = False,
        durability: str = "known",
        attempted_event_id: str | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.event_committed = event_committed
        self.durability = durability
        self.attempted_event_id = attempted_event_id


def make_quote_verifier(renderer: Any, snapshot: Any) -> Callable[[Event], None]:
    """A full-event quote verifier bound to one renderer and public snapshot.

    This checks not only the payload but its binding to the *enclosing* event:
    the event envelope (kind/actor/route), the event id against the receipt's
    emission event id, and the provenance sources against the candidate-derived
    provenance strings.  It is an integrity check of stored data, not proof of
    an authentic external source.
    """

    def verify_quote_event(event: Event) -> None:
        provenance = event.provenance if isinstance(event.provenance, Mapping) else {}
        payload = event.payload
        if (
            event.kind != "mercy_turn"
            or event.actor != "mercy"
            or provenance.get("route") != ROUTE
        ):
            raise QuoteIntegrityError(
                f"event {event.event_id} carries quote indicators but does not keep "
                f"the {ROUTE} event envelope"
            )
        if not isinstance(payload, Mapping) or not isinstance(
            payload.get("quote_receipt"), Mapping
        ):
            raise QuoteIntegrityError(
                f"quote event {event.event_id} carries no verifiable receipt"
            )
        try:
            binding = renderer.bind(
                payload["episode_id"], payload["quote_public_candidate"], snapshot
            )
            renderer.verify_quote_payload(payload, snapshot)
        except Exception as refusal:
            raise QuoteIntegrityError(
                f"quote event {event.event_id} failed payload verification: {refusal}"
            ) from refusal
        receipt = payload["quote_receipt"]
        if receipt.get("emission_event_id") != event.event_id:
            raise QuoteIntegrityError(
                f"quote event {event.event_id} does not bind its receipt to the "
                "enclosing event id"
            )
        sources = provenance.get("sources")
        if not isinstance(sources, (list, tuple)) or list(sources) != list(binding.provenance):
            raise QuoteIntegrityError(
                f"quote event {event.event_id} provenance does not match the "
                "candidate-derived provenance"
            )

    return verify_quote_event


@dataclass(frozen=True, slots=True)
class ENAQuoteReply:
    text: str
    receipt: Mapping[str, Any]
    event_id: str
    episode_id: str
    candidate_id: str
    selection_handle: str
    delivery: str
    feedback_status: str


class ENASession:
    """Coordinate one bound ENA episode against an authorized host."""

    def __init__(
        self,
        *,
        event_log: EventLog,
        memory: ProcessMemory,
        claim_world: Any,
        snapshot: Any,
        renderer: Any,
        lock: threading.RLock | None = None,
    ):
        self.event_log = event_log
        self.memory = memory
        self.claim_world = claim_world
        self.snapshot = snapshot
        self.renderer = renderer
        self._lock = lock or threading.RLock()
        self._stopped: str | None = None

    # ------------------------------------------------------------------ utils
    def _next_turn(self, session: str) -> int:
        # Same contract as the runtime-level allocation: derive from the
        # admitted history under the lock, not from a per-session counter that
        # would restart at 1 for a newly constructed coordinator.
        return next_automatic_turn(self.memory.state, session)

    def _stopped_error(self) -> ENASessionError:
        return ENASessionError(
            f"this session stopped after an uncertain write; reconcile the "
            f"event log before reuse ({self._stopped})",
            code="SESSION_STOPPED",
            durability="uncertain",
        )

    @staticmethod
    def _public_episode(episode: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(episode, Mapping):
            raise ENASessionError("an ENA episode is required", code="INPUT_INVALID")
        missing = {"episode_id", "question", "candidates"} - set(episode)
        if missing:
            raise ENASessionError(
                f"episode is missing {sorted(missing)}", code="INPUT_INVALID"
            )
        owned = copy.deepcopy(dict(episode))
        if not isinstance(owned["candidates"], list) or not owned["candidates"]:
            raise ENASessionError("an episode needs a candidate list", code="INPUT_INVALID")
        return owned

    # ----------------------------------------------------------------- public
    def respond_ena(
        self,
        *,
        episode: Mapping[str, Any],
        mode: str,
        selector: Callable[[Mapping[str, Any]], str],
        session: str = "ena",
        turn: int | None = None,
    ) -> ENAQuoteReply:
        if mode not in MODES:
            raise ENASessionError(f"unknown session mode {mode!r}", code="INPUT_INVALID")
        if not callable(selector):
            raise ENASessionError("a selector is required", code="INPUT_INVALID")
        # Fast failure outside the lock; the authoritative recheck runs inside
        # it, so a caller queued behind one that fails cannot proceed.
        if self._stopped:
            raise self._stopped_error()
        with self._lock:
            if self._stopped:
                raise self._stopped_error()
            return self._respond_ena(
                episode=episode, mode=mode, selector=selector, session=session, turn=turn
            )

    def _respond_ena(
        self,
        *,
        episode: Mapping[str, Any],
        mode: str,
        selector: Callable[[Mapping[str, Any]], str],
        session: str,
        turn: int | None,
    ) -> ENAQuoteReply:
        owned = self._public_episode(episode)
        episode_id = owned["episode_id"]
        question = owned["question"]

        # 1. Preflight every binding against an immutable copy, before the host opens.
        bindings = []
        for candidate in owned["candidates"]:
            try:
                bindings.append(self.renderer.bind(episode_id, candidate, self.snapshot))
            except Exception as refusal:  # noqa: BLE001 - the renderer owns the codes
                code = getattr(refusal, "code", None)
                raise ENASessionError(
                    f"candidate preflight failed: {refusal}",
                    code=getattr(code, "value", None) or "INPUT_INVALID",
                ) from refusal
        retired = set(self.memory.state.retired_identities)
        for binding in bindings:
            if binding.move_identity in retired:
                raise ENASessionError(
                    "a bound ENA action is retired; the episode cannot be served",
                    code="RETIRED_ACTION",
                )

        # 2. Open the authorized episode once and require an exact match.
        opened = self.claim_world.reset(episode_id, mode)
        if not isinstance(opened, Mapping):
            raise ENASessionError("the host returned no episode", code="SELECTION_MISMATCH")
        if copy.deepcopy(dict(opened)) != owned:
            raise ENASessionError(
                "the host episode does not match the bound public episode",
                code="SELECTION_MISMATCH",
            )
        action_set = {binding.candidate_id: binding for binding in bindings}

        # 3. The selector sees only the public observation and the action set.
        observation = {
            "episode_id": episode_id,
            "question": question,
            "candidates": [copy.deepcopy(candidate) for candidate in owned["candidates"]],
        }
        chosen = selector(observation)
        if not isinstance(chosen, str) or chosen not in action_set:
            raise ENASessionError(
                "the selector returned no bound candidate id", code="SELECTION_MISMATCH"
            )
        binding = action_set[chosen]

        # 4. Commit the selection exactly once and render the verified quotation.
        selection = self.claim_world.select(chosen)
        if not isinstance(selection, Mapping):
            raise ENASessionError("the host returned no selection", code="SELECTION_MISMATCH")
        handle = selection.get("selection_handle")
        selected = selection.get("selected")
        if not isinstance(handle, str) or not handle or not isinstance(selected, Mapping):
            raise ENASessionError("the host selection is incomplete", code="SELECTION_MISMATCH")
        if copy.deepcopy(dict(selected)) != copy.deepcopy(dict(binding.candidate)):
            raise ENASessionError(
                "the host selected a different candidate envelope",
                code="SELECTION_MISMATCH",
            )
        emission_event_id = "ena:" + uuid.uuid4().hex
        result = self.renderer.commit(
            binding,
            self.renderer.SelectionBinding(
                episode_id=episode_id,
                selected_candidate=selected,
                selection_handle=handle,
                emission_event_id=emission_event_id,
            ),
            self.snapshot,
        )
        if result.refusal_code is not None or result.text is None or result.receipt is None:
            raise ENASessionError(
                f"the committed rendering was refused: {result.refusal_code}",
                code=result.refusal_code or "NON_RAW_TEXT",
            )
        if result.receipt.get("emission_event_id") != emission_event_id:
            raise ENASessionError(
                "the rendered receipt does not bind to the reserved event id",
                code="SELECTION_MISMATCH",
            )
        payload = {
            "text": result.text,
            "move_identity": binding.move_identity,
            "family_identity": binding.family_identity,
            "candidate_id": binding.candidate_id,
            "episode_id": episode_id,
            "quote_receipt": dict(result.receipt),
            "quote_public_candidate": copy.deepcopy(dict(binding.candidate)),
        }
        try:
            self.renderer.verify_quote_payload(payload, self.snapshot)
        except Exception as refusal:  # noqa: BLE001 - the renderer owns the codes
            code = getattr(refusal, "code", None)
            raise ENASessionError(
                f"the final verification failed: {refusal}",
                code=getattr(code, "value", None) or "NON_RAW_TEXT",
            ) from refusal

        # 5. Commit the event durably, then update memory.
        event = Event(
            event_id=emission_event_id,
            kind="mercy_turn",
            session=session,
            turn=self._next_turn(session) if turn is None else turn,
            actor="mercy",
            observed_at=time.time(),
            payload=payload,
            provenance={"route": ROUTE, "sources": list(binding.provenance)},
        )
        try:
            self.event_log.append(event)
        except Exception as error:  # noqa: BLE001 - storage failures are operational
            # The cache in EventLog is updated only after a successful write, so
            # it cannot reveal whether the line reached the file.  Read the disk
            # fresh: a visible complete record is committed but its durability
            # after an fsync failure is still not retroactively proven; a clean
            # "absent" reading means the event was not committed.
            disk = getattr(self.event_log, "contains_on_disk", lambda _id: None)(
                emission_event_id
            )
            if disk:
                committed, durability = True, "uncertain"
            elif disk is None:
                committed, durability = None, "uncertain"
            else:
                committed, durability = False, "known"
            failure = ENASessionError(
                f"the quote event could not be committed ({durability}, "
                f"event_committed={committed}): {error}",
                code="APPEND_FAILED",
                event_committed=committed,
                durability=durability,
                attempted_event_id=emission_event_id,
            )
            if durability == "uncertain":
                self._stopped = failure.args[0]
            raise failure from error
        try:
            self.memory.observe(event)
            # Update memory fully: with the pending surface work drained, the
            # quote's recoverable origin association (ena_quote_events) exists
            # before the reply is returned, not only after a later replay.
            while self.memory.process_one():
                pass
        except Exception as error:  # noqa: BLE001 - memory failures are operational
            raise ENASessionError(
                f"the quote event was committed but memory rejected it: {error}",
                code="MEMORY_REJECTED",
                event_committed=True,
            ) from error

        # 6. No feedback is requested.  Training feedback was removed on
        # 2026-10-25: on real data the host's reward is gold, and Roy ruled
        # "don't use gold at all, figure out an alternative."  A future reward
        # must be one Roy has approved, and it must be saved with the quote
        # event (a reward returned only to the caller is lost on a crash).
        feedback_status = "not_requested"

        # 7. Delivery happens only after the steps above succeeded.
        return ENAQuoteReply(
            text=result.text,
            receipt=dict(result.receipt),
            event_id=emission_event_id,
            episode_id=episode_id,
            candidate_id=binding.candidate_id,
            selection_handle=handle,
            # ``return`` states only that the verified text came back to the
            # caller; it is not a claim that a display consumer rendered it.
            delivery="returned_to_caller",
            feedback_status=feedback_status,
        )

    # ---------------------------------------------------------------- helpers
    def verify_event(self, event: Event) -> None:
        """Re-verify a persisted quote event against the pinned snapshot.

        Binding to the enclosing event is part of the check: the event id, the
        event envelope, and the exact provenance sources are verified, not only
        the payload.
        """
        verifier = make_quote_verifier(self.renderer, self.snapshot)
        verifier(event)  # raises QuoteIntegrityError on any binding failure
