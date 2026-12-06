"""Paired identity-association metrics and frozen diagnostic conclusions."""

from __future__ import annotations

import math
import random
from collections import defaultdict

from .schema import Arm, ArmOutcome, AssociationAction, Trajectory


def _predicted_identity(action: AssociationAction) -> str:
    return action.slot_id or f"missing:{action.mention_id}:{action.kind}"


def action_correct(mention, action: AssociationAction) -> bool:
    if mention.expected_action == "abstain":
        return action.kind == "abstain"
    if mention.expected_action == "new":
        return action.kind == "new"
    return action.kind == "known" and action.slot_id == mention.gold_slot_id


def arm_metrics(
    trajectories: tuple[Trajectory, ...],
    outcomes: dict[str, ArmOutcome],
) -> dict[str, float | int]:
    total = correct = false_splits = false_merges = switches = 0
    known_total = known_correct = new_total = new_correct = abstain_total = abstain_correct = 0
    cluster_tp = cluster_fp = cluster_fn = 0
    per_case_correct: dict[str, bool] = {}
    for case in trajectories:
        outcome = outcomes[case.case_id]
        action_by_id = {item.mention_id: item for item in outcome.actions}
        mention_actions = [(mention, action_by_id[mention.mention_id]) for mention in case.mentions]
        flags = [action_correct(mention, action) for mention, action in mention_actions]
        for (mention, _), flag in zip(mention_actions, flags, strict=True):
            if mention.expected_action == "known":
                known_total += 1
                known_correct += int(flag)
            elif mention.expected_action == "new":
                new_total += 1
                new_correct += int(flag)
            else:
                abstain_total += 1
                abstain_correct += int(flag)
        total += len(flags)
        correct += sum(flags)
        per_case_correct[case.case_id] = all(flags)
        associable = [item for item in mention_actions if item[0].gold_slot_id is not None]
        for left_index, (left_mention, left_action) in enumerate(associable):
            for right_mention, right_action in associable[left_index + 1 :]:
                gold_same = left_mention.gold_slot_id == right_mention.gold_slot_id
                predicted_same = _predicted_identity(left_action) == _predicted_identity(right_action)
                cluster_tp += int(gold_same and predicted_same)
                cluster_fp += int(not gold_same and predicted_same)
                cluster_fn += int(gold_same and not predicted_same)
                false_splits += int(gold_same and not predicted_same)
                false_merges += int(not gold_same and predicted_same)
        last_by_gold: dict[str, str] = {}
        for mention, action in associable:
            assert mention.gold_slot_id is not None
            predicted = _predicted_identity(action)
            switches += int(
                mention.gold_slot_id in last_by_gold
                and last_by_gold[mention.gold_slot_id] != predicted
            )
            last_by_gold[mention.gold_slot_id] = predicted
    pair_precision = cluster_tp / max(1, cluster_tp + cluster_fp)
    pair_recall = cluster_tp / max(1, cluster_tp + cluster_fn)
    return {
        "mentions": total,
        "association_accuracy": correct / max(1, total),
        "known_attachment_accuracy": known_correct / max(1, known_total),
        "new_nil_accuracy": new_correct / max(1, new_total),
        "abstention_accuracy": abstain_correct / max(1, abstain_total),
        "false_splits": false_splits,
        "false_merges": false_merges,
        "identity_switches": switches,
        "pairwise_cluster_precision": pair_precision,
        "pairwise_cluster_recall": pair_recall,
        "pairwise_cluster_f1": 2 * pair_precision * pair_recall / max(1e-12, pair_precision + pair_recall),
        "case_accuracy": sum(per_case_correct.values()) / max(1, len(per_case_correct)),
        "mean_prompt_tokens": sum(
            outcome.prompt_tokens or 0 for outcome in outcomes.values()
        ) / max(1, sum(outcome.prompt_tokens is not None for outcome in outcomes.values())),
        "mean_latency_ms": sum(outcome.latency_ms or 0 for outcome in outcomes.values())
        / max(1, sum(outcome.latency_ms is not None for outcome in outcomes.values())),
    }


def exact_mcnemar(left: list[bool], right: list[bool]) -> dict[str, float | int]:
    if len(left) != len(right):
        raise ValueError("paired McNemar vectors must have equal length")
    left_only = sum(a and not b for a, b in zip(left, right, strict=True))
    right_only = sum(b and not a for a, b in zip(left, right, strict=True))
    discordant = left_only + right_only
    if not discordant:
        p_value = 1.0
    else:
        smaller = min(left_only, right_only)
        tail = sum(math.comb(discordant, value) for value in range(smaller + 1)) / 2**discordant
        p_value = min(1.0, 2 * tail)
    return {"left_only": left_only, "right_only": right_only, "p_value": p_value}


def paired_bootstrap_interval(
    left: list[float],
    right: list[float],
    *,
    seed: int = 20260903,
    samples: int = 10_000,
) -> tuple[float, float]:
    if len(left) != len(right) or not left:
        raise ValueError("paired bootstrap requires equal non-empty vectors")
    rng = random.Random(seed)
    differences = []
    for _ in range(samples):
        indexes = [rng.randrange(len(left)) for _ in left]
        differences.append(
            sum(left[index] - right[index] for index in indexes) / len(indexes)
        )
    differences.sort()
    return differences[int(samples * 0.025)], differences[min(samples - 1, int(samples * 0.975))]


def evaluate(
    trajectories: tuple[Trajectory, ...],
    outcomes_by_arm: dict[Arm, dict[str, ArmOutcome]],
    retrieval_recall: float,
) -> dict:
    metrics = {
        arm: arm_metrics(trajectories, outcomes_by_arm[arm]) for arm in outcomes_by_arm
    }
    correctness: dict[Arm, list[bool]] = defaultdict(list)
    case_scores: dict[Arm, list[float]] = defaultdict(list)
    style_scores: dict[Arm, dict[str, list[bool]]] = defaultdict(lambda: defaultdict(list))
    scale_scores: dict[Arm, dict[int, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for case in trajectories:
        for arm, arm_outcomes in outcomes_by_arm.items():
            action_by_id = {item.mention_id: item for item in arm_outcomes[case.case_id].actions}
            flags = [action_correct(item, action_by_id[item.mention_id]) for item in case.mentions]
            correctness[arm].append(all(flags))
            case_scores[arm].append(sum(flags) / max(1, len(flags)))
            style_scores[arm][case.schema_style].extend(flags)
            scale_scores[arm][case.catalog_size].extend(flags)
    mcnemar = exact_mcnemar(correctness["full_index"], correctness["free_label"])
    bootstrap = paired_bootstrap_interval(case_scores["full_index"], case_scores["free_label"])
    full = metrics["full_index"]
    free = metrics["free_label"]
    retrieved = metrics["retrieved_top8"]
    oracle = metrics["oracle_top8"]
    full_64 = sum(scale_scores["full_index"][64]) / max(1, len(scale_scores["full_index"][64]))
    retrieved_64 = sum(scale_scores["retrieved_top8"][64]) / max(
        1, len(scale_scores["retrieved_top8"][64])
    )
    canonical = sum(style_scores["full_index"]["canonical"]) / max(
        1, len(style_scores["full_index"]["canonical"])
    )
    variant = sum(style_scores["full_index"]["sgdx_v5"]) / max(
        1, len(style_scores["full_index"]["sgdx_v5"])
    )
    indexing_helpful = (
        full["association_accuracy"] > free["association_accuracy"]
        and full["false_splits"] + full["false_merges"]
        < free["false_splits"] + free["false_merges"]
        and mcnemar["p_value"] <= 0.05
    )
    conclusions = {
        "INDEXING_HELPFUL": indexing_helpful,
        "RETRIEVAL_READY": retrieval_recall >= 0.95 and full_64 - retrieved_64 <= 0.03,
        "RETRIEVAL_BOTTLENECK": (
            oracle["association_accuracy"] - retrieved["association_accuracy"] >= 0.10
        ),
        "SELECTOR_BOTTLENECK": oracle["association_accuracy"] < 0.90,
        "SCHEMA_SENSITIVE": canonical - variant > 0.05,
    }
    if not indexing_helpful:
        recommendation = "DO_NOT_PRODUCTIONIZE_V6_IDENTITY_SEAM"
    elif conclusions["RETRIEVAL_READY"]:
        recommendation = "BUILD_EXPERIMENTAL_OPAQUE_ID_SHORTLIST_SEAM"
    elif conclusions["RETRIEVAL_BOTTLENECK"]:
        recommendation = "IMPROVE_DISPOSABLE_RETRIEVER_ONLY"
    else:
        recommendation = "TEST_PAIRWISE_CLASSIFIER_OR_CLARIFICATION"
    return {
        "arm_metrics": metrics,
        "retrieval_recall_at_8": retrieval_recall,
        "mcnemar_full_index_vs_free_label": mcnemar,
        "bootstrap_full_index_minus_free_label": list(bootstrap),
        "schema_style_full_index": {"canonical": canonical, "sgdx_v5": variant},
        "catalog_64_accuracy": {"full_index": full_64, "retrieved_top8": retrieved_64},
        "conclusions": conclusions,
        "build_recommendation": recommendation,
    }
