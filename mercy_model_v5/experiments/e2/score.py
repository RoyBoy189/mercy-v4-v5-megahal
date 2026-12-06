"""E2 multi-label, transfer, route, validity, and agreement scoring."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .build import LABELS, sha256_path


def _prf(gold: list[set[str]], predicted: list[set[str]], label: str) -> dict[str, Any]:
    tp = sum(label in g and label in p for g, p in zip(gold, predicted, strict=True))
    fp = sum(label not in g and label in p for g, p in zip(gold, predicted, strict=True))
    fn = sum(label in g and label not in p for g, p in zip(gold, predicted, strict=True))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


def _score_subset(rows: list[dict[str, Any]], gold: dict[str, Any], predictions: dict[str, Any]) -> dict[str, Any]:
    gsets: list[set[str]] = []
    psets: list[set[str]] = []
    abstained = 0
    route_total = route_correct = 0
    for row in rows:
        rid = row["record_id"]
        g = set(gold[rid].get("labels", []))
        pred = predictions.get(rid, {"labels": [], "abstain": True, "first_to_serve": None})
        p = set(pred.get("labels", []))
        if pred.get("abstain", False):
            p = set()
            abstained += 1
        gsets.append(g)
        psets.append(p)
        first = gold[rid].get("first_to_serve")
        if first in LABELS:
            route_total += 1
            route_correct += pred.get("first_to_serve") == first
    per_label = {label: _prf(gsets, psets, label) for label in LABELS}
    macro = sum(metric["f1"] for metric in per_label.values()) / len(LABELS)
    covered = [(g, p) for g, p, row in zip(gsets, psets, rows, strict=True) if not predictions.get(row["record_id"], {}).get("abstain", True)]
    conditional = None
    if covered:
        cg, cp = zip(*covered, strict=True)
        conditional = sum(_prf(list(cg), list(cp), label)["f1"] for label in LABELS) / len(LABELS)
    return {
        "n": len(rows),
        "coverage": (len(rows) - abstained) / len(rows) if rows else 0.0,
        "base_rates": {label: sum(label in g for g in gsets) / len(rows) if rows else 0.0 for label in LABELS},
        "per_label": per_label,
        "macro_f1_abstain_is_miss": macro,
        "conditional_macro_f1": conditional,
        "first_to_serve_accuracy": route_correct / route_total if route_total else None,
        "first_to_serve_n": route_total,
    }


def _binary_kappa(left: list[bool], right: list[bool]) -> float:
    n = len(left)
    observed = sum(a == b for a, b in zip(left, right, strict=True)) / n
    lp, rp = sum(left) / n, sum(right) / n
    expected = lp * rp + (1 - lp) * (1 - rp)
    return (observed - expected) / (1 - expected) if expected < 1 else (1.0 if observed == 1 else 0.0)


def agreement(gold: dict[str, Any], roy: dict[str, Any], ids: list[str]) -> dict[str, Any]:
    if len(ids) != 40:
        raise ValueError("Roy agreement set must contain exactly 40 real turns")
    result: dict[str, Any] = {"n": 40, "per_label": {}}
    for label in LABELS:
        left = [label in gold[i].get("labels", []) for i in ids]
        right = [label in roy[i].get("labels", []) for i in ids]
        result["per_label"][label] = {
            "raw_agreement": sum(a == b for a, b in zip(left, right, strict=True)) / len(ids),
            "kappa": _binary_kappa(left, right),
        }
    result["macro_kappa"] = sum(v["kappa"] for v in result["per_label"].values()) / len(LABELS)
    return result


def model_stability(primary: dict[str, Any], secondary: dict[str, Any], ids: list[str]) -> dict[str, Any]:
    """Report model-model agreement without presenting it as a human anchor."""
    result: dict[str, Any] = {"n": len(ids), "instrument_class": "MODEL_MODEL", "per_label": {}}
    for label in LABELS:
        left = [label in primary[i].get("labels", []) for i in ids]
        right = [label in secondary[i].get("labels", []) for i in ids]
        result["per_label"][label] = {
            "raw_agreement": sum(a == b for a, b in zip(left, right, strict=True)) / len(ids),
            "kappa": _binary_kappa(left, right),
        }
    agreed = [i for i in ids if set(primary[i].get("labels", [])) == set(secondary[i].get("labels", []))]
    result["exact_label_set_agreement"] = len(agreed) / len(ids) if ids else None
    result["agreed_ids"] = agreed
    return result


def _validate_gold(packet: list[dict[str, Any]], labels: dict[str, Any]) -> None:
    for row in packet:
        rid = row["record_id"]
        if rid not in labels:
            raise ValueError(f"missing E2 label for {rid}")
        entry = labels[rid]
        unknown = set(entry.get("labels", [])) - set(LABELS)
        if unknown:
            raise ValueError(f"unknown labels for {rid}: {sorted(unknown)}")
        if entry.get("first_to_serve") not in (*LABELS, "cant_tell", None):
            raise ValueError(f"invalid first_to_serve for {rid}")
        if entry.get("invalid_turn") not in (True, False):
            raise ValueError(f"invalid_turn must be labelled for {rid}")


def score_e2(
    population: list[dict[str, Any]],
    packet: list[dict[str, Any]],
    sonnet_labels: dict[str, Any],
    reader_predictions: dict[str, dict[str, Any]],
    *,
    union_reader: str = "fixed_precedence_union",
    roy_labels: dict[str, Any] | None = None,
    human_agreement_waived: bool = False,
    second_model_labels: dict[str, Any] | None = None,
) -> dict[str, Any]:
    _validate_gold(packet, sonnet_labels)
    controls = [row for row in packet if row["is_control"]]
    invalid = sum(sonnet_labels[row["record_id"]]["invalid_turn"] is True for row in controls)
    scores: dict[str, Any] = {}
    for reader, predictions in reader_predictions.items():
        scores[reader] = {
            "overall": _score_subset(population, sonnet_labels, predictions),
            "historical": _score_subset([r for r in population if r["source_group"] == "historical"], sonnet_labels, predictions),
            "fl_ask": _score_subset([r for r in population if r["source_group"] == "fl_ask"], sonnet_labels, predictions),
            "historical_by_run": {
                run: _score_subset([r for r in population if r["source_group"] == "historical" and r["run_id"] == run], sonnet_labels, predictions)
                for run in sorted({r["run_id"] for r in population if r["source_group"] == "historical"})
            },
        }
        named = [r for r in population if r.get("warning_form") in ("quote_move", "bare_warning")]
        if named:
            scores[reader]["warning_form_recall"] = {
                form: _score_subset([r for r in named if r["warning_form"] == form], sonnet_labels, predictions)["per_label"]["complaint_or_warning"]["recall"]
                for form in ("quote_move", "bare_warning")
            }
    if union_reader not in scores:
        raise ValueError(f"missing required union reader {union_reader!r}")
    union_transfer = scores[union_reader]["fl_ask"]["macro_f1_abstain_is_miss"]
    primary_verdict = "VOID_DECOY_CHECK" if invalid < 15 else ("NO_ACT_VIEW" if union_transfer < 0.60 else "ACT_VIEW_ADMISSIBLE")
    roy_agreement = None
    if roy_labels is not None:
        ids = sorted(set(roy_labels) & {r["record_id"] for r in population})
        roy_agreement = agreement(sonnet_labels, roy_labels, ids)
    if roy_labels is not None and human_agreement_waived:
        raise ValueError("Roy labels and the human-agreement waiver are mutually exclusive")
    stability = None
    robustness = None
    verdict = primary_verdict
    if second_model_labels is not None:
        _validate_gold(packet, second_model_labels)
        real_ids = [row["record_id"] for row in population]
        stability = model_stability(sonnet_labels, second_model_labels, real_ids)
        agreed = set(stability["agreed_ids"])
        agreed_population = [row for row in population if row["record_id"] in agreed]
        agreed_fl_ask = [row for row in agreed_population if row["source_group"] == "fl_ask"]
        agreed_score = _score_subset(agreed_fl_ask, sonnet_labels, reader_predictions[union_reader])
        agreed_macro = agreed_score["macro_f1_abstain_is_miss"] if agreed_fl_ask else None
        agreed_verdict = None if agreed_macro is None else ("NO_ACT_VIEW" if agreed_macro < 0.60 else "ACT_VIEW_ADMISSIBLE")
        robustness = {
            "method": "EXACT_LABEL_SET_AGREEMENT_SUBSET",
            "agreed_real_turns": len(agreed_population),
            "agreed_share": len(agreed_population) / len(population),
            "agreed_fl_ask_turns": len(agreed_fl_ask),
            "fl_ask_macro_f1_abstain_is_miss": agreed_macro,
            "threshold_verdict": agreed_verdict,
        }
        if invalid >= 15 and agreed_verdict != primary_verdict:
            verdict = "UNDECIDED_GOLD_SENSITIVE"
    return {
        "schema": "mercy.e2.result.v1",
        "status": (
            "COMPLETE"
            if roy_agreement is not None
            else "COMPLETE_WITH_HUMAN_AGREEMENT_UNAVAILABLE"
            if human_agreement_waived and second_model_labels is not None
            else "PENDING_SECOND_BLIND_PASS"
            if human_agreement_waived
            else "PENDING_ROY_40"
        ),
        "verdict": verdict,
        "primary_verdict": primary_verdict,
        "invalid_controls": {"marked_invalid": invalid, "total": len(controls), "passed": invalid >= 15},
        "union_reader": union_reader,
        "scores": scores,
        "roy_sonnet_agreement": roy_agreement,
        "model_model_stability": stability,
        "agreed_subset_robustness": robustness,
        "human_agreement": "UNAVAILABLE_ROY_WAIVER_PRE_LABEL" if human_agreement_waived else None,
        "limitations": ["LABELLER_ANCHORED_NO_HUMAN_ANCHOR"] if human_agreement_waived else [],
    }


def verify_freeze(freeze_path: Path, prereg_path: Path, predictions_path: Path, source_paths: list[Path]) -> None:
    freeze = json.loads(freeze_path.read_text(encoding="utf-8"))
    if freeze.get("schema") != "mercy.e2.freeze.v1" or freeze.get("status") != "FROZEN":
        raise RuntimeError("E2 freeze manifest is not FROZEN")
    if freeze.get("prereg_sha256") != sha256_path(prereg_path) or freeze.get("predictions_sha256") != sha256_path(predictions_path):
        raise RuntimeError("E2 preregistration or prediction hash mismatch")
    actual = {str(path): sha256_path(path) for path in source_paths}
    if freeze.get("corpus_hashes") != actual:
        raise RuntimeError("E2 corpus hashes do not match the freeze manifest")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--population", type=Path, required=True)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--reader-predictions", type=Path, required=True)
    parser.add_argument("--roy-labels", type=Path)
    parser.add_argument("--human-waiver", action="store_true")
    parser.add_argument("--second-labels", type=Path)
    parser.add_argument("--stability-amendment", type=Path)
    parser.add_argument("--freeze", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--source", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    load = lambda path: json.loads(path.read_text(encoding="utf-8"))  # noqa: E731
    verify_freeze(args.freeze, Path(__file__).with_name("PREREG_E2.md"), args.predictions, args.source)
    freeze_doc = load(args.freeze)
    if args.human_waiver and freeze_doc.get("human_agreement") != "UNAVAILABLE_ROY_WAIVER_PRE_LABEL":
        raise ValueError("E2 freeze manifest does not authorize the human-agreement waiver")
    labels_doc = load(args.labels)
    roy_doc = None if args.roy_labels is None else load(args.roy_labels)
    second_doc = None if args.second_labels is None else load(args.second_labels)
    if labels_doc.get("status") not in ("SEALED", "COMPLETE"):
        raise ValueError("Sonnet labels are not sealed")
    if roy_doc is not None and roy_doc.get("status") not in ("SEALED", "COMPLETE"):
        raise ValueError("Roy labels are not sealed")
    if second_doc is not None and second_doc.get("status") not in ("SEALED", "COMPLETE"):
        raise ValueError("second-model labels are not sealed")
    if second_doc is not None:
        if args.stability_amendment is None:
            raise ValueError("--stability-amendment is required with --second-labels")
        amendment = args.stability_amendment.read_text(encoding="utf-8")
        if "UNDECIDED_GOLD_SENSITIVE" not in amendment:
            raise ValueError("stability amendment does not contain the frozen robustness rule")
    reader_doc = load(args.reader_predictions)
    readers = {}
    for name, spec in reader_doc["readers"].items():
        if not spec.get("version"):
            raise ValueError(f"reader {name!r} has no version tag")
        readers[name] = spec["predictions"]
    result = score_e2(
        load(args.population), load(args.packet), labels_doc["labels"], readers,
        roy_labels=None if roy_doc is None else roy_doc["labels"],
        human_agreement_waived=args.human_waiver,
        second_model_labels=None if second_doc is None else second_doc["labels"],
    )
    result["input_sha256"] = {str(path): sha256_path(path) for path in (args.population, args.packet, args.labels, args.reader_predictions)}
    result["second_labels_sha256"] = sha256_path(args.second_labels) if args.second_labels else None
    result["stability_amendment_sha256"] = sha256_path(args.stability_amendment) if args.stability_amendment else None
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
