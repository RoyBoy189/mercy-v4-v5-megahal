"""Part A core: the two-stage freeze (pattern: mercy_searcher/fresh_prose_1_20261116/fp.py).

Run from any folder, with the pinned interpreter and flags:

    <python> -I -B -X utf8 freeze.py spec
    <python> -I -B -X utf8 freeze.py code
    <python> -I -B -X utf8 freeze.py code --amendment AMENDMENT_<YYYYMMDD>.md
    <python> -I -B -X utf8 freeze.py check [--require spec,code]

A "freeze" is a JSON file that lists files of this folder with the sha256 of their raw
bytes. "Stage 1" is everything that must be fixed before any package code exists. "Stage 2"
is the package, the remaining scripts and the tests. Standard library only.

RULES. Each rule ends with its source:
    [T..]  the lead's binding triage of 2026-11-19;
    [0b]   the lead's instructions for this file in step 0b;
    [G..]  the lead's rulings of 2026-11-19 on the three step-0b reviews. SC.. names a
           finding of design/REVIEW_0B_SCRIPTS.md, PF.. a finding of
           design/REVIEW_0B_PREREG_FIXTURES.md;
    [P..]  a clause of PREREG.md;
    [D]    a choice of this script's drafter. It fills a gap. The lead confirmed these on
           2026-11-19.

F1  A freeze file has the form {"at": <UTC time>, "files": {<name>: <sha256>}}. Names are
    paths relative to this folder, with forward slashes. "at" is the only value taken from
    the system clock. Nothing else in this script reads a clock. [0b] The registered seed
    is derived from the "files" object alone, so "at" does not enter it (F9). [G4]
F2  Hashes are over raw bytes. A change of line ends is a change. [0b]
F3  STAGE 1 (FROZEN_SPEC.json) = every name in STAGE1_NAMED below, plus every file that
    is under oracles/ or corpus/ at the time of the freeze. [T19]
F4  STAGE 2 (FROZEN_CODE.json) = every file under parta/, scripts/ and tests/ that is not
    a stage-1 file [T19]; and, so that the code freeze pins what came before it,
    FROZEN_SPEC.json and every AMENDMENT_<tag>.md and AMENDMENT_<tag>.json that exists in
    this folder [D]. No file under oracles/ is a stage-2 file: that folder is closed at
    stage 1 (F11), and the oracle loader lives under tests/. [G6, SC2; P2.1, P2.2]
F5  Folders named __pycache__ are not hashed and are not "extra". Their number is printed.
    Runs use -B, so none should exist. [D]
F6  "spec" refuses, and writes nothing, if any of these holds:
      a. FROZEN_SPEC.json or any FROZEN_CODE*.json exists; [0b]
      b. a name in STAGE1_NAMED does not exist; [D]
      c. a line of PREREG.md contains "GO: PENDING" (Roy's go is not yet quoted); [0b]
      d. a manifest names a file whose byte count or sha256 differs from the file on
         disk; or a vendored file is not named in VENDOR_MANIFEST.json; or a file under
         oracles/ or corpus/ is not named in that folder's manifest (the manifest itself
         excepted); [D]
      e. a stage-2 file already exists under parta/, scripts/ or tests/ (the approved
         plan freezes stage 1 before any package code exists); [D]
      f. a file named by F13 exists and is not a stage-1 file. [D]
F7  "code" refuses, and writes nothing, if FROZEN_CODE.json exists [0b], if stage 1 is
    not frozen, if the stage-1 check fails, or if one of parta/, scripts/, tests/ holds
    no stage-2 file [D].
F8  "code --amendment AMENDMENT_<tag>.md" writes FROZEN_CODE_<tag>.json beside the kept
    original [0b]. <tag> is YYYYMMDD, or YYYYMMDD_b, _c and so on for a later amendment
    on the same day [P10.1]. The rest of this rule is [D]. The tag comes from the
    amendment's file name, never from the clock. The command refuses if FROZEN_CODE.json
    does not exist, if the amendment file is not in this folder, if FROZEN_CODE_<tag>.json
    exists, if the stage-1 check fails, or if an earlier freeze or amendment file has
    changed. It does not refuse because stage-2 files differ from the code freeze in
    force: after an amendment they are meant to. The new freeze has two more keys,
    "amendment" and "supersedes" (file names). By F4 its "files" also hold
    FROZEN_SPEC.json, every earlier code freeze and every amendment file.
    An amendment is two files, AMENDMENT_<tag>.md and AMENDMENT_<tag>.json. The command
    refuses if AMENDMENT_<tag>.json does not exist, and the new freeze pins both.
    [G7, SC3; P10.1, P10.2]
F9  The first FROZEN_CODE.json is never rewritten. The registered run's seed is derived
    from it once and reused after any amendment [T6]. The seed's base string is
    "parta-core|" + h. Here h is the sha256 hex digest of
        json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8")
    and files is the "files" object of the first FROZEN_CODE.json. "at" is not hashed, so
    freezing the same stage-2 bytes again gives the same h. [G4; P4.3.2]
    registered_base_hash() returns h. first_code_sha256() returns the sha256 of the file
    itself; that value is only recorded. Both raise Refused if a code freeze written
    later pins a different sha256 for FROZEN_CODE.json: the seed must not be derived
    from an altered file. "check" reports that case as "changed" and does not raise.
    [G4, SC10]
    Between the stage-2 freeze and the first registered result no check is run under the
    registered seed. [G4; P4.3.3]
    A freeze file that is deleted can be written again by the same command; this script
    cannot detect that. The record is the sha256 printed at each freeze and written into
    every result (PREREG P4.9.2, P8.11). The printed sha256 is copied into the hand-off
    to Roy on the day of each freeze. This script keeps no log of its freezes.
    [G4, SC5]
F10 The code freeze in force is the one that no other code freeze supersedes. There must
    be exactly one, and its chain of "supersedes" must end at FROZEN_CODE.json. [D]
F11 "check" verifies every stage that is frozen and names every problem: [0b]
      changed  a frozen file whose sha256 differs;
      missing  a frozen file that does not exist;
      extra    a file under corpus/ or oracles/ that is not in the stage-1 freeze; once
               stage 2 is frozen, a file under parta/, scripts/ or tests/ that is in
               neither freeze, and an AMENDMENT_<tag> file that the code freeze in force
               does not pin; and any file named by F13 that is not frozen;
      error    a freeze file that cannot be read, a broken chain (F10), or a required
               stage that is not frozen (F12).
    corpus/ and oracles/ are closed at the stage-1 freeze: no file is ever added to
    either. [G6, SC2; P2.1] The amendment files are covered by [G7, SC3].
F12 Exit codes of "check": 0 = every frozen stage verified and every required stage is
    frozen; 1 = at least one problem; 3 = nothing is frozen yet (only without
    --require). "--require spec,code" turns a stage that is not frozen into a problem.
    The registered run must use "--require spec,code" [T6]. A refused "spec" or "code"
    exits 1. [D]
F13 Scripts put this folder first on sys.path [T21]. A Python file here, or a folder
    here with an __init__ file, could then hide a standard-library module. So "check"
    reports as "extra" any *.py, *.pyw, *.pyc, *.pyd or *.pth file in this folder that is
    not frozen, and any folder here that has an __init__ file with one of those suffixes
    and is not parta, scripts or tests. A folder that holds only __init__.pyc is
    importable too: -B stops bytecode being written, not read. [D; SC13]
F14 Not hashed by this script: results/, the reports, and the files under design/ other
    than DESIGN_MANIFEST.json and DESIGN_MANIFEST_0B.json. Those two manifests record the
    sha256 of each design file and of each step-0b record, and "spec" verifies them once
    (F6d). T19 does not list the design files. [D]
F15 There is no second freeze of stage 1. A stage-1 file is never edited after its
    freeze. A change that Roy approves goes into new files named by a dated amendment;
    the next code freeze pins the amendment files (F4). No FROZEN_SPEC_<YYYYMMDD>.json
    is ever written. [0b; D; G9; P10.2]

Other code may import this file. verify(require) returns the same findings as "check".
run_checks.py calls verify(require=("spec", "code")) in its own process and never starts
this file as a command (PREREG P2.4). registered_base_hash() and first_code_sha256() are
described in F9.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# The standard-library imports above come first on purpose: once the folder root is on
# sys.path, a file placed in this folder could otherwise shadow one of them (F13).
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:  # [T21] -I leaves the script's folder off sys.path
    sys.path.insert(0, str(ROOT))

SPEC_NAME = "FROZEN_SPEC.json"
CODE_NAME = "FROZEN_CODE.json"
TAG = r"\d{8}(?:_[b-z])?"  # YYYYMMDD, then _b, _c ... for a later amendment on the same day (PREREG P10.1)
CODE_RE = re.compile(rf"^FROZEN_CODE(?:_({TAG}))?\.json$")
AMENDMENT_RE = re.compile(rf"^AMENDMENT_({TAG})\.md$")
AMENDMENT_FILE_RE = re.compile(rf"^AMENDMENT_{TAG}\.(?:md|json)$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
GO_PLACEHOLDER = "GO: PENDING"
PREREG = "PREREG.md"

VENDORED = [
    "parta/vendor/mercy_v5_min/events.py",
    "parta/vendor/mercy_v5_min/contracts.py",
    "parta/vendor/identity_prior/letter_prior.py",
    "parta/vendor/identity_prior/alphabet.py",
    "parta/vendor/megahal_port/segment.py",
]
CORPUS_FILES = [
    "corpus/personality_default.txt",
    "corpus/pool_sample_v1.jsonl",
    "corpus/pool_cues_v1.jsonl",
    "corpus/pool_voicecheck_v1.jsonl",
]
# manifest -> the stage-1 files that must be named in it (F6d)
MANIFESTS = {
    "design/DESIGN_MANIFEST.json": [],
    "design/DESIGN_MANIFEST_0B.json": [],
    "oracles/ORACLE_MANIFEST.json": [],
    "parta/vendor/VENDOR_MANIFEST.json": VENDORED,
    "corpus/CORPUS_MANIFEST.json": CORPUS_FILES,
}
STAGE1_NAMED = [
    "BUILD_SPEC.md",
    "PREREG.md",
    "FIXTURES.json",
    "freeze.py",
    "pytest.ini",
    "scripts/copy_oracles_0a.py",
    "scripts/vendor_copy.py",
    "scripts/build_pool_sample.py",
    "scripts/fixtures_build.py",
] + sorted(MANIFESTS) + VENDORED + CORPUS_FILES
STAGE1_TREES = ["oracles", "corpus"]              # walked whole by "spec" (F3)
STAGE1_CLOSED = ["corpus", "oracles"]             # no file may ever be added here after stage 1 (F11, PREREG P2.1)
STAGE2_TREES = ["parta", "scripts", "tests"]      # walked by "code"; stage-1 files left out (F4)
STAGE2_REQUIRED = ["parta", "scripts", "tests"]   # each must hold a stage-2 file at the code freeze (F7)
IMPORTABLE_SUFFIXES = {".py", ".pyw", ".pyc", ".pyd", ".pth"}


class Refused(Exception):
    """A freeze command will not run. The message says why."""


# ------------------------------------------------------------------ small helpers
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def now_utc() -> str:
    """The one clock read of this script (F1)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def walk(tree: str) -> tuple[list[str], int]:
    """Every file under ROOT/tree as a sorted list of relative names, and the number of
    __pycache__ folders left out (F5)."""
    base = ROOT / tree
    names: list[str] = []
    skipped = 0
    if not base.is_dir():
        return names, skipped
    for folder, dirs, files in os.walk(base):
        if "__pycache__" in dirs:
            dirs.remove("__pycache__")
            skipped += 1
        dirs.sort()
        for name in files:
            names.append((Path(folder) / name).relative_to(ROOT).as_posix())
    return sorted(names), skipped


def walk_all(trees: list[str]) -> tuple[list[str], int]:
    names: list[str] = []
    skipped = 0
    for tree in trees:
        n, s = walk(tree)
        names += n
        skipped += s
    return sorted(names), skipped


def parse_freeze(name: str, data: bytes) -> dict:
    """Parse the bytes of a freeze file and check its form (F1)."""
    try:
        doc = json.loads(data.decode("utf-8"))
    except ValueError as e:  # UnicodeDecodeError is a ValueError
        raise Refused(f"{name} cannot be read as JSON: {e}")
    ok = (isinstance(doc, dict) and isinstance(doc.get("at"), str) and isinstance(doc.get("files"), dict)
          and all(isinstance(k, str) and isinstance(v, str) and SHA_RE.match(v) for k, v in doc["files"].items()))
    if not ok:
        raise Refused(f'{name} is not of the form {{"at": ..., "files": {{name: sha256}}}}')
    return doc


def read_freeze(name: str) -> dict:
    """Load a freeze file and check its form (F1)."""
    try:
        data = (ROOT / name).read_bytes()
    except OSError as e:
        raise Refused(f"{name} cannot be read as JSON: {e}")
    return parse_freeze(name, data)


def write_new(name: str, doc: dict) -> str:
    """Write a freeze file that must not exist yet. Returns its sha256."""
    body = (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    path = ROOT / name
    with open(path, "xb") as f:  # "x": fails if the file exists
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    return hashlib.sha256(body).hexdigest()


def hash_names(names: list[str]) -> dict:
    return {n: sha256_file(ROOT / n) for n in sorted(names)}


def code_freeze_names() -> list[str]:
    return sorted(p.name for p in ROOT.iterdir() if p.is_file() and CODE_RE.match(p.name))


def amendment_file_names() -> list[str]:
    """Every AMENDMENT_<tag>.md and AMENDMENT_<tag>.json in this folder."""
    return sorted(p.name for p in ROOT.iterdir() if p.is_file() and AMENDMENT_FILE_RE.match(p.name))


def files_digest(files: dict) -> str:
    """F9: the sha256 hex digest of a "files" object in its one fixed byte form. "at" is not part of it."""
    return hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def first_code_checked() -> tuple[str, dict]:
    """F9. The first FROZEN_CODE.json, read once: (sha256 of its bytes, its document).
    Raises Refused if it does not exist or cannot be read, or if a code freeze written later
    pins a different sha256 for it (SC10)."""
    try:
        data = (ROOT / CODE_NAME).read_bytes()
    except OSError as e:
        raise Refused(f"{CODE_NAME} cannot be read ({e.__class__.__name__}); stage 2 is not frozen")
    digest = hashlib.sha256(data).hexdigest()
    doc = parse_freeze(CODE_NAME, data)
    for name in code_freeze_names():
        if name != CODE_NAME and read_freeze(name)["files"].get(CODE_NAME) != digest:
            raise Refused(f"{CODE_NAME} does not have the sha256 that {name} pins for it; the seed must not be derived")
    return digest, doc


def first_code_sha256() -> str:
    """sha256 of the bytes of the first FROZEN_CODE.json, for the record (F9, T6). It is not the
    source of the seed: see registered_base_hash(). Raises Refused as first_code_checked() does."""
    return first_code_checked()[0]


def registered_base_hash() -> str:
    """F9, G4: the h of PREREG P4.3.2. The registered run's base string is "parta-core|" + h.
    h is the sha256 hex digest of json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8"),
    where files is the "files" object of the first FROZEN_CODE.json. "at" is not hashed.
    Raises Refused as first_code_checked() does."""
    return files_digest(first_code_checked()[1]["files"])


# ------------------------------------------------------------------ stage contents
def stage1_names() -> list[str]:
    """F3."""
    walked, _ = walk_all(STAGE1_TREES)
    return sorted(set(STAGE1_NAMED) | set(walked))


def stage2_names(stage1: set) -> list[str]:
    """F4, without the freeze and amendment files that a code freeze also pins."""
    walked, _ = walk_all(STAGE2_TREES)
    return [n for n in walked if n not in stage1]


def root_importables() -> list[str]:
    """F13: names in this folder that Python could import once the folder is on sys.path."""
    out = []
    for p in sorted(ROOT.iterdir()):
        if p.is_file() and p.suffix.lower() in IMPORTABLE_SUFFIXES:
            out.append(p.name)
        elif p.is_dir() and p.name not in STAGE2_TREES:
            out += [f"{p.name}/{q.name}" for q in sorted(p.glob("__init__.*")) if q.suffix.lower() in IMPORTABLE_SUFFIXES]
    return out


def manifest_problems() -> list[str]:
    """F6d: every manifest must agree with the files on disk."""
    problems = []
    for man, must_name in sorted(MANIFESTS.items()):
        path = ROOT / man
        if not path.exists():
            continue  # reported as a missing stage-1 file
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))["files"]
            listed = {r["file"]: r for r in rows}
        except (ValueError, KeyError, TypeError) as e:
            problems.append(f'{man}: no readable "files" list ({e.__class__.__name__})')
            continue
        for name, row in sorted(listed.items()):
            f = ROOT / name
            if not f.is_file():
                problems.append(f"{man}: names {name}, which does not exist")
            elif sha256_file(f) != row.get("sha256"):
                problems.append(f"{man}: sha256 of {name} differs from the file on disk")
            elif "bytes" in row and f.stat().st_size != row["bytes"]:
                problems.append(f"{man}: byte count of {name} differs from the file on disk")
        tree = man.split("/")[0]
        here = walk(tree)[0] if tree in STAGE1_TREES else []  # every file of a stage-1 folder must be named
        for name in sorted(set(must_name) | set(here)):
            if name != man and name not in listed:
                problems.append(f"{man}: does not name {name}")
    return problems


def placeholder_lines() -> list[int]:
    """F6c: line numbers of PREREG.md that still hold the GO placeholder."""
    text = (ROOT / PREREG).read_text(encoding="utf-8")
    return [i for i, line in enumerate(text.split("\n"), 1) if GO_PLACEHOLDER in line]


# ------------------------------------------------------------------ verification
def code_chain(found: dict) -> tuple[str | None, dict]:
    """F10: the code freeze in force and every code freeze document. Problems go to found["errors"]."""
    docs = {}
    for name in code_freeze_names():
        try:
            docs[name] = read_freeze(name)
        except Refused as e:
            found["errors"].append(str(e))
    if not docs:
        return None, docs
    if CODE_NAME not in docs:
        found["errors"].append(f"a dated code freeze exists but {CODE_NAME} does not (or is unreadable)")
    superseded = set()
    for name, doc in sorted(docs.items()):
        dated = name != CODE_NAME
        if not dated:
            if "supersedes" in doc or "amendment" in doc:
                found["errors"].append(f"{CODE_NAME} must be the first code freeze; it names an amendment")
            continue
        prev, amend = doc.get("supersedes"), doc.get("amendment")
        tag = CODE_RE.match(name).group(1)
        if not isinstance(prev, str) or prev not in docs or prev == name:
            found["errors"].append(f"{name}: supersedes {prev!r}, which is not a code freeze here")
        elif prev in superseded:
            found["errors"].append(f"{prev} is superseded by more than one code freeze")
        else:
            superseded.add(prev)
        if amend != f"AMENDMENT_{tag}.md":
            found["errors"].append(f"{name}: its amendment must be AMENDMENT_{tag}.md, found {amend!r}")
        for must in (amend, f"AMENDMENT_{tag}.json", prev, CODE_NAME):  # an amendment is two files (F8)
            if isinstance(must, str) and must not in doc["files"]:
                found["errors"].append(f"{name}: its files do not hold {must}")
    heads = [n for n in sorted(docs) if n not in superseded]
    if len(heads) != 1:
        found["errors"].append(f"exactly one code freeze must be in force; found {heads}")
        return None, docs
    seen, cur = set(), heads[0]
    while cur != CODE_NAME:  # the chain must end at the first freeze
        if not isinstance(cur, str) or cur in seen or cur not in docs:
            found["errors"].append(f"the chain of code freezes from {heads[0]} does not end at {CODE_NAME}")
            return None, docs
        seen.add(cur)
        cur = docs[cur].get("supersedes")
    off_chain = sorted(set(docs) - seen - {CODE_NAME})  # dated freezes that supersede each other in a loop (SC8)
    if off_chain:
        found["errors"].append(f'code freezes that the chain of "supersedes" from {heads[0]} to {CODE_NAME} '
                               f"does not reach: {off_chain}")
        return None, docs
    return heads[0], docs


def compare(doc: dict, part: dict) -> None:
    """Hash every file of one freeze. Adds names to part["changed"] and part["missing"]."""
    for name, want in sorted(doc["files"].items()):
        path = ROOT / name
        if not path.is_file():
            part["missing"].append(name)
        elif sha256_file(path) != want:
            part["changed"].append(name)


def verify(require=()) -> dict:
    """F11. Returns {"ok", "nothing_frozen", "stages", "by_stage", "changed", "missing", "extra", "errors", "notes"}.
    "stages" maps "spec" / "code" to {"file", "at", "files", "sha256"} for each stage that is frozen. The "code"
    entry also has "first_code_sha256" and "registered_base_hash" (F9), taken from the files as they are on disk.
    "by_stage" holds the changed / missing / extra names of each stage; the top-level lists are their unions."""
    for r in require:
        if r not in ("spec", "code"):
            raise ValueError(f"unknown stage {r!r}")
    by_stage = {s: {"changed": [], "missing": [], "extra": []} for s in ("spec", "code")}
    found = {"ok": False, "nothing_frozen": False, "stages": {}, "by_stage": by_stage, "changed": [], "missing": [],
             "extra": [], "errors": [], "notes": []}
    spec_exists = (ROOT / SPEC_NAME).is_file()
    frozen1: set = set()
    if spec_exists:
        try:
            doc1 = read_freeze(SPEC_NAME)
        except Refused as e:
            found["errors"].append(str(e))
            doc1 = None
        if doc1 is not None:
            frozen1 = set(doc1["files"])
            compare(doc1, by_stage["spec"])
            walked, skipped = walk_all(STAGE1_CLOSED)
            by_stage["spec"]["extra"] += [n for n in walked if n not in frozen1]
            if skipped:
                found["notes"].append(f"{skipped} __pycache__ folder(s) under corpus/ and oracles/ not hashed")
            found["stages"]["spec"] = {"file": SPEC_NAME, "at": doc1["at"], "files": len(doc1["files"]),
                                       "sha256": sha256_file(ROOT / SPEC_NAME)}
    head, docs = code_chain(found)
    frozen2: set = set()
    if docs and not spec_exists:
        found["errors"].append(f"a code freeze exists but {SPEC_NAME} does not")
    if head is not None:
        doc2 = docs[head]
        frozen2 = set(doc2["files"])
        compare(doc2, by_stage["code"])
        walked, skipped = walk_all(STAGE2_TREES)
        by_stage["code"]["extra"] += [n for n in walked if n not in frozen2 and n not in frozen1]
        if skipped:
            found["notes"].append(f"{skipped} __pycache__ folder(s) under parta/, scripts/ and tests/ not hashed")
        if SPEC_NAME not in frozen2:
            found["errors"].append(f"{head} does not pin {SPEC_NAME}")
        by_stage["code"]["extra"] += [n for n in amendment_file_names() if n not in frozen2]  # F11 (SC3)
        found["stages"]["code"] = {"file": head, "at": doc2["at"], "files": len(doc2["files"]),
                                   "sha256": sha256_file(ROOT / head)}
        # The two values of F9, read without the guard of first_code_checked(): "check" reports an altered
        # first freeze as "changed" and does not raise.
        if (ROOT / CODE_NAME).is_file():
            found["stages"]["code"]["first_code_sha256"] = sha256_file(ROOT / CODE_NAME)
        if CODE_NAME in docs:
            found["stages"]["code"]["registered_base_hash"] = files_digest(docs[CODE_NAME]["files"])
    if spec_exists or docs:
        by_stage["spec"]["extra"] += [n for n in root_importables() if n not in frozen1 and n not in frozen2]  # F13
    else:
        found["nothing_frozen"] = True
    for r in require:
        if r not in found["stages"]:
            found["errors"].append(f"required stage is not frozen: {r}")
    for key in ("changed", "missing", "extra"):
        for part in by_stage.values():
            part[key] = sorted(set(part[key]))
        found[key] = sorted(set(by_stage["spec"][key]) | set(by_stage["code"][key]))
    problems = found["changed"] or found["missing"] or found["extra"] or found["errors"]
    found["ok"] = not problems and not found["nothing_frozen"]
    return found


def print_findings(found: dict) -> None:
    for stage, label in (("spec", "stage 1"), ("code", "stage 2")):
        s = found["stages"].get(stage)
        if s is None:
            print(f"{label}: not frozen")
        else:
            print(f"{label}: {s['file']}  at {s['at']}  {s['files']} files  sha256 {s['sha256']}")
            if "first_code_sha256" in s:
                print(f"         sha256 of the first {CODE_NAME} (for the record, F9): {s['first_code_sha256']}")
            if "registered_base_hash" in s:
                print(f"         registered base hash h of its files (seed source, F9, PREREG P4.3.2): {s['registered_base_hash']}")
    for key in ("changed", "missing", "extra"):
        for name in found[key]:
            print(f"  {key:8s} {name}")
    for e in found["errors"]:
        print(f"  error    {e}")
    for n in found["notes"]:
        print(f"  note     {n}")


# ------------------------------------------------------------------ commands
def cmd_spec() -> int:
    """F6."""
    reasons = []
    existing = [n for n in [SPEC_NAME] + code_freeze_names() if (ROOT / n).exists()]
    if existing:
        raise Refused("already frozen (" + ", ".join(existing) + "); a change goes in a dated amendment and needs Roy's go")
    missing = [n for n in STAGE1_NAMED if not (ROOT / n).is_file()]
    if missing:
        reasons.append("stage-1 files that do not exist: " + ", ".join(missing))
    if (ROOT / PREREG).is_file():
        lines = placeholder_lines()
        if lines:
            reasons.append(f'{PREREG} still holds the placeholder "{GO_PLACEHOLDER}" on line(s) '
                           + ", ".join(map(str, lines)) + "; Roy's go must be quoted verbatim with its date first")
    reasons += manifest_problems()
    names = stage1_names()
    early = stage2_names(set(names))
    if early:
        reasons.append("stage-2 files exist before the stage-1 freeze (move a file that belongs to stage 1 into "
                       "STAGE1_NAMED, or remove it): " + ", ".join(early))
    extra = root_importables()
    extra = [n for n in extra if n not in names]
    if extra:
        reasons.append("importable files in the folder root that are not stage-1 files (F13): " + ", ".join(extra))
    if reasons:
        raise Refused("stage 1 not frozen:\n  - " + "\n  - ".join(reasons))
    doc = {"at": now_utc(), "files": hash_names(names)}
    digest = write_new(SPEC_NAME, doc)
    print(f"{SPEC_NAME} written: {len(names)} files, at {doc['at']}, sha256 {digest}")
    return 0


def cmd_code(amendment: str | None) -> int:
    """F7 and F8."""
    if not (ROOT / SPEC_NAME).is_file():
        raise Refused(f"stage 1 is not frozen: run `freeze.py spec` first ({SPEC_NAME} does not exist)")
    if amendment is None and code_freeze_names():
        raise Refused(f"{CODE_NAME} exists; after a dated amendment use `freeze.py code --amendment AMENDMENT_<YYYYMMDD>.md`")
    if amendment is not None and not (ROOT / CODE_NAME).is_file():
        raise Refused(f"{CODE_NAME} does not exist; the first code freeze takes no --amendment")
    found = verify()
    bad = [f"{k} {n}" for k in ("changed", "missing", "extra") for n in found["by_stage"]["spec"][k]]
    # After an amendment the stage-2 files differ from the code freeze in force; that is expected. What may
    # not differ is anything that freeze pins in the folder root: earlier freezes and amendment files.
    bad += [f"{k} {n}" for k in ("changed", "missing") for n in found["by_stage"]["code"][k] if "/" not in n]
    bad += found["errors"]
    if bad:
        raise Refused("the freeze check fails, so no code freeze is written:\n  - " + "\n  - ".join(bad))
    stage1 = set(read_freeze(SPEC_NAME)["files"])
    names = stage2_names(stage1)
    empty = [t for t in STAGE2_REQUIRED if not any(n.startswith(t + "/") for n in names)]
    if empty:
        raise Refused("no stage-2 file under: " + ", ".join(empty))
    # Every code freeze also pins the spec freeze, every earlier code freeze and every amendment file (F4, F8).
    pinned = [SPEC_NAME] + code_freeze_names() + amendment_file_names()
    if amendment is None:
        target, extra_keys = CODE_NAME, {}
    else:
        a = Path(amendment)
        m = AMENDMENT_RE.match(a.name)
        if m is None:
            raise Refused("the amendment must be named AMENDMENT_<YYYYMMDD>.md, or AMENDMENT_<YYYYMMDD>_b.md "
                          f"(_c, ...) for a later one on the same day; got {a.name}")
        tag = m.group(1)
        try:
            datetime.strptime(tag[:8], "%Y%m%d")  # is it a date; no clock is read
        except ValueError:
            raise Refused(f"{tag[:8]} in {a.name} is not a date")
        here = ROOT / a.name
        if not here.is_file() or (a.parent != Path(".") and a.resolve() != here.resolve()):
            raise Refused(f"{amendment} is not a file in {ROOT}")
        twin = f"AMENDMENT_{tag}.json"
        if not (ROOT / twin).is_file():
            raise Refused(f"{twin} does not exist; an amendment is two files and the .json is written before "
                          "the freeze (PREREG P10.1)")
        head = found["stages"]["code"]["file"]
        target = f"FROZEN_CODE_{tag}.json"
        if (ROOT / target).exists():
            raise Refused(f"{target} exists; it is never rewritten")
        extra_keys = {"amendment": a.name, "supersedes": head}
    doc = {"at": now_utc(), "files": hash_names(sorted(set(names) | set(pinned)))}
    doc.update(extra_keys)
    digest = write_new(target, doc)
    print(f"{target} written: {len(doc['files'])} files, at {doc['at']}, sha256 {digest}")
    if amendment is not None:
        print(f"amendment {extra_keys['amendment']}; supersedes {extra_keys['supersedes']}; "
              f"the first {CODE_NAME} is kept (sha256 {first_code_sha256()})")
    print(f"registered base hash h of the files of the first {CODE_NAME} (F9, PREREG P4.3.2): {registered_base_hash()}")
    return 0


def cmd_check(require: tuple) -> int:
    """F11 and F12."""
    found = verify(require)
    print_findings(found)
    if found["nothing_frozen"]:
        print(f"NOT FROZEN: neither {SPEC_NAME} nor {CODE_NAME} exists in {ROOT}")
        missing = [n for n in STAGE1_NAMED if not (ROOT / n).is_file()]
        print(f"stage-1 files that do not exist yet ({len(missing)} of {len(STAGE1_NAMED)} named):")
        for n in missing:
            print(f"  {n}")
        if (ROOT / PREREG).is_file() and placeholder_lines():
            print(f'{PREREG} holds the placeholder "{GO_PLACEHOLDER}" on line(s) ' + ", ".join(map(str, placeholder_lines())))
        if not require:
            return 3
    if found["ok"]:
        print("FREEZE CHECK OK")
        return 0
    print("FREEZE CHECK FAILED")
    return 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Two-stage freeze of the Part A core folder. See the module docstring.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("spec", help="hash the stage-1 files into FROZEN_SPEC.json (once)")
    c = sub.add_parser("code", help="hash the stage-2 files into FROZEN_CODE.json (once)")
    c.add_argument("--amendment", metavar="AMENDMENT_<YYYYMMDD>.md",
                   help="after a dated amendment: write FROZEN_CODE_<YYYYMMDD>.json beside the kept original")
    k = sub.add_parser("check", help="verify every frozen stage; name every changed, missing or extra file")
    k.add_argument("--require", default="", metavar="spec,code",
                   help="stages that must be frozen; a stage that is not is a problem")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "spec":
            return cmd_spec()
        if args.cmd == "code":
            return cmd_code(args.amendment)
        require = tuple(r for r in args.require.split(",") if r)
        if any(r not in ("spec", "code") for r in require):
            ap.error("--require takes spec, code or spec,code")
        return cmd_check(require)
    except Refused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
