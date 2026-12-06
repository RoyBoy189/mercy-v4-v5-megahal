"""Frozen fixtures: Hutchens' keyword lists and the 1998 personality.

The files are built by fixtures/build_fixtures.py from fixtures/raw/ and hashed
in fixtures/MANIFEST.json. Nothing here reconstructs a list by hand.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "fixtures"


@lru_cache(maxsize=1)
def keywords() -> dict:
    return json.loads((FIXTURES / "keywords.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def personality() -> tuple[str, ...]:
    text = (FIXTURES / "personality_default.txt").read_text(encoding="utf-8")
    return tuple(line for line in text.splitlines() if line.strip())


def manifest() -> dict:
    return json.loads((FIXTURES / "MANIFEST.json").read_text(encoding="utf-8"))
