"""The package's own exception classes (BUILD_SPEC S20.2, row `errors`).

WalkInvariantError  an undefined step inside a walk (S10); never recorded as a cut.
VoiceLeakError      scoring an item a voice or heard model was trained on (S17.8).
InputHashError      a vendored file, an oracle file or a corpus file does not match the
                    sha256 its manifest records (S19.8, S20.3, S20.4; PREREG P4.7.6).
                    PREREG P8.5 and P8.14 make this error, and no other, a VOID condition,
                    so it is a class of its own and not a ValueError.

Refused input raises the built-in ValueError (S18.16).
"""

import hashlib


class WalkInvariantError(Exception):
    """An undefined step inside a walk (S10)."""


class VoiceLeakError(Exception):
    """An item was scored by a model that was trained on it (S17.8)."""


class InputHashError(Exception):
    """An input file failed its check against the manifest that records it (P8.5)."""


def sha256_hex(data):
    """sha256 of raw bytes, as lower-case hex."""
    return hashlib.sha256(data).hexdigest()


def require_sha256(name, data, expected):
    """Raise InputHashError unless the sha256 of `data` equals `expected`.

    `name` is the file's path relative to the folder; it is used in the message only.
    """
    got = sha256_hex(data)
    if got != expected:
        raise InputHashError(
            "%s: sha256 is %s, the manifest records %s" % (name, got, expected)
        )
