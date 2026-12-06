"""Preregistered three-arm LongMemEval knowledge-update experiment."""

import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
_SRC = str(_REPO / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
