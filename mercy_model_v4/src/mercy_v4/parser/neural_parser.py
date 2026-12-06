"""The neural parser backend: checkpoint → predict(row) -> op dict.

Shared by `eval_parser --backend neural` (the prereg §6 frozen command) and the
during-training diagnostics (TRAINING_SPEC §5), so a gate number and a training
log line can never be produced by two different decode paths.

Inference framing is TRAINING_SPEC §1 verbatim: the model is fed
`serialize.render_conditioning(text, context)` — everything through the
`> …\\n` newline — and `constrained_decode.greedy_decode` emits from there.
Constrained decode is the G3 honesty guarantee: malformed emissions are
structurally impossible; any inconsistency raises OpDecodeError and there is NO
unconstrained fallback. A decode failure here is reported as op="<decode_error>",
which scores as not-well-formed and matches nothing — fail-closed, visible in
every metric that matters.

No KV cache: op-lines are ≤ ~200 bytes and contexts a few hundred, so the
recompute-per-token cost is irrelevant at eval time. If profiling ever says
otherwise, that is an optimization, not a design change.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional

from mercy_v4.parser.constrained_decode import ByteVocab, OpDecodeError, greedy_decode
from mercy_v4.parser.ops_grammar import compiled_decoder, decode_op
from mercy_v4.parser.serialize import render_conditioning

#: Emission returned when constrained decoding itself fails. Deliberately not a
#: grammar op: encode_op rejects it, so it counts against well-formedness (G3)
#: and can never silently pass as an abstain.
DECODE_ERROR_OP = {"op": "<decode_error>"}


def load_model(checkpoint_path, device: Optional[str] = None):
    """Rebuild the model from a train.py checkpoint. Returns (model, metadata).
    Imports torch lazily so the rule-side tooling never requires it."""

    import torch

    from mercy_v4.parser.model import CONFIGS, OpModel

    ckpt = torch.load(str(checkpoint_path), map_location="cpu", weights_only=False)
    cfg = CONFIGS[ckpt["config"]]
    model = OpModel(cfg)
    state = ckpt["model_state"]
    # `torch.compile` returns an OptimizedModule wrapper holding the real model
    # under an attribute named `_orig_mod`, and state_dict() builds keys from the
    # attribute path — so a checkpoint saved from a compiled model has every key
    # prefixed. The weights are fine (same storage, verified); only the names
    # differ. Without this strip, a --compile run trains happily and then cannot
    # be evaluated at all: load_state_dict misses every key. Nobody could hit it
    # before, because no checkpoint had ever existed.
    if any(k.startswith("_orig_mod.") for k in state):
        state = {k.removeprefix("_orig_mod."): v for k, v in state.items()}
    model.load_state_dict(state)
    if device is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device).eval()
    return model, ckpt


def make_predict(model, device: str = "cpu") -> Callable[[Dict], Dict]:
    """predict(row) -> op dict, using the row's own context only (hint=False:
    single utterance, no feedback, no disclosed taught patterns beyond the
    row's own context — prereg §4)."""

    import torch

    decoder = compiled_decoder()
    vocab = ByteVocab()
    max_seq = model.cfg.max_seq

    def predict(row: Dict) -> Dict:
        try:
            cond_ids = vocab.encode_text(render_conditioning(row["text"],
                                                             row.get("context")))
        except OpDecodeError:
            return DECODE_ERROR_OP

        def logits_fn(prefix: List[int]) -> List[float]:
            ids = cond_ids + prefix
            if len(ids) > max_seq:
                raise OpDecodeError("conditioning + emission exceeds max_seq")
            with torch.no_grad():
                x = torch.tensor([ids], dtype=torch.long, device=device)
                return model(x)[0, -1].float().tolist()

        try:
            return decode_op(greedy_decode(decoder, logits_fn))
        except (OpDecodeError, ValueError):
            return DECODE_ERROR_OP

    return predict


def checkpoint_predict(checkpoint_path, device: Optional[str] = None
                       ) -> Callable[[Dict], Dict]:
    model, _ = load_model(checkpoint_path, device)
    return make_predict(model, next(model.parameters()).device.type)


__all__ = ["DECODE_ERROR_OP", "load_model", "make_predict", "checkpoint_predict"]
