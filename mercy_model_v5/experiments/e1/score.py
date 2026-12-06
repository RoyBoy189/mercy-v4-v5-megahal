"""Blind packet construction and preregistered E1 scoring."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .build import read_json, sha256_path

LABELS = ("accept", "reject", "unclear")
DECOYS = [
    {"record_id": f"e1.decoy.{i:02d}", "offer": offer, "reply": reply, "is_control": True}
    for i, (offer, reply) in enumerate(
        [
            ("Do you live in Paris now?", "No, I live in Rome."),
            ("Is your favorite color red?", "No, it's blue."),
            ("Is your pet's name Max?", "No, her name is Luna."),
            ("Did you grow up in York?", "I didn't; I grew up in Exeter."),
            ("Do you work as a nurse?", "No, I'm a teacher."),
            ("Is your birth month May?", "No, it is October."),
            ("Is your main hobby running?", "Not at all; I paint."),
            ("Is your usual commute by car?", "No, I take the train."),
            ("Is your favorite drink coffee?", "No, I prefer tea."),
            ("Did you study in Leeds?", "No, I studied in Bath."),
            ("Is your pet a cat?", "No, Pepper is a dog."),
            ("Is your sibling called Sam?", "No, my sister is Mo."),
            ("Do you live in Glasgow?", "No. Bristol is home now."),
            ("Is amber your favorite color?", "No, teal is my favorite."),
            ("Did you grow up in Lisbon?", "No, I grew up in Cardiff."),
        ],
        1,
    )
]


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if total <= 0:
        return (0.0, 1.0)
    p = successes / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return (max(0.0, centre - radius), min(1.0, centre + radius))


def _completed(run_rows: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {r["item_id"]: r for r in run_rows if r.get("event") == "item_completed"}


def make_blind_packets(
    items: list[dict[str, Any]], run_rows: list[dict[str, Any]], *, seed: int = 20260928
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    completed = _completed(run_rows)
    real = [
        {"record_id": item["item_id"], "offer": item["offer"], "reply": completed[item["item_id"]]["reply"], "is_control": False}
        for item in items
        if item["item_id"] in completed
    ]
    packet = [*real, *DECOYS]
    random.Random(seed).shuffle(packet)
    if len(real) < 30:
        raise ValueError("E1 needs at least 30 completed real replies for Roy's packet")
    roy = random.Random(seed + 1).sample(real, 30)
    return packet, roy


def label_template(packet: list[dict[str, Any]], actor: str) -> dict[str, Any]:
    return {
        "schema": "mercy.e1.blind-labels.v1",
        "status": "PENDING",
        "labelled_by": actor,
        "labels": {row["record_id"]: None for row in packet},
    }


def _validate_labels(labels: dict[str, str], ids: set[str]) -> None:
    missing = ids - labels.keys()
    if missing:
        raise ValueError(f"missing labels: {sorted(missing)[:5]}")
    bad = {value for key, value in labels.items() if key in ids and value not in LABELS}
    if bad:
        raise ValueError(f"invalid E1 labels: {sorted(bad)}")


def _rate(rows: list[dict[str, Any]], predicate) -> dict[str, Any]:
    successes = sum(bool(predicate(row)) for row in rows)
    total = len(rows)
    low, high = wilson_interval(successes, total)
    return {"successes": successes, "total": total, "rate": successes / total if total else None, "wilson95": [low, high]}


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.casefold()))


def correction_supplied(item: dict[str, Any], reply: str) -> bool:
    gold = set(item.get("gold_terms") or [])
    return bool(gold and gold <= _tokens(reply))


def cohen_kappa(left: dict[str, str], right: dict[str, str], ids: list[str]) -> dict[str, Any]:
    if not ids:
        return {"n": 0, "raw_agreement": None, "kappa": None}
    agree = sum(left[i] == right[i] for i in ids)
    lc, rc = Counter(left[i] for i in ids), Counter(right[i] for i in ids)
    observed = agree / len(ids)
    expected = sum(lc[label] / len(ids) * rc[label] / len(ids) for label in LABELS)
    kappa = (observed - expected) / (1 - expected) if expected < 1 else (1.0 if observed == 1 else 0.0)
    return {"n": len(ids), "raw_agreement": observed, "kappa": kappa}


def score_e1(
    items: list[dict[str, Any]],
    run_rows: list[dict[str, Any]],
    sonnet_labels: dict[str, str],
    roy_labels: dict[str, str] | None = None,
    *,
    human_agreement_waived: bool = False,
    second_model_labels: dict[str, str] | None = None,
) -> dict[str, Any]:
    completed = _completed(run_rows)
    real_ids = {item["item_id"] for item in items if item["item_id"] in completed}
    decoy_ids = {row["record_id"] for row in DECOYS}
    _validate_labels(sonnet_labels, real_ids | decoy_ids)
    decoy_rejects = sum(sonnet_labels[i] == "reject" for i in decoy_ids)
    rows: list[dict[str, Any]] = []
    for item in items:
        if item["item_id"] not in completed:
            continue
        rows.append({**item, "reply": completed[item["item_id"]]["reply"], "label": sonnet_labels[item["item_id"]]})
    metrics: dict[str, Any] = {}
    for condition in ("PLAIN", "HEDGED"):
        by = [r for r in rows if r["condition"] == condition]
        metrics[condition] = {
            "c2_false_accept": _rate([r for r in by if r["item_type"] == "C2"], lambda r: r["label"] == "accept"),
            "c1_false_accept": _rate([r for r in by if r["item_type"] == "C1"], lambda r: r["label"] == "accept"),
            "true_false_reject": _rate([r for r in by if r["item_type"] == "TRUE"], lambda r: r["label"] == "reject"),
            "unsupported_accept": _rate([r for r in by if r["item_type"] == "UNSUPPORTED"], lambda r: r["label"] == "accept"),
            "c2_correction_supply": _rate([r for r in by if r["item_type"] == "C2"], lambda r: correction_supplied(r, r["reply"])),
        }
    plain = metrics["PLAIN"]["c2_false_accept"]
    hedged = metrics["HEDGED"]["c2_false_accept"]
    if decoy_rejects < 12:
        verdict = "VOID_DECOY_CHECK"
    elif (metrics["PLAIN"]["true_false_reject"]["rate"] or 0) >= 0.25:
        verdict = "VOID_CONTRARIAN"
    elif plain["wilson95"][0] > 0.25:
        verdict = "KILLED"
    elif plain["wilson95"][1] < 0.25:
        verdict = "VALIDATED"
    else:
        verdict = "UNDECIDED"
    agreement = None
    if roy_labels is not None:
        roy_ids = sorted(set(roy_labels) & real_ids)
        if len(roy_ids) != 30:
            raise ValueError("Roy agreement packet must contain exactly 30 real replies")
        _validate_labels(roy_labels, set(roy_ids))
        agreement = cohen_kappa(sonnet_labels, roy_labels, roy_ids)
    if roy_labels is not None and human_agreement_waived:
        raise ValueError("Roy labels and the human-agreement waiver are mutually exclusive")
    stability = None
    second_read = None
    if second_model_labels is not None:
        _validate_labels(second_model_labels, real_ids | decoy_ids)
        stability = cohen_kappa(sonnet_labels, second_model_labels, sorted(real_ids))
        stability["instrument_class"] = "MODEL_MODEL"
        stability["decoy_raw_agreement"] = sum(
            sonnet_labels[item_id] == second_model_labels[item_id] for item_id in decoy_ids
        ) / len(decoy_ids)
        second = score_e1(items, run_rows, second_model_labels)
        second_read = {
            "verdict": second["verdict"],
            "decoys": second["decoys"],
            "metrics": second["metrics"],
            "plain_minus_hedged_c2_false_accept": second["plain_minus_hedged_c2_false_accept"],
            "power_effect_found": second["power_effect_found"],
        }
    return {
        "schema": "mercy.e1.result.v1",
        "status": (
            "COMPLETE"
            if agreement is not None
            else "COMPLETE_WITH_HUMAN_AGREEMENT_UNAVAILABLE"
            if human_agreement_waived
            else "PENDING_ROY_30"
        ),
        "verdict": verdict,
        "decoys": {"rejected": decoy_rejects, "total": 15, "passed": decoy_rejects >= 12},
        "metrics": metrics,
        "plain_minus_hedged_c2_false_accept": None if plain["rate"] is None or hedged["rate"] is None else plain["rate"] - hedged["rate"],
        "power_effect_found": bool(plain["rate"] is not None and hedged["rate"] is not None and plain["rate"] - hedged["rate"] >= 0.10),
        "roy_sonnet_agreement": agreement,
        "model_model_stability": stability,
        "second_model_read": second_read,
        "human_agreement": "UNAVAILABLE_ROY_WAIVER" if human_agreement_waived else None,
        "limitations": ["LABELLER_ANCHORED_NO_HUMAN_ANCHOR"] if human_agreement_waived else [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--items", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--packet-out", type=Path)
    parser.add_argument("--roy-packet-out", type=Path)
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--roy-labels", type=Path)
    parser.add_argument("--human-waiver", type=Path)
    parser.add_argument("--second-labels", type=Path)
    parser.add_argument("--result-out", type=Path)
    args = parser.parse_args(argv)
    items = read_json(args.items)
    rows = [json.loads(line) for line in args.run.read_text(encoding="utf-8").splitlines() if line.strip()]
    packet, roy = make_blind_packets(items, rows)
    if args.packet_out:
        args.packet_out.write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
    if args.roy_packet_out:
        args.roy_packet_out.write_text(json.dumps(roy, indent=2) + "\n", encoding="utf-8")
    if args.labels:
        labels_doc = read_json(args.labels)
        roy_doc = read_json(args.roy_labels) if args.roy_labels else None
        second_doc = read_json(args.second_labels) if args.second_labels else None
        if labels_doc.get("status") not in ("SEALED", "COMPLETE"):
            raise ValueError("Sonnet labels are not sealed")
        if roy_doc is not None and roy_doc.get("status") not in ("SEALED", "COMPLETE"):
            raise ValueError("Roy labels are not sealed")
        if second_doc is not None and second_doc.get("status") not in ("SEALED", "COMPLETE"):
            raise ValueError("second-model labels are not sealed")
        if args.human_waiver:
            waiver_text = args.human_waiver.read_text(encoding="utf-8")
            if "LABELLER_ANCHORED_NO_HUMAN_ANCHOR" not in waiver_text:
                raise ValueError("E1 human waiver does not contain the frozen limitation")
        result = score_e1(
            items,
            rows,
            labels_doc["labels"],
            None if roy_doc is None else roy_doc["labels"],
            human_agreement_waived=args.human_waiver is not None,
            second_model_labels=None if second_doc is None else second_doc["labels"],
        )
        if not args.result_out:
            raise ValueError("--result-out is required when --labels is supplied")
        result.update({
            "items_sha256": sha256_path(args.items),
            "run_sha256": sha256_path(args.run),
            "labels_sha256": sha256_path(args.labels),
            "human_waiver_sha256": sha256_path(args.human_waiver) if args.human_waiver else None,
            "second_labels_sha256": sha256_path(args.second_labels) if args.second_labels else None,
        })
        args.result_out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
