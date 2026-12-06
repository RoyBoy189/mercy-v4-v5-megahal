"""Step 0c prep: copy the five vendored source files and the 349-line seed into this folder, byte for byte.

    <python> -I -B -X utf8 scripts/vendor_copy.py --dry-run     print what would be done; write nothing
    <python> -I -B -X utf8 scripts/vendor_copy.py               do it (step 0c; needs Roy's go)

"Vendored" means copied here and never edited, so the instrument does not change when the
original changes. Nothing is executed and nothing is changed at the sources.

What it does, in order:

V1  Reads each source file once and checks its byte count and sha256 against the values
    pinned in COPIES below. Any difference stops the script before anything is written.
V2  Refuses if any destination file exists, if parta/vendor/VENDOR_MANIFEST.json exists, or
    if corpus/CORPUS_MANIFEST.json already has a "seed" section. Nothing is overwritten.
V3  Writes each destination from the bytes that were hashed in V1, then reads it back and
    compares the sha256.
V4  Writes parta/vendor/VENDOR_MANIFEST.json: file, source, sha256 and bytes of the five
    vendored files.
V5  Adds the "seed" section and the seed file's row to corpus/CORPUS_MANIFEST.json. If that
    manifest does not exist it is created. If it exists (build_pool_sample.py ran first) the
    section is added and every other part is kept. The two scripts may run in either order
    and give the same manifest bytes.

The pinned values are those of DESIGN_PLANNER.md section 0 and BUILD_SPEC.md S19.1 and
S20.3. The drafter of this script recomputed all six with sha256sum on 2026-11-19 and they
were equal.

Destinations (the tree of DESIGN_PLANNER.md section 1):

    parta/vendor/mercy_v5_min/events.py         from mercy_model_v5/src/mercy_v5/events.py
    parta/vendor/mercy_v5_min/contracts.py      from mercy_model_v5/src/mercy_v5/contracts.py
    parta/vendor/identity_prior/letter_prior.py from mercy_model_v5/experiments/identity_prior_20261101/letter_prior.py
    parta/vendor/identity_prior/alphabet.py     from mercy_model_v5/experiments/identity_prior_20261101/alphabet.py
    parta/vendor/megahal_port/segment.py        from megahal_study_20261115/megahal/segment.py
    corpus/personality_default.txt              from megahal_study_20261115/fixtures/personality_default.txt

What it does NOT write: any __init__.py and parta/vendor/load.py. Those are package code
and belong to the build (stage 2). This script writes only stage-1 files.

If the script stops part-way through writing, the files it wrote stay. Delete them by hand
and run it again; it will not overwrite them.

The seed file has CRLF line ends and is copied in binary. Its facts (349 lines by
splitlines(), 349 CRLF, the character count without line ends) are counted from the bytes
and written into the manifest. The script stops if the line count is not 349 (S19.1).

--repo-root names the folder that holds the source trees. The default is the parent of
this folder. It exists so that a copy of this folder elsewhere can be tested. The hashes
are checked whatever it is. Standard library only. No clock is read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

# Standard-library imports first, so that nothing in the folder root can shadow them.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # [T21] -I leaves the script's folder off sys.path
    sys.path.insert(0, str(ROOT))

VENDOR_MANIFEST = "parta/vendor/VENDOR_MANIFEST.json"
CORPUS_MANIFEST = "corpus/CORPUS_MANIFEST.json"
VENDOR_FORMAT = "parta-vendor-manifest-v1"
CORPUS_FORMAT = "parta-corpus-manifest-v1"
SEED_LINES = 349

# (source, relative to the repository root; destination, relative to this folder; sha256; bytes; note)
COPIES = [
    ("mercy_model_v5/src/mercy_v5/events.py", "parta/vendor/mercy_v5_min/events.py",
     "bff13d9bc5d07c141ecae921ac8749794d092ceecb1ea3b29133849ab1aa76fb", 7712,
     "append-only event log; line 14 is `from .contracts import Actor, JsonValue`, so both files sit in one sub-package"),
    ("mercy_model_v5/src/mercy_v5/contracts.py", "parta/vendor/mercy_v5_min/contracts.py",
     "30498d28bf15d3e4fb38df15b2e23fdaee5a3247867d9babd7538651fbb0ab18", 4274,
     "imported by events.py; standard library only"),
    ("mercy_model_v5/experiments/identity_prior_20261101/letter_prior.py", "parta/vendor/identity_prior/letter_prior.py",
     "03822730609b9694466cc02aff889ea32a52231878d52cbf47dcc38020bba528", 5270,
     "letter model; line 24 is `from alphabet import ...` (a top-level name), so the loader must place "
     "`alphabet` in sys.modules only while this file loads"),
    ("mercy_model_v5/experiments/identity_prior_20261101/alphabet.py", "parta/vendor/identity_prior/alphabet.py",
     "2288a63256375a5b8ccf1a6def135db10ef87ffa7264bf1656ccda4ce499e27c", 1044,
     "normalize() and the 28-symbol alphabet"),
    ("megahal_study_20261115/megahal/segment.py", "parta/vendor/megahal_port/segment.py",
     "a139b8c7426194ddcb00d02996285e540374fc32e9050cad4e03ec9d275e1644", 833,
     "segment(): the only thing taken from the port"),
]
SEED = ("megahal_study_20261115/fixtures/personality_default.txt", "corpus/personality_default.txt",
        "0eba71383012cab3031349cefda2c01b833ec6037eed954a5b3ff4f0a25d5c53", 20435,
        "the 349-line seed; CRLF line ends kept")


class Stop(Exception):
    """The script will not go on. The message says why."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(obj) -> bytes:
    """The byte form of a manifest: sorted keys, two-space indent, LF, UTF-8."""
    return (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def read_sources(repo: Path) -> tuple[list[dict], list[str]]:
    """V1. Returns one item per copy and the list of problems."""
    items, problems = [], []
    for source, dest, want_sha, want_bytes, note in COPIES + [SEED]:
        path = repo / source
        if not path.is_file():
            problems.append(f"source does not exist: {path}")
            continue
        data = path.read_bytes()
        got = sha256_bytes(data)
        if len(data) != want_bytes or got != want_sha:
            problems.append(f"source differs from its pin: {source}: {len(data)} bytes sha256 {got}; "
                            f"pinned {want_bytes} bytes sha256 {want_sha}")
            continue
        items.append({"source": source, "file": dest, "sha256": got, "bytes": len(data), "note": note, "data": data})
    return items, problems


def seed_facts(data: bytes) -> dict:
    """Counted from the bytes. Hash first, decode after (S19.1)."""
    text = data.decode("utf-8")
    lines = text.splitlines()
    if len(lines) != SEED_LINES:
        raise Stop(f"the seed file gives {len(lines)} lines by splitlines(); BUILD_SPEC S19.1 requires {SEED_LINES}")
    return {
        "lines": len(lines),
        "blank_lines": sum(1 for line in lines if not line.strip()),
        "crlf": data.count(b"\r\n"),
        "bare_lf": data.count(b"\n") - data.count(b"\r\n"),
        "chars_without_line_ends": sum(len(line) for line in lines),
        "ascii_only": all(b < 128 for b in data),
        "line_ends": "CRLF",
    }


def vendor_manifest(items: list[dict]) -> dict:
    return {
        "format": VENDOR_FORMAT,
        "step": "0c",
        "written_by": "scripts/vendor_copy.py",
        "source_root": "the repository root: the parent folder of megahal_parta_core_20261119",
        "notes": [
            "Each file is a byte-for-byte copy. Vendored files are never edited.",
            "The loader must check each sha256 before loading and raise on a mismatch (BUILD_SPEC S20.3).",
            "No __init__.py and no load.py is written by vendor_copy.py; they are stage-2 package code.",
        ],
        "files": [{"file": i["file"], "source": i["source"], "sha256": i["sha256"], "bytes": i["bytes"],
                   "role": "vendored, verbatim", "note": i["note"]} for i in items],
    }


def corpus_manifest_with_seed(seed: dict) -> dict:
    """V5. The corpus manifest with the "seed" section added. Refuses to replace an existing section."""
    path = ROOT / CORPUS_MANIFEST
    if path.exists():
        man = json.loads(path.read_text(encoding="utf-8"))
        if man.get("format") != CORPUS_FORMAT or not isinstance(man.get("files"), list):
            raise Stop(f"{CORPUS_MANIFEST} exists and is not a {CORPUS_FORMAT} manifest")
    else:
        man = {"format": CORPUS_FORMAT, "files": []}
    if "seed" in man or any(r.get("file") == seed["file"] for r in man["files"]):
        raise Stop(f'{CORPUS_MANIFEST} already has a "seed" section; refusing to replace it')
    facts = seed_facts(seed["data"])
    man["seed"] = {
        "written_by": "scripts/vendor_copy.py",
        "file": seed["file"],
        "source": seed["source"],
        "class_rule": "every line is class seed, learn now, session seed:megahal_personality, turn = line index "
                      "from 0 (BUILD_SPEC S19.2)",
        "load_rule": "hash the raw bytes, then decode UTF-8 and split with splitlines() (BUILD_SPEC S19.1)",
        **facts,
    }
    man["files"] = sorted(man["files"] + [{"file": seed["file"], "section": "seed", "sha256": seed["sha256"],
                                           "bytes": seed["bytes"], "lines": facts["lines"]}],
                          key=lambda r: r["file"])
    return man


def write_new(rel: str, data: bytes) -> None:
    """V3. Create a file that must not exist, then read it back and compare."""
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "xb") as f:  # "x": fails if the file exists
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if sha256_bytes(path.read_bytes()) != sha256_bytes(data):
        raise Stop(f"{rel} does not read back as written")


def replace_manifest(rel: str, data: bytes) -> None:
    """Write the corpus manifest through a pending file, so a half-written manifest is never left."""
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_name(path.name + ".pending")
    with open(pending, "xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(pending, path)
    if sha256_bytes(path.read_bytes()) != sha256_bytes(data):
        raise Stop(f"{rel} does not read back as written")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Copy the vendored files and the seed into this folder. See the module docstring.")
    ap.add_argument("--dry-run", action="store_true", help="print what would be done and write nothing")
    ap.add_argument("--repo-root", default=str(ROOT.parent), help="folder that holds the source trees (default: the parent of this folder)")
    args = ap.parse_args(argv)
    repo = Path(args.repo_root)
    try:
        items, problems = read_sources(repo)
        existing = [rel for rel in [i["file"] for i in items] + [VENDOR_MANIFEST] if (ROOT / rel).exists()]
        problems += [f"destination exists, refusing to overwrite: {rel}" for rel in existing]
        seed = next((i for i in items if i["file"] == SEED[1]), None)
        corpus_man = None
        if seed is not None:
            try:
                corpus_man = corpus_manifest_with_seed(seed)
            except Stop as e:
                problems.append(str(e))
        vendored = [i for i in items if i["file"] != SEED[1]]
        vendor_bytes = dump(vendor_manifest(vendored))
        mode = "DRY RUN: nothing is written" if args.dry_run else "WRITING"
        print(f"vendor_copy.py  {mode}")
        print(f"folder       {ROOT.as_posix()}")
        print(f"source root  {repo.as_posix()}")
        for i in items:
            print(f"  copy  {i['source']}")
            print(f"    to  {i['file']}   {i['bytes']} bytes   sha256 {i['sha256']}   source equals its pin: yes")
        if seed is not None and corpus_man is not None:
            s = corpus_man["seed"]
            print(f"  seed facts: {s['lines']} lines, {s['crlf']} CRLF, {s['bare_lf']} bare LF, {s['blank_lines']} blank lines, "
                  f"{s['chars_without_line_ends']} characters without line ends, ASCII only: {s['ascii_only']}")
        print(f"  manifest  {VENDOR_MANIFEST}   {len(vendored)} files   {len(vendor_bytes)} bytes   sha256 {sha256_bytes(vendor_bytes)}")
        if corpus_man is not None:
            corpus_bytes = dump(corpus_man)
            state = "exists; the seed section is added" if (ROOT / CORPUS_MANIFEST).exists() else "does not exist; it is created"
            print(f"  manifest  {CORPUS_MANIFEST}   ({state})   sections {sorted(k for k in corpus_man if k not in ('format', 'files'))}   "
                  f"{len(corpus_bytes)} bytes   sha256 {sha256_bytes(corpus_bytes)}")
        if problems:
            raise Stop("nothing written:\n  - " + "\n  - ".join(problems))
        if args.dry_run:
            print(f"would write {len(items)} files and 2 manifests; no destination exists; nothing was written")
            return 0
        for i in items:
            write_new(i["file"], i["data"])
        write_new(VENDOR_MANIFEST, vendor_bytes)
        replace_manifest(CORPUS_MANIFEST, corpus_bytes)
        print(f"wrote {len(items)} files and 2 manifests; every copy reads back equal to its source")
        return 0
    except Stop as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
