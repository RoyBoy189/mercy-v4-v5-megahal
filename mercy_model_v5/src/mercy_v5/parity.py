"""Validation helpers for pinned historical C5/C6 metric receipts.

These constants document, but do not claim to recompute, the historical runs.
The validator makes exact receipt comparison available to integration tooling.
"""

from __future__ import annotations

from collections.abc import Mapping

C5_EXPECTED = {
    "precision": 0.832,
    "coverage": 0.727,
    "answer": 0.529,
    "correction": 0.143,
}

C6_EXPECTED = {
    "precision": 0.811,
    "coverage": 0.694,
    "answer": 0.325,
    "correction": 0.118,
}


def validate_metric_receipt(
    candidate: Mapping[str, object],
    expected: Mapping[str, float],
    *,
    tolerance: float = 0.0005,
) -> list[str]:
    """Return human-readable mismatches against a pinned metric receipt."""

    problems: list[str] = []
    for name, target in expected.items():
        value = candidate.get(name)
        if not isinstance(value, (int, float)):
            problems.append(f"{name}: missing or non-numeric")
        elif abs(float(value) - target) > tolerance:
            problems.append(f"{name}: expected {target:.3f}, got {float(value):.3f}")
    return problems


__all__ = ["C5_EXPECTED", "C6_EXPECTED", "validate_metric_receipt"]
