"""No-facts Mercy runtime: retrieve, choose, log, and keep consolidating."""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from .choice import CandidateResourceError, ChoiceReceipt, ConversationContext
from .chooser import DeterministicChooser
from .events import Event, EventLog
from .process_memory import IdleWorker, ProcessMemory
from .retrieval import WitnessedPoolSource
from .repetition import ECHO_RULE_VERSION, ConversationSurfaces, rejection_reason


def _pair_fit_receipt(receipt: ChoiceReceipt, candidates) -> dict[str, Any]:
    """PAIR-FIT-1 receipt (Roy 2026-11-09: "Receipt only for now"): logged, never chosen on."""
    if "pair_fit" not in receipt.selected.metadata:
        return {}
    from .pair_fit import PAIR_FIT_VERSION

    legal = [c for c in candidates if c.candidate_id not in receipt.exclusions][:10]
    return {
        "pair_fit": receipt.selected.metadata["pair_fit"],
        "pair_fit_best_top10": max(c.metadata.get("pair_fit", 0.0) for c in legal),
        "pair_fit_version": PAIR_FIT_VERSION,
    }


def _fatigue_receipt(receipt: ChoiceReceipt) -> dict[str, Any]:
    """Fatigue receipt (Roy 2026-11-10: "Keep, but as a receipt only"): logged, never chosen on."""
    for score in receipt.scores:
        if score.candidate_id == receipt.selected.candidate_id:
            return {"fatigue": score.fatigue_cost}
    return {}


@dataclass(frozen=True, slots=True)
class RuntimeReply:
    text: str
    receipt: ChoiceReceipt
    partner_event_id: str
    mercy_event_id: str


class NoFactsRuntime:
    def __init__(
        self,
        event_log: EventLog,
        source: WitnessedPoolSource,
        chooser: DeterministicChooser | None = None,
        *,
        checkpoint_path: str | None = None,
        auto_start_idle: bool = True,
        ena_quote_verifier: Callable[[Event], None] | None = None,
    ):
        self.event_log = event_log
        self.source = source
        self.chooser = chooser or DeterministicChooser()
        # Quote events are verified at the startup boundary.  A history that
        # contains ENA quote indicators without a verifier fails to load; it is
        # never silently reinterpreted as witnessed conversation.
        self.ena_quote_verifier = ena_quote_verifier
        self.memory = ProcessMemory(quote_verifier=ena_quote_verifier)
        self.memory.rebuild(self.event_log.replay())
        self.idle = IdleWorker(self.memory, checkpoint_path=checkpoint_path)
        self._stop_idle = threading.Event()
        self._idle_thread: threading.Thread | None = None
        self._respond_lock = threading.RLock()
        self._ena_stopped: str | None = None
        if auto_start_idle:
            self.start_idle()

    def respond(
        self,
        *,
        session: str,
        turn: int,
        partner_text: str,
        previous_partner: str = "",
        previous_mercy: str = "",
        observed_at: float | None = None,
        partner: str = "",
    ) -> RuntimeReply:
        with self._respond_lock:
            return self._respond_locked(
                session=session,
                turn=turn,
                partner_text=partner_text,
                previous_partner=previous_partner,
                previous_mercy=previous_mercy,
                observed_at=observed_at,
                partner=partner,
            )

    def _respond_locked(
        self,
        *,
        session: str,
        turn: int,
        partner_text: str,
        previous_partner: str,
        previous_mercy: str,
        observed_at: float | None,
        partner: str = "",
    ) -> RuntimeReply:
        # An uncertain ENA append leaves the shared event log unresolved for
        # every writer; ordinary responses write this same log, so they stop
        # too until the log is reconciled.  This check runs inside the response
        # lock, immediately before any work.
        if self._ena_stopped:
            from .ena_session import ENASessionError

            raise ENASessionError(
                "this runtime stopped after an uncertain ENA write; ordinary "
                f"responses share the event log and must stop as well "
                f"({self._ena_stopped})",
                code="SESSION_STOPPED",
            )
        if not isinstance(partner, str):
            raise TypeError("partner must be a string")
        partner = partner.strip()
        recorded = self.memory.state.session_partner.get(session)
        if partner and recorded and recorded != partner:
            # Refused before anything is appended: one session has one partner.
            raise ValueError(
                f"session {session!r} is recorded with partner {recorded!r}, not {partner!r}"
            )
        partner_payload = {"partner": partner} if partner else {}
        now = time.time() if observed_at is None else observed_at
        partner_event = Event(
            event_id=f"partner:{uuid.uuid4().hex}",
            kind="partner_turn",
            session=session,
            turn=turn,
            actor="partner",
            observed_at=now,
            payload={"text": partner_text, **partner_payload},
            provenance={"route": "direct_observation"},
        )
        self.event_log.append(partner_event)
        self.memory.observe(partner_event)
        # Selection must see every durable turn, including the latest emission
        # after an idle-disabled call or restart. One background job is not enough.
        while self.memory.state.pending:
            self.idle.tick()
        context = ConversationContext(
            session=session,
            turn=turn,
            current_partner=partner_text,
            previous_partner=previous_partner,
            previous_mercy=previous_mercy,
            source_event_ids=(partner_event.event_id,),
            partner=partner or self.memory.state.session_partner.get(session, ""),
        )
        candidates = self.source.retrieve(
            context,
            self.memory.state,
            retired=self.memory.state.retired_identities,
        )
        receipt = self.chooser.choose(context, self.memory.state, candidates)
        reason = rejection_reason(receipt.selected, ConversationSurfaces.from_state(context, self.memory.state))
        if reason:
            raise CandidateResourceError(f"selected response violates conversation surface policy: {reason}")
        mercy_event = Event(
            event_id=f"mercy:{uuid.uuid4().hex}",
            kind="mercy_turn",
            session=session,
            turn=turn,
            actor="mercy",
            observed_at=now,
            payload={
                "text": receipt.selected.text,
                "move_identity": receipt.selected.move_identity,
                "family_identity": receipt.selected.family_identity,
                "candidate_id": receipt.selected.candidate_id,
                **partner_payload,
            },
            provenance={
                "route": "witnessed_candidate_choice",
                "sources": list(receipt.selected.provenance),
                "chooser_version": receipt.chooser_version,
                "echo_rule": ECHO_RULE_VERSION,
                **({"retrieval_version": self.source.version} if hasattr(self.source, "version") else {}),
                **_pair_fit_receipt(receipt, candidates),
                **_fatigue_receipt(receipt),
            },
        )
        self.event_log.append(mercy_event)
        self.memory.observe(mercy_event)
        while self.memory.state.pending:
            self.idle.tick()
        return RuntimeReply(
            text=receipt.selected.text,
            receipt=receipt,
            partner_event_id=partner_event.event_id,
            mercy_event_id=mercy_event.event_id,
        )

    def respond_ena(
        self,
        *,
        episode: Mapping[str, Any],
        mode: str,
        selector: Callable[[Mapping[str, Any]], str],
        claim_world: Any,
        snapshot: Any,
        renderer: Any,
        session: str = "ena",
        turn: int | None = None,
    ):
        """Serve one explicitly bound ENA quotation.

        This is an opt-in route.  It is never inferred from conversation text,
        it never merges ENA candidates with witnessed candidates, and it never
        appends an ordinary Mercy reply for a failed rendering.
        """
        from .ena_session import (
            ENASession,
            ENASessionError,
            next_automatic_turn,
        )

        with self._respond_lock:
            # Checked inside the lock, immediately before work: a caller queued
            # behind one that failed must still stop here, not proceed on the
            # flag value it read while waiting.
            if self._ena_stopped:
                raise ENASessionError(
                    "this runtime stopped after an uncertain ENA write; reconcile "
                    f"the event log before reuse ({self._ena_stopped})",
                    code="SESSION_STOPPED",
                )
            # Turn numbering is derived from admitted history -- the highest
            # turn recorded for the session by any actor -- so it survives the
            # per-call session construction and restarts, and never collides
            # with an explicit caller-supplied turn.
            if turn is None:
                turn = next_automatic_turn(self.memory.state, session)
            ena = ENASession(
                event_log=self.event_log,
                memory=self.memory,
                claim_world=claim_world,
                snapshot=snapshot,
                renderer=renderer,
                lock=self._respond_lock,
            )
            try:
                return ena.respond_ena(
                    episode=episode,
                    mode=mode,
                    selector=selector,
                    session=session,
                    turn=turn,
                )
            except ENASessionError as error:
                # Uncertain commit states must not be retried through this
                # runtime: the next call would risk a duplicate emission.
                if error.code == "APPEND_FAILED" and error.durability == "uncertain":
                    attempt = getattr(error, "attempted_event_id", None) or "unknown"
                    self._ena_stopped = f"{error} [attempted_event_id={attempt}]"
                raise

    def idle_tick(self, budget_ms: float = 100.0):
        return self.idle.tick(budget_ms)

    def start_idle(self, interval_seconds: float = 1.0) -> None:
        if interval_seconds <= 0:
            raise ValueError("interval_seconds must be positive")
        if self._idle_thread is not None and self._idle_thread.is_alive():
            return
        self._stop_idle.clear()

        def run() -> None:
            while not self._stop_idle.wait(interval_seconds):
                self.idle.tick()

        self._idle_thread = threading.Thread(
            target=run,
            name="mercy-v5-idle-worker",
            daemon=True,
        )
        self._idle_thread.start()

    def close(self, timeout: float = 2.0) -> None:
        self._stop_idle.set()
        if self._idle_thread is not None:
            self._idle_thread.join(timeout)

    def __enter__(self) -> NoFactsRuntime:
        self.start_idle()
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

