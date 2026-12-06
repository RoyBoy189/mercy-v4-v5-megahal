"""Small count-based probability helpers ported from Mercy v4.

The public :func:`pitman_yor` function is the former private
``KeyProb._py`` calculation.  Keeping it independent makes experimental
indexes reusable without importing the v4 package.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

DISCOUNT = 0.5
CONCENTRATION = 1.0


def pitman_yor(
    counts: Mapping[object, float],
    base: Mapping[object, float],
    support: Sequence[object],
    *,
    discount: float = DISCOUNT,
    concentration: float = CONCENTRATION,
) -> dict[object, float]:
    """Return an interpolated Pitman--Yor row over ``support``.

    This is a literal public port of v4 ``KeyProb._py``.  The caller owns the
    base distribution and support, which keeps unseen-mass policy explicit.
    """

    if not support:
        raise ValueError("support must not be empty")
    if set(support) != set(base):
        raise ValueError("base must define exactly the requested support")
    if not 0.0 <= discount < 1.0:
        raise ValueError("discount must be in [0, 1)")
    if concentration <= -discount:
        raise ValueError("concentration must be greater than -discount")
    if any(value < 0 for value in counts.values()):
        raise ValueError("counts must be non-negative")

    total = sum(counts.values())
    if total <= 0:
        return dict(base)
    types = sum(value > 0 for value in counts.values())
    backoff = (concentration + discount * types) / (total + concentration)
    return {
        key: max(counts.get(key, 0.0) - discount, 0.0) / (total + concentration)
        + backoff * base[key]
        for key in support
    }


def binary_probability(
    counts: Mapping[str, float],
    base_positive: float,
    *,
    positive: str = "end",
    negative: str = "cont",
) -> float:
    """v4's binary PY helper, used by the causal ending reader."""

    if not 0.0 <= base_positive <= 1.0:
        raise ValueError("base_positive must be in [0, 1]")
    total = counts.get(positive, 0.0) + counts.get(negative, 0.0)
    if total <= 0:
        return base_positive
    types = sum(counts.get(key, 0.0) > 0 for key in (positive, negative))
    backoff = (CONCENTRATION + DISCOUNT * types) / (total + CONCENTRATION)
    return max(counts.get(positive, 0.0) - DISCOUNT, 0.0) / (
        total + CONCENTRATION
    ) + backoff * base_positive


__all__ = [
    "CONCENTRATION",
    "DISCOUNT",
    "binary_probability",
    "pitman_yor",
]
