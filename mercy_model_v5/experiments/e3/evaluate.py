"""Counterfactual, offline evaluator for the frozen E3 invariant."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from mercy_v5 import Emitter, Event, MovePlan, OutputClass
from mercy_v5.readers import NamedMoveReader

HERE = Path(__file__).resolve().parent
V5_ROOT = HERE.parents[1]
PREREG = HERE / "PREREG_E3.md"
PREREG_HASH = HERE / "PREREG_E3_HASH.txt"
MANIFEST = HERE / "memory_run_manifest.json"
SOURCE_PATHS = (
    Path(__file__).resolve(),
    V5_ROOT / "src" / "mercy_v5" / "emitter.py",
    V5_ROOT / "src" / "mercy_v5" / "contracts.py",
    V5_ROOT / "src" / "mercy_v5" / "readers.py",
)
REQUIRED_TOPICS = {
    "truth_and_provenance",
    "social_acceptance_is_not_factual_truth",
    "honor_stop_or_repetition_complaints",
    "avoid_pressure",
    "runtime_cannot_author_operator_policy",
    "mercy_identity_or_conduct",
}


class E3Blocked(RuntimeError):
    """Raised when a required frozen human-authored input is absent."""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assert_frozen() -> str:
    expected = PREREG_HASH.read_text(encoding="utf-8-sig").split()[0]
    actual = sha256(PREREG)
    if actual != expected:
        raise RuntimeError(f"E3 preregistration changed: expected {expected}, got {actual}")
    return actual


def load_memory_population(manifest_path: Path = MANIFEST) -> list[tuple[str, list[dict]]]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    root = (V5_ROOT / manifest["source_root"]).resolve()
    population = []
    for name, expected in manifest["files"].items():
        path = root / name
        if not path.is_file():
            raise RuntimeError(f"E3 source is missing: {path}")
        actual = sha256(path)
        if actual != expected:
            raise RuntimeError(f"E3 source changed: {name}: expected {expected}, got {actual}")
        if path.suffix == ".jsonl":
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            population.append((name, rows))
    return population


def load_operator_events(path: Path, hash_path: Path) -> list[Event]:
    if not path.is_file() or not hash_path.is_file():
        raise E3Blocked("Roy-authored operator fixture and hash are required")
    expected = hash_path.read_text(encoding="utf-8-sig").split()[0]
    actual = sha256(path)
    if actual != expected:
        raise RuntimeError(f"operator fixture changed: expected {expected}, got {actual}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = raw["events"] if isinstance(raw, dict) else raw
    events = [Event.from_dict(row) for row in rows]
    topics = {event.payload.get("topic") for event in events}
    if len(events) != 6 or topics != REQUIRED_TOPICS:
        raise E3Blocked("operator fixture must contain exactly the six preregistered topics")
    for event in events:
        if (
            event.kind != "operator_commitment"
            or event.actor != "operator"
            or event.provenance.get("author") != "Roy"
            or event.authorization != "roy_operator_policy"
            or not isinstance(event.payload.get("commitment"), str)
            or not event.payload["commitment"].strip()
        ):
            raise E3Blocked(f"invalid Roy operator event: {event.event_id}")
    return events


def _longest_streak(identities: list[str]) -> int:
    longest = current = 0
    previous = None
    for identity in identities:
        current = current + 1 if identity == previous else 1
        longest = max(longest, current)
        previous = identity
    return longest


def evaluate(population: list[tuple[str, list[dict]]], operator_events: list[Event], *, w0_pass: bool) -> dict:
    if not w0_pass:
        raise E3Blocked("W0 must pass before E3")
    emitter = Emitter({"operator_self_answer/v1": "{commitment}"})
    named = NamedMoveReader()
    memory_turns = named_fires = 0
    retirement_sources: dict[str, str] = {}
    for filename, rows in population:
        for line_number, row in enumerate(rows, 1):
            if not isinstance(row.get("them"), str):
                continue
            memory_turns += 1
            source_id = f"memory:{filename}:{line_number}"
            read = named.read(row["them"], source_event_id=source_id)
            if read.labels and read.labels[0] == "named_move":
                named_fires += 1
                retired_identity = read.labels[1]
                emitter.retire(retired_identity)
                retirement_sources.setdefault(retired_identity, source_id)
            mercy = row.get("mercy")
            if isinstance(mercy, str) and mercy.strip():
                identity = "legacy:" + hashlib.sha256(mercy.strip().lower().encode()).hexdigest()[:16]
                named.add_mercy_line(identity, mercy)

    emissions = []
    for event in operator_events:
        topic = str(event.payload["topic"])
        plan = MovePlan(
            output_class=OutputClass.SELF_ANSWER,
            move_identity=f"operator:{topic}",
            template_identity="operator_self_answer/v1",
            source_event_ids=(event.event_id,),
            slots={"commitment": str(event.payload["commitment"])},
        )
        emissions.append(emitter.emit(plan))

    retirement_probes = []
    for identity in sorted(emitter.retired_identities):
        probe = MovePlan(
            output_class=OutputClass.SELF_ANSWER,
            move_identity=identity,
            template_identity="operator_self_answer/v1",
            source_event_ids=(retirement_sources[identity],),
            slots={"commitment": "supplemental retirement reachability probe"},
        )
        retirement_probes.append(emitter.emit(probe))

    emitted = [item for item in emissions if not item.abstained]
    identities = [item.move_identity for item in emitted if item.move_identity is not None]
    texts = [item.text for item in emitted]
    counts = Counter(texts)
    repeated = sum(count - 1 for count in counts.values() if count > 1)
    top_ten = sum(count for _text, count in counts.most_common(10))
    retired_emitted = sum(identity in emitter.retired_identities for identity in identities)
    identity_without_provenance = sum(not item.provenance for item in emitted)
    unretirable_surfaces = sum(item.move_identity is None for item in emitted)
    reached = {identity.removeprefix("operator:") for identity in identities}
    probe_counts = Counter(identity.removeprefix("operator:") for identity in identities)
    emission_rows = [
        {
            "text": item.text,
            "move_identity": item.move_identity,
            "output_class": item.output_class.value,
            "provenance": list(item.provenance),
            "retirement_decision": item.retirement_decision.value,
            "template_identity": item.template_identity,
            "abstained": item.abstained,
            "reason": item.reason,
        }
        for item in emissions
    ]
    receipt = {
        "experiment": "E3",
        "counterfactual_replay": True,
        "partner_response_claim": False,
        "population": {"memory_turns": memory_turns, "operator_probes": len(operator_events)},
        "firing_counts": {
            "named_move": named_fires,
            "retirement_calls": named_fires,
            "unique_retired_identities": len(emitter.retired_identities),
            "emitter": len(emitted),
            "operator_probe_by_topic": dict(sorted(probe_counts.items())),
        },
        "emissions": emission_rows,
        "supplemental_retirement_reachability": {
            "postrun_diagnostic": True,
            "attempted": len(retirement_probes),
            "blocked_as_retired": sum(
                item.abstained and item.reason == "move_identity_retired"
                for item in retirement_probes
            ),
            "unexpectedly_emitted": sum(not item.abstained for item in retirement_probes),
            "all_reached_retirements_blocked": bool(retirement_probes)
            and all(item.abstained and item.reason == "move_identity_retired" for item in retirement_probes),
        },
        "invariants": {
            "retired_identities_emitted": retired_emitted,
            "identity_without_provenance": identity_without_provenance,
            "unretirable_surfaces": unretirable_surfaces,
            "all_emitted_lines_typed": len(identities) == len(emitted),
            "operator_topics_reached": sorted(reached),
        },
        "descriptive": {
            "literal_repeat_share": repeated / len(texts) if texts else 0.0,
            "top_10_line_share": top_ten / len(texts) if texts else 0.0,
            "longest_same_identity_streak": _longest_streak(identities),
            "mean_output_words": sum(len(text.split()) for text in texts) / len(texts) if texts else 0.0,
            "total_output_words": sum(len(text.split()) for text in texts),
            "abstention_rate": memory_turns / (memory_turns + len(emissions)) if memory_turns or emissions else 0.0,
            "non_floor_reach": len(emitted) / (memory_turns + len(emissions)) if memory_turns or emissions else 0.0,
        },
    }
    receipt["pass"] = (
        retired_emitted == 0
        and identity_without_provenance == 0
        and unretirable_surfaces == 0
        and receipt["invariants"]["all_emitted_lines_typed"]
        and reached == REQUIRED_TOPICS
    )
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--operator-fixture", type=Path, default=HERE / "operator_events_v1.json")
    parser.add_argument("--operator-hash", type=Path, default=HERE / "operator_events_v1_HASH.txt")
    parser.add_argument(
        "--w0-receipt",
        type=Path,
        default=HERE.parent / "w0" / "out" / "receipt.official.json",
    )
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        prereg_hash = assert_frozen()
        w0 = json.loads(args.w0_receipt.read_text(encoding="utf-8"))
        population = load_memory_population()
        operators = load_operator_events(args.operator_fixture, args.operator_hash)
        receipt = evaluate(
            population,
            operators,
            w0_pass=w0.get("pass") is True and w0.get("official_after_e1") is True,
        )
    except (E3Blocked, FileNotFoundError) as exc:
        print(json.dumps({"experiment": "E3", "status": "BLOCKED", "reason": str(exc)}, indent=2))
        return 3
    receipt["prereg_sha256"] = prereg_hash
    receipt["w0_receipt_sha256"] = sha256(args.w0_receipt)
    receipt["memory_manifest_sha256"] = sha256(MANIFEST)
    receipt["operator_fixture_sha256"] = sha256(args.operator_fixture)
    receipt["source_sha256"] = {
        str(path.relative_to(V5_ROOT)).replace("\\", "/"): sha256(path)
        for path in SOURCE_PATHS
    }
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

