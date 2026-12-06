"""The pinned witnessed-reply pool for the v5 runtime (2026-11-08).

Until this file, v5 named no pool: every caller passed a path and hash.  The
pool used by the v5 experiments and the 2026-11-08 parroting study is the v4
adjacency pool (EmpatheticDialogues + PersonaChat), pinned here by the hash
recorded in its own manifest.  This is the existing file, not new data.
"""

from __future__ import annotations

from pathlib import Path

POOL_RELATIVE = "mercy_model_v4/experiments/ctp/pool/pool.jsonl"
POOL_SHA256 = "877cca2a66d9c64790b36676feb376abd36e21260d25cbb7ce997ac88af45945"
POOL_ROWS = 198740
MANIFEST_RELATIVE = "mercy_model_v4/experiments/ctp/pool/POOL_MANIFEST.json"


def repo_root() -> Path:
    # src/mercy_v5/pool_pin.py -> mercy_v5 -> src -> mercy_model_v5 -> repository root
    return Path(__file__).resolve().parents[3]


def pool_path() -> Path:
    return repo_root() / POOL_RELATIVE


def manifest_path() -> Path:
    return repo_root() / MANIFEST_RELATIVE


#: Frozen-MiniLM vectors of the pool's contexts (2026-11-09, RETRIEVAL-V2).
#: Built by `python -m mercy_v5.pool_vectors`; derived from the pool, not new data.
VECTORS_RELATIVE = "mercy_model_v5/data/pool_context_minilm_f16.npy"
VECTORS_SHA256: str | None = "7f090001a2877c03ac3ec748d0fccf2105738a1688af14aed6b4b00a78de5d8b"  # built 2026-11-09


def vectors_path() -> Path:
    return repo_root() / VECTORS_RELATIVE


#: Pair fit per pool row (2026-11-09, PAIR-FIT-1; Roy: "Receipt only for now", "Not a hint").
#: Built by `python -m mercy_v5.pair_fit`; counted from the pool, not new data.
PAIR_FIT_RELATIVE = "mercy_model_v5/data/pool_pair_fit_v1.npy"
PAIR_FIT_SHA256: str | None = "8c3781b20fa660903bb7e53371e4313ba85245c6701332b3b4cc5a650e364e62"  # built 2026-11-09


def pair_fit_path() -> Path:
    return repo_root() / PAIR_FIT_RELATIVE
