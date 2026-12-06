"""Permanent retirement of the quote-only conversation collection apparatus."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MESSAGE = ("RETIRED: quote-only conversation supply was removed at Roy's request. "
           "Further collection is disabled. Use report, verify, or check for historical evidence.")


class RetiredSupplyError(RuntimeError):
    pass


def refuse_collection():
    raise RetiredSupplyError(MESSAGE)


def verify_historical_sources(manifest):
    """Verify original pins using the explicit pre-retirement source snapshots.

    The original manifest is never rewritten. The separate retirement receipt
    identifies the replacement files and their preserved original bytes.
    Verification here authorizes read-only analysis, never new collection.
    """
    retirement = json.loads((HERE / "RETIREMENT.json").read_text(encoding="utf-8"))
    for relative, expected in retirement["replacement_sha256"].items():
        if hashlib.sha256((HERE / relative).read_bytes()).hexdigest() != expected:
            raise ValueError("post-retirement source drift: " + relative)
    for name, expected in manifest["sources"].items():
        path = Path(name)
        try:
            relative = path.relative_to(HERE).as_posix()
        except ValueError:
            relative = None
        if relative in retirement["replaced_files"]:
            path = HERE / "frozen_source" / relative
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("historical source pin mismatch: " + str(path))
