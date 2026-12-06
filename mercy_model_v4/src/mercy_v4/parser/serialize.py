"""Example serialization — TRAINING_SPEC §1, shared by training and inference.

One example is a byte sequence (ByteVocab, 257 ids, no BOS):

    ctx focus=<key|-> awaiting=<key|->
    pattern <surface> -> <key>          (zero or more, longest surface first)
    > <utterance>
    <op-line>                           (canonical, ops_grammar.encode_op)
    EOS

The `ctx` line is ALWAYS present (one canonical shape, no optional brackets to
learn); `pattern` lines appear only when the row's context carries taught rules
(the learned.use family), longest surface first, matching Agent.learned_patterns.
The op-line includes the grammar's terminating newline, then EOS immediately.

The loss mask (§2) covers ONLY the op-line bytes (newline included) and EOS —
context + utterance are conditioning. The model learns P(op | context,
utterance), not P(everything).

Inference feeds everything through the `> …\\n` newline and lets the
constrained decoder emit from there; `render_conditioning` is exactly that
prefix, so train and inference can never drift apart on framing.

**Amendment 2026-08-11 — conditioning is UTF-8, the op surface stays ASCII.**
§1 originally asserted ASCII over the whole example. That was a restriction, not
a capability limit: the vocabulary is byte-level 0..255, so every UTF-8 byte is
already representable. It also failed closed on real data — 11 rows of the
FROZEN B2 battery and 15 corpus rows carry U+2019 or U+2014 (ordinary generator
output), which crashed `train.py` at step 0 and would have crashed the first
neural eval on a battery that cannot be edited. Since `render_conditioning` is
shared by both paths, one fix covers them.

The split now is: **conditioning may be any UTF-8** (it is someone's actual
words); the **canonical op surface stays ASCII**, enforced twice over by
`ops_grammar._clean_text` on every field and `render_target` below. Nothing the
FSM or `greedy_decode`'s `bytes.decode("ascii")` touches has changed. Cost: a
multi-byte character is 2–3 tokens instead of 1. The span certificate is
unaffected — it compares bytes.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from mercy_v4.parser.constrained_decode import ByteVocab
from mercy_v4.parser.ops_grammar import encode_op

#: torch's cross_entropy ignore_index — conditioning positions are masked out.
IGNORE_INDEX = -100


def _assert_ascii(text: str) -> None:
    """Guard the CANONICAL OP SURFACE only — see the 2026-08-11 note below."""
    text.encode("ascii")


def render_conditioning(text: str, context: Optional[Dict]) -> str:
    """Everything through the `> …\\n` newline — the constrained decoder's
    starting prefix at inference, and the masked conditioning span in training."""

    ctx = context or {}
    focus = ctx.get("focus_key") or "-"
    awaiting = ctx.get("awaiting_value_for") or "-"
    lines = [f"ctx focus={focus} awaiting={awaiting}"]
    patterns: Sequence[Tuple[str, str]] = ctx.get("patterns") or []
    for surface, key in sorted(patterns, key=lambda p: -len(p[0])):
        lines.append(f"pattern {surface} -> {key}")
    lines.append(f"> {text}")
    # NO ascii assertion here: the utterance is someone's actual words (§1
    # amendment 2026-08-11). Encoding is UTF-8 via ByteVocab.
    return "\n".join(lines) + "\n"


def render_target(gold: Dict) -> str:
    """The canonical op-line, terminating newline included (§1: the newline is
    part of the canonical surface; the FSM requires it)."""

    line = encode_op(gold) + "\n"
    _assert_ascii(line)
    return line


def encode_example(text: str, context: Optional[Dict], gold: Dict,
                   vocab: Optional[ByteVocab] = None
                   ) -> Tuple[List[int], List[int]]:
    """(input_ids, labels) with labels masked (IGNORE_INDEX) except on the
    op-line bytes and the final EOS (§2). Labels are pre-shifted for the
    standard LM loss: labels[i] is the token the model should emit AFTER
    position i, so the first op-line byte is predicted from the `\\n` that
    closes the utterance line."""

    vocab = vocab or ByteVocab()
    cond_ids = vocab.encode_text(render_conditioning(text, context))
    target_ids = vocab.encode_text(render_target(gold)) + [vocab.eos_token_id]
    ids = cond_ids + target_ids
    labels = [IGNORE_INDEX] * len(ids)
    # labels[i] = ids[i+1]; unmask positions whose NEXT token is a target byte
    for i in range(len(cond_ids) - 1, len(ids) - 1):
        labels[i] = ids[i + 1]
    return ids, labels


__all__ = ["IGNORE_INDEX", "render_conditioning", "render_target", "encode_example"]
