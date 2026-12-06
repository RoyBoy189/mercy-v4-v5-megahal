from __future__ import annotations

import pytest

from mercy_v5 import (
    Actor,
    AuthorizationRoute,
    Event,
    EventLog,
    ProjectionProposal,
    ProjectionWriter,
)


def source(event_id, route, *, actor=Actor.PARTNER, author=None):
    provenance = {"source": "test"}
    if author:
        provenance["author"] = author
    return Event(
        event_id=event_id,
        kind="evidence",
        session="s",
        turn=0,
        actor=actor,
        observed_at=1,
        payload={"text": "evidence"},
        provenance=provenance,
        authorization=route.value,
    )


@pytest.mark.parametrize(
    ("route", "actor", "author"),
    [
        (AuthorizationRoute.PARTNER_ASSERTION, Actor.PARTNER, None),
        (AuthorizationRoute.PARTNER_CORRECTION, Actor.PARTNER, None),
        (AuthorizationRoute.INDEPENDENT_CORROBORATION, Actor.SYSTEM, None),
        (AuthorizationRoute.ROY_OPERATOR_POLICY, Actor.OPERATOR, "Roy"),
    ],
)
def test_only_four_routes_authorize_writes(tmp_path, route, actor, author):
    log = EventLog(tmp_path / f"{route.value}.jsonl")
    log.append(source("source", route, actor=actor, author=author))
    writer = ProjectionWriter(log)
    decision = writer.write(ProjectionProposal("p1", "city", "Leeds", "source", route))
    assert decision.accepted
    assert decision.authorizing_event_id == "source"
    assert writer.projection == {"city": "Leeds"}
    receipt = log.get(decision.decision_id)
    assert receipt is not None
    assert receipt.kind == "write_decision"
    assert receipt.payload["source_event_id"] == "source"


@pytest.mark.parametrize(
    ("route", "reason"),
    [
        (AuthorizationRoute.SOCIAL_ACCEPTANCE, "social_acceptance"),
        (AuthorizationRoute.SURFACE_LABEL, "surface_label"),
        (AuthorizationRoute.VIEW_OUTPUT, "view_to_view"),
        (AuthorizationRoute.UNAUTHORIZED, "not_allowed"),
        (None, "not_allowed"),
    ],
)
def test_forbidden_routes_are_receipted_without_mutation(tmp_path, route, reason):
    log = EventLog(tmp_path / "events.jsonl")
    auth = route.value if route else None
    log.append(Event("source", "evidence", "s", 0, "system", 1, {}, {}, auth))
    writer = ProjectionWriter(log)
    decision = writer.write(ProjectionProposal("p", "city", "Leeds", "source", route))
    assert not decision.accepted
    assert reason in decision.reason
    assert not writer.projection
    assert log.get(decision.decision_id).payload["accepted"] is False


def test_missing_mismatched_and_view_sources_are_rejected(tmp_path):
    log = EventLog(tmp_path / "events.jsonl")
    log.append(source("source", AuthorizationRoute.PARTNER_ASSERTION))
    writer = ProjectionWriter(log)
    missing = writer.write(
        ProjectionProposal("p1", "city", "Leeds", "absent", AuthorizationRoute.PARTNER_ASSERTION)
    )
    mismatch = writer.write(
        ProjectionProposal("p2", "city", "Leeds", "source", AuthorizationRoute.PARTNER_CORRECTION)
    )
    view = writer.write(
        ProjectionProposal(
            "p3",
            "city",
            "Leeds",
            "source",
            AuthorizationRoute.PARTNER_ASSERTION,
            origin_view="factual-current-v1",
        )
    )
    assert [missing.reason, mismatch.reason, view.reason] == [
        "source_event_missing",
        "authorization_does_not_match_source_event",
        "view_to_view_write_forbidden",
    ]
    assert not writer.projection


def test_projection_has_no_capacity_eviction(tmp_path, monkeypatch):
    monkeypatch.setattr("mercy_v5.events.os.fsync", lambda _: None)
    log = EventLog(tmp_path / "events.jsonl")
    writer = ProjectionWriter(log)
    for index in range(1_001):
        event_id = f"source-{index}"
        log.append(source(event_id, AuthorizationRoute.PARTNER_ASSERTION))
        assert writer.write(
            ProjectionProposal(
                f"p-{index}",
                f"key-{index}",
                index,
                event_id,
                AuthorizationRoute.PARTNER_ASSERTION,
            )
        ).accepted
    assert len(writer.projection) == 1_001
