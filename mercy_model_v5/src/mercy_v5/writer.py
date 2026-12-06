"""Authorization boundary for the factual-current projection."""

from __future__ import annotations

import time
import uuid
from collections.abc import Mapping
from types import MappingProxyType

from .contracts import AuthorizationRoute, JsonValue, ProjectionProposal, WriteDecision
from .events import Event, EventLog

ALLOWED_ROUTES = frozenset(
    {
        AuthorizationRoute.PARTNER_ASSERTION,
        AuthorizationRoute.PARTNER_CORRECTION,
        AuthorizationRoute.INDEPENDENT_CORROBORATION,
        AuthorizationRoute.ROY_OPERATOR_POLICY,
    }
)


class ProjectionWriter:
    """Maintain an unlimited projection while retaining every write decision."""

    def __init__(self, event_log: EventLog):
        self.event_log = event_log
        self._projection: dict[str, JsonValue] = {}
        self._decisions: list[WriteDecision] = []

    @property
    def projection(self) -> Mapping[str, JsonValue]:
        return MappingProxyType(self._projection)

    @property
    def decisions(self) -> tuple[WriteDecision, ...]:
        return tuple(self._decisions)

    def decide(self, proposal: ProjectionProposal) -> WriteDecision:
        if not isinstance(proposal, ProjectionProposal):
            raise TypeError("ProjectionWriter.decide accepts only ProjectionProposal instances")
        source = self.event_log.get(proposal.source_event_id)
        route = self._route(proposal.route)
        accepted, reason = self._authorize(proposal, source, route)
        decision = WriteDecision(
            decision_id=f"write-{uuid.uuid4().hex}",
            proposal_id=proposal.proposal_id,
            accepted=accepted,
            reason=reason,
            source_event_id=proposal.source_event_id,
            authorizing_event_id=source.event_id if accepted and source is not None else None,
            key=proposal.key,
            value=proposal.value,
        )
        if accepted:
            self._projection[proposal.key] = proposal.value
        self._decisions.append(decision)
        self._append_receipt(decision, source)
        return decision

    write = decide

    @staticmethod
    def _route(value: AuthorizationRoute | str | None) -> AuthorizationRoute | None:
        if value is None:
            return None
        try:
            return value if isinstance(value, AuthorizationRoute) else AuthorizationRoute(value)
        except ValueError:
            return None

    @staticmethod
    def _authorize(
        proposal: ProjectionProposal, source: Event | None, route: AuthorizationRoute | None
    ) -> tuple[bool, str]:
        if source is None:
            return False, "source_event_missing"
        if proposal.origin_view is not None:
            return False, "view_to_view_write_forbidden"
        if route is AuthorizationRoute.SOCIAL_ACCEPTANCE:
            return False, "social_acceptance_is_not_factual_authority"
        if route is AuthorizationRoute.SURFACE_LABEL:
            return False, "surface_label_is_not_factual_authority"
        if route is AuthorizationRoute.VIEW_OUTPUT:
            return False, "view_to_view_write_forbidden"
        if route not in ALLOWED_ROUTES:
            return False, "authorization_route_not_allowed"
        if source.authorization != route.value:
            return False, "authorization_does_not_match_source_event"
        if (
            route
            in {
                AuthorizationRoute.PARTNER_ASSERTION,
                AuthorizationRoute.PARTNER_CORRECTION,
            }
            and source.actor != "partner"
        ):
            return False, "partner_authorization_requires_partner_event"
        if route is AuthorizationRoute.ROY_OPERATOR_POLICY and (
            source.actor != "operator" or source.provenance.get("author") != "Roy"
        ):
            return False, "operator_policy_requires_roy_authorship"
        return True, "authorized"

    def _append_receipt(self, decision: WriteDecision, source: Event | None) -> None:
        receipt = Event(
            event_id=decision.decision_id,
            kind="write_decision",
            session=source.session if source is not None else "writer",
            turn=source.turn if source is not None else 0,
            actor="system",
            observed_at=time.time(),
            payload={
                "proposal_id": decision.proposal_id,
                "accepted": decision.accepted,
                "reason": decision.reason,
                "source_event_id": decision.source_event_id,
                "authorizing_event_id": decision.authorizing_event_id,
                "key": decision.key,
                "value": decision.value,
            },
            provenance={"writer": "projection-writer-v1"},
        )
        self.event_log.append(receipt)
