"""The Phase 5 op-decision model — architecture per docs/MODEL_CONSTRUCTION.md §2.

Dense decoder-only transformer, LLaMA recipe, byte vocab (257 ids: 256 single
bytes + EOS, per `constrained_decode.ByteVocab` — frozen in prereg §6). Pre-norm
RMSNorm, SwiGLU (hidden ≈ (8/3)·d rounded to a multiple of 256), RoPE (θ=10,000,
applied to q/k, head dim 64), tied embeddings, no biases anywhere, no dropout
(§7: memorizing the grammar is *desirable*; the B1-vs-B2 gap is the designed
overfitting detector, not a loss curve). Init normal(0, 0.02); residual-branch
projections scaled by 1/√(2L).

Configs (§2's frozen reference table):
- "51m": d640 L10 H10, SwiGLU 1792 — the first run. 51M is the honest first
  measurement; the LANGUAGE_SKIN estimate said ~30M suffices for the surface.
- "85m": d768 L12 H12, SwiGLU 2048 — the documented fallback, used only IF the
  gates say capacity binds. Scaling up after a measured shortfall is a result;
  before one is a guess.
- "smoke": a tiny CPU config for pipeline tests. NOT a training config — its
  head dim deviates from the frozen 64 because nothing downstream reads it.

Novel architecture is not what this project is measuring (§2), so there is
nothing novel here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict

import torch
import torch.nn as nn
import torch.nn.functional as F

#: Byte vocab: ids 0..255 are single bytes, 256 is EOS (constrained_decode.ByteVocab).
VOCAB_SIZE = 257

#: §5: context 2,048 is generous headroom — an utterance plus compact belief
#: rendering is a few hundred bytes.
MAX_SEQ = 2048


@dataclass(frozen=True)
class ModelConfig:
    name: str
    d_model: int
    n_layers: int
    n_heads: int
    mlp_hidden: int
    max_seq: int = MAX_SEQ
    vocab_size: int = VOCAB_SIZE
    rope_theta: float = 10_000.0

    @property
    def head_dim(self) -> int:
        return self.d_model // self.n_heads


#: §2's frozen table. Params ≈ 51.0M / ≈ 85.2M with tied byte-vocab embeddings.
CONFIGS: Dict[str, ModelConfig] = {
    "51m": ModelConfig("51m", d_model=640, n_layers=10, n_heads=10, mlp_hidden=1792),
    "85m": ModelConfig("85m", d_model=768, n_layers=12, n_heads=12, mlp_hidden=2048),
    "smoke": ModelConfig("smoke", d_model=64, n_layers=2, n_heads=2, mlp_hidden=176,
                         max_seq=512),
    # -- size-ladder DIAGNOSTIC configs (2026-08-18) --------------------------
    # Not training configs, same status as "smoke": they exist to answer whether
    # capacity is what binds at 14.4M tokens, where 51M is ~70x over-parameterised
    # by Chinchilla. Roughly log-spaced with 51m: 0.12M / 4.9M / 51.0M.
    #
    # NOTE the max_seq: "smoke" declares 512, which is BELOW train.py's
    # PACK_LEN=1024, so forward() raises on a production-length pack — the one
    # config with test coverage cannot run the real packing path. Ladder rungs
    # must therefore carry the default 2048.
    "ladder-xs": ModelConfig("ladder-xs", d_model=64, n_layers=2, n_heads=1,
                             mlp_hidden=176),
    "ladder-sm": ModelConfig("ladder-sm", d_model=256, n_layers=6, n_heads=4,
                             mlp_hidden=704),
}


class RMSNorm(nn.Module):
    def __init__(self, dim: int, eps: float = 1e-6):
        super().__init__()
        self.eps = eps
        self.weight = nn.Parameter(torch.ones(dim))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x * torch.rsqrt(x.float().pow(2).mean(-1, keepdim=True) + self.eps) \
            .to(x.dtype) * self.weight


def _rope_tables(head_dim: int, max_seq: int, theta: float):
    inv_freq = 1.0 / (theta ** (torch.arange(0, head_dim, 2).float() / head_dim))
    t = torch.arange(max_seq).float()
    freqs = torch.outer(t, inv_freq)                       # (max_seq, head_dim/2)
    # interleaved layout: pair (2i, 2i+1) shares freqs[i]
    return freqs.cos().repeat_interleave(2, dim=-1), freqs.sin().repeat_interleave(2, dim=-1)


def _apply_rope(x: torch.Tensor, cos: torch.Tensor, sin: torch.Tensor) -> torch.Tensor:
    # x: (B, H, T, head_dim); cos/sin: (T, head_dim)
    x1, x2 = x[..., ::2], x[..., 1::2]
    rotated = torch.stack((-x2, x1), dim=-1).flatten(-2)
    return x * cos + rotated * sin


class Attention(nn.Module):
    def __init__(self, cfg: ModelConfig):
        super().__init__()
        self.n_heads = cfg.n_heads
        self.head_dim = cfg.head_dim
        self.q_proj = nn.Linear(cfg.d_model, cfg.d_model, bias=False)
        self.k_proj = nn.Linear(cfg.d_model, cfg.d_model, bias=False)
        self.v_proj = nn.Linear(cfg.d_model, cfg.d_model, bias=False)
        self.o_proj = nn.Linear(cfg.d_model, cfg.d_model, bias=False)
        cos, sin = _rope_tables(cfg.head_dim, cfg.max_seq, cfg.rope_theta)
        self.register_buffer("rope_cos", cos, persistent=False)
        self.register_buffer("rope_sin", sin, persistent=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        b, t, _ = x.shape
        q = self.q_proj(x).view(b, t, self.n_heads, self.head_dim).transpose(1, 2)
        k = self.k_proj(x).view(b, t, self.n_heads, self.head_dim).transpose(1, 2)
        v = self.v_proj(x).view(b, t, self.n_heads, self.head_dim).transpose(1, 2)
        cos = self.rope_cos[:t].to(q.dtype)
        sin = self.rope_sin[:t].to(q.dtype)
        q, k = _apply_rope(q, cos, sin), _apply_rope(k, cos, sin)
        # SDPA: FlashAttention-2 is unavailable on T4/P100 (sm80+); the
        # memory-efficient backend covers Turing (MC amendment C).
        out = F.scaled_dot_product_attention(q, k, v, is_causal=True)
        return self.o_proj(out.transpose(1, 2).reshape(b, t, -1))


class SwiGLU(nn.Module):
    def __init__(self, cfg: ModelConfig):
        super().__init__()
        self.w1 = nn.Linear(cfg.d_model, cfg.mlp_hidden, bias=False)
        self.w2 = nn.Linear(cfg.d_model, cfg.mlp_hidden, bias=False)
        self.w3 = nn.Linear(cfg.mlp_hidden, cfg.d_model, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.w3(F.silu(self.w1(x)) * self.w2(x))


class Block(nn.Module):
    def __init__(self, cfg: ModelConfig):
        super().__init__()
        self.norm1 = RMSNorm(cfg.d_model)
        self.attn = Attention(cfg)
        self.norm2 = RMSNorm(cfg.d_model)
        self.mlp = SwiGLU(cfg)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x + self.attn(self.norm1(x))
        return x + self.mlp(self.norm2(x))


class OpModel(nn.Module):
    """Decoder-only op-decision model: P(op | context, utterance) — the loss
    mask (TRAINING_SPEC §2) makes it nothing more general than that."""

    def __init__(self, cfg: ModelConfig):
        super().__init__()
        self.cfg = cfg
        self.embed = nn.Embedding(cfg.vocab_size, cfg.d_model)
        self.blocks = nn.ModuleList(Block(cfg) for _ in range(cfg.n_layers))
        self.norm = RMSNorm(cfg.d_model)
        self.lm_head = nn.Linear(cfg.d_model, cfg.vocab_size, bias=False)
        self.lm_head.weight = self.embed.weight          # tied (§2)
        self.apply(self._init)
        # residual-branch projections scaled by 1/sqrt(2L) (§2)
        scale = 0.02 / math.sqrt(2 * cfg.n_layers)
        for block in self.blocks:
            nn.init.normal_(block.attn.o_proj.weight, std=scale)
            nn.init.normal_(block.mlp.w3.weight, std=scale)

    @staticmethod
    def _init(module: nn.Module) -> None:
        if isinstance(module, (nn.Linear, nn.Embedding)):
            nn.init.normal_(module.weight, std=0.02)

    def forward(self, ids: torch.Tensor) -> torch.Tensor:
        if ids.shape[1] > self.cfg.max_seq:
            raise ValueError(f"sequence length {ids.shape[1]} exceeds max_seq "
                             f"{self.cfg.max_seq}")
        x = self.embed(ids)
        for block in self.blocks:
            x = block(x)
        return self.lm_head(self.norm(x))


def param_count(model: nn.Module) -> int:
    """Tied embeddings counted once — the number a parameter budget reads."""

    return sum(p.numel() for p in model.parameters())


__all__ = ["ModelConfig", "CONFIGS", "OpModel", "param_count", "VOCAB_SIZE", "MAX_SEQ"]
