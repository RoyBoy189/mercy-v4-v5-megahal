"""Frozen-MiniLM vectors of the pinned pool's contexts, for retrieval's meaning match (2026-11-09).

Roy 2026-11-09: "I agree lets do this" (RETRIEVAL-V2 promotion).  The vectors are
derived from the pinned pool by the frozen encoder; they are not new data.

Build once:  python -B -X utf8 -m mercy_v5.pool_vectors
It writes the float16 matrix and a receipt next to it, and prints the sha256 to
pin in pool_pin.VECTORS_SHA256.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .pool_pin import POOL_ROWS, POOL_SHA256, VECTORS_SHA256, pool_path, vectors_path

CHUNK = 4096


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def build(pool: Path | None = None, out: Path | None = None) -> str:
    import numpy as np

    from .encoder import MODEL_FILES, MiniLM
    from .retrieval import load_adjacency_pool

    pool = pool or pool_path()
    out = out or vectors_path()
    if _sha256(pool) != POOL_SHA256:
        raise SystemExit("pool hash does not match the pin")
    rows = load_adjacency_pool(pool)
    encoder = MiniLM()
    matrix = np.empty((len(rows), 384), dtype=np.float16)
    for start in range(0, len(rows), CHUNK):
        batch = [row.context for row in rows[start:start + CHUNK]]
        matrix[start:start + len(batch)] = encoder.vectors(batch).astype(np.float16)
        encoder._cache.clear()
        print(f"{start + len(batch)}/{len(rows)}", flush=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.save(out, matrix)
    digest = _sha256(out)
    out.with_suffix(".json").write_text(json.dumps({
        "pool_sha256": POOL_SHA256, "rows": len(rows), "dtype": "float16", "dim": 384,
        "encoder_files": MODEL_FILES, "vectors_sha256": digest,
    }, indent=1), encoding="utf-8")
    print("vectors sha256", digest)
    return digest


def load(path: Path | None = None, expected_sha256: str | None = VECTORS_SHA256):
    """Memory-mapped float16 matrix, checked against the pin."""
    import numpy as np

    path = path or vectors_path()
    if not path.is_file():
        raise FileNotFoundError(f"pool context vectors missing: {path} (build: python -m mercy_v5.pool_vectors)")
    if expected_sha256 is None:
        raise ValueError("no vectors hash is pinned")
    if _sha256(path) != expected_sha256:
        raise ValueError("pool context vectors do not match the pinned hash")
    matrix = np.load(path, mmap_mode="r")
    if matrix.shape != (POOL_ROWS, 384):
        raise ValueError(f"unexpected vectors shape {matrix.shape}")
    return matrix


if __name__ == "__main__":
    build()
