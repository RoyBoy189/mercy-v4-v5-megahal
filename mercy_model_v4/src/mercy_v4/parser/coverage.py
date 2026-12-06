"""Coverage-guided corpus construction — the cell inventory.

Every corpus row maps to exactly one cell in the grammar-induced feature
space (research Finding 11, NIST t-way lineage; the generation-time diversity
mechanism phi-1 used by hand). Generation is then DIRECTED at sparse cells
instead of fanning out uniformly over full ones — the corpus equivalent of
coverage-guided fuzzing.

Cell = (op, subject, strength, frequency, key-route, cue-pattern)

- subject/strength/frequency: from the gold op ("-" where the op has none).
- key-route: how the key is established — named in text / resolved from
  focus / awaited answer / via a taught pattern / none. Derived from the
  row's context, not the family name.
- cue-pattern: the cue lexicon that fires on the text (correction/weak/
  strong/quantifier/valence/repudiation), or "none". For negatives the trap
  class stands in (idiom / third-person-fact / chat).
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Dict, Iterable, List, Optional, Tuple

from mercy_v4 import perception


def _cue_pattern(text: str, gold: Dict) -> str:
    low = text.lower()
    if any(c in low for c in perception.CORRECTION_CUES):
        return "correction-cue"
    if any(c in low for c in perception.WEAK_CUES):
        return "weak-cue"
    if any(c in low for c in perception.STRONG_CUES):
        return "strong-cue"
    for quant in perception.FREQUENCY_CUES:
        if re.search(rf"\b{re.escape(quant)}\b", low):
            return f"quant:{quant}"
    if any(c in low for c in perception.PRAISE_CUES):
        return "praise-cue"
    if any(c in low for c in perception.CRITICISM_CUES):
        return "criticism-cue"
    if any(c in low for c in perception.REPUDIATION_CUES):
        return "repudiation-cue"
    return "none"


def _key_route(row: Dict) -> str:
    ctx = row.get("context") or {}
    op = row["gold"]["op"]
    if op not in ("observe", "query", "clarify"):
        return "-"
    if ctx.get("awaiting_value_for"):
        return "awaited"
    if ctx.get("focus_key"):
        return "focus"
    if ctx.get("patterns"):
        return "taught"
    return "named"


def cell_for(row: Dict) -> Tuple[str, str, str, str, str, str]:
    gold = row["gold"]
    op = gold["op"]
    subject = gold.get("subject") or "-"
    strength = gold.get("strength") or "-"
    freq = gold.get("frequency")
    freq_s = "-" if freq is None else str(freq)
    return (op, subject, strength, freq_s, _key_route(row),
            _cue_pattern(row["text"], gold))


def coverage_report(rows: Iterable[Dict]) -> Counter:
    """Cell -> row count, for the stats report and sparse-cell targeting."""

    return Counter(cell_for(r) for r in rows)


def sparse_cells(report: Counter, *, threshold: int = 20) -> List[Tuple]:
    """Cells below the fill threshold — the direction targets for any new
    generation fan-out."""

    return sorted(cell for cell, n in report.items() if n < threshold)


def render(report: Counter) -> List[str]:
    lines = ["## coverage (op × subject × strength × freq × key-route × cue)",
             ""]
    for cell, n in sorted(report.items()):
        lines.append(f"- {'/'.join(cell)}: {n}")
    return lines


__all__ = ["cell_for", "coverage_report", "sparse_cells", "render"]
