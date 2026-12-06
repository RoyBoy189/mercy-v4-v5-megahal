"""The learned parser's grammar, constrained decoder, and (later) backends.

`ops_grammar.py` owns the canonical op serialization and the FSM grammar;
`constrained_decode.py` owns the fail-closed decoding machinery adapted from
mercy_model_v3's `arm_b_decode.py`. Nothing here touches the store, the agent,
or `perception.py` — the neural backend only becomes visible to the agent in
Phase 5, behind a flag, if the preregistered gates pass
(`docs/PARSER_PREREGISTRATION.md`).
"""

from mercy_v4.parser.constrained_decode import (
    CompiledOpsDecoder,
    OpDecodeError,
    compile_ops_decoder,
    greedy_decode,
)
from mercy_v4.parser.ops_grammar import (
    OP_NAMES,
    decode_op,
    encode_op,
)

__all__ = [
    "CompiledOpsDecoder",
    "OpDecodeError",
    "compile_ops_decoder",
    "greedy_decode",
    "OP_NAMES",
    "decode_op",
    "encode_op",
]
