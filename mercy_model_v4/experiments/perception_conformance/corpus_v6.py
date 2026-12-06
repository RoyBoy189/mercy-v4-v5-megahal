"""Deterministically derive source-isolated operational-identity corpora."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from experiments.longmemeval_ku.schema import TurnInput
from mercy_v4.perception import canonical_key

from .schema_v6 import (
    OperationalGoldFactV6,
    OperationalPairV6,
    OperationalSessionV6,
    operational_pair_from_dict,
)

SEED_V6 = 20260902
CATEGORIES_V6 = ("repeat", "replacement", "weak_rival", "multi_fact", "negative")
SOURCE_HASHES_V6 = {
    "train": "5aef80158edd0c86f3648dc71df51512ea9d5befda627aa5f9904121afc7de05",
    "b2": "39e816c4c6cce380ce510c50054c988e2e35388b3f072a53d4161c356d6efb43",
    "b3": "7ab503cc42c1b6bcaa6d5ffdd0fba07fa2764463849ca8a02bf64efdf870fa78",
    "b4": "038f8bf873fe69a77fce7842eff2ba64c1f0c4178fe2a2070a28ca0a95650749",
    "b5": "56d4e18ff29f26ecf3be2a8d3deb550cb6e0c80d81f13818513421835b20b294",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _rank(value: str) -> str:
    return hashlib.sha256(f"{SEED_V6}|{value}".encode()).hexdigest()


def _eligible_observations(rows: list[dict], excluded: set[str]) -> list[dict]:
    result = []
    for row in rows:
        fields = row.get("gold_fields", {})
        if (
            str(row.get("id")) not in excluded
            and row.get("gold_op") == "observe"
            and fields.get("subject") == "user"
            and fields.get("strength") in ("weak", "confirmed", "correction")
            and isinstance(fields.get("key"), str)
            and isinstance(fields.get("value"), str)
            and fields["value"] in str(row.get("text", ""))
        ):
            result.append(row)
    return sorted(result, key=lambda row: _rank(str(row["id"])))


def _v5_source_ids(repo: Path) -> set[str]:
    used: set[str] = set()
    corpus = repo / "experiments/perception_conformance/corpus"
    for name in ("development.jsonl", "heldout.jsonl"):
        for row in _rows(corpus / name):
            used.update(str(item) for item in row.get("source_ids", []))
    return used


def _group(rows: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[canonical_key(str(row["gold_fields"]["key"]))].append(row)
    return dict(grouped)


def _pick_pattern(
    grouped: dict[str, list[dict]],
    used: set[str],
    pattern: str,
    blocked_concepts: set[str] | None = None,
) -> tuple[dict, dict]:
    candidates: list[tuple[str, dict, dict]] = []
    for concept, rows in grouped.items():
        if blocked_concepts is not None and concept in blocked_concepts:
            continue
        confirmed = sorted(
            [
            row
            for row in rows
            if row["gold_fields"]["strength"] == "confirmed" and str(row["id"]) not in used
            ],
            key=lambda row: _rank(str(row["id"])),
        )
        later_strength = {"repeat": "confirmed", "replacement": "correction", "weak_rival": "weak"}[
            pattern
        ]
        later = sorted(
            [
            row
            for row in rows
            if row["gold_fields"]["strength"] == later_strength and str(row["id"]) not in used
            ],
            key=lambda row: _rank(str(row["id"])),
        )
        selected: tuple[dict, dict] | None = None
        for first in confirmed:
            first_value = canonical_key(str(first["gold_fields"]["value"]))
            for second in later:
                if first["id"] == second["id"]:
                    continue
                second_value = canonical_key(str(second["gold_fields"]["value"]))
                if pattern == "repeat" and first_value != second_value:
                    continue
                if pattern != "repeat" and first_value == second_value:
                    continue
                selected = (first, second)
                break
            if selected is not None:
                break
        if selected is not None:
            first, second = selected
            signature = f"{pattern}|{concept}|{first['id']}|{second['id']}"
            candidates.append((_rank(signature), first, second))
    if not candidates:
        raise ValueError(f"insufficient source rows for {pattern}")
    _, first, second = min(candidates, key=lambda item: item[0])
    used.update((str(first["id"]), str(second["id"])))
    return first, second


def _padding(pool: list[dict], target: int, salt: str) -> tuple[str, tuple[str, ...]]:
    ranked = sorted(pool, key=lambda row: _rank(f"{salt}|{row['id']}"))
    if not ranked:
        raise ValueError("no no-write padding rows available")
    chunks: list[str] = []
    source_ids: list[str] = []
    size = 0
    index = 0
    while size < target:
        row = ranked[index % len(ranked)]
        chunk = f"Neutral no-write control: {row['text']}\n"
        chunks.append(chunk)
        source_ids.append(str(row["id"]))
        size += len(chunk)
        index += 1
    return "".join(chunks)[:target], tuple(sorted(set(source_ids)))


def _target_chars(split: str, pair_index: int) -> int:
    if split == "development":
        low, high = 2_000, 6_000
    elif pair_index < 20:
        low, high = 2_000, 6_000
    elif pair_index < 32:
        low, high = 6_001, 12_000
    else:
        low, high = 12_001, 23_000
    digest = int(_rank(f"{split}|chars|{pair_index}")[:8], 16)
    return low + digest % (high - low + 1)


def _gold(row: dict, turn: int, slot_kind: str, strength: str | None = None) -> OperationalGoldFactV6:
    fields = row["gold_fields"]
    return OperationalGoldFactV6(
        turn=turn,
        concept_key=canonical_key(str(fields["key"])),
        value=str(fields["value"]),
        expected_slot_kind=slot_kind,
        expected_strength=strength or str(fields["strength"]),
    )


def _session(
    pair_id: str,
    ordinal: int,
    rows: list[dict],
    slot_kind: str,
    padding_pool: list[dict],
    target_chars: int,
    *,
    strengths: tuple[str, ...] | None = None,
) -> tuple[OperationalSessionV6, tuple[str, ...]]:
    session_id = f"{pair_id}:session-{ordinal}"
    contents = ["Acknowledged; no durable personal fact is stated here."] * 12
    fact_turn = 4 if len(rows) > 1 else 2
    if rows:
        contents[fact_turn] = "\n".join(str(row["text"]) for row in rows)
    fixed = sum(len(content) for content in contents)
    padding, padding_ids = _padding(padding_pool, max(1, target_chars - fixed), session_id)
    contents[11] = (contents[11] + "\n" + padding)[: max(1, len(contents[11]) + target_chars - fixed)]
    turns = tuple(
        TurnInput(
            turn_id=f"{session_id}:{index}",
            session_id=session_id,
            timestamp=f"2026/09/02 (Wed) {ordinal + 9:02d}:{index:02d}",
            role="user" if index % 2 == 0 else "assistant",
            content=content,
        )
        for index, content in enumerate(contents)
    )
    gold = tuple(
        _gold(row, fact_turn, slot_kind, None if strengths is None else strengths[index])
        for index, row in enumerate(rows)
    )
    return OperationalSessionV6(session_id, turns, tuple(sorted(gold))), padding_ids


def _build_split(
    split: str,
    rows: list[dict],
    padding_pool: list[dict],
) -> list[OperationalPairV6]:
    grouped = _group(rows)
    used: set[str] = set()
    pairs: list[OperationalPairV6] = []
    pair_index = 0
    for category in CATEGORIES_V6:
        for _ in range(8):
            pair_id = f"pcv6-{split}-{pair_index:03d}-{category}"
            target = _target_chars(split, pair_index)
            if category == "negative":
                first_rows: list[dict] = []
                second_rows: list[dict] = []
                first_strengths = second_strengths = None
            elif category == "multi_fact":
                selected = []
                blocked: set[str] = set()
                for name in ("repeat", "replacement", "weak_rival"):
                    picked = _pick_pattern(grouped, used, name, blocked)
                    selected.append(picked)
                    blocked.add(canonical_key(str(picked[0]["gold_fields"]["key"])))
                first_rows = [item[0] for item in selected]
                second_rows = [item[1] for item in selected]
                first_strengths = ("confirmed", "confirmed", "confirmed")
                second_strengths = ("confirmed", "correction", "weak")
            else:
                first, second = _pick_pattern(grouped, used, category)
                first_rows, second_rows = [first], [second]
                first_strengths = ("confirmed",)
                second_strengths = (
                    {"repeat": "confirmed", "replacement": "correction", "weak_rival": "weak"}[category],
                )
            first_session, first_padding = _session(
                pair_id, 0, first_rows, "new", padding_pool, target, strengths=first_strengths
            )
            second_session, second_padding = _session(
                pair_id, 1, second_rows, "known", padding_pool, target, strengths=second_strengths
            )
            source_ids = tuple(
                sorted(
                    {str(row["id"]) for row in (*first_rows, *second_rows)}
                    | set(first_padding)
                    | set(second_padding)
                )
            )
            pairs.append(
                OperationalPairV6(
                    pair_id,
                    split,
                    category,
                    (first_session, second_session),
                    source_ids,
                )
            )
            pair_index += 1
    return pairs


def _write_jsonl(path: Path, pairs: list[OperationalPairV6]) -> str:
    payload = "".join(
        json.dumps(pair.to_dict(), ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n"
        for pair in pairs
    ).encode()
    if path.exists() and path.read_bytes() != payload:
        raise FileExistsError(f"refusing to overwrite different frozen corpus: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def build_corpora_v6(repo: Path, output: Path) -> dict:
    paths = {
        "train": repo / "parser_corpus/v1/train.jsonl",
        "b2": repo / "parser_corpus/v1/batteries/b2_paraphrase_holdout.jsonl",
        "b3": repo / "parser_corpus/v1/batteries/b3_negative.jsonl",
        "b4": repo / "parser_corpus/v1/batteries/b4_unseen_key.jsonl",
        "b5": repo / "parser_corpus/v1/batteries/b5_capability.jsonl",
    }
    for name, path in paths.items():
        if _sha256(path) != SOURCE_HASHES_V6[name]:
            raise ValueError(f"source corpus hash mismatch: {name}")
    excluded = _v5_source_ids(repo)
    train = _rows(paths["train"])
    b2 = _rows(paths["b2"])
    b3 = _rows(paths["b3"])
    b4 = _rows(paths["b4"])
    b5 = _rows(paths["b5"])
    development = _build_split(
        "development",
        _eligible_observations(train, excluded),
        [row for row in b3 if row.get("gold_op") in ("abstain", "valence", "clarify")],
    )
    heldout = _build_split(
        "heldout",
        _eligible_observations(b2 + b4, excluded),
        [row for row in b5 if row.get("gold_op") != "observe"],
    )
    development_ids = {source for pair in development for source in pair.source_ids}
    heldout_ids = {source for pair in heldout for source in pair.source_ids}
    if development_ids & heldout_ids:
        raise ValueError("development and heldout source IDs overlap")
    hashes = {
        "development": _write_jsonl(output / "development.jsonl", development),
        "heldout": _write_jsonl(output / "heldout.jsonl", heldout),
    }
    sessions = [session for pair in heldout for session in pair.sessions]
    manifest = {
        "version": "mercy-perception-operational-identity-corpus-v6",
        "seed": SEED_V6,
        "source_hashes": SOURCE_HASHES_V6,
        "v5_target_source_ids_excluded": True,
        "corpus_hashes": hashes,
        "counts": {"development_pairs": 40, "heldout_pairs": 40},
        "categories": {
            split: dict(sorted(Counter(pair.category for pair in pairs).items()))
            for split, pairs in (("development", development), ("heldout", heldout))
        },
        "heldout_pair_character_bands": {
            "2000_6000": sum(all(2_000 <= session.character_count <= 6_000 for session in pair.sessions) for pair in heldout),
            "6001_12000": sum(all(6_001 <= session.character_count <= 12_000 for session in pair.sessions) for pair in heldout),
            "12001_23000": sum(all(12_001 <= session.character_count <= 23_000 for session in pair.sessions) for pair in heldout),
        },
        "heldout_sessions": len(sessions),
        "longmemeval_private_or_user_inputs_used": False,
        "padding_policy": "source-attributed no-write controls; repetition disclosed",
    }
    payload = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    path = output / "manifest.json"
    if path.exists() and path.read_bytes() != payload:
        raise FileExistsError("refusing to overwrite a different v6 manifest")
    path.write_bytes(payload)
    return manifest


def load_pairs_v6(path: Path) -> tuple[OperationalPairV6, ...]:
    return tuple(operational_pair_from_dict(row) for row in _rows(path))
