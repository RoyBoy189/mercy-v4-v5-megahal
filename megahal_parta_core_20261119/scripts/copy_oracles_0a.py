"""Step 0a: copy the at-risk temp scripts and the design output into this folder, byte for byte.

Run once:  <python> -I -B -X utf8 scripts/copy_oracles_0a.py
It refuses to overwrite an existing destination file. It writes
oracles/ORACLE_MANIFEST.json and design/DESIGN_MANIFEST.json with the source path,
sha256 and byte count of every copied file. Nothing is executed and nothing is changed
at the sources.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
TEMP = Path(
    "C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/"
    "c14a4036-0e92-435e-a738-995438b52a45"
)
SCRATCH = TEMP / "scratchpad"
PROPOSAL_REF = REPO / "megahal_study_20261115" / "proposal_ref"

# Files the checks will execute. Everything else is evidence only.
EXECUTED = [
    (PROPOSAL_REF / "ref2.py", "oracles/ref2.py"),
    (PROPOSAL_REF / "ref2_output.txt", "oracles/ref2_output.txt"),
    (SCRATCH / "v3check_rederive3" / "core.py", "oracles/v3check_rederive3/core.py"),
    (SCRATCH / "v3check_rederive3" / "walks.py", "oracles/v3check_rederive3/walks.py"),
]

# Whole folders kept as evidence (not imported, not run).
EVIDENCE_DIRS = [
    "v3check_rederive3",
    "v3check_adversarial3",
    "v2check_rederive2",
    "v2check_consistency2",
    "rederive_lens",
    "adv_logic",
    "cold_reader_check",
    "proposal_ref",
    "critic_mech",
    "critic_evidence",
    "critic_build",
    "wf_out",
]

# Workflow outputs behind the plan (JSON; the text fields are extracted beside them).
DESIGN_FILES = [
    (TEMP / "tasks" / "we8iyxp1p.output", "design/raw/explore_we8iyxp1p.output.json"),
    (TEMP / "tasks" / "whb7lkabb.output", "design/raw/design_whb7lkabb.output.json"),
    (Path("C:/Users/roypo/.claude/plans/abundant-rolling-wind.md"), "design/APPROVED_PLAN_20261119.md"),
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy(src: Path, rel: str, role: str, rows: list) -> None:
    dst = ROOT / rel
    if dst.exists():
        raise SystemExit(f"refusing to overwrite {dst}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    a, b = sha256(src), sha256(dst)
    if a != b:
        raise SystemExit(f"copy differs from source: {src}")
    rows.append({"file": rel, "source": str(src).replace("\\", "/"), "sha256": a,
                 "bytes": dst.stat().st_size, "role": role})


def main() -> int:
    oracle_rows: list = []
    for src, rel in EXECUTED:
        copy(src, rel, "executed", oracle_rows)
    for name in EVIDENCE_DIRS:
        base = SCRATCH / name
        for src in sorted(p for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
            rel = "oracles/evidence/" + name + "/" + src.relative_to(base).as_posix()
            copy(src, rel, "evidence only", oracle_rows)
    notes = [
        "Files with role 'executed' are the only ones the checks import or run.",
        "oracles/ref2.py is the copy kept beside the proposal (megahal_study_20261115/proposal_ref). "
        "oracles/evidence/proposal_ref/ref2.py is the temp copy; the two differ only in the "
        "docstring on line 1 (reported by a reviewer on 2026-11-19, not re-checked here).",
        "The attack*.py scripts exec ref2.py from a hard-coded absolute path and print at module "
        "level, so they are kept as evidence and never imported.",
    ]
    (ROOT / "oracles").mkdir(exist_ok=True)
    with open(ROOT / "oracles" / "ORACLE_MANIFEST.json", "x", encoding="utf-8", newline="\n") as f:
        json.dump({"step": "0a", "notes": notes, "files": oracle_rows}, f, indent=2, ensure_ascii=False)
        f.write("\n")

    design_rows: list = []
    for src, rel in DESIGN_FILES:
        copy(src, rel, "design record", design_rows)
    # Extract the text fields of the two workflow outputs so they can be read as documents.
    extracts = [
        ("design/raw/explore_we8iyxp1p.output.json",
         {"interfaces": "EXPLORE_1_REUSABLE_INTERFACES.md", "references": "EXPLORE_2_REFERENCE_SCRIPTS.md",
          "spec": "EXPLORE_3_SPEC_ISSUES_AND_PREREG_CONVENTIONS.md"}),
        ("design/raw/design_whb7lkabb.output.json",
         {"plan": "DESIGN_PLANNER.md", "critic_spec": "DESIGN_CRITIC_SPEC_COVERAGE.md",
          "critic_feasibility": "DESIGN_CRITIC_FEASIBILITY.md"}),
    ]
    for raw_rel, fields in extracts:
        data = json.loads((ROOT / raw_rel).read_text(encoding="utf-8"))
        result = data["result"] if isinstance(data, dict) and "result" in data else data
        for key, name in fields.items():
            dst = ROOT / "design" / name
            if dst.exists():
                raise SystemExit(f"refusing to overwrite {dst}")
            with open(dst, "x", encoding="utf-8", newline="\n") as f:
                f.write(result[key].rstrip("\n") + "\n")
            design_rows.append({"file": "design/" + name, "source": raw_rel + "#" + key,
                                "sha256": sha256(dst), "bytes": dst.stat().st_size,
                                "role": "extracted text"})
    with open(ROOT / "design" / "DESIGN_MANIFEST.json", "x", encoding="utf-8", newline="\n") as f:
        json.dump({"step": "0a", "files": design_rows}, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"copied {len(oracle_rows)} oracle/evidence files and {len(design_rows)} design files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
