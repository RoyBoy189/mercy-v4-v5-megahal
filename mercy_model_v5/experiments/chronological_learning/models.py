"""Small trainable heads over a frozen sentence encoder."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import torch
from torch import Tensor, nn
from torch.nn import functional as F


class SemanticAdapter(nn.Module):
    """Zero-output residual adapter; the initial mapping is exactly identity."""

    def __init__(self, dimension: int = 384, rank: int = 32, seed: int = 20261006):
        super().__init__()
        generator = torch.Generator().manual_seed(seed)
        self.down = nn.Linear(dimension, rank, bias=False)
        self.up = nn.Linear(rank, dimension, bias=False)
        with torch.no_grad():
            self.down.weight.copy_(torch.randn(rank, dimension, generator=generator) * 0.02)
            self.up.weight.zero_()

    def forward(self, values: Tensor) -> Tensor:
        return F.normalize(values + self.up(torch.tanh(self.down(values))), dim=-1)


class ReactionHead(nn.Module):
    def __init__(self, dimension: int = 384):
        super().__init__()
        self.projection = nn.Linear(dimension * 4, dimension)

    def forward(self, context: Tensor, candidate: Tensor) -> Tensor:
        features = torch.cat((context, candidate, context * candidate, (context - candidate).abs()), dim=-1)
        return F.normalize(self.projection(features), dim=-1)

    def predict(self, context: Tensor, candidate: Tensor) -> Tensor:
        return self.forward(context, candidate)


class CandidateFitHead(nn.Module):
    def __init__(self, compatibility: Tensor):
        super().__init__()
        self.register_buffer("compatibility", compatibility.detach().clone())

    def score(self, context: Tensor, candidate: Tensor) -> Tensor:
        left = F.normalize(context @ self.compatibility, dim=-1)
        right = F.normalize(candidate, dim=-1)
        return (left * right).sum(-1)


@dataclass(frozen=True, slots=True)
class LearningCheckpoint:
    day: int
    observed_triples: int
    state_sha256: str
    fit_head_sha256: str
    frozen_twin_sha256: str
    mean_loss: float


class ChronologicalLearner(nn.Module):
    def __init__(self, compatibility: Tensor, dimension: int = 384, rank: int = 32):
        super().__init__()
        self.adapter = SemanticAdapter(dimension, rank)
        self.reaction = ReactionHead(dimension)
        self.fit = CandidateFitHead(compatibility)

    def predict_reaction_embedding(self, context: Tensor, candidate: Tensor) -> Tensor:
        return self.reaction.predict(self.adapter(context), self.adapter(candidate))

    def score_candidate(self, context: Tensor, candidate: Tensor) -> Tensor:
        return self.fit.score(self.adapter(context), self.adapter(candidate))


def state_digest(module: nn.Module, *, include: Sequence[str] | None = None) -> str:
    digest = hashlib.sha256()
    allowed = tuple(include or ())
    for name, value in sorted(module.state_dict().items()):
        if allowed and not name.startswith(allowed):
            continue
        array = value.detach().cpu().contiguous().numpy()
        digest.update(name.encode())
        digest.update(str(array.dtype).encode())
        digest.update(str(array.shape).encode())
        digest.update(array.tobytes())
    return digest.hexdigest()


def tensor(values: np.ndarray, device: str = "cpu") -> Tensor:
    return torch.as_tensor(values, dtype=torch.float32, device=device)

