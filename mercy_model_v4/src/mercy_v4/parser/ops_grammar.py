"""The canonical op surface for the learned parser — the contract between the
neural model and the agent.

This grammar is EXACTLY the op set `agent.py` already consumes from
`perception.py` (pinned in `docs/PARSER_PREREGISTRATION.md` §2 — frozen). The
neural parser's job is to map an utterance to one of these ops; the constrained
decoder makes emitting anything else structurally impossible.

Canonical serialization (one op per line, fields tab-separated, lowercase):

    abstain
    retract_last
    observe\tsubject=<user|agent>\tstrength=<weak|confirmed|correction>\tfreq=<_|0.0|0.2|0.35|0.5|0.7|0.85|1.0>\tkey=<text>\tvalue=<text>
    query\tsubject=<user|agent>\tkey=<text>
    self_query\tkind=<known|changed|unsure|conflicts|self>
    clarify\ton=<text, may be empty>
    learn_pattern\tsurface=<text>\tkey=<text>
    valence\tpolarity=<praise|criticism>

`freq` is `_` when the utterance is unquantified (the caller then defaults to
1.0, matching `perception.frequency`). The grammar has no optionality anywhere
else — every emission is a fixed linear frame, which keeps the FSM a shallow
DAG.
"""

from __future__ import annotations

from typing import Dict, Optional

from mercy_v4.parser.constrained_decode import (
    _TERMINAL,
    _chain,
    _options_trie,
    _text_field,
    _union,
    compile_ops_decoder,
    CompiledOpsDecoder,
    OpDecodeError,
)

# --- domains (frozen by the preregistration) --------------------------------
SUBJECTS = ("user", "agent")
STRENGTHS = ("weak", "confirmed", "correction")
SELF_QUERY_KINDS = ("known", "changed", "unsure", "conflicts", "self")
POLARITIES = ("praise", "criticism")

#: Quantified frequency as an enum — the rule parser only ever produces these
#: (perception.FREQUENCY_CUES), so the neural parser is held to the same set.
FREQ_UNQUANTIFIED = "_"
_FREQ_TO_LITERAL = {0.0: "0.0", 0.2: "0.2", 0.35: "0.35", 0.5: "0.5",
                    0.7: "0.7", 0.85: "0.85", 1.0: "1.0"}
_LITERAL_TO_FREQ = {v: k for k, v in _FREQ_TO_LITERAL.items()}
FREQ_LITERALS = (FREQ_UNQUANTIFIED,) + tuple(_LITERAL_TO_FREQ)

#: Text-field caps. Keys mirror perception's 40-char regex budget with slack;
#: values mirror `resolvable_value`'s 60 with slack; surfaces cover a taught
#: pattern. Longer text is an encode error, never a silent truncation.
KEY_MAX = 48
VALUE_MAX = 64
SURFACE_MAX = 96
ON_MAX = 64

OP_NAMES = (
    "abstain", "retract_last", "observe", "query",
    "self_query", "clarify", "learn_pattern", "valence",
)


# --- encode -----------------------------------------------------------------


def _clean_text(text: str, *, max_len: int, allow_empty: bool, field: str) -> str:
    # Tab/newline is checked on the RAW text. The check used to sit after
    # `" ".join(...split())`, which strips both — so it could never fire, and a
    # tab was silently normalised to a space instead of rejected as the line
    # below says. Not a field-injection hole either way (the separator was gone
    # before it could be re-read), but the intent is to reject, so reject.
    # Verified safe when made live: 0 of 36,870 corpus + battery rows contain
    # either character (audit 2026-08-08).
    raw = str(text)
    if "\t" in raw or "\n" in raw:
        raise ValueError(f"{field} cannot contain tab/newline")
    t = " ".join(raw.split()).lower()
    if not t and not allow_empty:
        raise ValueError(f"{field} must be non-empty")
    if len(t) > max_len:
        raise ValueError(f"{field} exceeds {max_len} chars: {t!r}")
    try:
        t.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError(f"{field} must be ASCII: {t!r}") from exc
    return t


def _check_enum(name: str, value: str, domain) -> str:
    if value not in domain:
        raise ValueError(f"{name} must be one of {domain}, got {value!r}")
    return value


def encode_op(op: Dict) -> str:
    """Serialize an op dict to its canonical line (no trailing newline).

    Raises ValueError on anything off-contract — encoding is as fail-closed as
    decoding.
    """

    kind = op.get("op")
    if kind == "abstain":
        return "abstain"
    if kind == "retract_last":
        return "retract_last"
    if kind == "observe":
        subject = _check_enum("subject", op["subject"], SUBJECTS)
        strength = _check_enum("strength", op["strength"], STRENGTHS)
        freq = op.get("frequency")
        if freq is None:
            freq_lit = FREQ_UNQUANTIFIED
        else:
            freq_lit = _FREQ_TO_LITERAL.get(float(freq))
            if freq_lit is None:
                raise ValueError(f"frequency must be one of {sorted(_FREQ_TO_LITERAL)}, got {freq!r}")
        key = _clean_text(op["key"], max_len=KEY_MAX, allow_empty=False, field="key")
        value = _clean_text(op["value"], max_len=VALUE_MAX, allow_empty=False, field="value")
        return (f"observe\tsubject={subject}\tstrength={strength}\tfreq={freq_lit}"
                f"\tkey={key}\tvalue={value}")
    if kind == "query":
        subject = _check_enum("subject", op["subject"], SUBJECTS)
        key = _clean_text(op["key"], max_len=KEY_MAX, allow_empty=False, field="key")
        return f"query\tsubject={subject}\tkey={key}"
    if kind == "self_query":
        k = _check_enum("kind", op["kind"], SELF_QUERY_KINDS)
        return f"self_query\tkind={k}"
    if kind == "clarify":
        on = _clean_text(op.get("key") or "", max_len=ON_MAX, allow_empty=True, field="on")
        return f"clarify\ton={on}"
    if kind == "learn_pattern":
        surface = _clean_text(op["surface"], max_len=SURFACE_MAX, allow_empty=False, field="surface")
        key = _clean_text(op["key"], max_len=KEY_MAX, allow_empty=False, field="key")
        return f"learn_pattern\tsurface={surface}\tkey={key}"
    if kind == "valence":
        pol = _check_enum("polarity", op["polarity"], POLARITIES)
        return f"valence\tpolarity={pol}"
    raise ValueError(f"unknown op: {kind!r}")


# --- decode -----------------------------------------------------------------


def decode_op(text: str) -> Dict:
    """Parse a canonical op line back to a dict. Raises ValueError on malformed
    input — callers treat that as a well-formedness (G3) failure."""

    t = text.rstrip("\n")
    parts = t.split("\t")
    head, rest = parts[0], parts[1:]
    fields: Dict[str, str] = {}
    for p in rest:
        if "=" not in p:
            raise ValueError(f"malformed field: {p!r}")
        k, v = p.split("=", 1)
        fields[k] = v

    if head == "abstain" and not fields:
        return {"op": "abstain"}
    if head == "retract_last" and not fields:
        return {"op": "retract_last"}
    if head == "observe":
        freq_lit = fields.get("freq", "")
        if freq_lit == FREQ_UNQUANTIFIED:
            freq: Optional[float] = None
        elif freq_lit in _LITERAL_TO_FREQ:
            freq = _LITERAL_TO_FREQ[freq_lit]
        else:
            raise ValueError(f"bad freq literal: {freq_lit!r}")
        return {"op": "observe",
                "subject": _check_enum("subject", fields.get("subject"), SUBJECTS),
                "strength": _check_enum("strength", fields.get("strength"), STRENGTHS),
                "frequency": freq,
                "key": fields.get("key") or _raise("missing key"),
                "value": fields.get("value") or _raise("missing value")}
    if head == "query":
        return {"op": "query",
                "subject": _check_enum("subject", fields.get("subject"), SUBJECTS),
                "key": fields.get("key") or _raise("missing key")}
    if head == "self_query":
        return {"op": "self_query",
                "kind": _check_enum("kind", fields.get("kind"), SELF_QUERY_KINDS)}
    if head == "clarify":
        return {"op": "clarify", "key": fields.get("on") or None}
    if head == "learn_pattern":
        return {"op": "learn_pattern",
                "surface": fields.get("surface") or _raise("missing surface"),
                "key": fields.get("key") or _raise("missing key")}
    if head == "valence":
        return {"op": "valence",
                "polarity": _check_enum("polarity", fields.get("polarity"), POLARITIES)}
    raise ValueError(f"unknown op: {head!r}")


def _raise(msg: str):
    raise ValueError(msg)


# --- grammar compilation -----------------------------------------------------


def _build_start():
    after_value = {"\n": _TERMINAL}
    value_field = _chain("value=", _text_field(1, VALUE_MAX, after_value))
    key_then_value = _chain("key=", _text_field(1, KEY_MAX, {"\t": value_field}))

    freq = _options_trie([(f, _chain("\t", key_then_value)) for f in FREQ_LITERALS])
    strength = _options_trie([(s, _chain("\tfreq=", freq)) for s in STRENGTHS])
    subject_obs = _options_trie([(s, _chain("\tstrength=", strength)) for s in SUBJECTS])
    observe = _chain("observe\tsubject=", subject_obs)

    query_key = _chain("key=", _text_field(1, KEY_MAX, {"\n": _TERMINAL}))
    subject_q = _options_trie([(s, _chain("\t", query_key)) for s in SUBJECTS])
    query = _chain("query\tsubject=", subject_q)

    self_query = _chain(
        "self_query\tkind=",
        _options_trie([(k, _chain("\n", _TERMINAL)) for k in SELF_QUERY_KINDS]))
    clarify = _chain("clarify\ton=", _text_field(0, ON_MAX, {"\n": _TERMINAL}))
    learn_pattern = _chain(
        "learn_pattern\tsurface=",
        _text_field(1, SURFACE_MAX,
                    {"\t": _chain("key=", _text_field(1, KEY_MAX, {"\n": _TERMINAL}))}))
    valence = _chain(
        "valence\tpolarity=",
        _options_trie([(p, _chain("\n", _TERMINAL)) for p in POLARITIES]))

    return _union([
        _chain("abstain\n", _TERMINAL),
        _chain("retract_last\n", _TERMINAL),
        observe,
        query,
        self_query,
        clarify,
        learn_pattern,
        valence,
    ])


_COMPILED: Optional[CompiledOpsDecoder] = None


def compiled_decoder() -> CompiledOpsDecoder:
    """The shared compiled decoder (the FSM is immutable, so one instance)."""

    global _COMPILED
    if _COMPILED is None:
        _COMPILED = compile_ops_decoder(_build_start())
    return _COMPILED


__all__ = [
    "SUBJECTS", "STRENGTHS", "SELF_QUERY_KINDS", "POLARITIES",
    "FREQ_LITERALS", "FREQ_UNQUANTIFIED",
    "KEY_MAX", "VALUE_MAX", "SURFACE_MAX", "ON_MAX", "OP_NAMES",
    "encode_op", "decode_op", "compiled_decoder", "OpDecodeError",
]
