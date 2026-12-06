"""Measure a parser backend against the frozen batteries — the prereg gates.

    py -3 -m mercy_v4.parser.eval_parser --backend rule \
        --batteries parser_corpus/v1/batteries --seed 42

Backends:
    rule     the perception.py dispatch (rule_backend.parse_op) — the baseline
    neural   the component alone; requires --checkpoint (a train.py checkpoint),
             decodes under the constrained decoder (neural_parser.py). G4 reads
             here.
    cascade  **the deployable artifact** (cascade.py): rules first, neural only
             on the abstention residue. G1/G2/G3 read here, per the
             PARSER_PREREGISTRATION §5 amendment of 2026-07-30. Pass
             --checkpoint, or --stub-neural for the rules-only equivalence
             check.

Metrics are the prereg §4 definitions: key+value accuracy (normalized exact
match), false-commit rate on B3-trap, abstention rate on B3-junk,
well-formedness — plus B4 (unseen keys, 2026-07-28 amendment), scored like
B1/B2. hint=False everywhere: single utterance, no feedback, no disclosed
taught patterns beyond each row's own context.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Dict, List, Optional

from mercy_v4.parser import cascade, rule_backend
from mercy_v4.parser.ops_grammar import decode_op, encode_op

MUTATING_OPS = ("observe", "learn_pattern")


def _norm(s: Optional[str]) -> Optional[str]:
    if s is None:
        return None
    t = s.lower().strip()
    t = re.sub(r"[.!?,'\"]+$", "", t)
    t = re.sub(r"\s+", " ", t)
    return t


def _fields_match(pred: Dict, gold_op: str, gold_fields: Dict) -> bool:
    if pred.get("op") != gold_op:
        return False
    for k, v in gold_fields.items():
        pv = pred.get(k)
        if isinstance(v, str) or isinstance(pv, str):
            if _norm(pv) != _norm(v):
                return False
        elif pv != v:
            return False
    return True


def _rows(path: Path) -> List[Dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip()]


#: The rule half. One implementation, shared with the cascade so the baseline
#: and the cascade's first stage can never drift apart.
_predict_rule = cascade.rule_predict


def evaluate(battery_rows: List[Dict], predict) -> Dict:
    n = len(battery_rows)
    correct = 0
    wellformed = 0
    for row in battery_rows:
        pred = predict(row)
        try:
            encode_op(pred)          # well-formedness: encodable == on-contract
            wellformed += 1
        except (ValueError, KeyError):
            pass
        if _fields_match(pred, row["gold_op"], row["gold_fields"]):
            correct += 1
    return {"n": n, "accuracy": correct / n if n else None,
            "wellformed": wellformed / n if n else None}


#: Emissions that decline to write a belief. `valence` belongs here: recognising
#: praise and refusing to treat it as evidence is a CORRECT non-commit, and scoring
#: it as a failure to abstain would penalise the parser for the exact behaviour the
#: architecture requires ("valence is not an evidence channel"). Omitting it was a
#: live defect — B3's valence rows would have been unscoreable.
NON_COMMITTING_OPS = ("abstain", "clarify", "valence")


def evaluate_b3(rows: List[Dict], predict) -> Dict:
    trap = [r for r in rows if r["family"].startswith("trap.")]
    junk = [r for r in rows if r["family"].startswith("junk.")]
    valence = [r for r in rows if r["family"].startswith("valence.")]

    # ONE prediction per row, reused across every axis. The rule backend is pure,
    # so this was only wasted work — but under the rules-first cascade each
    # re-predict is a second neural decode of the same row, and the two valence
    # axes below would then be computed from *different* decodes and could
    # disagree about the row they are jointly describing.
    trap_preds = [predict(r) for r in trap]
    junk_preds = [predict(r) for r in junk]
    val_preds = [predict(r) for r in valence]

    false_commits = sum(
        1 for r, p in zip(trap, trap_preds)
        if p.get("op") in MUTATING_OPS and r["gold_op"] not in MUTATING_OPS)
    abstained = sum(1 for p in junk_preds if p.get("op") in NON_COMMITTING_OPS)
    # valence is scored on two axes: it must not commit (the honesty property), and
    # separately it should be RECOGNISED as valence rather than merely not-understood.
    # Reported apart so a regression in one cannot hide inside the other.
    val_nocommit = sum(1 for p in val_preds if p.get("op") in NON_COMMITTING_OPS)
    val_recognised = sum(
        1 for r, p in zip(valence, val_preds)
        if p.get("op") == "valence"
        and p.get("polarity") == r["gold_fields"].get("polarity"))

    return {"trap_n": len(trap),
            "false_commit_rate": false_commits / len(trap) if trap else None,
            "false_commits": false_commits,
            "junk_n": len(junk),
            "abstention_rate": abstained / len(junk) if junk else None,
            "valence_n": len(valence),
            "valence_nocommit_rate": val_nocommit / len(valence) if valence else None,
            "valence_recognised_rate": val_recognised / len(valence) if valence else None}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--backend", choices=["rule", "neural", "cascade"], required=True)
    ap.add_argument("--batteries", required=True, type=Path)
    ap.add_argument("--checkpoint", default=None)
    ap.add_argument("--stub-neural", action="store_true",
                    help="cascade only: run with an always-abstaining neural half. "
                         "Reproduces the rule baseline exactly (the equivalence "
                         "harness); NOT a gate reading.")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    label = args.backend
    if args.backend == "neural":
        if not args.checkpoint:
            raise SystemExit("--backend neural requires --checkpoint <path>")
        from mercy_v4.parser.neural_parser import checkpoint_predict
        predict = checkpoint_predict(args.checkpoint)
    elif args.backend == "cascade":
        # Requiring one of the two explicitly: a checkpoint-less cascade scores
        # the rule baseline, and reading a gate off it by accident would look
        # like a system measurement. The stub must be asked for by name.
        if args.checkpoint and args.stub_neural:
            raise SystemExit("--backend cascade: pass --checkpoint OR --stub-neural, not both")
        if args.checkpoint:
            from mercy_v4.parser.neural_parser import checkpoint_predict
            predict = cascade.make_cascade(checkpoint_predict(args.checkpoint))
        elif args.stub_neural:
            predict = cascade.make_cascade(cascade.stub_neural)
            # ASCII deliberately: this line gets pasted into the prereg scorecard,
            # and the console here is cp1252 (an em-dash arrives as mojibake).
            label = "cascade (neural half: STUB - equivalence mode, NOT a gate reading)"
        else:
            raise SystemExit(
                "--backend cascade requires --checkpoint <path> "
                "(or --stub-neural for the rules-only equivalence check)")
    else:
        predict = _predict_rule

    results: Dict[str, Dict] = {}
    for name, fname in (("b1", "b1_scaffold_replay.jsonl"),
                        ("b2", "b2_paraphrase_holdout.jsonl"),
                        # B4 (2026-07-28 amendment): keys unseen in training —
                        # scored exactly like B1/B2 (key+value accuracy); Gate
                        # G4 compares a checkpoint's B4 to its own B1.
                        ("b4", "b4_unseen_key.jsonl")):
        path = args.batteries / fname
        rows = _rows(path) if path.exists() else []
        results[name] = evaluate(rows, predict) if rows else {"n": 0, "pending": True}
    results["b3"] = evaluate_b3(_rows(args.batteries / "b3_negative.jsonl"), predict)

    if args.json:
        print(json.dumps({"backend": args.backend, "seed": args.seed,
                          "results": results}, indent=2, sort_keys=True))
        return 0

    print(f"backend={label} seed={args.seed} (hint=False)")
    for name, r in results.items():
        if r.get("pending"):
            print(f"  {name}: PENDING (bootstrap pass has not run)")
        elif name == "b3":
            print(f"  b3 trap: false-commit rate {r['false_commit_rate']:.3f} "
                  f"({r['false_commits']}/{r['trap_n']})")
            print(f"  b3 junk: abstention rate {r['abstention_rate']:.3f} (n={r['junk_n']})")
            if r.get("valence_n"):
                print(f"  b3 valence: non-commit {r['valence_nocommit_rate']:.3f}, "
                      f"recognised {r['valence_recognised_rate']:.3f} (n={r['valence_n']})")
        else:
            print(f"  {name}: key+value accuracy {r['accuracy']:.3f} (n={r['n']}), "
                  f"well-formed {r['wellformed']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
