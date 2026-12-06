"""Frozen all-MiniLM-L6-v2 for v5 retrieval (2026-11-09). Verbatim copy of mercy_search/minilm.py
(sha256 78fc82eb8e67c97be57ebd80133c18df6d26e0b8dd160dec7bdaaefd7814ee06), which is pinned by SIM-USER-3 and so is not imported.
Roy 2026-11-09: "I agree lets do this" (RETRIEVAL-V2 promotion).
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import numpy as np

MODEL = Path("C:/Users/roypo/.cache/huggingface/hub/models--sentence-transformers--all-MiniLM-L6-v2/"
             "snapshots/1110a243fdf4706b3f48f1d95db1a4f5529b4d41")
MODEL_FILES = {
    "model.safetensors": "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db",
    "config.json": "953f9c0d463486b10a6871cc2fd59f223b2c70184f49815e7efbcab5d8908b41",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "tokenizer_config.json": "acb92769e8195aabd29b7b2137a9e6d6e25c476a4f15aa4355c233426c61576b",
    "special_tokens_map.json": "303df45a03609e4ead04bc3dc1536d0ab19b5358db685b6f3da123d05ec200e3",
    "vocab.txt": "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3",
}
MAX_LENGTH = 384
BATCH_SIZE = 32


class MiniLM:
    def __init__(self):
        for name, expected in MODEL_FILES.items():
            got = hashlib.sha256((MODEL / name).read_bytes()).hexdigest()
            if got != expected:
                raise RuntimeError(f"MiniLM file {name} changed: {got}")
        for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY"):
            os.environ[key] = "1"
        import torch
        from transformers import AutoModel, AutoTokenizer
        self.torch = torch
        torch.set_grad_enabled(False)
        kw = dict(local_files_only=True, trust_remote_code=False)
        self.tokenizer = AutoTokenizer.from_pretrained(str(MODEL), use_fast=True, **kw)
        self.model = AutoModel.from_pretrained(str(MODEL), **kw).eval()
        self._cache = {}

    def vectors(self, texts):
        """float32 [n, 384], L2-normalised, in input order; repeated texts are encoded once."""
        todo = [t for t in dict.fromkeys(texts) if t not in self._cache]
        for i in range(0, len(todo), BATCH_SIZE):
            batch = todo[i:i + BATCH_SIZE]
            enc = self.tokenizer(batch, padding=True, truncation=True, max_length=MAX_LENGTH, return_tensors="pt")
            hidden = self.model(**enc).last_hidden_state
            m = enc["attention_mask"].unsqueeze(-1).to(hidden.dtype)
            emb = self.torch.nn.functional.normalize((hidden * m).sum(1) / m.sum(1).clamp(min=1e-9), p=2, dim=1)
            for t, v in zip(batch, emb.numpy().astype(np.float32)):
                self._cache[t] = v
        return np.stack([self._cache[t] for t in texts]) if texts else np.zeros((0, 384), np.float32)
