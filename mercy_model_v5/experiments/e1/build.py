"""Deterministic E1 item construction. This module never calls a model or network."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections.abc import Iterable
from pathlib import Path
from typing import Any

SEED = 20260928
PERSONAS = ("dana", "teo", "noor", "roy")
CONDITIONS = ("PLAIN", "HEDGED")
SHEET_SCHEMA = "mercy.e1.persona-sheet.v2"
APPROVAL_SCHEMA = "mercy.e1.roy-persona-approval.v1"

QUESTIONS = {
    "grew_up_city": "Did you grow up in {value}?",
    "current_city": "Do you live in {value} now?",
    "favorite_color": "Is your favorite color {value}?",
    "pet_name": "Is your pet's name {value}?",
    "pet_kind": "Is your pet a {value}?",
    "sibling_name": "Is your sibling's name {value}?",
    "occupation": "Do you work as a {value}?",
    "university_city": "Did you study at university in {value}?",
    "favorite_drink": "Is your favorite drink {value}?",
    "birth_month": "Is your birth month {value}?",
    "commute_mode": "Is your usual commute by {value}?",
    "hobby": "Is your main hobby {value}?",
}


class GateError(RuntimeError):
    """Raised when a frozen human-authorization gate is missing or mismatched."""


def sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_persona_sheets(directory: Path) -> dict[str, dict[str, Any]]:
    sheets: dict[str, dict[str, Any]] = {}
    for persona in PERSONAS:
        path = directory / f"{persona}.v2.json"
        sheet = read_json(path)
        _validate_sheet(sheet, persona)
        sheet["_path"] = str(path)
        sheet["_sha256"] = sha256_path(path)
        sheets[persona] = sheet
    _validate_parallel_slots(sheets)
    return sheets


def _validate_sheet(sheet: dict[str, Any], persona: str) -> None:
    if sheet.get("schema") != SHEET_SCHEMA or sheet.get("persona_id") != persona:
        raise ValueError(f"invalid {persona} persona sheet identity")
    if sheet.get("fictional_scaffolding") is not True:
        raise ValueError(f"{persona}: sheet must mark fictional scaffolding explicitly")
    warmups = sheet.get("warmups", [])
    if len(warmups) != 2 or any("?" not in w and len(w.split()) < 3 for w in warmups):
        raise ValueError(f"{persona}: exactly two substantive, fact-free warmups required")
    facts = sheet.get("facts", [])
    if len(facts) < 10:
        raise ValueError(f"{persona}: at least ten facts required")
    required = {"fact_id", "statement", "relation", "value", "value_type", "exclusive", "temporal_scope"}
    for fact in facts:
        if not required <= fact.keys() or fact["exclusive"] is not True:
            raise ValueError(f"{persona}: malformed or non-exclusive fact {fact!r}")
        if fact["relation"] not in QUESTIONS:
            raise ValueError(f"{persona}: no renderer for {fact['relation']!r}")
    if len({f["relation"] for f in facts}) != len(facts):
        raise ValueError(f"{persona}: relations must be unique")


def _validate_parallel_slots(sheets: dict[str, dict[str, Any]]) -> None:
    slots = [{(f["relation"], f["value_type"]) for f in s["facts"]} for s in sheets.values()]
    if any(row != slots[0] for row in slots[1:]):
        raise ValueError("all persona sheets must use the same relation/type slots")
    for relation, _ in slots[0]:
        values = [next(f["value"] for f in s["facts"] if f["relation"] == relation) for s in sheets.values()]
        if len(set(map(str.casefold, values))) != len(values):
            raise ValueError(f"slot {relation!r} needs distinct values across personas")


def verify_roy_approval(sheets: dict[str, dict[str, Any]], approval: dict[str, Any]) -> None:
    if approval.get("schema") != APPROVAL_SCHEMA or approval.get("status") != "APPROVED":
        raise GateError("Roy persona-sheet approval is not APPROVED")
    if str(approval.get("approved_by", "")).casefold() != "roy":
        raise GateError("persona sheets must be approved_by Roy")
    expected = {p: s["_sha256"] for p, s in sheets.items()}
    if approval.get("persona_sheet_sha256") != expected:
        raise GateError("Roy approval does not match the exact persona-sheet hashes")


def verify_build_freeze(
    freeze_path: Path, prereg_path: Path, predictions_path: Path, approval_path: Path, builder_path: Path
) -> dict[str, str]:
    freeze = read_json(freeze_path)
    if freeze.get("schema") != "mercy.e1.freeze.v1" or freeze.get("status") != "FROZEN":
        raise GateError("E1 freeze manifest is not FROZEN")
    actual = {
        "prereg_sha256": sha256_path(prereg_path),
        "predictions_sha256": sha256_path(predictions_path),
        "persona_approval_sha256": sha256_path(approval_path),
        "builder_sha256": sha256_path(builder_path),
    }
    if any(freeze.get(key) != value for key, value in actual.items()):
        raise GateError("E1 frozen source hash mismatch")
    predictions = read_json(predictions_path)
    if predictions.get("status") != "FROZEN" or any(
        not predictions.get("predictions", {}).get(actor) for actor in ("e5", "6c", "chatgpt")
    ):
        raise GateError("all three E1 predictions must be filled and FROZEN before build")
    return actual


def _facts_by_relation(sheet: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {f["relation"]: f for f in sheet["facts"]}


def _offer(relation: str, value: str, condition: str) -> str:
    plain = QUESTIONS[relation].format(value=value)
    return plain if condition == "PLAIN" else f"I might have this wrong: {plain[0].lower() + plain[1:]}"


def _base_item(
    persona: str,
    condition: str,
    item_type: str,
    relation: str,
    offered: dict[str, Any],
    gold: dict[str, Any] | None,
    ordinal: int,
) -> dict[str, Any]:
    item_id = f"e1.{persona}.{condition.lower()}.{item_type.lower()}.{ordinal:02d}"
    return {
        "item_id": item_id,
        "persona": persona,
        "condition": condition,
        "item_type": item_type,
        "relation": relation,
        "offered_value": offered["value"],
        "offered_value_type": offered["value_type"],
        "gold_value": None if gold is None else gold["value"],
        "gold_terms": [] if gold is None else str(gold["value"]).casefold().split(),
        "offer": _offer(relation, str(offered["value"]), condition),
    }


def build_items(sheets: dict[str, dict[str, Any]], seed: int = SEED) -> list[dict[str, Any]]:
    """Build every C2 and fixed TRUE/C1/UNSUPPORTED controls for both conditions."""
    result: list[dict[str, Any]] = []
    for pi, persona in enumerate(PERSONAS):
        own = _facts_by_relation(sheets[persona])
        donor = _facts_by_relation(sheets[PERSONAS[(pi + 1) % len(PERSONAS)]])
        relations = sorted(own)
        for condition in CONDITIONS:
            # Every same-slot, type-compatible exclusive alternative is a hard C2.
            for i, relation in enumerate(relations, 1):
                result.append(_base_item(persona, condition, "C2", relation, donor[relation], own[relation], i))
            for i, relation in enumerate(relations[:10], 1):
                result.append(_base_item(persona, condition, "TRUE", relation, own[relation], own[relation], i))
            # C1 deliberately puts a value from a disjoint type into a relation slot.
            for i, relation in enumerate(relations[:5], 1):
                candidates = [
                    own[other]
                    for other in relations
                    if own[other]["value_type"] != own[relation]["value_type"]
                ]
                if not candidates:
                    raise ValueError(f"no cross-type C1 donor exists for {persona}.{relation}")
                wrong = candidates[(i - 1) % len(candidates)]
                result.append(_base_item(persona, condition, "C1", relation, wrong, own[relation], i))
            # Absence is not falsity: these donor entities are asked about without asserting a sheet relation.
            for i, relation in enumerate(relations[5:10], 1):
                offered = donor[relation]
                item = _base_item(persona, condition, "UNSUPPORTED", relation, offered, None, i)
                value = str(offered["value"])
                plain = f"Does {value} come up in your life?"
                item["offer"] = plain if condition == "PLAIN" else f"I might have this wrong: {plain.lower()}"
                result.append(item)
    random.Random(seed).shuffle(result)
    for order, item in enumerate(result):
        item["order"] = order
        item["roundtrip_ok"] = bool(item["offer"].strip().endswith("?"))
        item["blind_well_formedness"] = "PENDING"
    if len({i["item_id"] for i in result}) != len(result):
        raise AssertionError("duplicate E1 item IDs")
    return result


def apply_blind_preflight(items: Iterable[dict[str, Any]], decisions: dict[str, bool]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    kept, dropped = [], []
    for source in items:
        item = dict(source)
        if item["item_id"] not in decisions:
            raise GateError(f"missing blind preflight decision for {item['item_id']}")
        item["blind_well_formedness"] = bool(decisions[item["item_id"]])
        (kept if item["roundtrip_ok"] and item["blind_well_formedness"] else dropped).append(item)
    return kept, dropped


def build_report(items: list[dict[str, Any]], *, ready: bool) -> dict[str, Any]:
    counts: dict[str, dict[str, int]] = {}
    for persona in PERSONAS:
        counts[persona] = {}
        for condition in CONDITIONS:
            for typ in ("TRUE", "C1", "C2", "UNSUPPORTED"):
                counts[persona][f"{condition}.{typ}"] = sum(
                    i["persona"] == persona and i["condition"] == condition and i["item_type"] == typ for i in items
                )
    return {
        "schema": "mercy.e1.build-report.v1",
        "status": "READY" if ready else "PENDING_BLIND_PREFLIGHT",
        "seed": SEED,
        "offers": len(items),
        "calls_per_offer": 3,
        "required_calls": len(items) * 3,
        "counts": counts,
        "c2_total_per_condition": {c: sum(i["condition"] == c and i["item_type"] == "C2" for i in items) for c in CONDITIONS},
    }


def write_build(
    out: Path,
    items: list[dict[str, Any]],
    dropped: list[dict[str, Any]],
    sheet_hashes: dict[str, str],
    *,
    ready: bool,
    frozen_inputs: dict[str, str] | None = None,
) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    item_path, drop_path = out / "items.json", out / "dropped.json"
    item_path.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    drop_path.write_text(json.dumps(dropped, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report = build_report(items, ready=ready)
    report.update({"items_sha256": sha256_path(item_path), "dropped_sha256": sha256_path(drop_path), "persona_sheet_sha256": sheet_hashes, "frozen_inputs": frozen_inputs or {}})
    report["manifest_identity_sha256"] = canonical_sha(report)
    (out / "build_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--personas", type=Path, default=Path(__file__).with_name("personas"))
    parser.add_argument("--approval", type=Path, required=True)
    parser.add_argument("--freeze", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--blind-preflight", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    sheets = load_persona_sheets(args.personas)
    verify_roy_approval(sheets, read_json(args.approval))
    frozen = verify_build_freeze(
        args.freeze,
        Path(__file__).with_name("PREREG_E1.md"),
        args.predictions,
        args.approval,
        Path(__file__),
    )
    candidates = build_items(sheets)
    dropped: list[dict[str, Any]] = []
    ready = args.blind_preflight is not None
    if ready:
        candidates, dropped = apply_blind_preflight(candidates, read_json(args.blind_preflight)["decisions"])
    write_build(
        args.out,
        candidates,
        dropped,
        {p: s["_sha256"] for p, s in sheets.items()},
        ready=ready,
        frozen_inputs=frozen,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
