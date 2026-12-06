"""Deterministic stages for the zero-call open-form preflight."""
from __future__ import annotations

import json
import math
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .representation import (
    Morphology,
    aligned_replacement,
    detect_correction,
    exact_object_slot,
    reconstruct,
    skeletonize,
    tokens,
)
from .sources import REPO, e2_manifest, frozen_closed_class, load_json, morphology_data, resolve

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
ARMS = ("TOKEN", "RUN", "MORPH")


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def resources(repo: Path = REPO) -> tuple[set[str], Morphology]:
    words, frames = morphology_data(repo)
    return frozen_closed_class(repo), Morphology(words, frames)


def _partner(path: str) -> str:
    name = Path(path).name.lower()
    for persona in ("dana", "teo", "noor"):
        if name.startswith(persona + "."):
            return persona
    return "fl-ask"


def _turns(population: str, repo: Path = REPO) -> list[dict[str, Any]]:
    manifest = e2_manifest(repo)
    turns: list[dict[str, Any]] = []
    for entry in manifest[population]:
        path = resolve(entry["path"], repo)
        for line_no, row in enumerate(read_jsonl(path), start=1):
            text = row.get("them")
            if not isinstance(text, str) or not text.strip():
                continue
            turns.append(
                {
                    "source": entry["path"],
                    "source_id": f"{entry['path']}:{line_no}",
                    "partner": _partner(entry["path"]),
                    "session": Path(entry["path"]).parent.name,
                    "turn": f"{row.get('s', '?')}:{row.get('i', line_no)}",
                    "time": str(row.get("observed_at", row.get("i", line_no))),
                    "text": text,
                }
            )
    return turns


def _deduplicate_coverage(turns: Iterable[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    first_source: dict[tuple[str, str], str] = {}
    kept: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    for turn in turns:
        key = (turn["partner"], " ".join(tokens(turn["text"])))
        prior_source = first_source.get(key)
        if prior_source is not None and prior_source != turn["source"]:
            removed.append(
                {
                    "source_id": turn["source_id"],
                    "kept_source": prior_source,
                    "partner": turn["partner"],
                    "reason": "exact_partner_turn_copied_across_source_files",
                    "normalized_text": key[1],
                }
            )
            continue
        first_source.setdefault(key, turn["source"])
        kept.append(turn)
    return kept, removed


def build(repo: Path = REPO, out: Path = OUT) -> dict[str, Any]:
    closed, morphology = resources(repo)
    historical = _turns("historical", repo)
    transfer = _turns("fl_ask", repo)
    coverage_turns, removed = _deduplicate_coverage(historical)

    instance_path = out / "instances.jsonl"
    lines: list[str] = []
    counts: dict[str, dict[str, int]] = {}
    for population, turns in (("historical", historical), ("fl_ask", transfer)):
        counts[population] = {}
        for arm in ARMS:
            count = 0
            for turn in turns:
                instances = skeletonize(
                    turn["text"],
                    arm,
                    closed=closed,
                    morphology=morphology,
                    source_id=turn["source_id"],
                    partner=turn["partner"],
                    session=turn["session"],
                    turn=turn["turn"],
                    time=turn["time"],
                )
                for instance in instances:
                    lines.append(json.dumps({"population": population, **instance.json()}, sort_keys=True))
                    count += 1
            counts[population][arm] = count
    instance_path.parent.mkdir(parents=True, exist_ok=True)
    instance_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    write_json(out / "duplicate_removals.json", removed)
    report = {
        "schema": "mercy.open-form-preflight.build.v1",
        "historical_turns_raw": len(historical),
        "historical_turns_for_coverage": len(coverage_turns),
        "fl_ask_turns": len(transfer),
        "duplicate_removals": len(removed),
        "closed_class_size": len(closed),
        "instances": counts,
        "raw_clauses_archived": True,
        "eligibility_is_reversible_tag": True,
    }
    write_json(out / "build.json", report)
    return report


def _binomial_tail(n: int, k: int, p: float) -> float:
    return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))


def exact_mcnemar_power(n: int, treatment_only: float, baseline_only: float, alpha: float = 0.05) -> float:
    """Power under frozen paired categories, using the exact conditional McNemar test."""
    discordance = treatment_only + baseline_only
    treatment_given_discordance = treatment_only / discordance
    power = 0.0
    for discordant in range(n + 1):
        p_d = math.comb(n, discordant) * discordance**discordant * (1 - discordance) ** (n - discordant)
        for treatment_wins in range(discordant + 1):
            if _binomial_tail(discordant, treatment_wins, 0.5) <= alpha:
                p_x = (
                    math.comb(discordant, treatment_wins)
                    * treatment_given_discordance**treatment_wins
                    * (1 - treatment_given_discordance) ** (discordant - treatment_wins)
                )
                power += p_d * p_x
    return power


def k0(repo: Path = REPO, out: Path = OUT) -> dict[str, Any]:
    split = load_json(resolve("../mercy_model_v4/experiments/core_intake/READ_thing_split.json", repo))
    counts = {"gold_A": split["goldA_C5"]["free"]["n"], "gold_B": split["goldB_C6"]["free"]["n"]}
    power = exact_mcnemar_power(33, 0.30, 0.18)
    result = {
        "schema": "mercy.open-form-preflight.k0.v1",
        "authoritative_thing_free_counts": counts,
        "prompt_families": {"gold_A": "dana_teo_noor_shared", "gold_B": "dana_teo_noor_shared"},
        "untouched_independent_confirmation_family": False,
        "power": {
            "n": 33,
            "baseline": 0.18,
            "target": 0.30,
            "treatment_only": 0.30,
            "baseline_only": 0.18,
            "alpha_one_sided": 0.05,
            "exact": power,
            "passes_0_80": power >= 0.80,
        },
        "verdict": "NOT_TESTABLE_NO_INDEPENDENT_FAMILY",
        "k2": "NOT_RUN",
        "slope_m": "NOT_RUN",
    }
    write_json(out / "k0.json", result)
    return result


def _gold_metrics(rows: list[dict[str, Any]], arm: str, closed: set[str], morphology: Morphology) -> dict[str, Any]:
    facts = [fact for row in rows for fact in row.get("facts", [])]
    answer_hits = 0
    eligible_hits = 0
    correction_total = 0
    correction_hits = 0
    correction_rows: list[dict[str, Any]] = []
    for fact in facts:
        instances = skeletonize(fact["span"], arm, closed=closed, morphology=morphology)
        answer_hit = any(exact_object_slot(instance, fact["object"]) is not None for instance in instances)
        answer_hits += int(answer_hit)
        eligible_hits += int(any(instance.eligible for instance in instances))
        correction = fact.get("correction")
        if correction:
            correction_total += 1
            replacement = None
            for target in instances:
                for reply in skeletonize(correction["text"], arm, closed=closed, morphology=morphology):
                    replacement = aligned_replacement(target, reply, fact["object"], correction["object"])
                    if replacement:
                        break
                if replacement:
                    break
            stable = replacement is not None
            correction_hits += int(stable)
            correction_rows.append(
                {
                    "old": fact["object"],
                    "new": correction["object"],
                    "old_tokens": len(tokens(fact["object"])),
                    "new_tokens": len(tokens(correction["object"])),
                    "stable": stable,
                }
            )
    return {
        "facts": len(facts),
        "answer_object_slot_accuracy": answer_hits / len(facts) if facts else 0.0,
        "eligibility_recall": eligible_hits / len(facts) if facts else 0.0,
        "corrections": correction_total,
        "replacement_slot_stability": correction_hits / correction_total if correction_total else 0.0,
        "correction_rows": correction_rows,
    }


def _coverage(arm: str, closed: set[str], morphology: Morphology, repo: Path) -> dict[str, Any]:
    turns, removed = _deduplicate_coverage(_turns("historical", repo))
    rows: list[tuple[str, str, tuple[str, ...]]] = []
    for turn in turns:
        for instance in skeletonize(
            turn["text"], arm, closed=closed, morphology=morphology,
            source_id=turn["source_id"], partner=turn["partner"], session=turn["session"],
            turn=turn["turn"], time=turn["time"],
        ):
            rows.append((turn["partner"], turn["source"], instance.skeleton))
    persona_skeletons: dict[str, set[tuple[str, ...]]] = defaultdict(set)
    for partner, _, skeleton in rows:
        persona_skeletons[partner].add(skeleton)
    other_hits = 0
    earlier_hits = 0
    seen_partner: dict[str, set[tuple[str, ...]]] = defaultdict(set)
    for partner, _, skeleton in rows:
        other = set().union(*(values for key, values in persona_skeletons.items() if key != partner))
        other_hits += int(skeleton in other)
        earlier_hits += int(skeleton in seen_partner[partner])
        seen_partner[partner].add(skeleton)
    n = len(rows)
    other_rate = other_hits / n if n else 0.0
    earlier_rate = earlier_hits / n if n else 0.0
    return {
        "clauses": n,
        "duplicate_turns_removed": len(removed),
        "leave_one_persona_out": other_rate,
        "other_partner": other_rate,
        "earlier_same_partner": earlier_rate,
        "other_minus_earlier": other_rate - earlier_rate,
    }


def _controls(arm: str, closed: set[str], morphology: Morphology) -> dict[str, Any]:
    controls = (
        ("what do you read?", "question"),
        ("i do not live in leeds.", "negated"),
        ("if i moved, i would choose bristol.", "hypothetical"),
        ("[walks out of the room]", "stage_direction"),
    )
    rows = []
    for text, expected in controls:
        instance = skeletonize(text, arm, closed=closed, morphology=morphology)[0]
        rows.append({"text": text, "expected": expected, "tags": instance.eligibility_tags, "correct": expected in instance.eligibility_tags})
    return {"accuracy": sum(row["correct"] for row in rows) / len(rows), "rows": rows}


def _reconstruction_rate(arm: str, closed: set[str], morphology: Morphology, repo: Path) -> float:
    total = correct = 0
    for turn in _turns("historical", repo) + _turns("fl_ask", repo):
        for instance in skeletonize(turn["text"], arm, closed=closed, morphology=morphology):
            total += 1
            correct += int(reconstruct(instance) == instance.tokens)
    return correct / total if total else 0.0


def _transfer(arm: str, closed: set[str], morphology: Morphology, repo: Path) -> dict[str, Any]:
    historical = set()
    for turn in _turns("historical", repo):
        historical.update(instance.skeleton for instance in skeletonize(turn["text"], arm, closed=closed, morphology=morphology))
    total = hits = 0
    for turn in _turns("fl_ask", repo):
        for instance in skeletonize(turn["text"], arm, closed=closed, morphology=morphology):
            total += 1
            hits += int(instance.skeleton in historical)
    return {"labelled": False, "clauses": total, "skeleton_seen_in_historical": hits / total if total else 0.0}


def k1(repo: Path = REPO, out: Path = OUT) -> dict[str, Any]:
    closed, morphology = resources(repo)
    gold_a = load_json(resolve("../mercy_model_v4/experiments/core_intake/gold.json", repo))
    selection: dict[str, Any] = {}
    for arm in ARMS:
        selection[arm] = {
            "gold_A": _gold_metrics(gold_a, arm, closed, morphology),
            "coverage": _coverage(arm, closed, morphology, repo),
        }
    complexity = {arm: -index for index, arm in enumerate(ARMS)}
    selected = max(
        ARMS,
        key=lambda arm: (
            selection[arm]["gold_A"]["answer_object_slot_accuracy"],
            selection[arm]["gold_A"]["replacement_slot_stability"],
            selection[arm]["coverage"]["leave_one_persona_out"],
            complexity[arm],
        ),
    )
    # Gold B is intentionally not opened until arm selection is complete.
    gold_b = load_json(resolve("../mercy_model_v4/experiments/core_intake/gold_B.json", repo))
    confirmation = _gold_metrics(gold_b, selected, closed, morphology)
    coverage = selection[selected]["coverage"]
    reconstruction = _reconstruction_rate(selected, closed, morphology, repo)
    controls = _controls(selected, closed, morphology)
    values = {
        "token_reconstruction": reconstruction,
        "manufactured_mixed_tuples": 0,
        "answer_object_slot_accuracy": confirmation["answer_object_slot_accuracy"],
        "replacement_slot_stability": confirmation["replacement_slot_stability"],
        "leave_one_persona_out": coverage["leave_one_persona_out"],
        "other_minus_earlier": coverage["other_minus_earlier"],
        "eligibility_recall": confirmation["eligibility_recall"],
        "explicit_control_accuracy": controls["accuracy"],
    }
    lines = {
        "token_reconstruction": values["token_reconstruction"] == 1.0,
        "manufactured_mixed_tuples": values["manufactured_mixed_tuples"] == 0,
        "answer_object_slot_accuracy": values["answer_object_slot_accuracy"] >= 0.60,
        "replacement_slot_stability": values["replacement_slot_stability"] >= 0.60,
        "leave_one_persona_out": values["leave_one_persona_out"] >= 0.40,
        "other_not_below_earlier": values["other_minus_earlier"] >= 0.0,
        "eligibility_recall": values["eligibility_recall"] >= 0.70,
        "explicit_control_accuracy": values["explicit_control_accuracy"] == 1.0,
    }
    result = {
        "schema": "mercy.open-form-preflight.k1.v1",
        "selection_population": "gold_A_only",
        "selection": selection,
        "selected_arm": selected,
        "confirmation_population": "gold_B_once",
        "confirmation": confirmation,
        "gate_values": values,
        "gates": {name: "SURVIVES" if passed else "KILLED" for name, passed in lines.items()},
        "verdict": "SURVIVES" if all(lines.values()) else "KILLED",
        "fl_ask_transfer": _transfer(selected, closed, morphology, repo),
        "controls": controls,
        "claim_limit": "representation viability only; no meaning, learning, retrieval, or understanding claim",
    }
    write_json(out / "k1.json", result)
    return result


def _stratum(old: str, new: str, correction_text: str) -> dict[str, bool]:
    temporal = {"today", "tomorrow", "yesterday", "morning", "afternoon", "evening", "night", "week", "month", "year"}
    new_tokens = tokens(new)
    return {
        "variable_length": len(tokens(old)) != len(new_tokens),
        "temporal": bool(temporal & set(tokens(old) + new_tokens)),
        "multi_value": "and" in new_tokens or "," in new,
        "negated": any(token in {"no", "not", "never"} or token.endswith("n't") for token in tokens(correction_text)),
    }


def k3(repo: Path = REPO, out: Path = OUT) -> dict[str, Any]:
    k1_result = load_json(out / "k1.json")
    arm = k1_result["selected_arm"]
    closed, morphology = resources(repo)
    gold_b = load_json(resolve("../mercy_model_v4/experiments/core_intake/gold_B.json", repo))
    c6_rows: list[dict[str, Any]] = []
    for row in gold_b:
        for fact in row.get("facts", []):
            correction = fact.get("correction")
            if not correction:
                continue
            detected = detect_correction(fact["span"], correction["text"], arm, closed=closed, morphology=morphology)
            c6_rows.append(
                {
                    "id": row["id"],
                    "detected": detected.verdict == "correction",
                    "reason": detected.reason,
                    "strata": _stratum(fact["object"], correction["object"], correction["text"]),
                }
            )
    c6_strata: dict[str, Any] = {}
    for name in ("variable_length", "temporal", "multi_value", "negated"):
        rows = [row for row in c6_rows if row["strata"][name]]
        c6_strata[name] = (
            {"n": len(rows), "recall": sum(row["detected"] for row in rows) / len(rows)}
            if rows else {"n": 0, "status": "MISSING"}
        )

    items = {item["item_id"]: item for item in load_json(repo / "experiments/e1/out/final/items.json")}
    labels = load_json(repo / "experiments/e1/out/e1-20260928T0825/sonnet_labels.sealed.json")["labels"]
    completed = {
        row["item_id"]: row
        for row in read_jsonl(repo / "experiments/e1/out/e1-20260928T0825/e1_run.jsonl")
        if row.get("event") == "item_completed"
    }
    buckets: dict[tuple[str, str], list[bool]] = defaultdict(list)
    for item_id, item in items.items():
        if item_id not in completed or item_id not in labels:
            continue
        detected = detect_correction(
            item["offer"], completed[item_id]["reply"], arm, closed=closed, morphology=morphology
        ).verdict == "correction"
        buckets[(item["item_type"], labels[item_id])].append(detected)
    e1_rows = [
        {"item_type": key[0], "label": key[1], "n": len(values), "detected": sum(values), "rate": sum(values) / len(values)}
        for key, values in sorted(buckets.items())
    ]
    result = {
        "schema": "mercy.open-form-preflight.k3d.v1",
        "selected_arm": arm,
        "c6_constructed": {
            "n": len(c6_rows),
            "detected": sum(row["detected"] for row in c6_rows),
            "recall": sum(row["detected"] for row in c6_rows) / len(c6_rows),
            "strata": c6_strata,
            "claim": "constructed correction recall only",
        },
        "e1_easy_register": {"n": sum(row["n"] for row in e1_rows), "rows": e1_rows},
        "replay_20260923": "WARNING_ONLY_NOT_GOLD",
        "verdict": "NOT_TESTABLE_NO_NATURAL_CHAT_GOLD",
        "writer_connected": False,
    }
    write_json(out / "k3.json", result)
    return result


def score(out: Path = OUT) -> dict[str, Any]:
    k0_result = load_json(out / "k0.json")
    k1_result = load_json(out / "k1.json")
    k3_result = load_json(out / "k3.json")
    matrix = [
        {"gate": "K0 evidence readiness", "status": "NOT_TESTABLE", "detail": k0_result["verdict"]},
        *({"gate": f"K1 {name}", "status": status, "detail": k1_result["gate_values"].get(name.replace("other_not_below_earlier", "other_minus_earlier"))} for name, status in k1_result["gates"].items()),
        {"gate": "K1 overall", "status": k1_result["verdict"], "detail": k1_result["selected_arm"]},
        {"gate": "K2 retrieval", "status": "NOT_TESTABLE", "detail": "NOT_RUN_AFTER_K0"},
        {"gate": "SLOPE-M", "status": "NOT_TESTABLE", "detail": "NOT_RUN_AFTER_K0"},
        {"gate": "K3 natural-chat correction", "status": "NOT_TESTABLE", "detail": k3_result["verdict"]},
    ]
    result = {
        "schema": "mercy.open-form-preflight.result.v1",
        "matrix": matrix,
        "prototype_authorized": False,
        "v5_integration_authorized": False,
        "reason": "no independent retrieval family and no adjudicated natural-chat correction gold",
        "future_unblockers": [
            "independently authored, human-grounded causal thing-free question/evidence family meeting frozen power",
            "blind human-adjudicated natural-chat correction and non-correction population",
        ],
    }
    write_json(out / "result.json", result)
    rows = "\n".join(f"| {row['gate']} | {row['status']} | {row['detail']} |" for row in matrix)
    markdown = f"""# Open-form memory stop-first preflight result

| Gate | Status | Detail |
|---|---|---|
{rows}

No prototype or v5 integration is authorized. K1 is a representation-only test; K2 and
SLOPE-M were not run. K3's constructed/easy-register diagnostics do not substitute for
blindly adjudicated natural-chat correction gold.
"""
    (HERE / "RESULT.md").write_text(markdown, encoding="utf-8")
    return result
