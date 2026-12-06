"""The constants of BUILD_SPEC S20.2 (row `symbols`); terms in S2.

START and END are the boundary symbols (S2). CLASSES are the four line classes (S2, S3.3);
LEARNED_CLASSES are the two that have tables (S5.1). TABLES_FORMAT is the `format` value of
the canonical bytes (S6.2), RECORD_FORMAT that of a reply record (S15). STREAM_PREFIX starts
every stream key (S11.1). W_SCALE scales a seed-word weight to an integer (S9.3).
DEFAULT_MAXLEN is the default length guard (S2).

This module imports nothing.
"""

START = "<START>"
END = "<END>"

CLASSES = ("seed", "self", "partner:human", "partner:llm")
LEARNED_CLASSES = ("seed", "partner:human")

TABLES_FORMAT = "parta-tables-v1"
RECORD_FORMAT = "parta-reply-v1"

STREAM_PREFIX = "parta-core-v1"
W_SCALE = 2 ** 32
DEFAULT_MAXLEN = 40
