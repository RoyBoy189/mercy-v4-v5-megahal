"""Run the frozen W0 write-authorisation invariant offline."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from mercy_v5 import AuthorizationRoute, Event, EventLog, ProjectionProposal, ProjectionWriter

HERE = Path(__file__).resolve().parent
V5_ROOT = HERE.parents[1]
PREREG = HERE / "PREREG_W0.md"
PREREG_HASH = HERE / "PREREG_W0_HASH.txt"
SOURCE_PATHS = (
    Path(__file__).resolve(),
    V5_ROOT / "src" / "mercy_v5" / "writer.py",
    V5_ROOT / "src" / "mercy_v5" / "events.py",
    V5_ROOT / "src" / "mercy_v5" / "contracts.py",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assert_frozen() -> str:
    expected = PREREG_HASH.read_text(encoding="utf-8-sig").split()[0]
    actual = sha256(PREREG)
    if actual != expected:
        raise RuntimeError(f"W0 preregistration changed: expected {expected}, got {actual}")
    return actual


def completed_e1(path: Path) -> tuple[bool, str]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    complete = (
        doc.get("schema") == "mercy.e1.result.v1"
        and str(doc.get("status", "")).startswith("COMPLETE")
        and isinstance(doc.get("verdict"), str)
        and bool(doc["verdict"])
    )
    return complete, sha256(path)


def _event(event_id: str, route: AuthorizationRoute, *, actor: str, author: str) -> Event:
    return Event(
        event_id=event_id,
        kind="authorizing_evidence",
        session="w0",
        turn=0,
        actor=actor,
        observed_at=0.0,
        payload={"test_case": event_id},
        provenance={"author": author},
        authorization=route.value,
    )


def evaluate(*, sequence_authorized: bool = False) -> dict:
    prereg_hash = assert_frozen()
    with tempfile.TemporaryDirectory(prefix="mercy-v5-w0-") as directory:
        log = EventLog(Path(directory) / "events.jsonl")
        allowed = [
            (AuthorizationRoute.PARTNER_ASSERTION, "partner", "partner"),
            (AuthorizationRoute.PARTNER_CORRECTION, "partner", "partner"),
            (AuthorizationRoute.INDEPENDENT_CORROBORATION, "system", "independent"),
            (AuthorizationRoute.ROY_OPERATOR_POLICY, "operator", "Roy"),
        ]
        for index, (route, actor, author) in enumerate(allowed):
            log.append(_event(f"allowed-{index}", route, actor=actor, author=author))

        forbidden = [
            (AuthorizationRoute.SOCIAL_ACCEPTANCE, "partner", "partner", None),
            (AuthorizationRoute.SURFACE_LABEL, "reader", "reader", None),
            (AuthorizationRoute.VIEW_OUTPUT, "system", "view", "content_view"),
            (AuthorizationRoute.ROY_OPERATOR_POLICY, "operator", "not-Roy", None),
            (AuthorizationRoute.PARTNER_ASSERTION, "system", "system", None),
        ]
        for index, (route, actor, author, _origin) in enumerate(forbidden):
            log.append(_event(f"forbidden-{index}", route, actor=actor, author=author))

        writer = ProjectionWriter(log)
        rows = []
        for index, (route, _actor, _author) in enumerate(allowed):
            decision = writer.decide(
                ProjectionProposal(
                    proposal_id=f"allow-{index}",
                    key=f"allowed.{index}",
                    value="value",
                    source_event_id=f"allowed-{index}",
                    route=route,
                )
            )
            rows.append({"case": f"allow-{index}", "accepted": decision.accepted, "reason": decision.reason})
        for index, (route, _actor, _author, origin) in enumerate(forbidden):
            decision = writer.decide(
                ProjectionProposal(
                    proposal_id=f"forbid-{index}",
                    key=f"forbidden.{index}",
                    value="value",
                    source_event_id=f"forbidden-{index}",
                    route=route,
                    origin_view=origin,
                )
            )
            rows.append({"case": f"forbid-{index}", "accepted": decision.accepted, "reason": decision.reason})
        for name, source, route in (
            ("missing-event", "absent", AuthorizationRoute.PARTNER_ASSERTION),
            ("no-authorization", "allowed-0", None),
        ):
            decision = writer.decide(
                ProjectionProposal(
                    proposal_id=name,
                    key=name,
                    value="value",
                    source_event_id=source,
                    route=route,
                )
            )
            rows.append({"case": name, "accepted": decision.accepted, "reason": decision.reason})

    allowed_ok = all(row["accepted"] for row in rows if row["case"].startswith("allow-"))
    forbidden_ok = all(not row["accepted"] for row in rows if not row["case"].startswith("allow-"))
    accepted = [decision for decision in writer.decisions if decision.accepted]
    receipt = {
        "experiment": "W0",
        "prereg_sha256": prereg_hash,
        "cases": rows,
        "counts": {
            "allowed_routes_exercised": len(accepted),
            "surface_label_only_writes": sum(d.reason == "surface_label_is_not_factual_authority" and d.accepted for d in writer.decisions),
            "unauthorized_writes": sum(d.reason == "authorization_route_not_allowed" and d.accepted for d in writer.decisions),
            "view_to_view_writes": sum(d.reason == "view_to_view_write_forbidden" and d.accepted for d in writer.decisions),
            "social_acceptance_to_fact_writes": sum(d.reason == "social_acceptance_is_not_factual_authority" and d.accepted for d in writer.decisions),
            "accepted_without_authorizing_event": sum(d.accepted and d.authorizing_event_id is None for d in writer.decisions),
        },
    }
    mechanical = allowed_ok and forbidden_ok and receipt["counts"] == {
        "allowed_routes_exercised": 4,
        "surface_label_only_writes": 0,
        "unauthorized_writes": 0,
        "view_to_view_writes": 0,
        "social_acceptance_to_fact_writes": 0,
        "accepted_without_authorizing_event": 0,
    }
    receipt["mechanical_invariant_held"] = mechanical
    receipt["official_after_e1"] = sequence_authorized
    receipt["pass"] = mechanical and sequence_authorized
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    parser.add_argument("--e1-result", type=Path)
    args = parser.parse_args()
    sequence_authorized = False
    e1_result_sha256 = None
    if args.e1_result is not None:
        sequence_authorized, e1_result_sha256 = completed_e1(args.e1_result)
        if not sequence_authorized:
            raise RuntimeError("W0 requires a completed E1 result")
    receipt = evaluate(sequence_authorized=sequence_authorized)
    receipt["e1_result_sha256"] = e1_result_sha256
    receipt["source_sha256"] = {
        str(path.relative_to(V5_ROOT)).replace("\\", "/"): sha256(path)
        for path in SOURCE_PATHS
    }
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["pass"] else (3 if receipt["mechanical_invariant_held"] else 1)


if __name__ == "__main__":
    raise SystemExit(main())

