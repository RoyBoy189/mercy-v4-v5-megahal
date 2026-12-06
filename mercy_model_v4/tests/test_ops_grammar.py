"""The ops grammar accepts exactly the preregistered op set — no more, no less."""

from __future__ import annotations

import pytest

from mercy_v4.parser.constrained_decode import OpDecodeError
from mercy_v4.parser.ops_grammar import (
    FREQ_LITERALS,
    OP_NAMES,
    compiled_decoder,
    decode_op,
    encode_op,
)

EXAMPLE_OPS = [
    {"op": "abstain"},
    {"op": "retract_last"},
    {"op": "observe", "subject": "user", "strength": "confirmed",
     "frequency": None, "key": "city", "value": "bergen"},
    {"op": "observe", "subject": "agent", "strength": "weak",
     "frequency": 0.2, "key": "name", "value": "mercy"},
    {"op": "observe", "subject": "user", "strength": "correction",
     "frequency": 1.0, "key": "favorite color", "value": "deep blue"},
    {"op": "query", "subject": "user", "key": "city"},
    {"op": "query", "subject": "agent", "key": "name"},
    {"op": "self_query", "kind": "conflicts"},
    {"op": "clarify", "key": None},
    {"op": "clarify", "key": "city"},
    {"op": "learn_pattern", "surface": "i love x", "key": "preference"},
    {"op": "valence", "polarity": "praise"},
    {"op": "valence", "polarity": "criticism"},
]


def _feed(decoder, text):
    """Walk the FSM over `text` + newline, then assert terminal."""
    state = decoder.initial_state
    for ch in text + "\n":
        state = decoder.advance(state, ord(ch))
    assert decoder.is_terminal(state)


@pytest.mark.parametrize("op", EXAMPLE_OPS)
def test_round_trip(op):
    line = encode_op(op)
    assert decode_op(line) == op
    # canonical: encoding the decoded form is a fixed point
    assert encode_op(decode_op(line)) == line


@pytest.mark.parametrize("op", EXAMPLE_OPS)
def test_grammar_accepts_every_op(op):
    _feed(compiled_decoder(), encode_op(op))


def test_grammar_rejects_off_contract_strings():
    decoder = compiled_decoder()
    bad = [
        "bogus",                                  # unknown op
        "observe\tsubject=admin\tstrength=weak\tfreq=_\tkey=a\tvalue=b",
        "observe\tsubject=user\tstrength=sorta\tfreq=_\tkey=a\tvalue=b",
        "observe\tsubject=user\tstrength=weak\tfreq=0.9\tkey=a\tvalue=b",
        "observe\tsubject=user\tstrength=weak\tfreq=_\tkey=\tvalue=b",
        "observe\tsubject=user\tstrength=weak\tkey=a\tvalue=b",  # missing freq
        "query\tkey=city",                        # missing subject
        "self_query\tkind=feelings",
        "valence\tpolarity=meh",
        "learn_pattern\tsurface=i love x",        # missing key
        "abstain\textra=1",
        "observe\tsubject=user\tstrength=weak\tfreq=_\tkey=a\tvalue=b\tjunk=1",
    ]
    for text in bad:
        with pytest.raises((OpDecodeError, AssertionError)):
            _feed(decoder, text)


def test_truncated_emission_is_not_terminal():
    decoder = compiled_decoder()
    state = decoder.initial_state
    for ch in "abstain":  # no newline — the op is incomplete
        state = decoder.advance(state, ord(ch))
    assert not decoder.is_terminal(state)
    with pytest.raises(OpDecodeError):
        decoder.advance(state, decoder.vocab.eos_token_id)


def test_encode_is_fail_closed():
    with pytest.raises(ValueError):
        encode_op({"op": "observe", "subject": "them", "strength": "weak",
                   "frequency": None, "key": "a", "value": "b"})
    with pytest.raises(ValueError):
        encode_op({"op": "observe", "subject": "user", "strength": "weak",
                   "frequency": 0.9, "key": "a", "value": "b"})
    with pytest.raises(ValueError):
        encode_op({"op": "observe", "subject": "user", "strength": "weak",
                   "frequency": None, "key": "a" * 100, "value": "b"})
    with pytest.raises(ValueError):
        encode_op({"op": "observe", "subject": "user", "strength": "weak",
                   "frequency": None, "key": "a", "value": "béc"})  # non-ASCII
    with pytest.raises(ValueError):
        encode_op({"op": "fly", "to": "the moon"})


def test_freq_literals_cover_the_rule_parsers_set():
    from mercy_v4.perception import FREQUENCY_CUES
    # every quantifier the rule parser can emit is representable on the wire
    for f in FREQUENCY_CUES.values():
        op = {"op": "observe", "subject": "user", "strength": "confirmed",
              "frequency": f, "key": "k", "value": "v"}
        assert decode_op(encode_op(op))["frequency"] == f
    assert "_" in FREQ_LITERALS
