"""Capability census — what the corpus trains, and what any surface can see.

Answers the counting half of `docs/SCAFFOLD_ADAPTIVITY_SCOPE.md` (decision rule
D1, preregistered 2026-08-10). Five measurements, no model anywhere:

  1. op x split          — rows per op in train and in each frozen battery
  2. subject axis        — the same for `observe`'s subject (user vs agent)
  3. cell-level          — coverage cells in train vs cells any battery reaches
  4. rule coverage       — what the rule parser already answers, per op
  5. headroom            — share of eval rows sitting in train-sparse cells
                           (reported as context; D1's bar is capability, not this)

READ-ONLY. Writes one JSON artifact next to this file and prints a report; it
never touches the corpus or the batteries.

    py -3 experiments/coverage_census/census.py

`coverage.cell_for` reads `row["gold"]`, which is the shape rows have *inside*
`corpus_build` before finalisation. Both train.jsonl and the batteries carry the
finalised `gold_op` / `gold_fields` instead, so `_as_cell_row` adapts on the READ
side — `cell_for` is not modified, and no corpus hash is at risk.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.parser import cascade, coverage  # noqa: E402
from mercy_v4.parser.eval_parser import _fields_match  # noqa: E402

CORPUS = REPO / "parser_corpus" / "v1"
BATTERIES = {
    "b1": "b1_scaffold_replay.jsonl",
    "b2": "b2_paraphrase_holdout.jsonl",
    "b3": "b3_negative.jsonl",
    "b4": "b4_unseen_key.jsonl",
}
SPARSE_THRESHOLD = 20
OPS = ("observe", "abstain", "valence", "retract_last", "query", "clarify",
       "self_query", "learn_pattern")


def _rows(path: Path) -> List[Dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip()]


def _as_cell_row(row: Dict) -> Dict:
    """Finalised row -> the shape `coverage.cell_for` expects (read-side only)."""
    return {"text": row["text"], "context": row.get("context"),
            "gold": {**row.get("gold_fields", {}), "op": row["gold_op"]}}


#: The rule half, imported rather than reimplemented: a local copy is
#: behaviourally identical today and free to drift tomorrow, and the census
#: must measure the same rule stage the cascade actually runs.
_predict = cascade.rule_predict


def main() -> int:
    train = _rows(CORPUS / "train.jsonl")
    batteries = {name: _rows(CORPUS / "batteries" / fn)
                 for name, fn in BATTERIES.items()}
    eval_rows = [r for rows in batteries.values() for r in rows]

    out: Dict = {"train_rows": len(train),
                 "eval_rows": len(eval_rows),
                 "sparse_threshold": SPARSE_THRESHOLD}

    # -- 1. op x split ------------------------------------------------------
    tr_ops = Counter(r["gold_op"] for r in train)
    bat_ops = {n: Counter(r["gold_op"] for r in rows) for n, rows in batteries.items()}
    ev_ops = Counter()
    for c in bat_ops.values():
        ev_ops.update(c)

    print("=" * 74)
    print("1. OP x SPLIT")
    print("=" * 74)
    hdr = f"{'op':15s} {'train':>7s} |" + "".join(f"{n:>6s}" for n in BATTERIES) + f" |{'eval':>7s}"
    print(hdr)
    for op in OPS:
        cells = "".join(f"{bat_ops[n].get(op, 0):6d}" for n in BATTERIES)
        print(f"{op:15s} {tr_ops.get(op, 0):7d} |{cells} |{ev_ops.get(op, 0):7d}")
    out["op_train"] = dict(tr_ops)
    out["op_eval"] = dict(ev_ops)
    out["op_by_battery"] = {n: dict(c) for n, c in bat_ops.items()}

    trained_unseen = [o for o in OPS if tr_ops.get(o, 0) > 0 and ev_ops.get(o, 0) == 0]
    eval_untrained = [o for o in OPS if ev_ops.get(o, 0) > 0 and tr_ops.get(o, 0) == 0]
    out["trained_but_never_evaluated"] = trained_unseen
    out["evaluated_but_never_trained"] = eval_untrained
    print(f"\n  trained but never evaluated : {trained_unseen or 'none'}")
    print(f"  evaluated but never trained : {eval_untrained or 'none'}")

    # -- 2. subject axis ----------------------------------------------------
    def subj(rows):
        return Counter(r["gold_fields"].get("subject")
                       for r in rows if r["gold_op"] in ("observe", "query"))
    print("\n" + "=" * 74)
    print("2. SUBJECT AXIS (observe + query rows)")
    print("=" * 74)
    tr_s, ev_s = subj(train), subj(eval_rows)
    for s in ("user", "agent"):
        print(f"  subject={s:6s} train {tr_s.get(s, 0):6d}   eval {ev_s.get(s, 0):6d}")
    out["subject_train"] = {k: v for k, v in tr_s.items() if k}
    out["subject_eval"] = {k: v for k, v in ev_s.items() if k}

    # -- 3. cell-level ------------------------------------------------------
    tr_cov = coverage.coverage_report(_as_cell_row(r) for r in train)
    ev_cov = coverage.coverage_report(_as_cell_row(r) for r in eval_rows)
    # sparse_cells returns the cells themselves, not (cell, count) pairs
    sparse = {c: tr_cov[c]
              for c in coverage.sparse_cells(tr_cov, threshold=SPARSE_THRESHOLD)}

    unseen_by_eval = [c for c in tr_cov if c not in ev_cov]
    sparse_unseen = [c for c in sparse if c not in ev_cov]
    eval_only = [c for c in ev_cov if c not in tr_cov]

    print("\n" + "=" * 74)
    print("3. CELL-LEVEL")
    print("=" * 74)
    print(f"  train cells occupied            : {len(tr_cov)}")
    print(f"  eval  cells occupied            : {len(ev_cov)}")
    print(f"  train-sparse cells (<{SPARSE_THRESHOLD})        : {len(sparse)}")
    print(f"  train cells NO battery reaches  : {len(unseen_by_eval)}")
    print(f"  ...of which are ALSO sparse     : {len(sparse_unseen)}  <- starved AND invisible")
    print(f"  eval cells absent from train    : {len(eval_only)}")
    print(f"\n  the {len(sparse)} train-sparse cells, and whether any battery sees them:")
    for cell, n in sorted(sparse.items(), key=lambda kv: kv[1]):
        seen = ev_cov.get(cell, 0)
        flag = "INVISIBLE" if seen == 0 else f"eval n={seen}"
        print(f"     train n={n:3d}  {flag:12s}  {'/'.join(cell)}")
    out["cells"] = {
        "train_occupied": len(tr_cov), "eval_occupied": len(ev_cov),
        "sparse": len(sparse), "train_cells_no_battery_reaches": len(unseen_by_eval),
        "sparse_and_invisible": len(sparse_unseen),
        "eval_cells_absent_from_train": len(eval_only),
        "sparse_detail": [{"cell": "/".join(c), "train": n, "eval": ev_cov.get(c, 0)}
                          for c, n in sorted(sparse.items(), key=lambda kv: kv[1])],
    }

    # -- 4. what the rules already cover -----------------------------------
    print("\n" + "=" * 74)
    print("4. RULE COVERAGE (per gold op, over all four batteries)")
    print("=" * 74)
    per_op = defaultdict(lambda: [0, 0, 0])          # [n, exact, abstained]
    for r in eval_rows:
        pred = _predict(r)
        rec = per_op[r["gold_op"]]
        rec[0] += 1
        rec[1] += _fields_match(pred, r["gold_op"], r["gold_fields"])
        rec[2] += pred.get("op") == "abstain"
    print(f"{'op':15s} {'n':>6s} {'rules exact':>12s} {'rules abstain':>14s}")
    for op in OPS:
        if op not in per_op:
            print(f"{op:15s} {0:6d} {'--':>12s} {'--':>14s}   (no eval rows)")
            continue
        n, ok, ab = per_op[op]
        print(f"{op:15s} {n:6d} {ok/n:11.3f} {ab/n:13.3f}")
    out["rule_coverage"] = {op: {"n": v[0], "exact": v[1] / v[0], "abstain": v[2] / v[0]}
                            for op, v in per_op.items()}

    # -- 5. headroom (context, not the criterion) ---------------------------
    in_sparse = sum(1 for r in eval_rows
                    if coverage.cell_for(_as_cell_row(r)) in sparse)
    print("\n" + "=" * 74)
    print("5. HEADROOM (context only — D1's bar is capability, not this)")
    print("=" * 74)
    print(f"  eval rows whose cell is train-sparse: {in_sparse}/{len(eval_rows)}"
          f" = {in_sparse/len(eval_rows):.2%}")
    print("  -> perfecting every train-sparse cell could move the batteries by at most this.")
    out["headroom_eval_rows_in_sparse_cells"] = in_sparse
    out["headroom_share"] = in_sparse / len(eval_rows)

    dest = Path(__file__).resolve().parent / "census.json"
    dest.write_text(json.dumps(out, indent=2, sort_keys=True), encoding="utf-8")
    print(f"\nwrote {dest.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
