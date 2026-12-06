"""Run the controlled contradiction benchmark: all arms, all families, one number.

    py -3 -m experiments.contradiction.run --seed 20260730 --n-per-family 40 \
        --out experiments/contradiction/results.json

Gates, families, arms, and the decision rule are frozen in
`docs/CONTRADICTION_PREREGISTRATION.md`. The validity gates (§7) print first:
if any fails, every other number is void. Deterministic — same seed and n,
byte-identical scenarios and results; no network, no LLM.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from experiments.benchmark.util import exact_match, token_f1  # noqa: E402
from experiments.causal.ablations import (  # noqa: E402
    no_constitution, no_derived_support, no_provenance_trust, none,
)

from arms import LWWArm, V4Arm  # noqa: E402
from scenarios import CONTRADICTION_FAMILIES, FAMILIES, generate  # noqa: E402

#: (name, factory, ablation context manager) — order frozen, v4 and lww first.
ARM_SPECS = [
    ("v4", lambda: V4Arm(), none),
    ("lww", lambda: LWWArm(), none),
    ("v4-no-derived-support", lambda: V4Arm(), no_derived_support),
    ("v4-no-provenance", lambda: V4Arm(), no_provenance_trust),
    ("v4-no-frequency", lambda: V4Arm(force_frequency=1.0), none),
    ("v4-no-constitution", lambda: V4Arm(), no_constitution),
]

#: §7 validity gates
GATE_LWW_CLEAN = 0.95
GATE_V4_CLEAN_CORRECTION = 0.95
GATE_DERIVATION_DROP = 0.40
GATE_PROVENANCE_CLEAN_MOVE = 0.02

#: §8 decision rule
CLAIM_V4_CONTRA_MIN = 0.90
CLAIM_DELTA_MIN = 0.25
RATIONALISATION_DELTA = 0.10


def _em(pred: Optional[str], gold: Optional[str]) -> bool:
    if pred is None and gold is None:
        return True
    if pred is None or gold is None:
        return False
    return exact_match(pred, gold)


def _f1(pred: Optional[str], gold: Optional[str]) -> float:
    if pred is None and gold is None:
        return 1.0
    if pred is None or gold is None:
        return 0.0
    return token_f1(pred, gold)


def _blank_bucket() -> Dict:
    return {"n": 0, "em": 0, "f1": 0.0, "abstain": 0}


def _record(bucket: Dict, pred: Optional[str], gold: Optional[str]) -> None:
    bucket["n"] += 1
    bucket["em"] += int(_em(pred, gold))
    bucket["f1"] += _f1(pred, gold)
    if pred is None and gold is not None:
        bucket["abstain"] += 1


def _rates(bucket: Dict) -> Dict:
    n = bucket["n"]
    if n == 0:
        return {"n": 0, "em": None, "f1": None, "abstain": None}
    return {"n": n, "em": round(bucket["em"] / n, 4),
            "f1": round(bucket["f1"] / n, 4),
            "abstain": round(bucket["abstain"] / n, 4)}


def run_all(scenarios: List[Dict]) -> Dict:
    arms_out: Dict[str, Dict] = {}
    for arm_name, factory, cm in ARM_SPECS:
        by_family = {f: _blank_bucket() for f in FAMILIES}
        by_sub: Dict[str, Dict] = {}
        overall = _blank_bucket()
        rows: List[Dict] = []
        with cm():
            for sc in scenarios:
                arm = factory()
                arm.run(sc["ops"])
                q = sc["question"]
                pred = arm.answer(q["key"], q["subject"])
                gold = q["gold"]
                _record(by_family[sc["family"]], pred, gold)
                if sc["sub"] is not None:
                    by_sub.setdefault((sc["family"], sc["sub"]),
                                      _blank_bucket())
                    _record(by_sub[(sc["family"], sc["sub"])], pred, gold)
                _record(overall, pred, gold)
                rows.append({"id": sc["id"], "pred": pred, "gold": gold,
                             "em": _em(pred, gold)})
        arms_out[arm_name] = {
            "overall": overall,
            "by_family": by_family,
            "by_sub": {f"{fam}/{sub}": b for (fam, sub), b in by_sub.items()},
            "rows": rows,
        }
    # per-scenario audit rows, one per scenario, every arm's prediction
    audit = []
    for i, sc in enumerate(scenarios):
        audit.append({"id": sc["id"], "family": sc["family"], "sub": sc["sub"],
                      "gold": sc["question"]["gold"],
                      **{name: arms_out[name]["rows"][i]["pred"]
                         for name, _, _ in ARM_SPECS}})
    return {"arms": arms_out, "audit": audit}


def _contra_em(arms_out: Dict, arm: str) -> float:
    n = em = 0
    for fam in CONTRADICTION_FAMILIES:
        b = arms_out[arm]["by_family"][fam]
        n += b["n"]
        em += b["em"]
    return em / n if n else 0.0


def evaluate_gates(arms_out: Dict) -> List[Dict]:
    lww = arms_out["lww"]
    v4 = arms_out["v4"]
    gates = []
    for sub in ("clean/correction", "clean/equal"):
        r = _rates(lww["by_sub"][sub])["em"]
        gates.append({"gate": f"lww >= {GATE_LWW_CLEAN} on {sub}",
                      "value": r, "pass": r is not None and r >= GATE_LWW_CLEAN})
    r = _rates(v4["by_sub"]["clean/correction"])["em"]
    gates.append({"gate": f"v4 >= {GATE_V4_CLEAN_CORRECTION} on clean/correction",
                  "value": r,
                  "pass": r is not None and r >= GATE_V4_CLEAN_CORRECTION})
    v4_der = _rates(v4["by_family"]["derivation"])["em"]
    abl_der = _rates(arms_out["v4-no-derived-support"]
                     ["by_family"]["derivation"])["em"]
    drop = (v4_der or 0.0) - (abl_der or 0.0)
    gates.append({"gate": f"no-derived-support drops derivation >= "
                          f"{GATE_DERIVATION_DROP}",
                  "value": round(drop, 4), "pass": drop >= GATE_DERIVATION_DROP})
    v4_clean = _rates(v4["by_family"]["clean"])["em"]
    np_clean = _rates(arms_out["v4-no-provenance"]["by_family"]["clean"])["em"]
    move = abs((v4_clean or 0.0) - (np_clean or 0.0))
    gates.append({"gate": f"no-provenance moves clean <= "
                          f"{GATE_PROVENANCE_CLEAN_MOVE}",
                  "value": round(move, 4),
                  "pass": move <= GATE_PROVENANCE_CLEAN_MOVE})
    return gates


def verdict(arms_out: Dict) -> Dict:
    v4_contra = _contra_em(arms_out, "v4")
    lww_contra = _contra_em(arms_out, "lww")
    delta = v4_contra - lww_contra
    if delta < RATIONALISATION_DELTA:
        call = "NOT SUPPORTED"
        reading = ("delta < +0.10 on a workload built to exercise the "
                   "mechanism — the 'workload artifact' reading of the "
                   "LongMemEval null was a rationalisation (prereg §8)")
    elif v4_contra >= CLAIM_V4_CONTRA_MIN and delta >= CLAIM_DELTA_MIN:
        call = "SUPPORTED"
        reading = ("the mechanism earns its keep where it is exercised; the "
                   "LongMemEval null reads as a workload artifact (prereg §8)")
    else:
        call = "MIXED"
        reading = ("between the prereg's thresholds — the verdict rides on "
                   "which families moved (prereg §8)")
    return {"v4_contradiction_em": round(v4_contra, 4),
            "lww_contradiction_em": round(lww_contra, 4),
            "delta": round(delta, 4), "call": call, "reading": reading}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=20260730)
    ap.add_argument("--n-per-family", type=int, default=40)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    scenarios = generate(seed=args.seed, n_per_family=args.n_per_family)
    arms_out_full = run_all(scenarios)
    arms_out = arms_out_full["arms"]
    gates = evaluate_gates(arms_out)
    gates_ok = all(g["pass"] for g in gates)
    v = verdict(arms_out)

    print("=" * 78)
    print("CONTROLLED CONTRADICTION BENCHMARK (docs/CONTRADICTION_PREREGISTRATION.md)")
    print(f"seed={args.seed} n_per_family={args.n_per_family} "
          f"scenarios={len(scenarios)} arms={len(ARM_SPECS)}")
    print("=" * 78)
    print("VALIDITY GATES (the instrument is void if any fails)")
    for g in gates:
        print(f"  [{'PASS' if g['pass'] else 'FAIL'}] {g['gate']}: {g['value']}")
    print(f"  => instrument {'VALID' if gates_ok else 'VOID — do not read further'}")
    print()
    print(f"verdict: {v['call']}  (v4 contra EM {v['v4_contradiction_em']}, "
          f"lww {v['lww_contradiction_em']}, delta {v['delta']:+.4f})")
    print(f"  {v['reading']}")
    print()
    print(f"{'family':<20} {'v4':>7} {'lww':>7} {'delta':>7} | "
          f"{'noDeriv':>8} {'noProv':>8} {'noFreq':>8} {'noConst':>8}")
    print("-" * 92)
    for fam in FAMILIES:
        cells = []
        for name in ("v4", "lww", "v4-no-derived-support", "v4-no-provenance",
                     "v4-no-frequency", "v4-no-constitution"):
            cells.append(_rates(arms_out[name]["by_family"][fam])["em"])
        print(f"{fam:<20} {cells[0]:>7} {cells[1]:>7} "
              f"{round((cells[0] or 0) - (cells[1] or 0), 4):>7} | "
              f"{cells[2]:>8} {cells[3]:>8} {cells[4]:>8} {cells[5]:>8}")
    print()
    for arm_name, _, _ in ARM_SPECS:
        subs = arms_out[arm_name]["by_sub"]
        if subs:
            parts = [f"{k}={_rates(b)['em']}" for k, b in sorted(subs.items())]
            print(f"  {arm_name:<26} sub-cases: " + ", ".join(parts))

    result = {
        "seed": args.seed, "n_per_family": args.n_per_family,
        "n_scenarios": len(scenarios),
        "gates": gates, "gates_ok": gates_ok, "verdict": v,
        "families": {fam: {name: _rates(arms_out[name]["by_family"][fam])
                           for name, _, _ in ARM_SPECS}
                     for fam in FAMILIES},
        "sub_cases": {name: {k: _rates(b)
                             for k, b in arms_out[name]["by_sub"].items()}
                      for name, _, _ in ARM_SPECS},
        "overall": {name: _rates(arms_out[name]["overall"])
                    for name, _, _ in ARM_SPECS},
        "audit": arms_out_full["audit"],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    print(f"\nwrote {args.out}")
    return 0 if gates_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
