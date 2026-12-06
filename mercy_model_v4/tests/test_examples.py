"""The examples are the project's handshake with a reader — and they are not
covered by the unit tests. `restart_demo.py` rotted at the subject-qualification
seam (it read `protected_keys` as bare keys) while 138 tests stayed green, because
nothing ran it. Run every example as a subprocess and require a clean exit.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted((ROOT / "examples").glob("*.py"))


@pytest.mark.parametrize("script", EXAMPLES, ids=[p.name for p in EXAMPLES])
def test_example_runs_clean(script: Path, tmp_path: Path, monkeypatch) -> None:
    # demos that write state land in tmp_path (or the OS tempdir), never the repo
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setenv("TEMP", str(tmp_path))
    monkeypatch.setenv("TMP", str(tmp_path))
    proc = subprocess.run(
        [sys.executable, str(script)],
        cwd=ROOT, capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, (
        f"{script.name} exited {proc.returncode}\n{proc.stderr[-2000:]}")
