"""Deterministic derivation of the 40-case association corpus."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from .schema import Mention, SlotDefinition, Trajectory, trajectory_from_dict

SEED = 20260903
SGD_COMMIT = "e852981ae34990f4358979625854259302feaa78"
CATEGORIES = (
    "paraphrased_repetition",
    "confusable_sibling",
    "new_nil",
    "identity_switch",
    "multi_fact_distractor",
)
COMBINATIONS = ((8, "canonical"), (8, "sgdx_v5"), (64, "canonical"), (64, "sgdx_v5"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_path(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def _rank(value: str) -> str:
    return hashlib.sha256(f"{SEED}|{value}".encode()).hexdigest()


def _masked(text: str, value: str) -> str:
    start = text.find(value)
    if start < 0:
        raise ValueError("value is not grounded")
    left = max(0, start - 44)
    right = min(len(text), start + len(value) + 45)
    return text[left:start] + "<VALUE>" + text[start + len(value) : right]


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _slot_id(source: str, name: str) -> str:
    safe = "".join(character if character.isalnum() else "_" for character in name.casefold())
    return f"{source}:{safe.strip('_')}"


def _schema_slots(path: Path, source: str) -> dict[str, SlotDefinition]:
    result = {}
    for service in json.loads(path.read_text(encoding="utf-8")):
        for item in service["slots"]:
            slot_id = _slot_id(service["service_name"], item["name"])
            result[slot_id] = SlotDefinition(
                slot_id,
                item["name"].replace("_", " "),
                item["description"],
                tuple(str(value) for value in item.get("possible_values", [])[:3]),
            )
    return result


def _sgd_events(external: Path) -> tuple[list[dict], dict[str, SlotDefinition], dict[str, str]]:
    canonical = _schema_slots(external / "dev/schema.json", "sgd")
    variant = _schema_slots(external / "sgd_x/data/v5/dev/schema.json", "sgd")
    variant_descriptions = {slot_id: slot.description for slot_id, slot in variant.items()}
    events = []
    for path in sorted((external / "dev").glob("dialogues_*.json")):
        for dialogue in json.loads(path.read_text(encoding="utf-8")):
            for turn_index, turn in enumerate(dialogue["turns"]):
                if turn["speaker"] != "USER":
                    continue
                utterance = turn["utterance"]
                seen = set()
                for frame in turn["frames"]:
                    service = frame["service"]
                    canonical_by_slot: dict[str, dict[str, str]] = defaultdict(dict)
                    for action in frame.get("actions", []):
                        values = action.get("values", [])
                        canonical_values = action.get("canonical_values", [])
                        for value_index, value in enumerate(values):
                            canonical_value = (
                                canonical_values[value_index]
                                if value_index < len(canonical_values)
                                else value
                            )
                            canonical_by_slot[action.get("slot", "")][str(value)] = str(
                                canonical_value
                            )
                    for span in frame.get("slots", []):
                        start, end = span["start"], span["exclusive_end"]
                        value = utterance[start:end]
                        slot_id = _slot_id(service, span["slot"])
                        signature = (slot_id, start, end)
                        if not value or slot_id not in canonical or signature in seen:
                            continue
                        seen.add(signature)
                        events.append(
                            {
                                "event_id": f"{dialogue['dialogue_id']}:{turn_index}:{start}:{end}",
                                "dialogue_id": dialogue["dialogue_id"],
                                "turn": turn_index,
                                "utterance": utterance,
                                "value": value,
                                "canonical_value": canonical_by_slot[span["slot"]].get(
                                    value, value.casefold()
                                ),
                                "slot_id": slot_id,
                                "service": service,
                                "source_file": path.name,
                            }
                        )
    return events, canonical, variant_descriptions


def _sgd_candidates(events: list[dict], category: str) -> list[tuple[list[dict], tuple[str, ...]]]:
    result: list[tuple[list[dict], tuple[str, ...]]] = []
    by_dialogue_slot: dict[tuple[str, str], list[dict]] = defaultdict(list)
    by_turn: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for event in events:
        by_dialogue_slot[(event["dialogue_id"], event["slot_id"])].append(event)
        by_turn[(event["dialogue_id"], event["turn"])].append(event)
    if category == "paraphrased_repetition":
        by_identity: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for event in events:
            by_identity[(event["slot_id"], event["canonical_value"].casefold())].append(event)
        for grouped in by_identity.values():
            ordered = sorted(grouped, key=lambda item: item["event_id"])
            for left_index, left in enumerate(ordered):
                right = next(
                    (
                        item
                        for item in ordered[left_index + 1 :]
                        if item["dialogue_id"] != left["dialogue_id"]
                        and item["value"].casefold() != left["value"].casefold()
                    ),
                    None,
                )
                if right is not None:
                    result.append(
                        ([left, right], (f"sgd:{left['event_id']}", f"sgd:{right['event_id']}"))
                    )
    elif category == "identity_switch":
        for grouped in by_dialogue_slot.values():
            ordered = sorted(grouped, key=lambda item: (item["turn"], item["event_id"]))
            for left_index, left in enumerate(ordered):
                for right in ordered[left_index + 1 :]:
                    same = left["canonical_value"].casefold() == right["canonical_value"].casefold()
                    if not same:
                        result.append(
                            ([left, right], (f"sgd:{left['event_id']}", f"sgd:{right['event_id']}"))
                        )
                        break
    elif category == "multi_fact_distractor":
        for grouped in by_turn.values():
            unique = {item["slot_id"]: item for item in grouped}
            if len(unique) >= 2:
                picked = sorted(unique.values(), key=lambda item: item["event_id"])[:3]
                result.append(
                    (picked, tuple(sorted(f"sgd:{item['event_id']}" for item in picked)))
                )
    else:
        for event in events:
            result.append(([event], (f"sgd:{event['event_id']}",)))
    return sorted(result, key=lambda item: _rank("|".join(row["event_id"] for row in item[0])))


def _native_candidates(v6_rows: list[dict], category: str) -> list[tuple[list[dict], tuple[str, ...]]]:
    category_map = {
        "paraphrased_repetition": "repeat",
        "confusable_sibling": "weak_rival",
        "new_nil": "repeat",
        "identity_switch": "replacement",
        "multi_fact_distractor": "multi_fact",
    }
    result = []
    for pair in v6_rows:
        if pair["category"] != category_map[category]:
            continue
        events = []
        for session_index, session in enumerate(pair["sessions"]):
            for gold in session["gold"]:
                turn = session["turns"][gold["turn"]]
                events.append(
                    {
                        "event_id": f"{pair['pair_id']}:{session_index}:{gold['turn']}:{gold['concept_key']}",
                        "dialogue_id": pair["pair_id"],
                        "turn": session_index * 100 + gold["turn"],
                        "utterance": turn["content"],
                        "value": gold["value"],
                        "slot_id": _slot_id("mercy", gold["concept_key"]),
                        "service": "mercy",
                        "source_file": "corpus_v6/development.jsonl",
                    }
                )
        if category in ("confusable_sibling", "new_nil"):
            events = events[:1]
        result.append((events, (pair["pair_id"],)))
    return sorted(result, key=lambda item: _rank("|".join(row["event_id"] for row in item[0])))


def _native_slots(v6_rows: list[dict]) -> dict[str, SlotDefinition]:
    concepts = sorted(
        {
            gold["concept_key"]
            for pair in v6_rows
            for session in pair["sessions"]
            for gold in session["gold"]
        }
    )
    return {
        _slot_id("mercy", concept): SlotDefinition(
            _slot_id("mercy", concept),
            concept.replace("_", " "),
            f"Personal memory field describing the user's {concept.replace('_', ' ')}.",
        )
        for concept in concepts
    }


def _styled(slot: SlotDefinition, style: str, variant_descriptions: dict[str, str]) -> SlotDefinition:
    if style == "canonical":
        return slot
    description = variant_descriptions.get(
        slot.slot_id,
        f"The conversational detail that expresses the user's {slot.display_name}.",
    )
    return SlotDefinition(slot.slot_id, slot.display_name, description, slot.examples)


def _catalog(
    targets: set[str],
    all_slots: dict[str, SlotDefinition],
    size: int,
    style: str,
    case_id: str,
    variant_descriptions: dict[str, str],
    *,
    omit_targets: bool,
    confusable_sibling: bool,
) -> tuple[SlotDefinition, ...]:
    included = [] if omit_targets else [all_slots[item] for item in sorted(targets)]
    distractors = [slot for slot_id, slot in all_slots.items() if slot_id not in targets]
    target_namespaces = {item.split(":", 1)[0] for item in targets}
    distractors.sort(
        key=lambda slot: (
            0
            if confusable_sibling and slot.slot_id.split(":", 1)[0] in target_namespaces
            else 1,
            _rank(f"{case_id}|distractor|{slot.slot_id}"),
        )
    )
    included.extend(distractors[: size - len(included)])
    if len(included) != size:
        raise ValueError("not enough unique slots for catalog")
    return tuple(sorted(_styled(item, style, variant_descriptions) for item in included))


def _trajectory(
    case_id: str,
    source: str,
    category: str,
    source_case: tuple[list[dict], tuple[str, ...]],
    size: int,
    style: str,
    all_slots: dict[str, SlotDefinition],
    variant_descriptions: dict[str, str],
) -> Trajectory:
    events, source_ids = source_case
    targets = {event["slot_id"] for event in events}
    expected_action = "new" if category == "new_nil" else "known"
    mentions = tuple(
        Mention(
            event["event_id"],
            index,
            event["utterance"],
            event["value"],
            _masked(event["utterance"], event["value"]),
            event["slot_id"],
            expected_action,
        )
        for index, event in enumerate(sorted(events, key=lambda item: (item["turn"], item["event_id"])))
    )
    return Trajectory(
        case_id,
        source,
        category,
        size,
        style,
        _catalog(
            targets,
            all_slots,
            size,
            style,
            case_id,
            variant_descriptions,
            omit_targets=category == "new_nil",
            confusable_sibling=category == "confusable_sibling",
        ),
        mentions,
        source_ids,
    )


def build_corpus(repo: Path, external: Path, output: Path) -> dict:
    head_path = external / ".git/HEAD"
    if not head_path.exists() or head_path.read_text(encoding="utf-8").strip() != SGD_COMMIT:
        raise ValueError("SGD checkout is not at the frozen commit")
    v6_path = repo / "experiments/perception_conformance/corpus_v6/development.jsonl"
    v6_rows = _jsonl(v6_path)
    events, sgd_slots, variants = _sgd_events(external)
    native_slots = _native_slots(v6_rows)
    all_slots = {**sgd_slots, **native_slots}
    trajectories = []
    selected_source_ids: set[str] = set()
    index = 0
    for category in CATEGORIES:
        native = _native_candidates(v6_rows, category)
        sgd = _sgd_candidates(events, category)
        if len(native) < 4 or len(sgd) < 4:
            raise ValueError(f"insufficient deterministic candidates for {category}")
        for source, candidates in (
            ("mercy_v6_development", native),
            ("sgd_development", sgd),
        ):
            picked = []
            for candidate in candidates:
                if selected_source_ids & set(candidate[1]):
                    continue
                picked.append(candidate)
                if len(picked) == 4:
                    break
            if len(picked) != 4:
                raise ValueError(f"insufficient source-isolated candidates for {category}/{source}")
            for source_case in picked:
                size, style = COMBINATIONS[index % len(COMBINATIONS)]
                case_id = f"sia-v1-{index:03d}-{category}"
                trajectory = _trajectory(
                    case_id,
                    source,
                    category,
                    source_case,
                    size,
                    style,
                    all_slots,
                    variants,
                )
                selected_source_ids.update(trajectory.source_ids)
                trajectories.append(trajectory)
                index += 1
    payload = "".join(
        json.dumps(item.to_dict(), ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n"
        for item in trajectories
    ).encode()
    output.mkdir(parents=True, exist_ok=True)
    cases_path = output / "cases.jsonl"
    if cases_path.exists() and cases_path.read_bytes() != payload:
        raise FileExistsError("refusing to overwrite a different frozen association corpus")
    cases_path.write_bytes(payload)
    source_files = sorted(path.name for path in (external / "dev").glob("dialogues_*.json"))
    source_hashes = {
        name: sha256_path(external / "dev" / name)
        for name in source_files
    }
    manifest = {
        "artifact_version": "mercy-stable-identity-corpus-v1",
        "seed": SEED,
        "sgd_upstream_commit": SGD_COMMIT,
        "sgd_license": "CC-BY-SA-4.0",
        "sgd_dev_schema_sha256": sha256_path(external / "dev/schema.json"),
        "sgdx_v5_dev_schema_sha256": sha256_path(external / "sgd_x/data/v5/dev/schema.json"),
        "sgd_dialogue_source_hashes": source_hashes,
        "v6_development_sha256": sha256_path(v6_path),
        "cases_sha256": sha256_bytes(payload),
        "case_count": len(trajectories),
        "source_counts": dict(Counter(item.source for item in trajectories)),
        "category_counts": dict(Counter(item.category for item in trajectories)),
        "catalog_size_counts": {str(key): value for key, value in Counter(item.catalog_size for item in trajectories).items()},
        "schema_style_counts": dict(Counter(item.schema_style for item in trajectories)),
        "combination_counts": {
            f"{item[0]}:{item[1]}": sum(
                trajectory.catalog_size == item[0] and trajectory.schema_style == item[1]
                for trajectory in trajectories
            )
            for item in COMBINATIONS
        },
        "v6_heldout_used": False,
        "longmemeval_used": False,
        "private_dialogue_or_user_data_used": False,
    }
    manifest_path = output / "manifest.json"
    manifest_payload = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    if manifest_path.exists() and manifest_path.read_bytes() != manifest_payload:
        raise FileExistsError("refusing to overwrite a different frozen association manifest")
    manifest_path.write_bytes(manifest_payload)
    return manifest


def load_corpus(path: Path) -> tuple[Trajectory, ...]:
    return tuple(trajectory_from_dict(item) for item in _jsonl(path))


def verify_frozen_corpus(path: Path) -> dict:
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    if sha256_path(path / "cases.jsonl") != manifest["cases_sha256"]:
        raise ValueError("association corpus hash mismatch")
    cases = load_corpus(path / "cases.jsonl")
    if len(cases) != manifest["case_count"]:
        raise ValueError("association corpus count mismatch")
    return manifest
