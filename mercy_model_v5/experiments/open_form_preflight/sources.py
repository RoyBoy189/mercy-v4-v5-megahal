"""Hash-gated access to the preflight's frozen inputs."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


class IntegrityError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def resolve(path: str, repo: Path = REPO) -> Path:
    return (repo / path).resolve()


def _assert_hash(path: Path, expected: str, role: str) -> None:
    if not path.is_file():
        raise IntegrityError(f"missing {role}: {path}")
    actual = sha256(path)
    if actual != expected.lower():
        raise IntegrityError(f"hash mismatch for {role}: {path} ({actual} != {expected})")


def verify_design(repo: Path = REPO) -> dict[str, Any]:
    directory = repo / "experiments" / "open_form_preflight"
    freeze = load_json(directory / "DESIGN_FREEZE.json")
    for name, expected in freeze["files"].items():
        _assert_hash(directory / name, expected, f"design file {name}")
    manifest_path = directory / "SOURCE_MANIFEST.json"
    manifest = load_json(manifest_path)
    for entry in manifest["direct"]:
        _assert_hash(resolve(entry["path"], repo), entry["sha256"], entry["role"])

    # The already-pinned E2 manifest is a transitive inventory of the raw corpora.
    e2_entry = next(item for item in manifest["direct"] if item["role"].startswith("transitive"))
    e2 = load_json(resolve(e2_entry["path"], repo))
    _assert_hash(resolve(e2["source_receipt"], repo), e2["source_receipt_sha256"], "E2 source receipt")
    for population in ("historical", "fl_ask"):
        for item in e2[population]:
            _assert_hash(resolve(item["path"], repo), item["sha256"], f"E2 {population} source")

    tooling_path = directory / "TOOLING_FREEZE.json"
    if tooling_path.exists():
        tooling = load_json(tooling_path)
        for name, expected in tooling["files"].items():
            _assert_hash(directory / name, expected, f"tooling file {name}")
        for name, expected in tooling.get("tests", {}).items():
            _assert_hash((directory / name).resolve(), expected, f"tooling test {name}")
    return {"design": "VERIFIED", "direct_inputs": len(manifest["direct"]), "corpora": 84}


def frozen_closed_class(repo: Path = REPO) -> set[str]:
    manifest = load_json(repo / "experiments" / "open_form_preflight" / "SOURCE_MANIFEST.json")
    entry = next(item for item in manifest["direct"] if item["role"] == "frozen closed-class source")
    tree = ast.parse(resolve(entry["path"], repo).read_text(encoding="utf-8"))
    values: dict[str, set[str]] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in {"_EDGE", "_STOP"}:
                    value = ast.literal_eval(node.value)
                    values[target.id] = set(value)
    if set(values) != {"_EDGE", "_STOP"}:
        raise IntegrityError("could not extract frozen _EDGE and _STOP")
    return values["_EDGE"] | values["_STOP"]


def morphology_data(repo: Path = REPO) -> tuple[dict[str, str], dict[str, object]]:
    manifest = load_json(repo / "experiments" / "open_form_preflight" / "SOURCE_MANIFEST.json")
    word_entry = next(item for item in manifest["direct"] if item["role"] == "frozen WordNet features")
    frame_entry = next(item for item in manifest["direct"] if item["role"] == "frozen morphology tables")
    words = load_json(resolve(word_entry["path"], repo))["words"]
    frames = load_json(resolve(frame_entry["path"], repo))
    return words, frames


def source_manifest(repo: Path = REPO) -> dict[str, Any]:
    return load_json(repo / "experiments" / "open_form_preflight" / "SOURCE_MANIFEST.json")


def e2_manifest(repo: Path = REPO) -> dict[str, Any]:
    return load_json(repo / "experiments" / "e2" / "SOURCE_MANIFEST.json")
