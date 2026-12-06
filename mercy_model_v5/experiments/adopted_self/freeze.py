"""Freeze adopted-self design, source, and code identity before scoring."""

from __future__ import annotations

import argparse
from pathlib import Path

from experiments.integrity import sha256, workspace_root, write_json

HERE = Path(__file__).resolve().parent
CODE = (
    "__init__.py",
    "schema.py",
    "intake.py",
    "relatedness.py",
    "ledger.py",
    "voice.py",
    "runner.py",
    "freeze.py",
    "../../tests/test_adopted_self.py",
)
DESIGN = (
    "PREREG.md",
    "PREDICTIONS.json",
    "EXPOSURE_LEDGER.md",
    "VOICE_READER_INSTRUCTIONS.md",
    "fixtures/author_a.jsonl",
    "fixtures/author_b.jsonl",
    "fixtures/author_a_confirmation_v2.jsonl",
    "fixtures/author_b_confirmation_v2.jsonl",
)
SOURCES = {
    "boot_pool_personachat": "boot_pool/pool/pc.jsonl",
    "boot_pool_empatheticdialogues": "boot_pool/pool/ed.jsonl",
    "r3a_prereg": "mercy_model_v4/experiments/listener/PREREG_R3A_ROLEREV.md",
    "r3a_result": "mercy_model_v4/experiments/listener/RESULT_R3A_ROLEREV.md",
    "r3a_v2_prereg": "mercy_model_v4/experiments/listener/PREREG_R3A_ROLEREV_V2.md",
    "r3a_v2_result": "mercy_model_v4/experiments/listener/RESULT_R3A_ROLEREV_V2.md",
    "role_identity_result": "mercy_model_v4/experiments/role_identity/RESULT_ROLE_IDENTITY.md",
    "process_memory_result": "mercy_model_v5/experiments/process_memory_replay/RESULT.md",
    "reaction_draft": "mercy_model_v4/experiments/listener/PREREG_REACT_PILOT_DRAFT.md",
}


def freeze(*, force: bool = False) -> dict:
    destination = HERE / "DESIGN_FREEZE.json"
    if destination.exists() and not force:
        raise RuntimeError("design is already frozen; pass --force only for a disclosed pre-score repair")
    root = workspace_root(HERE)
    code_manifest = {name: sha256(HERE / name) for name in CODE}
    write_json(HERE / "CODE_MANIFEST.json", {"files": code_manifest})
    source_manifest = {
        "sources": {
            name: {"path": relative, "sha256": sha256(root / relative)}
            for name, relative in SOURCES.items()
        }
    }
    write_json(HERE / "SOURCE_MANIFEST.json", source_manifest)
    pinned = {
        **{name: sha256(HERE / name) for name in DESIGN},
        **{name: sha256(HERE / name) for name in CODE},
        "CODE_MANIFEST.json": sha256(HERE / "CODE_MANIFEST.json"),
        "SOURCE_MANIFEST.json": sha256(HERE / "SOURCE_MANIFEST.json"),
    }
    freeze_data = {
        "design": "adopted-self-v1",
        "seed": 20261002,
        "files": pinned,
        "confirmation_policy": "fit writes predictions before score may open sealed key",
        "live_authorized": False,
    }
    write_json(destination, freeze_data)
    return freeze_data


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    freeze(force=args.force)
    print(sha256(HERE / "DESIGN_FREEZE.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

