"""Kairos: when Dream runs.

v0 is deliberately dumb (prereg §4): exactly one boundary per stream — the
session end. N-turn windows are Kairos-v1 material and are out of scope for
this gate. This module exists so the trigger is a named seam rather than an
implicit `if last:` buried in the runner.
"""
from __future__ import annotations


class SessionBoundary:
    """Fires once, at the end of the stream."""

    mode = "session_end"

    @staticmethod
    def boundaries(n_steps: int) -> list[int]:
        return [n_steps]
