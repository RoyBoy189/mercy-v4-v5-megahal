"""Deterministic E2 population and blind packet construction."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import defaultdict, deque
from collections.abc import Iterable
from pathlib import Path
from typing import Any

SEED = 20260928
BRACKETED = re.compile(r"^\s*\[[^\]]+\]\s*$")
LABELS = ("addressed_question", "factual_contribution", "complaint_or_warning", "other")


def sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _value(row: dict[str, Any], *names: str, default: Any = None) -> Any:
    for name in names:
        if name in row:
            return row[name]
    return default


def load_corpora(paths: Iterable[Path], source_group: str) -> tuple[list[dict[str, Any]], list[str]]:
    eligible: list[dict[str, Any]] = []
    controls: list[str] = []
    histories: dict[tuple[str, str], deque[dict[str, str]]] = defaultdict(lambda: deque(maxlen=2))
    last_eligible: dict[tuple[str, str], dict[str, Any]] = {}
    for path in sorted(paths, key=lambda p: str(p)):
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            raw = json.loads(line)
            text = str(_value(raw, "them", "partner", "text", default="")).strip()
            if not text:
                continue
            default_persona = "roy" if source_group == "fl_ask" else path.stem.split(".")[0]
            persona = str(_value(raw, "persona", "speaker", default=default_persona))
            session = str(_value(raw, "session", "s", default=path.stem))
            key = (str(path), session)
            mercy = str(_value(raw, "mercy", "assistant", default="")).strip()
            if mercy:
                controls.append(mercy)
            ending_marker = bool(raw.get("bye")) or BRACKETED.fullmatch(text) is not None
            if ending_marker and key in last_eligible:
                last_eligible[key]["ended_next"] = True
            if BRACKETED.fullmatch(text):
                controls.append(text)
                continue
            record = {
                "source_group": source_group,
                "source_file": str(path),
                "source_line": line_number,
                "run_id": str(_value(raw, "run_id", default=path.parent.name)),
                "persona": persona,
                "session": session,
                "turn_index": int(_value(raw, "turn_index", "i", "turn", default=line_number - 1)),
                "context": list(histories[key]),
                "text": text,
                "ended_next": bool(raw.get("ended_next", False)),
            }
            if "warning_form" in raw:
                record["warning_form"] = raw["warning_form"]
            eligible.append(record)
            last_eligible[key] = record
            histories[key].append({"speaker": "partner", "text": text})
            if mercy:
                histories[key].append({"speaker": "mercy", "text": mercy})
    return eligible, controls


def stratified_sample(rows: list[dict[str, Any]], n: int, seed: int) -> list[dict[str, Any]]:
    if len(rows) < n:
        raise ValueError(f"need {n} eligible rows, found {len(rows)}")
    rng = random.Random(seed)
    buckets: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        buckets[(row["persona"], row["session"], row["run_id"])].append(row)
    for bucket in buckets.values():
        rng.shuffle(bucket)
    keys = sorted(buckets)
    rng.shuffle(keys)
    selected: list[dict[str, Any]] = []
    while len(selected) < n:
        progressed = False
        for key in keys:
            if buckets[key] and len(selected) < n:
                selected.append(buckets[key].pop())
                progressed = True
        if not progressed:
            raise AssertionError("stratified sampler exhausted unexpectedly")
    return selected


def build_population(
    historical_paths: Iterable[Path], fl_ask_paths: Iterable[Path], *, seed: int = SEED
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    historical_paths, fl_ask_paths = list(historical_paths), list(fl_ask_paths)
    historical, h_controls = load_corpora(historical_paths, "historical")
    fl_ask, f_controls = load_corpora(fl_ask_paths, "fl_ask")
    selected = stratified_sample(historical, 100, seed) + stratified_sample(fl_ask, 100, seed + 1)
    selected.sort(key=lambda row: (row["source_group"], row["source_file"], row["source_line"]))
    real: list[dict[str, Any]] = []
    for i, row in enumerate(selected, 1):
        real.append({"record_id": f"e2.real.{i:03d}", "is_control": False, **row})
    candidates = list(dict.fromkeys([*h_controls, *f_controls]))
    if len(candidates) < 20:
        raise ValueError(f"need 20 known Mercy/stage controls, found {len(candidates)}")
    rng = random.Random(seed + 2)
    controls = [
        {
            "record_id": f"e2.control.{i:02d}",
            "is_control": True,
            "source_group": "control",
            "context": [],
            "text": text,
        }
        for i, text in enumerate(rng.sample(candidates, 20), 1)
    ]
    packet = [*real, *controls]
    rng.shuffle(packet)
    excluded = sum(BRACKETED.fullmatch(text) is not None for text in [*h_controls, *f_controls])
    report = {
        "schema": "mercy.e2.population-report.v1",
        "seed": seed,
        "real_turns": len(real),
        "historical_turns": sum(r["source_group"] == "historical" for r in real),
        "fl_ask_turns": sum(r["source_group"] == "fl_ask" for r in real),
        "invalid_controls": len(controls),
        "bracketed_excluded": excluded,
        "source_sha256": {str(p): sha256_path(p) for p in [*historical_paths, *fl_ask_paths]},
    }
    return real, packet, report


def roy_sample(real: list[dict[str, Any]], seed: int = SEED) -> list[dict[str, Any]]:
    historical = [r for r in real if r["source_group"] == "historical"]
    fl_ask = [r for r in real if r["source_group"] == "fl_ask"]
    rng = random.Random(seed + 3)
    return rng.sample(historical, 20) + rng.sample(fl_ask, 20)


def label_template(packet: list[dict[str, Any]], actor: str) -> dict[str, Any]:
    return {
        "schema": "mercy.e2.blind-labels.v1",
        "status": "PENDING",
        "labelled_by": actor,
        "instructions": {
            "labels": list(LABELS),
            "multi_label": True,
            "first_to_serve": [*LABELS, "cant_tell"],
            "invalid_turn": "true only when the presented text is not a partner turn",
        },
        "labels": {
            row["record_id"]: {"labels": [], "cant_tell": None, "first_to_serve": None, "invalid_turn": None}
            for row in packet
        },
    }


def write_build(out: Path, real: list[dict[str, Any]], packet: list[dict[str, Any]], report: dict[str, Any]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    real_path, packet_path = out / "population.json", out / "blind_packet.json"
    real_path.write_text(json.dumps(real, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    packet_path.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "roy_40_packet.json").write_text(json.dumps(roy_sample(real), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report.update({"population_sha256": sha256_path(real_path), "blind_packet_sha256": sha256_path(packet_path)})
    (out / "build_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (out / "sonnet_labels.template.json").write_text(json.dumps(label_template(packet, "sonnet"), indent=2) + "\n", encoding="utf-8")
    (out / "roy_labels.template.json").write_text(json.dumps(label_template(roy_sample(real), "roy"), indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--historical", type=Path, nargs="+", required=True)
    parser.add_argument("--fl-ask", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    write_build(args.out, *build_population(args.historical, args.fl_ask))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
