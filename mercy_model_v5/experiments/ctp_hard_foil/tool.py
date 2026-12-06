"""Zero-call CTP hard-foil development and confirmation runner."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

from experiments.ctp_hard_foil.model import CTPModel, tokens
from experiments.integrity import (
    assert_design_freeze,
    assert_freeze,
    assert_source_manifest,
    write_json,
)
from mercy_v5.retrieval import PoolRow, _SparseIndex, load_adjacency_pool
from mercy_v5.text import normalize, response_family

HERE = Path(__file__).resolve().parent
SEED = 20260930
ALIGNMENTS = ("mean", "max", "softmax", "last_sentence")
ALPHAS = (0.75, 1.0, 1.25, 1.5)
K_VALUES = (10, 20, 50, 100)
CHANCE_MRR = sum(1 / rank for rank in range(1, 22)) / 21


def _fold_key(row: PoolRow) -> str:
    corpus = "empatheticdialogues" if row.corpus == "empatheticdialogues" else row.corpus
    return f"{corpus}|{row.dialogue_id}"


def _sample_key(row: PoolRow) -> str:
    value = f"{SEED}|{row.corpus}|{row.dialogue_id}|{row.turn_idx}".encode()
    return hashlib.sha256(value).hexdigest()


def _near_duplicate(left: str, right: str) -> bool:
    if normalize(left) == normalize(right):
        return True
    left_tokens, right_tokens = tokens(left), tokens(right)
    if len(left_tokens) < 5 or len(right_tokens) < 5:
        return False
    left_shingles = set(zip(*(left_tokens[index:] for index in range(5)), strict=False))
    right_shingles = set(zip(*(right_tokens[index:] for index in range(5)), strict=False))
    union = left_shingles | right_shingles
    return bool(union) and len(left_shingles & right_shingles) / len(union) >= 0.90


def _length_band(text: str) -> str:
    length = len(tokens(text))
    if length <= 5:
        return "0-5"
    if length <= 10:
        return "6-10"
    if length <= 20:
        return "11-20"
    return "21+"


def _rank(target: float, foils: list[float]) -> int:
    return 1 + sum(score >= target for score in foils)


def _spearman(left: list[int], right: list[int]) -> float:
    if len(left) != len(right) or len(left) < 2:
        return 1.0
    mean_left = sum(left) / len(left)
    mean_right = sum(right) / len(right)
    numerator = sum((a - mean_left) * (b - mean_right) for a, b in zip(left, right, strict=True))
    denom_left = math.sqrt(sum((a - mean_left) ** 2 for a in left))
    denom_right = math.sqrt(sum((b - mean_right) ** 2 for b in right))
    return numerator / (denom_left * denom_right) if denom_left and denom_right else 1.0


def _bootstrap_mrr(items: list[dict[str, object]], seed: int, draws: int = 2000) -> list[float]:
    by_dialogue: dict[str, list[float]] = defaultdict(list)
    for item in items:
        by_dialogue[str(item["dialogue_id"])].append(1.0 / int(item["rank"]))
    groups = sorted(by_dialogue)
    rng = random.Random(seed)
    values = []
    for _ in range(draws):
        sample = [rng.choice(groups) for _group in groups]
        observations = [value for group in sample for value in by_dialogue[group]]
        values.append(sum(observations) / len(observations))
    values.sort()
    return [values[int(0.025 * draws)], values[min(draws - 1, int(0.975 * draws))]]


def _reference_bank(
    rows: list[PoolRow],
    candidate: PoolRow,
    query: PoolRow,
    maximum: int = 100,
) -> list[str]:
    if not rows:
        raise RuntimeError("reference-bank stratum is empty")
    digest = hashlib.sha256(f"ref|{SEED}|{candidate.source_id}".encode()).digest()
    start = int.from_bytes(digest[:8], "big") % len(rows)
    step = int.from_bytes(digest[8:16], "big") % len(rows) or 1
    while math.gcd(step, len(rows)) != 1:
        step = (step + 1) % len(rows) or 1
    output: list[str] = []
    for offset in range(len(rows)):
        row = rows[(start + offset * step) % len(rows)]
        if row.dialogue_id in {query.dialogue_id, candidate.dialogue_id}:
            continue
        if _near_duplicate(row.context, query.context):
            continue
        output.append(row.context)
        if len(output) == maximum:
            return output
    raise RuntimeError(f"reference bank has only {len(output)} eligible rows")


def _hard_foils(
    query: PoolRow,
    training: list[PoolRow],
    index: _SparseIndex,
) -> tuple[list[PoolRow], int]:
    output: list[PoolRow] = []
    seen: set[str] = {normalize(query.response)}
    excluded_near = 0
    for doc_id, _score in index.bm25(query.context, 1000):
        row = training[doc_id]
        if row.dialogue_id == query.dialogue_id:
            continue
        if _near_duplicate(row.context, query.context):
            excluded_near += 1
            continue
        normalized = normalize(row.response)
        if normalized in seen:
            continue
        seen.add(normalized)
        output.append(row)
        if len(output) == 20:
            break
    return output, excluded_near


def run_fold(fold: int, output: Path, *, limit_per_corpus: int = 1500) -> dict[str, object]:
    assert_design_freeze(HERE)
    assert_freeze(HERE, "TOOLING_FREEZE.json")
    sources = assert_source_manifest(HERE)
    pool = load_adjacency_pool(sources["v4_adjacency_pool"])
    folds = json.loads(sources["v4_folds"].read_text(encoding="utf-8"))["by_dialogue"]
    training = [row for row in pool if folds[_fold_key(row)] != fold]
    heldout = [row for row in pool if folds[_fold_key(row)] == fold]
    selected: list[PoolRow] = []
    for corpus in sorted({row.corpus for row in heldout}):
        candidates = sorted((row for row in heldout if row.corpus == corpus), key=_sample_key)
        selected.extend(candidates[:limit_per_corpus])
    model = CTPModel().fit((row.context, row.response) for row in training)
    bm25 = _SparseIndex([row.context for row in training])
    reference_groups: dict[tuple[str, str, str], list[PoolRow]] = defaultdict(list)
    for row in training:
        reference_groups[(row.corpus, row.direction, _length_band(row.context))].append(row)
    response_counts = Counter(normalize(row.response) for row in training)
    family_counts = Counter(response_family(row.response) for row in training)
    normalized_example: dict[str, PoolRow] = {}
    family_example: dict[str, PoolRow] = {}
    for row in training:
        normalized_example.setdefault(normalize(row.response), row)
        family_example.setdefault(response_family(row.response), row)
    generic_rows: list[PoolRow] = []
    seen_generic: set[str] = set()
    for value, _count in response_counts.most_common(10):
        row = normalized_example[value]
        if value not in seen_generic:
            generic_rows.append(row)
            seen_generic.add(value)
    for value, _count in family_counts.most_common(10):
        row = family_example[value]
        normalized = normalize(row.response)
        if normalized not in seen_generic:
            generic_rows.append(row)
            seen_generic.add(normalized)
    arms = [f"raw:{alignment}:a{alpha}" for alignment in ALIGNMENTS for alpha in ALPHAS]
    arms.extend(f"contingency:{alignment}" for alignment in ALIGNMENTS)
    results: dict[str, list[dict[str, object]]] = {arm: [] for arm in arms}
    contingency_results: dict[str, dict[int, list[dict[str, object]]]] = {
        alignment: {value: [] for value in K_VALUES} for alignment in ALIGNMENTS
    }
    sum_control: list[dict[str, object]] = []
    drops = Counter()
    near_exclusions = 0
    k_ranks: dict[int, list[int]] = {value: [] for value in K_VALUES}
    k_winners: dict[int, list[str]] = {value: [] for value in K_VALUES}
    for query in selected:
        foils, excluded = _hard_foils(query, training, bm25)
        near_exclusions += excluded
        if len(foils) != 20:
            drops["fewer_than_20_hard_foils"] += 1
            continue
        candidates = [query, *foils]
        candidate_components = {
            row.source_id: model.score_components(row.response, query.context)
            for row in candidates
        }
        generic_components = {
            row.source_id: model.score_components(row.response, query.context)
            for row in generic_rows
        }
        for alignment in ALIGNMENTS:
            for alpha in ALPHAS:
                arm = f"raw:{alignment}:a{alpha}"
                scores = [
                    candidate_components[row.source_id][0][alignment]
                    - alpha * candidate_components[row.source_id][1]
                    for row in candidates
                ]
                generic_scores = [
                    generic_components[row.source_id][0][alignment]
                    - alpha * generic_components[row.source_id][1]
                    for row in generic_rows
                ]
                rank = _rank(scores[0], scores[1:])
                results[arm].append(
                    _item(query, rank, scores, candidates, foils, generic_scores)
                )
        sum_scores = [
            (
                candidate_components[row.source_id][0]["mean"]
                - candidate_components[row.source_id][1]
            )
            * candidate_components[row.source_id][2]
            for row in candidates
        ]
        sum_control.append(
            _item(
                query,
                _rank(sum_scores[0], sum_scores[1:]),
                sum_scores,
                candidates,
                foils,
                [],
            )
        )
        reference_group = reference_groups[
            (query.corpus, query.direction, _length_band(query.context))
        ]
        banks = {
            row.source_id: _reference_bank(reference_group, row, query) for row in candidates
        }
        generic_banks = {
            row.source_id: _reference_bank(reference_group, row, query) for row in generic_rows
        }
        candidate_series = {
            row.source_id: model.contingency_series(
                row.response, query.context, banks[row.source_id], K_VALUES
            )
            for row in candidates
        }
        generic_series = {
            row.source_id: model.contingency_series(
                row.response, query.context, generic_banks[row.source_id], K_VALUES
            )
            for row in generic_rows
        }
        for alignment in ALIGNMENTS:
            for k_value in K_VALUES:
                scores = [
                    candidate_series[row.source_id][k_value][alignment]
                    for row in candidates
                ]
                generic_scores = [
                    generic_series[row.source_id][k_value][alignment]
                    for row in generic_rows
                ]
                rank = _rank(scores[0], scores[1:])
                k_ranks[k_value].append(rank)
                k_winners[k_value].append(candidates[max(range(len(scores)), key=scores.__getitem__)].source_id)
                contingency_results[alignment][k_value].append(
                    _item(query, rank, scores, candidates, foils, generic_scores)
                )
    k_stability = {}
    for k_value in K_VALUES:
        k_stability[str(k_value)] = {
            "spearman_vs_100": _spearman(k_ranks[k_value], k_ranks[100]),
            "winner_agreement_vs_100": sum(
                left == right for left, right in zip(k_winners[k_value], k_winners[100], strict=True)
            ) / max(1, len(k_winners[100])),
        }
    chosen_k = next(
        (
            value
            for value in K_VALUES
            if k_stability[str(value)]["spearman_vs_100"] >= 0.98
            and k_stability[str(value)]["winner_agreement_vs_100"] >= 0.95
        ),
        100,
    )
    for alignment in ALIGNMENTS:
        results[f"contingency:{alignment}"] = contingency_results[alignment][chosen_k]
    summary = {arm: _summarize(items, fold) for arm, items in results.items()}
    best_mrr = max(float(value["mrr"]) for value in summary.values())
    baseline_generic = float(summary["raw:mean:a1.0"]["generic_top_quartile_share"])
    eligible_arms = [
        arm
        for arm, value in summary.items()
        if float(value["mrr"]) >= best_mrr - 0.03
        and float(value["generic_top_quartile_share"]) <= baseline_generic - 0.05
    ]
    generic_gate = bool(eligible_arms)
    winner_pool = eligible_arms or list(summary)
    best_arm = max(winner_pool, key=lambda arm: (summary[arm]["mrr"], arm))
    result = {
        "experiment": "ctp_hard_foil",
        "fold": fold,
        "development": fold == 0,
        "limit_per_corpus": limit_per_corpus,
        "selected": len(selected),
        "scored": len(results[best_arm]),
        "drops": dict(drops),
        "near_duplicate_exclusions": near_exclusions,
        "chance_mrr": CHANCE_MRR,
        "k_stability": k_stability,
        "chosen_k": chosen_k,
        "arms": summary,
        "sum_control": _summarize(sum_control, fold),
        "selected_arm": best_arm,
        "max_mrr": best_mrr,
        "generic_gate": generic_gate,
        "generic_set_size": len(generic_rows),
        "source_hashes_verified": True,
        "partner_calls": 0,
    }
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / f"fold-{fold}.json", result)
    return result


def _item(
    query: PoolRow,
    rank: int,
    scores: list[float],
    candidates: list[PoolRow],
    foils: list[PoolRow],
    generic_scores: list[float],
) -> dict[str, object]:
    ordered = sorted(scores, reverse=True)
    quartile = ordered[max(0, math.ceil(0.25 * len(ordered)) - 1)]
    target_band = _length_band(query.response)
    matched_indices = [
        index
        for index, candidate in enumerate(candidates[1:], 1)
        if _length_band(candidate.response) == target_band
    ]
    null_rr = (
        sum(1.0 / _rank(scores[index], scores[:index] + scores[index + 1 :]) for index in matched_indices)
        / len(matched_indices)
        if matched_indices
        else CHANCE_MRR
    )
    return {
        "corpus": query.corpus,
        "dialogue_id": query.dialogue_id,
        "source_id": query.source_id,
        "rank": rank,
        "top1": rank == 1,
        "top5": rank <= 5,
        "beats_top_bm25": scores[0] > scores[1],
        "response_length": len(tokens(query.response)),
        "foil_source_ids": [row.source_id for row in foils],
        "length_matched_null_rr": null_rr,
        "generic_top_quartile_share": (
            sum(score >= quartile for score in generic_scores) / len(generic_scores)
            if generic_scores
            else 0.0
        ),
        "beats_generic_share": (
            sum(scores[0] > score for score in generic_scores) / len(generic_scores)
            if generic_scores
            else 0.0
        ),
    }


def _summarize(items: list[dict[str, object]], seed: int) -> dict[str, object]:
    if not items:
        return {"n": 0, "mrr": 0.0, "top1": 0.0, "top5": 0.0, "beats_top_bm25": 0.0}
    by_corpus = {}
    for corpus in sorted({str(item["corpus"]) for item in items}):
        subset = [item for item in items if item["corpus"] == corpus]
        by_corpus[corpus] = sum(1.0 / int(item["rank"]) for item in subset) / len(subset)
    return {
        "n": len(items),
        "mrr": sum(1.0 / int(item["rank"]) for item in items) / len(items),
        "mrr_ci95": _bootstrap_mrr(items, SEED + seed),
        "top1": sum(bool(item["top1"]) for item in items) / len(items),
        "top5": sum(bool(item["top5"]) for item in items) / len(items),
        "beats_top_bm25": sum(bool(item["beats_top_bm25"]) for item in items) / len(items),
        "length_matched_null_mrr": sum(
            float(item["length_matched_null_rr"]) for item in items
        )
        / len(items),
        "generic_top_quartile_share": sum(
            float(item["generic_top_quartile_share"]) for item in items
        )
        / len(items),
        "beats_generic_share": sum(float(item["beats_generic_share"]) for item in items)
        / len(items),
        "mrr_by_corpus": by_corpus,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fold", type=int, choices=range(5), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit-per-corpus", type=int, default=1500)
    args = parser.parse_args()
    result = run_fold(args.fold, args.output, limit_per_corpus=args.limit_per_corpus)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

