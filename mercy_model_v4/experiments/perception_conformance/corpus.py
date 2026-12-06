"""Deterministically derive development and heldout session corpora."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from experiments.longmemeval_ku.schema import TurnInput
from mercy_v4.perception import canonical_key

from .schema import GoldFact, KnownSlot, SessionCase, session_case_from_dict

SEED = 20260901
CATEGORIES = ("single", "multi_fact", "correction", "negative", "unseen_key")
SOURCE_HASHES = {
    "train": "5aef80158edd0c86f3648dc71df51512ea9d5befda627aa5f9904121afc7de05",
    "b2": "39e816c4c6cce380ce510c50054c988e2e35388b3f072a53d4161c356d6efb43",
    "b3": "7ab503cc42c1b6bcaa6d5ffdd0fba07fa2764463849ca8a02bf64efdf870fa78",
    "b4": "038f8bf873fe69a77fce7842eff2ba64c1f0c4178fe2a2070a28ca0a95650749",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _rank(row: dict, category: str) -> str:
    return hashlib.sha256(f"{SEED}|{category}|{row['id']}".encode()).hexdigest()


def _observations(rows: list[dict], *, strength: str | None = None) -> list[dict]:
    selected = []
    for row in rows:
        fields = row.get("gold_fields", {})
        value = fields.get("value")
        key = fields.get("key")
        row_strength = fields.get("strength")
        if (
            row.get("gold_op") == "observe"
            and fields.get("subject") == "user"
            and isinstance(key, str)
            and isinstance(value, str)
            and value in str(row.get("text", ""))
            and row_strength in ("weak", "confirmed", "correction")
            and (strength is None or row_strength == strength)
        ):
            selected.append(row)
    return selected


def _negative(rows: list[dict]) -> list[dict]:
    return [row for row in rows if row.get("gold_op") in ("abstain", "valence", "clarify")]


def _padding(pool: list[dict], target: int, salt: str) -> tuple[str, tuple[str, ...]]:
    ranked = sorted(pool, key=lambda row: hashlib.sha256(f"{salt}|{row['id']}".encode()).hexdigest())
    chunks: list[str] = []
    source_ids: list[str] = []
    index = 0
    while sum(len(chunk) for chunk in chunks) < target:
        row = ranked[index % len(ranked)]
        chunks.append(f"Neutral conversation fragment: {row['text']}\n")
        source_ids.append(str(row["id"]))
        index += 1
    text = "".join(chunks)[:target]
    return text, tuple(dict.fromkeys(source_ids))


def _target_chars(split: str, index: int) -> int:
    count = 120 if split == "development" else 60
    if index < count // 2:
        low, high = 8_000, 12_000
    elif index < count // 2 + count // 3:
        low, high = 12_000, 18_000
    else:
        low, high = 18_000, 23_000
    digest = int(hashlib.sha256(f"{SEED}|{split}|{index}".encode()).hexdigest()[:8], 16)
    return low + digest % (high - low + 1)


def _fact(row: dict, turn: int, *, strength: str | None = None) -> GoldFact:
    fields = row["gold_fields"]
    return GoldFact(
        turn=turn,
        subject="user",
        slot_key=canonical_key(str(fields["key"])),
        value=str(fields["value"]),
        strength=strength or str(fields["strength"]),
    )


def _case(
    split: str,
    category: str,
    case_index: int,
    fact_rows: list[dict],
    distractors: list[dict],
) -> SessionCase:
    case_id = f"pcv1-{split}-{case_index:03d}-{category}"
    target = _target_chars(split, case_index)
    contents = ["Acknowledged; no durable personal fact is stated here."] * 12
    roles = ["user" if index % 2 == 0 else "assistant" for index in range(12)]
    gold: list[GoldFact] = []
    known_slots: list[KnownSlot] = []
    source_ids = [str(row["id"]) for row in fact_rows]

    if category in ("single", "unseen_key"):
        contents[2] = str(fact_rows[0]["text"])
        gold.append(_fact(fact_rows[0], 2))
    elif category == "multi_fact":
        contents[4] = " ".join(str(row["text"]) for row in fact_rows)
        gold.extend(_fact(row, 4) for row in fact_rows)
    elif category == "correction":
        row = fact_rows[0]
        key = str(row["gold_fields"]["key"])
        slot_key = canonical_key(key)
        known_slots.append(KnownSlot("user", slot_key, key))
        contents[6] = str(row["text"])
        gold.append(_fact(row, 6, strength="correction"))

    fixed = sum(len(content) for content in contents)
    padding_text, padding_ids = _padding(
        distractors,
        max(1, target - fixed),
        case_id,
    )
    contents[11] = (contents[11] + "\n" + padding_text)[: max(1, len(contents[11]) + target - fixed)]
    source_ids.extend(padding_ids)
    turns = tuple(
        TurnInput(
            turn_id=f"{case_id}:{index}",
            session_id=case_id,
            timestamp=f"2026/09/01 (Tue) 10:{index:02d}",
            role=roles[index],
            content=content,
        )
        for index, content in enumerate(contents)
    )
    return SessionCase(
        case_id,
        split,
        category,
        turns,
        tuple(known_slots),
        tuple(sorted(gold)),
        tuple(sorted(set(source_ids))),
    )


def _build_split(
    split: str,
    count_per_category: int,
    fact_rows: list[dict],
    unseen_rows: list[dict],
    distractors: list[dict],
) -> list[SessionCase]:
    cases: list[SessionCase] = []
    by_category = {
        "single": sorted(_observations(fact_rows), key=lambda row: _rank(row, "single")),
        "correction": sorted(
            _observations(fact_rows, strength="correction"),
            key=lambda row: _rank(row, "correction"),
        ),
        "unseen_key": sorted(
            _observations(unseen_rows),
            key=lambda row: _rank(row, "unseen_key"),
        ),
    }
    multi_pool = sorted(_observations(fact_rows), key=lambda row: _rank(row, "multi_fact"))
    used: set[str] = set()
    case_index = 0
    for category in CATEGORIES:
        for _within in range(count_per_category):
            if category == "negative":
                selected: list[dict] = []
            elif category == "multi_fact":
                selected = []
                for row in multi_pool:
                    row_id = str(row["id"])
                    key = canonical_key(str(row["gold_fields"]["key"]))
                    if row_id in used or key in {
                        canonical_key(str(item["gold_fields"]["key"])) for item in selected
                    }:
                        continue
                    selected.append(row)
                    used.add(row_id)
                    if len(selected) == 3:
                        break
            else:
                selected = []
                for row in by_category[category]:
                    if str(row["id"]) not in used:
                        selected = [row]
                        used.add(str(row["id"]))
                        break
            if category != "negative" and not selected:
                raise ValueError(f"insufficient source rows for {split} {category}")
            cases.append(_case(split, category, case_index, selected, distractors))
            case_index += 1
    return cases


def _write_jsonl(path: Path, cases: list[SessionCase]) -> str:
    payload = "".join(
        json.dumps(case.to_dict(), ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        + "\n"
        for case in cases
    ).encode()
    if path.exists() and path.read_bytes() != payload:
        raise FileExistsError(f"refusing to overwrite different frozen corpus: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def build_corpora(repo: Path, output: Path) -> dict:
    paths = {
        "train": repo / "parser_corpus/v1/train.jsonl",
        "b2": repo / "parser_corpus/v1/batteries/b2_paraphrase_holdout.jsonl",
        "b3": repo / "parser_corpus/v1/batteries/b3_negative.jsonl",
        "b4": repo / "parser_corpus/v1/batteries/b4_unseen_key.jsonl",
    }
    for name, path in paths.items():
        if _sha256(path) != SOURCE_HASHES[name]:
            raise ValueError(f"source corpus hash mismatch: {name}")
    train = _rows(paths["train"])
    b2 = _rows(paths["b2"])
    b3 = _rows(paths["b3"])
    b4 = _rows(paths["b4"])
    development = _build_split("development", 24, train, train, _negative(train))
    heldout = _build_split("heldout", 12, b2, b4, _negative(b3))
    development_ids = {source for case in development for source in case.source_ids}
    heldout_ids = {source for case in heldout for source in case.source_ids}
    if development_ids & heldout_ids:
        raise ValueError("development and heldout source IDs overlap")
    hashes = {
        "development": _write_jsonl(output / "development.jsonl", development),
        "heldout": _write_jsonl(output / "heldout.jsonl", heldout),
    }
    manifest = {
        "version": "mercy-perception-conformance-corpus-v1",
        "seed": SEED,
        "source_hashes": SOURCE_HASHES,
        "corpus_hashes": hashes,
        "counts": {"development": len(development), "heldout": len(heldout)},
        "categories": {
            split: dict(sorted(Counter(case.category for case in cases).items()))
            for split, cases in (("development", development), ("heldout", heldout))
        },
        "heldout_character_bands": {
            "8000_12000": sum(8_000 <= case.character_count <= 12_000 for case in heldout),
            "12001_18000": sum(12_001 <= case.character_count <= 18_000 for case in heldout),
            "18001_23000": sum(18_001 <= case.character_count <= 23_000 for case in heldout),
        },
        "longmemeval_or_private_inputs_used": False,
    }
    manifest_payload = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    manifest_path = output / "manifest.json"
    if manifest_path.exists() and manifest_path.read_bytes() != manifest_payload:
        raise FileExistsError("refusing to overwrite a different corpus manifest")
    manifest_path.write_bytes(manifest_payload)
    return manifest


def load_cases(path: Path) -> tuple[SessionCase, ...]:
    return tuple(session_case_from_dict(row) for row in _rows(path))
