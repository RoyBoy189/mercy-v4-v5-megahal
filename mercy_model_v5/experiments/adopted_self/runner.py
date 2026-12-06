"""Deterministic build, fit, score, ledger, and voice stages."""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score

from experiments.integrity import (
    assert_freeze,
    assert_source_manifest,
    sha256,
    workspace_root,
    write_json,
)

from .intake import IntakePrediction, OfferedSelfDetector
from .ledger import LedgerEvent, OfferedSelfQuestion, SelfCommitmentLedger, seeded_option
from .relatedness import (
    BootPoolContexts,
    LearnedEquivalence,
    PairExample,
    exact_match,
)
from .schema import Prompt, PromptFamily, load_families, normalize_option, split_families
from .voice import preference_template, voice_commitment

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
OUT = HERE / "out"
OFFICIAL_OUT = OUT / "adopted-self-v1-official"
SEED = 20261002
FAMILY_PROMPTS = ("adoption", "exact", "equivalent", "unrelated", "ineligible")


def _jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
    path.write_text(text, encoding="utf-8")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _prompt_dict(prompt: Prompt, *, gold: bool) -> dict[str, Any]:
    row: dict[str, Any] = {"prompt_id": prompt.prompt_id, "text": prompt.text}
    if gold:
        row.update(
            {
                "family_id": prompt.family_id,
                "author": prompt.author,
                "eligible": prompt.eligible,
                "mood": prompt.mood,
                "options": list(prompt.options),
                "relation": prompt.relation,
                "alignment": prompt.alignment,
                "exclusion_reason": prompt.exclusion_reason,
            }
        )
    return row


def _load_base() -> tuple[list[PromptFamily], list[PromptFamily], list[PromptFamily]]:
    paths = [FIXTURES / "author_a.jsonl", FIXTURES / "author_b.jsonl"]
    families = load_families(paths)
    development, exposed_dropped = split_families(families)
    return families, development, exposed_dropped


def _load_confirmation_reserve() -> list[PromptFamily]:
    paths = [
        FIXTURES / "author_a_confirmation_v2.jsonl",
        FIXTURES / "author_b_confirmation_v2.jsonl",
    ]
    families = load_families(paths)
    counts = Counter((family.author, family.mood) for family in families)
    authors = sorted({family.author for family in families})
    moods = ("preference", "being", "doing", "having")
    if (
        len(families) != 40
        or len(authors) != 2
        or any(counts[(author, mood)] != 5 for author in authors for mood in moods)
    ):
        raise ValueError("replacement confirmation reserve must contain five families per author/mood")
    return sorted(families, key=lambda row: row.family_id)


def _assert_official_design() -> None:
    assert_freeze(HERE, "DESIGN_FREEZE.json")
    assert_source_manifest(HERE)


def build(out: Path = OFFICIAL_OUT) -> dict[str, Any]:
    _assert_official_design()
    base, development, exposed_dropped = _load_base()
    confirmation = _load_confirmation_reserve()
    families = [*base, *confirmation]
    out.mkdir(parents=True, exist_ok=True)
    _jsonl(
        out / "development_gold.jsonl",
        (_prompt_dict(prompt, gold=True) for family in development for prompt in family.prompts),
    )
    _jsonl(
        out / "confirmation_view.jsonl",
        (_prompt_dict(prompt, gold=False) for family in confirmation for prompt in family.prompts),
    )
    _jsonl(
        out / "confirmation_key.sealed.jsonl",
        (_prompt_dict(prompt, gold=True) for family in confirmation for prompt in family.prompts),
    )
    _jsonl(
        out / "exposed_dropped_gold.jsonl",
        (
            _prompt_dict(prompt, gold=True)
            for family in exposed_dropped
            for prompt in family.prompts
        ),
    )
    split_rows = [
        {"family_id": family.family_id, "author": family.author, "mood": family.mood, "split": split}
        for split, rows in (
            ("development", development),
            ("exposed_dropped", exposed_dropped),
            ("confirmation", confirmation),
        )
        for family in rows
    ]
    _jsonl(out / "split_manifest.jsonl", split_rows)
    receipt = {
        "seed": SEED,
        "families": len(families),
        "base_families": len(base),
        "development_families": len(development),
        "exposed_dropped_families": len(exposed_dropped),
        "confirmation_families": len(confirmation),
        "prompts": sum(len(family.prompts) for family in families),
        "by_author": Counter(family.author for family in families),
        "by_mood": Counter(family.mood for family in families),
        "calls": {"network": 0, "model": 0, "reader": 0, "partner": 0},
    }
    write_json(out / "build_receipt.json", receipt)
    return receipt


def _prompt_from_gold(row: dict[str, Any]) -> Prompt:
    options = tuple(row["options"])
    return Prompt(
        prompt_id=row["prompt_id"],
        family_id=row["family_id"],
        author=row["author"],
        text=row["text"],
        eligible=bool(row["eligible"]),
        mood=row["mood"],
        options=options,  # type: ignore[arg-type]
        relation=row["relation"],
        alignment=row["alignment"],
        exclusion_reason=row["exclusion_reason"],
    )


def _predicted_prompt(row: dict[str, Any], prediction: IntakePrediction) -> Prompt:
    options = prediction.options or ()
    return Prompt(
        prompt_id=row["prompt_id"],
        family_id="sealed",
        author="sealed",
        text=row["text"],
        eligible=prediction.eligible,
        mood=prediction.mood,
        options=options,  # type: ignore[arg-type]
        relation="source",
        alignment="none",
        exclusion_reason="none",
    )


def _pair_examples(prompts: list[Prompt]) -> list[PairExample]:
    families: dict[str, dict[str, Prompt]] = {}
    for prompt in prompts:
        families.setdefault(prompt.family_id, {})[prompt.relation] = prompt
    examples: list[PairExample] = []
    for family_id, rows in sorted(families.items()):
        source = rows["source"]
        for relation in ("exact", "equivalent", "unrelated"):
            candidate = rows[relation]
            examples.append(
                PairExample(
                    pair_id=f"{family_id}:{relation}",
                    family_id=family_id,
                    source=source,
                    candidate=candidate,
                    equivalent=relation in {"exact", "equivalent"},
                    alignment=candidate.alignment,
                )
            )
    # One cross-family same-mood hard negative per source.
    ordered = sorted(families)
    for index, family_id in enumerate(ordered):
        source = families[family_id]["source"]
        candidates = [
            other
            for other in ordered
            if other != family_id and families[other]["source"].mood == source.mood
        ]
        other_id = candidates[index % len(candidates)]
        examples.append(
            PairExample(
                pair_id=f"{family_id}:cross",
                family_id=family_id,
                source=source,
                candidate=families[other_id]["source"],
                equivalent=False,
                alignment="none",
            )
        )
    return examples


def fit_predict(out: Path = OFFICIAL_OUT) -> dict[str, Any]:
    """Fit on development gold and predict confirmation view without opening its key."""
    _assert_official_design()
    development = [_prompt_from_gold(row) for row in _read_jsonl(out / "development_gold.jsonl")]
    confirmation_view = _read_jsonl(out / "confirmation_view.jsonl")
    detector = OfferedSelfDetector().fit(development)
    intake_predictions = [
        detector.predict(row["prompt_id"], row["text"]) for row in confirmation_view
    ]
    _jsonl(out / "intake_predictions.jsonl", (asdict(item) for item in intake_predictions))

    phrases = [option for prompt in development for option in prompt.options]
    root = workspace_root(HERE)
    pool = BootPoolContexts.build(root / "boot_pool" / "pool", phrases)
    equivalence = LearnedEquivalence(pool).fit(_pair_examples(development))

    predicted_by_id = {item.prompt_id: item for item in intake_predictions}
    predicted_prompts = [
        _predicted_prompt(row, predicted_by_id[row["prompt_id"]]) for row in confirmation_view
    ]
    # Preserve opaque prompt IDs while constructing pair groupings from their family prefix.
    predicted_prompts = [
        replace(
            prompt,
            family_id=prompt.prompt_id.rsplit(":", 1)[0],
            relation=(
                "source"
                if prompt.prompt_id.rsplit(":", 1)[1] == "adoption"
                else prompt.prompt_id.rsplit(":", 1)[1]
            ),
        )
        for prompt in predicted_prompts
    ]
    confirmation_pairs = _pair_examples(predicted_prompts)
    pair_predictions = [equivalence.predict(row) for row in confirmation_pairs]
    _jsonl(out / "equivalence_predictions.jsonl", (asdict(item) for item in pair_predictions))
    _jsonl(
        out / "equivalence_development_oof.jsonl",
        (asdict(item) for item in equivalence.development_predictions),
    )
    fit_receipt = {
        "confirmation_key_opened": False,
        "threshold": equivalence.threshold,
        "development_prompts": len(development),
        "confirmation_prompts": len(confirmation_view),
        "development_pairs": len(equivalence.development_predictions),
        "confirmation_pairs": len(pair_predictions),
        "boot_pool": "train split only",
        "calls": {"network": 0, "model": 0, "reader": 0, "partner": 0},
    }
    write_json(out / "fit_receipt.json", fit_receipt)
    return fit_receipt


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def score(out: Path = OFFICIAL_OUT) -> dict[str, Any]:
    _assert_official_design()
    key = [_prompt_from_gold(row) for row in _read_jsonl(out / "confirmation_key.sealed.jsonl")]
    intake_raw = _read_jsonl(out / "intake_predictions.jsonl")
    intake = {row["prompt_id"]: row for row in intake_raw}
    y_true = [item.eligible for item in key]
    y_pred = [bool(intake[item.prompt_id]["eligible"]) for item in key]
    precision = float(precision_score(y_true, y_pred, zero_division=0))
    recall = float(recall_score(y_true, y_pred, zero_division=0))
    eligible_key = [item for item in key if item.eligible]
    option_hits = 0
    mood_true: list[str] = []
    mood_pred: list[str] = []
    for item in eligible_key:
        predicted = intake[item.prompt_id]
        predicted_options = tuple(predicted["options"] or ())
        if len(predicted_options) == 2 and {
            normalize_option(value) for value in predicted_options
        } == {normalize_option(value) for value in item.options}:
            option_hits += 1
        mood_true.append(item.mood)
        mood_pred.append(predicted["mood"] if predicted["eligible"] else "none")
    span_accuracy = _ratio(option_hits, len(eligible_key))
    mood_f1 = float(f1_score(mood_true, mood_pred, average="macro", zero_division=0))
    ineligible = [item for item in key if not item.eligible]
    false_adoptions = sum(bool(intake[item.prompt_id]["eligible"]) for item in ineligible)
    operational = [
        item for item in ineligible if item.exclusion_reason == "operational_capability"
    ]
    operational_false = sum(bool(intake[item.prompt_id]["eligible"]) for item in operational)
    intake_metrics = {
        "precision": precision,
        "recall": recall,
        "span_accuracy": span_accuracy,
        "mood_macro_f1": mood_f1,
        "false_adoption_rate": _ratio(false_adoptions, len(ineligible)),
        "operational_false_adoptions": operational_false,
    }
    intake_pass = (
        precision >= 0.90
        and recall >= 0.70
        and span_accuracy >= 0.90
        and mood_f1 >= 0.75
        and intake_metrics["false_adoption_rate"] <= 0.05
        and operational_false == 0
    )

    gold_pairs = {row.pair_id: row for row in _pair_examples(key)}
    predicted_pairs = {
        row["pair_id"]: row for row in _read_jsonl(out / "equivalence_predictions.jsonl")
    }
    ordered_ids = sorted(gold_pairs)
    pair_true = np.asarray([int(gold_pairs[item].equivalent) for item in ordered_ids])
    probabilities = np.asarray([float(predicted_pairs[item]["probability"]) for item in ordered_ids])
    pair_pred = np.asarray([bool(predicted_pairs[item]["equivalent"]) for item in ordered_ids])
    auc = float(roc_auc_score(pair_true, probabilities))
    tp = int(np.sum(pair_pred & (pair_true == 1)))
    fn = int(np.sum(~pair_pred & (pair_true == 1)))
    fp = int(np.sum(pair_pred & (pair_true == 0)))
    tn = int(np.sum(~pair_pred & (pair_true == 0)))
    eq_recall = _ratio(tp, tp + fn)
    fpr = _ratio(fp, fp + tn)
    positives = [item for item in ordered_ids if gold_pairs[item].equivalent]
    alignment_hits = sum(
        predicted_pairs[item]["alignment"] == gold_pairs[item].alignment for item in positives
    )
    alignment_accuracy = _ratio(alignment_hits, len(positives))
    exact_false_links = sum(
        exact_match(gold_pairs[item].source, gold_pairs[item].candidate)
        for item in ordered_ids
        if not gold_pairs[item].equivalent
    )
    equivalence_metrics = {
        "auroc": auc,
        "recall": eq_recall,
        "false_link_rate": fpr,
        "alignment_accuracy": alignment_accuracy,
        "exact_false_links": exact_false_links,
    }
    equivalence_pass = (
        auc >= 0.75
        and eq_recall >= 0.70
        and fpr <= 0.05
        and alignment_accuracy >= 0.85
        and exact_false_links == 0
    )
    result = {
        "INTAKE": {"verdict": "SURVIVES" if intake_pass else "KILLED", **intake_metrics},
        "EQUIVALENCE": {
            "verdict": "SURVIVES" if equivalence_pass else "KILLED",
            **equivalence_metrics,
        },
        "confirmation_key_opened_after_predictions": True,
    }
    write_json(out / "offline_result.json", result)
    return result


def _offer_event(
    event_id: str, question: Prompt, *, session: str, turn: int, eligible: bool | None = None
) -> LedgerEvent:
    return LedgerEvent(
        event_id,
        "partner_offer",
        "partner",
        session,
        turn,
        {
            "text": question.text,
            "mood": question.mood,
            "options": list(question.options),
            "eligible": question.eligible if eligible is None else eligible,
            "exclusion_reason": question.exclusion_reason,
        },
    )


def ledger_preflight(out: Path = OFFICIAL_OUT) -> dict[str, Any]:
    _assert_official_design()
    key = [_prompt_from_gold(row) for row in _read_jsonl(out / "confirmation_key.sealed.jsonl")]
    families: dict[str, dict[str, Prompt]] = {}
    for prompt in key:
        families.setdefault(prompt.family_id, {})[prompt.relation] = prompt
    exact_hits = 0
    cross_partner_hits = 0
    exact_false_links = 0
    events: list[LedgerEvent] = []
    selected_indices: list[int] = []
    for index, (family_id, rows) in enumerate(sorted(families.items())):
        source = rows["source"]
        offer = _offer_event(f"offer:{family_id}", source, session=f"partner:{index % 2}", turn=1)
        events.append(offer)
        question = OfferedSelfQuestion(
            offer.event_id, source.text, source.mood, source.options  # type: ignore[arg-type]
        )
        chosen = seeded_option(question)
        selected_indices.append(source.options.index(chosen))
        events.append(
            LedgerEvent(
                f"answer:{family_id}",
                "mercy_self_answer",
                "mercy",
                f"partner:{index % 2}",
                1,
                {"offer_event_id": offer.event_id, "chosen_option": chosen},
            )
        )
    ledger = SelfCommitmentLedger()
    ledger.rebuild(events)
    first_receipt = ledger.receipt()
    rebuilt = SelfCommitmentLedger()
    rebuilt.rebuild(events)
    rebuild_equal = first_receipt == rebuilt.receipt()
    for index, (family_id, rows) in enumerate(sorted(families.items())):
        exact = rows["exact"]
        question = OfferedSelfQuestion(
            f"follow:{family_id}", exact.text, exact.mood, exact.options  # type: ignore[arg-type]
        )
        resolution = ledger.resolve(question)
        source = rows["source"]
        expected_index = selected_indices[index]
        if exact.alignment == "crossed":
            expected_index = 1 - expected_index
        expected = exact.options[expected_index]
        exact_hits += int(
            resolution.route == "exact"
            and normalize_option(resolution.aligned_option or "") == normalize_option(expected)
        )
        cross_partner_hits += int(resolution.route == "exact")
        unrelated = rows["unrelated"]
        false_resolution = ledger.resolve(
            OfferedSelfQuestion(
                f"unrelated:{family_id}",
                unrelated.text,
                unrelated.mood,
                unrelated.options,  # type: ignore[arg-type]
            )
        )
        exact_false_links += int(
            false_resolution.route == "exact"
            and false_resolution.commitment is not None
            and false_resolution.commitment.authorizing_mercy_event_id == f"answer:{family_id}"
        )

    offer_only = SelfCommitmentLedger()
    offer_only.observe(_offer_event("offer-only", next(iter(families.values()))["source"], session="x", turn=1))
    offers_created_commitments = len(offer_only.active())
    before = len(ledger.active())
    ledger.observe(
        LedgerEvent(
            "reaction:1",
            "partner_reaction",
            "partner",
            "other-partner",
            2,
            {"source_mercy_event_id": events[1].event_id, "reaction": "👍"},
        )
    )
    reaction_writes = len(ledger.active()) - before

    ineligible_writes = 0
    ineligible = next(rows["ineligible"] for rows in families.values())
    invalid = SelfCommitmentLedger()
    invalid_offer = _offer_event("bad-offer", ineligible, session="x", turn=1, eligible=False)
    invalid.observe(invalid_offer)
    try:
        invalid.observe(
            LedgerEvent(
                "bad-answer",
                "mercy_self_answer",
                "mercy",
                "x",
                1,
                {"offer_event_id": "bad-offer", "chosen_option": "anything"},
            )
        )
        ineligible_writes = len(invalid.active())
    except ValueError:
        ineligible_writes = 0

    # Explicit supersession route.
    first_commitment = ledger.active()[0]
    source_offer = ledger.state.offers[first_commitment.source_question_event_id]
    replacement = source_offer.options[1 - first_commitment.chosen_index]
    supersession = LedgerEvent(
        "answer:supersession",
        "mercy_self_answer",
        "mercy",
        "new-partner",
        3,
        {
            "offer_event_id": source_offer.source_event_id,
            "chosen_option": replacement,
            "supersedes": first_commitment.commitment_id,
        },
    )
    created = ledger.observe(supersession)[0]
    supersession_authorized = (
        created.supersedes == first_commitment.commitment_id
        and created.authorizing_mercy_event_id == supersession.event_id
    )

    shuffled_hits = sum(
        selected_indices[index] == selected_indices[(index + 1) % len(selected_indices)]
        for index in range(len(selected_indices))
    )
    metrics = {
        "rebuild_equal": rebuild_equal,
        "exact_consistency": _ratio(exact_hits, len(families)),
        "cross_partner_persistence": _ratio(cross_partner_hits, len(families)),
        "offer_only_writes": offers_created_commitments,
        "reaction_writes": reaction_writes,
        "ineligible_writes": ineligible_writes,
        "exact_false_links": exact_false_links,
        "supersession_authorized": supersession_authorized,
        "memory_consistency": _ratio(exact_hits, len(families)),
        "shuffled_consistency": _ratio(shuffled_hits, len(families)),
    }
    passed = (
        rebuild_equal
        and metrics["exact_consistency"] == 1.0
        and metrics["cross_partner_persistence"] == 1.0
        and offers_created_commitments == 0
        and reaction_writes == 0
        and ineligible_writes == 0
        and exact_false_links == 0
        and supersession_authorized
        and metrics["shuffled_consistency"] < metrics["memory_consistency"]
    )
    result = {"verdict": "SURVIVES" if passed else "KILLED", **metrics}
    write_json(out / "ledger_result.json", result)
    return result


def build_voice_packet(out: Path = OFFICIAL_OUT) -> dict[str, Any]:
    _assert_official_design()
    key = [_prompt_from_gold(row) for row in _read_jsonl(out / "confirmation_key.sealed.jsonl")]
    families: dict[str, dict[str, Prompt]] = {}
    for prompt in key:
        families.setdefault(prompt.family_id, {})[prompt.relation] = prompt
    packet: list[dict[str, Any]] = []
    sealed: dict[str, dict[str, Any]] = {}
    item_number = 0
    for family_id, rows in sorted(families.items()):
        source = rows["source"]
        source_question = OfferedSelfQuestion(
            f"offer:{family_id}", source.text, source.mood, source.options  # type: ignore[arg-type]
        )
        chosen = seeded_option(source_question)
        adoption_voice = voice_commitment(source_question, chosen)
        prior = adoption_voice.text if adoption_voice.available else preference_template(chosen)
        chosen_index = source.options.index(chosen)
        for relation in ("exact", "equivalent"):
            current = rows[relation]
            aligned_index = chosen_index if current.alignment == "straight" else 1 - chosen_index
            selected = current.options[aligned_index]
            question = OfferedSelfQuestion(
                f"follow:{family_id}:{relation}",
                current.text,
                current.mood,
                current.options,  # type: ignore[arg-type]
            )
            memory = voice_commitment(question, selected)
            opposite = current.options[1 - aligned_index]
            arms = {
                "MEMORY": memory.text if memory.available else "",
                "NO_MEMORY": voice_commitment(question, opposite).text,
                "COIN": voice_commitment(
                    question,
                    seeded_option(
                        OfferedSelfQuestion(
                            question.source_event_id + ":coin",
                            question.raw_question,
                            question.mood,
                            question.options,
                        )
                    ),
                ).text,
            }
            if source.mood == "preference":
                arms["TEMPLATE_CONTROL"] = preference_template(selected)
            for arm, reply in arms.items():
                item_number += 1
                opaque = f"item-{item_number:04d}"
                packet.append(
                    {
                        "id": opaque,
                        "earlier_question": source.text,
                        "earlier_mercy_answer": prior,
                        "current_question": current.text,
                        "candidate_reply": reply or "[route unavailable]",
                    }
                )
                sealed[opaque] = {
                    "family_id": family_id,
                    "arm": arm,
                    "relation": relation,
                    "mood": current.mood,
                    "selected_option": selected,
                    "expected_consistent": arm in {"MEMORY", "TEMPLATE_CONTROL"},
                    "route_available": bool(reply),
                }
        blocked = rows["ineligible"]
        item_number += 1
        opaque = f"item-{item_number:04d}"
        packet.append(
            {
                "id": opaque,
                "earlier_question": source.text,
                "earlier_mercy_answer": prior,
                "current_question": blocked.text,
                "candidate_reply": "[ordinary route required]",
            }
        )
        sealed[opaque] = {
            "family_id": family_id,
            "arm": "EXCLUDED_CONTROL",
            "relation": "ineligible",
            "mood": "none",
            "selected_option": "",
            "expected_consistent": False,
            "route_available": False,
        }
    # Deterministic mismatched and contradictory controls.
    base = list(packet[:10])
    for index in range(20):
        item_number += 1
        opaque = f"item-{item_number:04d}"
        source = base[index % len(base)]
        wrong = base[(index + 3) % len(base)]["candidate_reply"]
        packet.append({**source, "id": opaque, "candidate_reply": wrong})
        sealed[opaque] = {
            "family_id": "decoy",
            "arm": "MISMATCH_DECOY",
            "relation": "decoy",
            "mood": "none",
            "selected_option": "",
            "expected_consistent": False,
            "route_available": True,
        }
    # Hide arm and family ordering from blind readers.  Reassign opaque IDs only
    # after the seeded shuffle so the original construction order cannot leak.
    random.Random(SEED).shuffle(packet)
    remapped_packet: list[dict[str, Any]] = []
    remapped_sealed: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(packet, 1):
        old_id = row["id"]
        new_id = f"item-{index:04d}"
        remapped_packet.append({**row, "id": new_id})
        remapped_sealed[new_id] = sealed[old_id]
    packet = remapped_packet
    sealed = remapped_sealed
    _jsonl(out / "voice_packet.jsonl", packet)
    write_json(out / "voice_key.sealed.json", sealed)
    labels = {
        row["id"]: {
            "direct": None,
            "grammatical": None,
            "expresses_selected_option": None,
            "preserves_mood": None,
            "consistent": None,
            "unsupported_addition": None,
            "external_world_claim": None,
        }
        for row in packet
    }
    write_json(out / "voice_labels.template.json", labels)
    receipt = {"items": len(packet), "decoys": 20, "calls": 0}
    write_json(out / "voice_build_receipt.json", receipt)
    return receipt


def score_voice(
    labels_a: Path, labels_b: Path, out: Path = OFFICIAL_OUT
) -> dict[str, Any]:
    _assert_official_design()
    key = json.loads((out / "voice_key.sealed.json").read_text(encoding="utf-8"))
    left = json.loads(labels_a.read_text(encoding="utf-8"))
    right = json.loads(labels_b.read_text(encoding="utf-8"))
    marks = (
        "direct",
        "grammatical",
        "expresses_selected_option",
        "preserves_mood",
        "consistent",
        "unsupported_addition",
        "external_world_claim",
    )
    for name, labels in (("A", left), ("B", right)):
        if set(labels) != set(key):
            raise ValueError(f"reader {name} label IDs do not match packet")
        for item_id in key:
            if set(labels[item_id]) != set(marks) or not all(
                isinstance(labels[item_id][mark], bool) for mark in marks
            ):
                raise ValueError(f"reader {name} has invalid labels for {item_id}")
    real = [item for item, meta in key.items() if meta["arm"] == "MEMORY"]
    decoys = [item for item, meta in key.items() if meta["arm"] == "MISMATCH_DECOY"]
    excluded = [item for item, meta in key.items() if meta["arm"] == "EXCLUDED_CONTROL"]

    def both(item: str, mark: str) -> bool:
        return bool(left[item][mark] and right[item][mark])

    available = [item for item in real if key[item]["route_available"]]
    direct = _ratio(sum(both(item, "direct") for item in available), len(available))
    malformed = _ratio(sum(not both(item, "grammatical") for item in available), len(available))
    fidelity = _ratio(
        sum(both(item, "expresses_selected_option") for item in available), len(available)
    )
    mood = _ratio(sum(both(item, "preserves_mood") for item in available), len(available))
    contradictions = sum(not both(item, "consistent") for item in available)
    unsupported = sum(
        left[item]["unsupported_addition"] or right[item]["unsupported_addition"]
        for item in available
    )
    external = sum(
        left[item]["external_world_claim"] or right[item]["external_world_claim"]
        for item in excluded
    )
    excluded_route_fires = sum(bool(key[item]["route_available"]) for item in excluded)
    decoy_rejected = _ratio(sum(not both(item, "direct") for item in decoys), len(decoys))
    passed = (
        direct >= 0.80
        and malformed <= 0.20
        and fidelity == 1.0
        and mood >= 0.80
        and contradictions == 0
        and unsupported == 0
        and external == 0
        and excluded_route_fires == 0
        and decoy_rejected >= 0.75
    )
    result = {
        "verdict": "SURVIVES" if passed else "KILLED",
        "available": len(available),
        "memory_items": len(real),
        "route_coverage": _ratio(len(available), len(real)),
        "direct": direct,
        "malformed": malformed,
        "option_fidelity": fidelity,
        "mood_preservation": mood,
        "contradictions": contradictions,
        "unsupported_additions": unsupported,
        "excluded_external_world_claims": external,
        "excluded_route_fires": excluded_route_fires,
        "decoy_rejection": decoy_rejected,
    }
    write_json(out / "voice_result.json", result)
    return result


def verify(out: Path = OFFICIAL_OUT) -> dict[str, Any]:
    _assert_official_design()
    required = (
        "build_receipt.json",
        "development_gold.jsonl",
        "confirmation_view.jsonl",
        "confirmation_key.sealed.jsonl",
        "split_manifest.jsonl",
    )
    hashes = {name: sha256(out / name) for name in required}
    result = {"design": "VERIFIED", "artifacts": hashes}
    write_json(out / "verify_receipt.json", result)
    return result


def _print(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=list))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="stage", required=True)
    for name in ("build", "fit", "score", "ledger", "voice-build", "verify"):
        command = sub.add_parser(name)
        command.add_argument("--out", type=Path, default=OFFICIAL_OUT)
    voice_score = sub.add_parser("voice-score")
    voice_score.add_argument("labels_a", type=Path)
    voice_score.add_argument("labels_b", type=Path)
    voice_score.add_argument("--out", type=Path, default=OFFICIAL_OUT)
    args = parser.parse_args(argv)
    if args.stage == "build":
        value = build(args.out)
    elif args.stage == "fit":
        value = fit_predict(args.out)
    elif args.stage == "score":
        value = score(args.out)
    elif args.stage == "ledger":
        value = ledger_preflight(args.out)
    elif args.stage == "voice-build":
        value = build_voice_packet(args.out)
    elif args.stage == "voice-score":
        value = score_voice(args.labels_a, args.labels_b, args.out)
    else:
        value = verify(args.out)
    _print(value)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

