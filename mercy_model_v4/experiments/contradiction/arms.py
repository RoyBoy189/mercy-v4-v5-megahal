"""The arms for the controlled contradiction benchmark.

Semantics frozen by `docs/CONTRADICTION_PREREGISTRATION.md` §4–§5:

  * `V4Arm`  — the full `BeliefStore`. `force_frequency` implements the
    `v4-no-frequency` arm ("every observe forced to f=1.0", pre-W7 behaviour);
    the other ablations are the causal harness's monkeypatch context managers,
    applied by the runner around a plain `V4Arm`.
  * `LWWArm` — charitable last-write-wins: a per-(subject, key) **stack** so
    `retract` can pop (the prereg gives it this); `derive`/`seed` are plain
    writes (no support tracking or protection exists to give it); weight,
    provenance and frequency are ignored — that is the naive policy.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "src"))

from mercy_v4 import BeliefStore  # noqa: E402


class LWWArm:
    name = "lww"

    def __init__(self) -> None:
        self._stacks: Dict[Tuple[str, str], List[Tuple[str, str]]] = {}
        self._refs: Dict[str, Tuple[str, str]] = {}

    def _write(self, ref: str, subject: str, key: str, value: str) -> None:
        self._stacks.setdefault((subject, key), []).append((ref, value))
        self._refs[ref] = (subject, key)

    def run(self, ops: List[Dict]) -> None:
        for op in ops:
            kind = op["op"]
            if kind in ("observe", "derive", "seed"):
                self._write(op["ref"], op["subject"], op["key"], op["value"])
            elif kind == "retract":
                subject_key = self._refs[op["target"]]
                self._stacks[subject_key] = [
                    (r, v) for r, v in self._stacks[subject_key]
                    if r != op["target"]]
            else:
                raise ValueError(f"unknown op {kind!r}")

    def answer(self, key: str, subject: str) -> Optional[str]:
        stack = self._stacks.get((subject, key))
        return stack[-1][1] if stack else None


class V4Arm:
    name = "v4"

    def __init__(self, capacity: int = 2048,
                 force_frequency: Optional[float] = None) -> None:
        self.store = BeliefStore(capacity=capacity)
        self.refs: Dict[str, Optional[str]] = {}
        #: v4-no-frequency arm: pretend the frequency axis was never wired
        self.force_frequency = force_frequency

    def run(self, ops: List[Dict]) -> None:
        for op in ops:
            self._apply(op)

    def _apply(self, op: Dict) -> None:
        kind = op["op"]
        if kind == "observe":
            freq = (self.force_frequency if self.force_frequency is not None
                    else op["frequency"])
            self.store.observe(op["key"], op["value"], op["weight"],
                               provenance=op["provenance"],
                               subject=op["subject"], frequency=freq)
            b = self.store.live_for_key_value(op["key"], op["value"],
                                              op["subject"])
            # None when the challenger was constitutionally held (never written)
            self.refs[op["ref"]] = None if b is None else b.bid
        elif kind == "derive":
            bids = [self.refs[p] for p in op["premises"]]
            if any(b is None for b in bids):
                raise KeyError(
                    f"derive {op['ref']!r}: a premise was never written "
                    f"(held?) — scenario/arm mismatch, the instrument is broken")
            _, bid = self.store.derive(op["key"], op["value"], bids,
                                       subject=op["subject"])
            self.refs[op["ref"]] = bid
        elif kind == "retract":
            bid = self.refs[op["target"]]
            if bid is None:
                raise KeyError(
                    f"retract target {op['target']!r} was never written — "
                    f"scenario/arm mismatch, the instrument is broken")
            self.store.retract(bid)
        elif kind == "seed":
            b = self.store.seed(op["key"], op["value"], subject=op["subject"])
            self.refs[op["ref"]] = b.bid
        else:
            raise ValueError(f"unknown op {kind!r}")

    def answer(self, key: str, subject: str) -> Optional[str]:
        b = self.store.active_for(key, subject)
        return None if b is None else b.value


__all__ = ["LWWArm", "V4Arm"]
