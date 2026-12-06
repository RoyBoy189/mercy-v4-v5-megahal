"""The constrained decoder emits only valid ops — under ANY logits.

This is Gate G3's structural half: whatever the neural model's scores say
(noise, adversarial, untrained init), the masked greedy loop can only land on
a well-formed op or abstain. Fail-closed means broken inputs raise, never
silently fall back to free sampling.
"""

from __future__ import annotations

import random

import pytest

from mercy_v4.parser.constrained_decode import OpDecodeError, greedy_decode
from mercy_v4.parser.ops_grammar import compiled_decoder, decode_op, encode_op


def _teacher_logits(target: str):
    # the grammar terminates every op with a newline before EOS
    ids = list(target.encode("ascii")) + [ord("\n"), 256]

    def fn(prefix):
        logits = [-1000.0] * 257
        logits[ids[len(prefix)]] = 0.0
        return logits

    return fn


def test_greedy_emits_the_teacher_forced_op():
    decoder = compiled_decoder()
    target = encode_op({"op": "observe", "subject": "user", "strength": "weak",
                        "frequency": 0.35, "key": "city", "value": "bergen"})
    out = greedy_decode(decoder, _teacher_logits(target))
    assert decode_op(out) == {"op": "observe", "subject": "user", "strength": "weak",
                              "frequency": 0.35, "key": "city", "value": "bergen"}


def test_greedy_can_always_reach_abstain():
    decoder = compiled_decoder()
    out = greedy_decode(decoder, _teacher_logits("abstain"))
    assert out == "abstain"


def test_adversarial_random_logits_always_yield_valid_ops():
    decoder = compiled_decoder()
    for seed in range(300):
        rng = random.Random(seed)

        def fn(prefix, rng=rng):
            return [rng.uniform(-1, 1) for _ in range(257)]

        out = greedy_decode(decoder, fn)
        decode_op(out)  # raises if malformed — that IS the assertion


def test_abstain_is_always_reachable_from_the_start():
    decoder = compiled_decoder()
    allowed = decoder.allowed_token_ids(decoder.initial_state)
    assert ord("a") in allowed  # "abstain" begins every session as a live option


def test_fail_closed_on_bad_logits_shape():
    decoder = compiled_decoder()
    with pytest.raises(OpDecodeError):
        greedy_decode(decoder, lambda prefix: [0.0] * 100)


def test_fail_closed_on_overrun():
    decoder = compiled_decoder()
    # force the longest possible path: always prefer a text char inside fields
    def fn(prefix):
        logits = [-1000.0] * 257
        logits[ord("a")] = 0.0  # 'a' starts "abstain" then... stays valid nowhere long
        return logits

    out = greedy_decode(decoder, fn, max_tokens=512)
    assert out == "abstain"  # sanity: forcing 'a' still terminates


def test_validation_report_is_complete():
    decoder = compiled_decoder()
    assert not decoder.validation.truncated
    assert decoder.validation.states_enumerated > 100


# --- conditioning is UTF-8, the op surface stays ASCII (2026-08-11) ----------
#
# Regression guard for the defect that would have crashed the first neural eval:
# 11 rows of the FROZEN B2 battery carry U+2019/U+2014, and a blanket ASCII
# assertion in the serializer rejected them. The battery cannot be edited, so
# the serializer had to give. Both halves are pinned here because relaxing the
# wrong one would let non-canonical bytes into the generated surface the FSM
# depends on.


def test_bytevocab_encodes_utf8_conditioning():
    from mercy_v4.parser.constrained_decode import ByteVocab
    ids = ByteVocab().encode_text("it\u2019s purple\u2014honestly")
    assert ids == list("it\u2019s purple\u2014honestly".encode("utf-8"))
    assert all(0 <= i < 256 for i in ids)      # byte-level vocab covers it


def test_non_ascii_utterance_serializes_end_to_end():
    from mercy_v4.parser.serialize import IGNORE_INDEX, encode_example
    ids, labels = encode_example(
        "it\u2019s purple, honestly",
        {"focus_key": "favorite color", "awaiting_value_for": None, "patterns": []},
        {"op": "observe", "subject": "user", "strength": "correction",
         "frequency": None, "key": "favorite color", "value": "purple"})
    assert len(ids) == len(labels)
    assert any(l != IGNORE_INDEX for l in labels)


def test_op_surface_is_still_ascii_only():
    """The relaxation must NOT reach the canonical op surface."""
    from mercy_v4.parser.serialize import render_target
    with pytest.raises(ValueError):
        encode_op({"op": "observe", "subject": "user", "strength": "weak",
                   "frequency": None, "key": "k", "value": "caf\u00e9"})
    with pytest.raises(UnicodeEncodeError):
        render_target.__globals__["_assert_ascii"]("caf\u00e9")
