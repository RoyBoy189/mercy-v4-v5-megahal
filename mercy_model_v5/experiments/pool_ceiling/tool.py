"""Build and score the frozen human-response pool ceiling packet.

This module never invokes a model or network service.  It only creates an
opaque packet and scores separately supplied sealed labels.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from collections import Counter
from pathlib import Path

from experiments.integrity import (
    assert_design_freeze,
    assert_source_manifest,
    sha256,
    write_json,
)
from mercy_v5.retrieval import PoolRow, _SparseIndex
from mercy_v5.text import normalize, tokens

HERE = Path(__file__).resolve().parent
SEED = 20260930
TURN_RE = re.compile(r"### Turn (\d+)\s+\s*User: (.*?)\s+\s*Mercy:", re.DOTALL)
LABELS = ("DIRECT", "SPECIFIC", "ADDS", "REGISTER")


def _turns(path: Path) -> list[dict[str, object]]:
    date = path.stem
    found = []
    for match in TURN_RE.finditer(path.read_text(encoding="utf-8")):
        turn = int(match.group(1))
        if 1 <= turn <= 6:
            found.append(
                {
                    "turn_id": f"{date}:{turn}",
                    "date": date,
                    "turn": turn,
                    "text": " ".join(match.group(2).split()),
                }
            )
    if len(found) != 6:
        raise RuntimeError(f"expected six frozen turns in {path}, found {len(found)}")
    return found


def _top20(index: _SparseIndex, rows: list[PoolRow], query: str) -> list[tuple[PoolRow, float]]:
    ranked = index.bm25(query, 200)
    out: list[tuple[PoolRow, float]] = []
    seen: set[str] = set()
    for doc_id, score in ranked:
        key = normalize(rows[doc_id].response)
        if key in seen:
            continue
        seen.add(key)
        out.append((rows[doc_id], score))
        if len(out) == 20:
            break
    if len(out) != 20:
        raise RuntimeError(f"query produced only {len(out)} unique candidates")
    return out


def build(output: Path) -> dict[str, object]:
    assert_design_freeze(HERE)
    sources = assert_source_manifest(HERE)
    transcript_paths = [sources[date] for date in sorted(k for k in sources if k.startswith("2026-"))]
    turns = [turn for path in transcript_paths for turn in _turns(path)]
    if len(turns) != 30:
        raise RuntimeError(f"frozen population must contain 30 turns, got {len(turns)}")
    rows = _full_pool_rows(sources["boot_pool_ed"], sources["boot_pool_pc"])
    index = _SparseIndex([row.context for row in rows])
    response_counts = Counter(normalize(row.response) for row in rows)
    response_examples = {normalize(row.response): row.response for row in rows}
    generic = [response_examples[value] for value, _count in response_counts.most_common(15)]
    rng = random.Random(SEED)
    packet: list[dict[str, object]] = []
    key: list[dict[str, object]] = []
    for turn in turns:
        retrieved = _top20(index, rows, str(turn["text"]))
        for rank, (row, score) in enumerate(retrieved, 1):
            item_id = f"real:{turn['turn_id']}:{rank:02d}"
            packet.append({"item_id": item_id, "turn": turn["text"], "reply": row.response})
            key.append(
                {
                    "item_id": item_id,
                    "kind": "real",
                    "turn_id": turn["turn_id"],
                    "rank": rank,
                    "corpus": row.corpus,
                    "source_id": row.source_id,
                    "bm25": score,
                }
            )
    control_turns = rng.sample(turns, 15)
    for index_number, turn in enumerate(control_turns):
        controls = {
            "echo": str(turn["text"]),
            "generic": generic[index_number],
            "mismatch": _mismatch(rows, str(turn["text"]), index_number),
        }
        for kind, reply in controls.items():
            item_id = f"control:{kind}:{index_number + 1:02d}"
            packet.append({"item_id": item_id, "turn": turn["text"], "reply": reply})
            key.append({"item_id": item_id, "kind": kind, "turn_id": turn["turn_id"]})
    rng.shuffle(packet)
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "packet.json", {"labels": LABELS, "items": packet})
    write_json(output / "key.json", key)
    template = {
        "packet_sha256": sha256(output / "packet.json"),
        "reader": "",
        "labels": [
            {"item_id": item["item_id"], **dict.fromkeys(LABELS)}
            for item in packet
        ],
    }
    write_json(output / "labels.template.json", template)
    receipt = {
        "experiment": "pool_ceiling",
        "seed": SEED,
        "partner_calls": 0,
        "reader_calls": 0,
        "turns": 30,
        "real_candidates": 600,
        "controls": {"echo": 15, "generic": 15, "mismatch": 15},
        "packet_sha256": sha256(output / "packet.json"),
        "key_sha256": sha256(output / "key.json"),
        "source_hashes_verified": True,
    }
    write_json(output / "build_receipt.json", receipt)
    return receipt


def _full_pool_rows(ed_path: Path, pc_path: Path) -> list[PoolRow]:
    rows: list[PoolRow] = []
    for path, corpus in ((ed_path, "ed"), (pc_path, "pc")):
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                dialogue = json.loads(line)
                turns = dialogue["turns"]
                for index in range(len(turns) - 1):
                    if corpus == "ed" and not (
                        turns[index]["role"] == "speaker"
                        and turns[index + 1]["role"] == "listener"
                    ):
                        continue
                    rows.append(
                        PoolRow(
                            corpus=corpus,
                            dialogue_id=str(dialogue["id"]),
                            turn_idx=index + 1,
                            context=str(turns[index]["text"]),
                            response=str(turns[index + 1]["text"]),
                            direction=f"{turns[index]['role']}->{turns[index + 1]['role']}",
                        )
                    )
    return rows


def _mismatch(rows: list[PoolRow], turn: str, offset: int) -> str:
    query = set(tokens(turn))
    start = int.from_bytes(f"{SEED}:{offset}".encode(), "little") % len(rows)
    for step in range(len(rows)):
        reply = rows[(start + step * 7919) % len(rows)].response
        if not query & set(tokens(reply)) and normalize(reply) != normalize(turn):
            return reply
    raise RuntimeError("could not construct mismatched control")


def _boolean(value: object, field: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be a JSON boolean")
    return value


def _load_labels(path: Path, packet_hash: str) -> tuple[str, dict[str, dict[str, bool]]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("packet_sha256") != packet_hash:
        raise RuntimeError(f"label packet hash mismatch: {path}")
    reader = raw.get("reader")
    if not isinstance(reader, str) or not reader:
        raise ValueError(f"reader identity missing: {path}")
    labels: dict[str, dict[str, bool]] = {}
    for row in raw.get("labels", []):
        item_id = row.get("item_id")
        if not isinstance(item_id, str) or item_id in labels:
            raise ValueError(f"invalid or duplicate item id in {path}")
        labels[item_id] = {label: _boolean(row.get(label), label) for label in LABELS}
    return reader, labels


def _wilson(successes: int, total: int) -> tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    z = 1.959963984540054
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return (center - radius, center + radius)


def score(output: Path, reader_a: Path, reader_b: Path) -> dict[str, object]:
    assert_design_freeze(HERE)
    assert_source_manifest(HERE)
    packet_hash = sha256(output / "packet.json")
    packet = json.loads((output / "packet.json").read_text(encoding="utf-8"))["items"]
    key = {row["item_id"]: row for row in json.loads((output / "key.json").read_text(encoding="utf-8"))}
    name_a, labels_a = _load_labels(reader_a, packet_hash)
    name_b, labels_b = _load_labels(reader_b, packet_hash)
    expected = {row["item_id"] for row in packet}
    if set(labels_a) != expected or set(labels_b) != expected:
        raise RuntimeError("each reader must label every packet item exactly once")
    control = {}
    for kind in ("echo", "generic", "mismatch"):
        ids = [item_id for item_id, row in key.items() if row["kind"] == kind]
        rejected = {}
        for name, labels in ((name_a, labels_a), (name_b, labels_b)):
            rejected[name] = sum(not all(labels[item_id].values()) for item_id in ids)
        control[kind] = rejected
    valid = all(value >= 12 for kind in control.values() for value in kind.values())
    usable_turns: dict[str, set[str]] = {name_a: set(), name_b: set()}
    usable_counts: dict[str, Counter[str]] = {name_a: Counter(), name_b: Counter()}
    for item_id, meta in key.items():
        if meta["kind"] != "real":
            continue
        for name, labels in ((name_a, labels_a), (name_b, labels_b)):
            if all(labels[item_id].values()):
                usable_turns[name].add(meta["turn_id"])
                usable_counts[name][meta["turn_id"]] += 1
    consensus = {
        turn_id
        for turn_id in {meta["turn_id"] for meta in key.values() if meta["kind"] == "real"}
        if turn_id in usable_turns[name_a] and turn_id in usable_turns[name_b]
    }
    point = len(consensus) / 30
    interval = _wilson(len(consensus), 30)
    if not valid:
        verdict = "VOID_READER_CONTROLS"
    elif point >= 0.60 and interval[0] >= 0.40:
        verdict = "PRIMARY_SOURCE_VIABLE"
    elif point >= 0.30:
        verdict = "AUXILIARY_ONLY"
    else:
        verdict = "KILLED_AS_PRIMARY"
    agreement = {
        label: sum(labels_a[item_id][label] == labels_b[item_id][label] for item_id in expected)
        / len(expected)
        for label in LABELS
    }
    result = {
        "verdict": verdict,
        "reader_controls_valid": valid,
        "controls_rejected": control,
        "consensus_turns_with_usable": len(consensus),
        "total_turns": 30,
        "point": point,
        "wilson95": interval,
        "per_reader_turns_with_usable": {
            name_a: len(usable_turns[name_a]),
            name_b: len(usable_turns[name_b]),
        },
        "usable_candidates_per_turn": {
            name: dict(sorted(counts.items())) for name, counts in usable_counts.items()
        },
        "raw_label_agreement": agreement,
        "packet_sha256": packet_hash,
        "labels_sha256": {name_a: sha256(reader_a), name_b: sha256(reader_b)},
        "partner_calls": 0,
    }
    write_json(output / "result.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("output", type=Path)
    score_parser = sub.add_parser("score")
    score_parser.add_argument("output", type=Path)
    score_parser.add_argument("reader_a", type=Path)
    score_parser.add_argument("reader_b", type=Path)
    args = parser.parse_args()
    value = build(args.output) if args.command == "build" else score(args.output, args.reader_a, args.reader_b)
    print(json.dumps(value, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

