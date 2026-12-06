"""The rules-first cascade — the deployable artifact the gates actually read.

Preregistered by `docs/PARSER_PREREGISTRATION.md` §5, amendment 2026-07-30
(settling handoff decisions 2a/2b): the rule parser runs first; utterances it
**abstains** on go to the neural backend; if the backend abstains too, the
system abstains. The fallback direction is deliberate and is the *reverse* of
the original §5 parenthetical — **the model backs up the rules, never the
reverse**.

Why this way round is a measured choice, not a preference:

  * rules are perfect where they fire (B1 1.000, B4 1.000 on unseen keys), and
  * **100% of their B2 failures are abstentions, never wrong guesses**
    (2,646/2,646, re-verified per row on the frozen battery).

A straight replacement would trade 1.000 → ~0 on open-vocabulary keys to buy
0.110 → ≥0.31 on paraphrases. The cascade keeps both, and it inherits a surface
where honesty is already enforced: the neural half is only ever consulted where
the rules declined to guess.

Gate arithmetic (amendment (2)). Because rules never guess wrong, the cascade
can never score below the rule line, and

    cascade B2 = 0.110 + 0.890 × residue-accuracy

so G1's 0.310 threshold needs the neural backend to reach **≥ 22.5% on the
rule-abstaining residue**, not 31% overall. G2/G3 are read over the cascade's
emissions; G4 gates the neural component alone (a cascade-level B4 reads 1.000
regardless of the model and would detect nothing).
"""

from __future__ import annotations

from typing import Callable, Dict, Optional, Sequence, Tuple

from mercy_v4.parser import rule_backend

#: What the rule half emits when it declines to guess — the one op that hands
#: control to the neural half.
ABSTAIN = "abstain"

#: A row-shaped predictor: battery/corpus row in, op dict out.
Predictor = Callable[[Dict], Dict]


def rule_predict(row: Dict) -> Dict:
    """The rule half, driven from a battery/corpus row's frozen context."""
    ctx = row.get("context") or {}
    return rule_backend.parse_op(
        row["text"],
        focus_key=ctx.get("focus_key"),
        awaiting_value_for=ctx.get("awaiting_value_for"),
        patterns=[tuple(p) for p in ctx.get("patterns", [])],
        # optional, absent on B1-B4 -> "user" -> today's behaviour unchanged
        focus_subject=ctx.get("focus_subject"),
        awaiting_subject=ctx.get("awaiting_subject"),
    )


def cascade_predict(row: Dict, neural: Optional[Predictor] = None) -> Dict:
    """One utterance through the cascade.

    `neural=None` is the **rules-only** cascade: it must reproduce the rule
    baseline exactly, which is the acceptance test for this module (see
    `tests/test_cascade.py`). Any deviation there is a cascade bug, never a
    model result.

    A `<decode_error>` from the neural half is passed through **unchanged**
    rather than laundered into an abstain. `neural_parser` is fail-closed by
    design, and G3 (well-formedness over the cascade's emissions) is exactly
    the gate that should see a decode failure. Converting it to an abstain
    here would hide a broken decoder inside a gate that reads as honest.
    """
    op = rule_predict(row)
    if op.get("op") != ABSTAIN:
        return op                      # rules fire: the model never overrides
    if neural is None:
        return op
    return neural(row)


def make_cascade(neural: Optional[Predictor] = None) -> Predictor:
    """A `predict(row) -> op` closure, the shape `eval_parser` consumes."""
    def predict(row: Dict) -> Dict:
        return cascade_predict(row, neural)
    return predict


def stub_neural(_row: Dict) -> Dict:
    """A neural half that always abstains — the equivalence harness.

    Lets the whole cascade path (dispatch, residue routing, eval wiring) be
    exercised and gated before any checkpoint exists.
    """
    return {"op": ABSTAIN}


def ground_subject(op: Dict, text: str, session) -> Dict:
    """Re-ground a parsed op's subject against the session. **Op consumers must
    call this**; the parser's `subject` field alone is not safe to execute.

    Audit finding, 2026-08-08. The frozen battery `context` schema has no
    `focus_subject`/`awaiting_subject`, so `rule_backend` hardcodes
    `subject="user"` on the ellipsis and awaiting paths and `clarify` carries no
    subject at all. Executing `op["subject"]` verbatim therefore regresses the
    bug `Session.focus_subject` exists to fix — and **no gate can catch it**: a
    neural parser scoring 1.000 on B1–B4 would still get this wrong, because
    the batteries cannot represent the state that distinguishes the cases.

    Returns a new dict carrying a **store** subject (`self` / `user:<name>`)
    under `"store_subject"`, leaving the grammar-level `"subject"` untouched so
    the op still encodes and still scores identically.
    """
    out = dict(op)
    if op.get("op") in ("observe", "query", "clarify"):
        out["store_subject"] = session.subject_for(text)
    return out


def residue(rows: Sequence[Dict]) -> Tuple[list, list]:
    """Split rows into (rules-handled, rules-abstained).

    The second list is the residue the neural half is measured on, and the
    0.890 in the gate arithmetic above is its share.
    """
    handled, abstained = [], []
    for row in rows:
        (abstained if rule_predict(row).get("op") == ABSTAIN else handled).append(row)
    return handled, abstained


__all__ = ["ABSTAIN", "Predictor", "rule_predict", "cascade_predict",
           "make_cascade", "stub_neural", "ground_subject", "residue"]
