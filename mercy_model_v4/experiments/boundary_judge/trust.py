"""JudgeTrust -- continuous, anytime-valid oversight for the boundary judge.

Charter Amendment C (2026-08-23): the binary human audit gate is replaced by
a NARS/betting trust ledger. Every accepted judged proposal lives under a
HedgedWealth account (WSR hedged capital; Ville => lifetime false-demotion
<= alpha). Deterministic outcome detectors feed support/violation events;
on demotion the judge is rejected automatically.

Rice framing (why this works): "is this a durable attribute key?" is not
decidable in general, so nothing decides it. Violations are observable --
contradictions with parsed turns -- and observation plus an e-process budget
is enough to govern. The ledger is the parent that actually watches.

Detectors are pure functions over (proposal, later evidence) pairs so both
the live loop and offline benchmark reporting can drive them.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

_WS = Path(__file__).resolve().parents[3]
_REPO_SRC = Path(__file__).resolve().parents[2] / "src"
for p in (_WS, _REPO_SRC):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from betting_wealth import HedgedWealth  # noqa: E402  (root workspace, stdlib)
from mercy_v4 import perception as P     # noqa: E402

#: tolerated judge error rate m: consistent with the calibration target of
#: ~0.90 precision. Demotion asks for evidence the EXCESS rate exceeds m.
NULL_MEAN = 0.10
ALPHA = 0.05


@dataclass
class JudgeTrust:
    """One account per (model, prompt_version). Not dataclass-inherited
    wealth state -- HedgedWealth owns it."""

    model: str
    prompt_version: str
    null_mean: float = NULL_MEAN
    alpha: float = ALPHA

    def __post_init__(self) -> None:
        self.hw = HedgedWealth(null_mean=self.null_mean,
                               alpha=self.alpha, one_sided=True)
        self.supports = 0
        self.violations = 0

    @property
    def demoted(self) -> bool:
        return self.hw.demoted

    @property
    def wealth(self) -> float:
        return self.hw.wealth

    def violation(self, kind: str, detail: str = "") -> None:
        self.violations += 1
        self.hw.step(True)
        self.events.append({"kind": "violation", "kind_name": kind,
                            "detail": detail, "t": self.hw.t})

    def support(self, kind: str, detail: str = "") -> None:
        self.supports += 1
        self.hw.step(False)
        self.events.append({"kind": "support", "kind_name": kind,
                            "detail": detail, "t": self.hw.t})

    def accepts(self) -> bool:
        """Whether further judged proposals may stage."""
        return not self.hw.demoted

    events: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# Deterministic detectors (registry Amendment C §2). Pure: take a proposal
# record and later evidence, return event kind or None.

def link_contradiction(proposal: dict, slot_key: str, value_canon: str,
                       parsed_value_canon: str) -> str | None:
    """V-LINK-CONTRA: a judged LINK adopted value v on slot S; a later PARSED
    turn asserts a different canonical value on the same S."""
    if proposal["verdict"]["decision"] != "link":
        return None
    if proposal["target_slot_key"] == slot_key \
            and proposal["value_canon"] != parsed_value_canon:
        return f"link_contradiction:{slot_key}"
    return None


def link_corroboration(proposal: dict, slot_key: str,
                       parsed_value_canon: str) -> str | None:
    """S-LINK-CORROB: a later parsed turn asserts the SAME canonical value
    on the slot the judge linked to."""
    if proposal["verdict"]["decision"] != "link":
        return None
    if proposal["target_slot_key"] == slot_key \
            and proposal["value_canon"] == parsed_value_canon:
        return f"link_corroboration:{slot_key}"
    return None


def mint_duplicate(proposal: dict, known_keys: set[str]) -> str | None:
    """V-MINT-DUP: the minted key canonicalizes to an attribute key that
    already existed -- it should have been a LINK."""
    if proposal["verdict"]["decision"] != "mint":
        return None
    minted = P.canonical_key(proposal["key_name"])
    if any(minted == P.canonical_key(k) for k in known_keys):
        return f"mint_duplicate:{minted}"
    return None


def mint_adopted(proposal: dict, later_parsed_keys: set[str]) -> str | None:
    """S-MINT-ADOPT: later parsed turns produce the minted key themselves --
    the judge named a real recurring attribute."""
    if proposal["verdict"]["decision"] != "mint":
        return None
    minted = P.canonical_key(proposal["key_name"])
    if any(minted == P.canonical_key(k) for k in later_parsed_keys):
        return f"mint_adopted:{minted}"
    return None
