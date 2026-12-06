"""Hash and deterministic JSON helpers shared by offline experiments."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def workspace_root(start: str | Path) -> Path:
    here = Path(start).resolve()
    for parent in (here, *here.parents):
        if (parent / "mercy_model_v5").is_dir() and (parent / "mercy_model_v4").is_dir():
            return parent
    raise RuntimeError("cannot locate IdentityExperiments workspace root")


def assert_design_freeze(directory: str | Path) -> None:
    assert_freeze(directory, "DESIGN_FREEZE.json")


def assert_freeze(directory: str | Path, filename: str) -> None:
    directory = Path(directory)
    freeze = json.loads((directory / filename).read_text(encoding="utf-8"))
    for relative, expected in freeze["files"].items():
        actual = sha256(directory / relative)
        if actual != expected:
            raise RuntimeError(f"design freeze mismatch for {relative}: {actual} != {expected}")


def assert_source_manifest(directory: str | Path) -> dict[str, Path]:
    directory = Path(directory)
    root = workspace_root(directory)
    manifest = json.loads((directory / "SOURCE_MANIFEST.json").read_text(encoding="utf-8"))
    resolved: dict[str, Path] = {}
    for name, entry in manifest["sources"].items():
        path = root / entry["path"]
        if sha256(path) != entry["sha256"]:
            raise RuntimeError(f"source hash mismatch for {name}: {path}")
        resolved[name] = path
    return resolved


def write_json(path: str | Path, value: Any) -> None:
    Path(path).write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

