"""Frozen metrics, paired statistics, validity checks, and verdicts."""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
from collections import Counter
from pathlib import Path

ARMS = ("raw_oracle", "lww", "mercy")
EXPECTED_ROWS = 78
BOOTSTRAP_REPS = 10_000
SEED = 20260825


def normalise(text: str | None) -> str:
    if not text:
        return ""
    value = re.sub(r"[^\w\s]", " ", text.lower())
    return re.sub(r"\s+", " ", value).strip()


def token_f1(prediction: str | None, gold: str) -> float:
    pred, ref = normalise(prediction).split(), normalise(gold).split()
    if not pred or not ref:
        return float(pred == ref)
    overlap = sum((Counter(pred) & Counter(ref)).values())
    if not overlap:
        return 0.0
    precision, recall = overlap / len(pred), overlap / len(ref)
    return 2 * precision * recall / (precision + recall)


def exact_mcnemar(mercy_wins: int, lww_wins: int) -> float:
    if mercy_wins < 0 or lww_wins < 0:
        raise ValueError("discordant counts must be non-negative")
    n = mercy_wins + lww_wins
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, index) for index in range(min(mercy_wins, lww_wins) + 1))
    return min(1.0, 2.0 * tail / (2 ** n))


def paired_bootstrap_interval(
    mercy: list[bool],
    lww: list[bool],
    *,
    reps: int = BOOTSTRAP_REPS,
    seed: int = SEED,
) -> tuple[float, float]:
    if len(mercy) != len(lww) or not mercy:
        raise ValueError("paired non-empty labels are required")
    if reps < 100:
        raise ValueError("bootstrap requires at least 100 resamples")
    rng = random.Random(seed)
    n = len(mercy)
    deltas = []
    for _ in range(reps):
        indices = (rng.randrange(n) for _ in range(n))
        deltas.append(sum(int(mercy[i]) - int(lww[i]) for i in indices) / n)
    deltas.sort()
    return deltas[int(0.025 * reps)], deltas[int(0.975 * reps) - 1]


def classify_verdict(
    *,
    valid: bool,
    memory_divergences: int,
    mercy_wins: int,
    lww_wins: int,
    delta: float,
    p_value: float,
) -> dict:
    if not valid:
        return {"capability": "INVALID", "mechanism": "INVALID"}
    capability = "EXTERNALLY_MEASURED"
    if memory_divergences < 10:
        mechanism = "MECHANISM_NOT_EXERCISED"
    elif delta > 0 and mercy_wins > lww_wins and p_value <= 0.05:
        mechanism = "BENEFIT_SUPPORTED"
    elif delta < 0 and lww_wins > mercy_wins and p_value <= 0.05:
        mechanism = "HARM_SUPPORTED"
    else:
        mechanism = "INCONCLUSIVE"
    return {"capability": capability, "mechanism": mechanism}


def classify_exploratory_verdict(
    *,
    valid: bool,
    memory_divergences: int,
    mercy_wins: int,
    lww_wins: int,
    delta: float,
    p_value: float,
) -> dict:
    """Apply the frozen paired criteria without producing official claims."""
    if not valid:
        return {"capability_status": "INVALID", "mechanism_verdict": "INVALID"}
    if memory_divergences < 10:
        mechanism = "MECHANISM_NOT_EXERCISED"
    elif delta > 0 and mercy_wins > lww_wins and p_value <= 0.05:
        mechanism = "EXPLORATORY_BENEFIT_SIGNAL"
    elif delta < 0 and lww_wins > mercy_wins and p_value <= 0.05:
        mechanism = "EXPLORATORY_HARM_SIGNAL"
    else:
        mechanism = "INCONCLUSIVE"
    return {
        "capability_status": "EXPLORATORY_MEASURED",
        "mechanism_verdict": mechanism,
    }


def write_frozen_jsonl(path: Path, rows: list[dict]) -> str:
    data = b"".join(
        (json.dumps(row, ensure_ascii=True, sort_keys=True) + "\n").encode()
        for row in rows
    )
    digest = hashlib.sha256(data).hexdigest()
    if path.exists():
        if path.read_bytes() != data:
            raise FileExistsError(f"refusing to overwrite frozen artifact: {path}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    marker = path.with_suffix(path.suffix + ".sha256")
    marker_data = (digest + "\n").encode()
    if marker.exists() and marker.read_bytes() != marker_data:
        raise FileExistsError(f"refusing to overwrite frozen hash: {marker}")
    if not marker.exists():
        marker.write_bytes(marker_data)
    return digest


def score_run(
    references: list[dict],
    hypotheses: dict[str, list[dict]],
    labels: dict[str, list[dict]],
    *,
    memory_divergences: int,
    validity_failures: list[str] | None = None,
) -> dict:
    if len(references) != EXPECTED_ROWS:
        raise ValueError(f"expected {EXPECTED_ROWS} references")
    ref_by_id = {str(row["question_id"]): row for row in references}
    official: dict[str, list[bool | None]] = {}
    deterministic: dict[str, dict] = {}
    for arm in ARMS:
        arm_hypotheses = hypotheses.get(arm, [])
        arm_labels = labels.get(arm, [])
        if len(arm_hypotheses) != EXPECTED_ROWS or len(arm_labels) != EXPECTED_ROWS:
            raise ValueError(f"arm {arm} must have 78 hypotheses and labels")
        hyp_by_id = {str(row["question_id"]): row["hypothesis"] for row in arm_hypotheses}
        label_by_id = {str(row["question_id"]): row.get("label") for row in arm_labels}
        if any(label is not None and not isinstance(label, bool) for label in label_by_id.values()):
            raise TypeError(f"arm {arm} labels must be bool or None")
        if set(hyp_by_id) != set(ref_by_id) or set(label_by_id) != set(ref_by_id):
            raise ValueError(f"arm {arm} question ids do not match references")
        ordered_ids = sorted(ref_by_id)
        official[arm] = [label_by_id[qid] for qid in ordered_ids]
        predictions = [hyp_by_id[qid] for qid in ordered_ids]
        gold = [str(ref_by_id[qid]["answer"]) for qid in ordered_ids]
        valid_labels = [label for label in official[arm] if label is not None]
        deterministic[arm] = {
            "official_accuracy": (
                sum(valid_labels) / EXPECTED_ROWS
                if len(valid_labels) == EXPECTED_ROWS
                else None
            ),
            "exact_match": sum(normalise(p) == normalise(g) for p, g in zip(predictions, gold, strict=True)) / EXPECTED_ROWS,
            "token_f1": sum(token_f1(p, g) for p, g in zip(predictions, gold, strict=True)) / EXPECTED_ROWS,
            "abstention_rate": sum(not normalise(p) for p in predictions) / EXPECTED_ROWS,
        }

    mercy_optional, lww_optional = official["mercy"], official["lww"]
    paired_complete = all(label is not None for label in mercy_optional + lww_optional)
    mercy_labels = [bool(label) for label in mercy_optional]
    lww_labels = [bool(label) for label in lww_optional]
    mercy_wins = sum(
        mercy_label and not lww_label
        for mercy_label, lww_label in zip(mercy_labels, lww_labels, strict=True)
    ) if paired_complete else 0
    lww_wins = sum(
        lww_label and not mercy_label
        for mercy_label, lww_label in zip(mercy_labels, lww_labels, strict=True)
    ) if paired_complete else 0
    mercy_accuracy = deterministic["mercy"]["official_accuracy"]
    lww_accuracy = deterministic["lww"]["official_accuracy"]
    delta = (
        mercy_accuracy - lww_accuracy
        if isinstance(mercy_accuracy, float) and isinstance(lww_accuracy, float)
        else 0.0
    )
    p_value = exact_mcnemar(mercy_wins, lww_wins) if paired_complete else 1.0
    failures = list(validity_failures or [])
    verdict = classify_verdict(
        valid=not failures,
        memory_divergences=memory_divergences,
        mercy_wins=mercy_wins,
        lww_wins=lww_wins,
        delta=delta,
        p_value=p_value,
    )
    return {
        "metrics": deterministic,
        "primary_comparison": {
            "delta_mercy_minus_lww": delta,
            "memory_divergences": memory_divergences,
            "mercy_discordant_wins": mercy_wins,
            "lww_discordant_wins": lww_wins,
            "mcnemar_exact_p": p_value,
            "bootstrap_95_interval": (
                list(paired_bootstrap_interval(mercy_labels, lww_labels))
                if paired_complete
                else None
            ),
        },
        "validity_failures": failures,
        "verdict": verdict,
    }


def score_exploratory_run(
    references: list[dict],
    hypotheses: dict[str, list[dict]],
    labels: dict[str, list[dict]],
    *,
    memory_divergences: int,
    validity_failures: list[str] | None = None,
) -> dict:
    """Score Ollama self-judgments under explicitly non-official field names."""
    if len(references) != EXPECTED_ROWS:
        raise ValueError(f"expected {EXPECTED_ROWS} references")
    ref_by_id = {str(row["question_id"]): row for row in references}
    judged: dict[str, list[bool | None]] = {}
    metrics: dict[str, dict] = {}
    ordered_ids = sorted(ref_by_id)
    for arm in ARMS:
        arm_hypotheses = hypotheses.get(arm, [])
        arm_labels = labels.get(arm, [])
        if len(arm_hypotheses) != EXPECTED_ROWS or len(arm_labels) != EXPECTED_ROWS:
            raise ValueError(f"arm {arm} must have 78 hypotheses and labels")
        hyp_by_id = {str(row["question_id"]): row["hypothesis"] for row in arm_hypotheses}
        label_by_id = {str(row["question_id"]): row.get("label") for row in arm_labels}
        if any(
            label is not None and not isinstance(label, bool)
            for label in label_by_id.values()
        ):
            raise TypeError(f"arm {arm} labels must be bool or None")
        if set(hyp_by_id) != set(ref_by_id) or set(label_by_id) != set(ref_by_id):
            raise ValueError(f"arm {arm} question ids do not match references")
        judged[arm] = [label_by_id[qid] for qid in ordered_ids]
        predictions = [str(hyp_by_id[qid]) for qid in ordered_ids]
        gold = [str(ref_by_id[qid]["answer"]) for qid in ordered_ids]
        valid_labels = [label for label in judged[arm] if label is not None]
        metrics[arm] = {
            "exploratory_judge_accuracy": (
                sum(valid_labels) / EXPECTED_ROWS
                if len(valid_labels) == EXPECTED_ROWS
                else None
            ),
            "exact_match": sum(
                normalise(prediction) == normalise(answer)
                for prediction, answer in zip(predictions, gold, strict=True)
            )
            / EXPECTED_ROWS,
            "token_f1": sum(
                token_f1(prediction, answer)
                for prediction, answer in zip(predictions, gold, strict=True)
            )
            / EXPECTED_ROWS,
            "abstention_rate": sum(not normalise(prediction) for prediction in predictions)
            / EXPECTED_ROWS,
        }

    mercy_optional = judged["mercy"]
    lww_optional = judged["lww"]
    paired_complete = all(label is not None for label in mercy_optional + lww_optional)
    mercy_labels = [bool(label) for label in mercy_optional]
    lww_labels = [bool(label) for label in lww_optional]
    mercy_wins = (
        sum(
            mercy_label and not lww_label
            for mercy_label, lww_label in zip(mercy_labels, lww_labels, strict=True)
        )
        if paired_complete
        else 0
    )
    lww_wins = (
        sum(
            lww_label and not mercy_label
            for mercy_label, lww_label in zip(mercy_labels, lww_labels, strict=True)
        )
        if paired_complete
        else 0
    )
    mercy_accuracy = metrics["mercy"]["exploratory_judge_accuracy"]
    lww_accuracy = metrics["lww"]["exploratory_judge_accuracy"]
    delta = (
        mercy_accuracy - lww_accuracy
        if isinstance(mercy_accuracy, float) and isinstance(lww_accuracy, float)
        else 0.0
    )
    p_value = exact_mcnemar(mercy_wins, lww_wins) if paired_complete else 1.0
    failures = list(validity_failures or [])
    verdict = classify_exploratory_verdict(
        valid=not failures,
        memory_divergences=memory_divergences,
        mercy_wins=mercy_wins,
        lww_wins=lww_wins,
        delta=delta,
        p_value=p_value,
    )
    return {
        "metrics": metrics,
        "primary_comparison": {
            "delta_mercy_minus_lww": delta,
            "memory_divergences": memory_divergences,
            "mercy_discordant_wins": mercy_wins,
            "lww_discordant_wins": lww_wins,
            "mcnemar_exact_p": p_value,
            "bootstrap_95_interval": (
                list(paired_bootstrap_interval(mercy_labels, lww_labels))
                if paired_complete
                else None
            ),
        },
        "validity_failures": failures,
        "verdict": verdict,
    }
