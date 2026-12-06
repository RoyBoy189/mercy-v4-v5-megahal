"""Run the v2 belief-hazard measurement (PREREGISTRATION_V2.md).

Controls first. If either control fails, every number here is void — the harness says so
and prints no verdict. All verdict clauses from the prereg are computed in code; nothing
is "checked by eye".

  PYTHONPATH=src py -3 -m experiments.belief_hazard_v2.run_experiment
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from .evaluate import (CONTROL_NEG_TOL, PATH_PREREG, RANDOM_STATE, auprc, auroc,
                       cluster_bootstrap_auroc, grouped_oof, lowf_table,
                       paired_delta_bootstrap, prereg_sha256)
from .panel import (EVIDENCE_FEATURES, FEATURES, K, STRUCTURAL_FEATURES, T, build_panel,
                    panel_summary)

HERE = Path(__file__).resolve().parent


def _risk_null(X: np.ndarray, idx: int) -> np.ndarray:
    return 1.0 - X[:, idx]


def _oofs(X, y, seed_idx, fams):
    """All model arms, pooled out-of-fold under seed-grouped 5-fold CV."""
    cols = {f: i for i, f in enumerate(FEATURES)}
    ev_cols = [cols[f] for f in EVIDENCE_FEATURES]
    st_cols = [cols[f] for f in STRUCTURAL_FEATURES]
    arms = {
        "evidence_only": grouped_oof(X[:, ev_cols], y, seed_idx),
        "full": grouped_oof(X, y, seed_idx),
        "structural_only": grouped_oof(X[:, st_cols], y, seed_idx),
    }
    for f in STRUCTURAL_FEATURES:
        arms[f"evidence_plus_{f}"] = grouped_oof(X[:, ev_cols + [cols[f]]], y, seed_idx)
    return arms, cols, ev_cols, st_cols


def _measure_target(name: str, spells, primary: bool) -> dict:
    label_attr = "event_any" if name == "T2_reversed_ever" else "event_k"
    use = [s for s in spells if getattr(s, label_attr) is not None]
    y = np.array([getattr(s, label_attr) for s in use], dtype=int)
    seeds = np.array([s.seed for s in use])
    fams = np.array([s.family for s in use])
    X = np.array([[s.features[f] for f in FEATURES] for s in use], dtype=float)

    rng = np.random.RandomState(RANDOM_STATE)
    cols = {f: i for i, f in enumerate(FEATURES)}
    null_score = _risk_null(X, cols["expectation"])

    neg = float(auroc(y, rng.permutation(null_score)))
    pos = float(auroc(y, y.astype(float)))
    controls_ok = abs(neg - 0.5) <= CONTROL_NEG_TOL and pos >= 0.99

    out = {
        "target": name, "primary": primary, "n": len(y), "events": int(y.sum()),
        "event_rate": float(y.mean()),
        "controls": {"negative_permuted_null": neg, "positive_oracle": pos,
                     "neg_tolerance": CONTROL_NEG_TOL, "controls_ok": controls_ok},
    }

    if not controls_ok:
        out["verdict"] = ("VOID — controls failed; no other number in this target "
                          "is interpretable")
        return out

    arms, cols, ev_cols, st_cols = _oofs(X, y, seeds, fams)

    arm_auc = {"null_oriented": auroc(y, null_score),
               "null_auprc": auprc(y, null_score)}
    arm_ci = {"null_oriented": cluster_bootstrap_auroc(y, null_score, seeds)}
    for an, sc in arms.items():
        arm_auc[an] = auroc(y, sc)
        arm_auc[an + "_auprc"] = auprc(y, sc)
        arm_ci[an] = cluster_bootstrap_auroc(y, sc, seeds)

    delta_full_null = arm_auc["full"] - arm_auc["null_oriented"]
    ci_full_null = paired_delta_bootstrap(y, arms["full"], null_score, seeds)
    delta_full_ev = arm_auc["full"] - arm_auc["evidence_only"]
    ci_full_ev = paired_delta_bootstrap(y, arms["full"], arms["evidence_only"], seeds)

    forward = {}
    for f in STRUCTURAL_FEATURES:
        an = f"evidence_plus_{f}"
        d = arm_auc[an] - arm_auc["evidence_only"]
        forward[f] = {"gain": float(d),
                      "ci": paired_delta_bootstrap(y, arms[an], arms["evidence_only"], seeds)}

    lowf = lowf_table(X, y, fams,
                      {"evidence_only": ev_cols, "full": list(range(X.shape[1]))})

    c1 = (delta_full_null >= 0.050) and ci_full_null[0] > 0
    c2_block = (delta_full_ev >= 0.010) and ci_full_ev[0] > 0
    c2_indiv = any(g["gain"] >= 0.005 and g["ci"][0] > 0 for g in forward.values())
    verdict = "SUPPORTED" if (c1 and c2_block and c2_indiv) else "NOT SUPPORTED"

    out.update({
        "arms_auroc": {k: float(v) for k, v in arm_auc.items()},
        "arms_ci95": {k: list(v) for k, v in arm_ci.items()},
        "delta_full_minus_null": {"point": float(delta_full_null), "ci": list(ci_full_null),
                                  "clause_b_C1": bool(c1)},
        "delta_full_minus_evidence": {"point": float(delta_full_ev), "ci": list(ci_full_ev),
                                      "clause_c2_block": bool(c2_block)},
        "forward_gains_over_evidence": forward,
        "clause_c2_individual": bool(c2_indiv),
        "lowf_auroc": lowf,
        "verdict": verdict,
    })
    return out


def main() -> int:
    results = {"schema": "belief_hazard_v2.results.1",
               "n_seeds_per_family": 240, "n_slots": 4, "t": T, "k": K,
               "random_state": RANDOM_STATE,
               "prereg_sha256": prereg_sha256()}

    spells = build_panel()
    results["panel_summary"] = panel_summary(spells)

    print("== prereg ==")
    print(f"  sha256: {results['prereg_sha256'][:16]}…")
    print("== panel summary ==")
    for fam, d in results["panel_summary"].items():
        print(f"  {fam:12s} spells={d['spells']} | T1 events={d['k_events']} surv="
              f"{d['k_survivors']} cens={d['k_censored']} | T2 events={d['any_events']} "
              f"surv={d['any_survivors']} cens={d['any_censored']}")

    results["targets"] = {}
    for name, primary in (("T2_reversed_ever", True), ("T1_within_K", False)):
        print(f"\n== target: {name} ({'PRIMARY' if primary else 'secondary'}) ==")
        r = _measure_target(name, spells, primary)
        results["targets"][name] = r
        print(f"  n={r['n']} events={r['events']} rate={r['event_rate']:.3f}")
        print(f"  controls: neg={r['controls']['negative_permuted_null']:.3f} "
              f"pos={r['controls']['positive_oracle']:.3f}")
        if "verdict" in r and "arms_auroc" in r:
            for k_, v in r["arms_auroc"].items():
                if k_.endswith("_auprc"):
                    continue
                ci = r["arms_ci95"].get(k_)
                ci_s = f" [{ci[0]:.3f},{ci[1]:.3f}]" if ci is not None else ""
                print(f"    {k_:20s} AUROC={v:.3f}{ci_s}")
            print(f"  delta full-null: {r['delta_full_minus_null']['point']:+.3f} "
                  f"[{r['delta_full_minus_null']['ci'][0]:+.3f},"
                  f"{r['delta_full_minus_null']['ci'][1]:+.3f}]  C1={r['delta_full_minus_null']['clause_b_C1']}")
            print(f"  delta full-evid: {r['delta_full_minus_evidence']['point']:+.3f} "
                  f"[{r['delta_full_minus_evidence']['ci'][0]:+.3f},"
                  f"{r['delta_full_minus_evidence']['ci'][1]:+.3f}]  "
                  f"C2block={r['delta_full_minus_evidence']['clause_c2_block']}")
            for f, g in r["forward_gains_over_evidence"].items():
                print(f"    +{f:20s} gain={g['gain']:+.4f} "
                      f"[{g['ci'][0]:+.4f},{g['ci'][1]:+.4f}]")
            print("  LOWF (evidence-only -> full):")
            for fam, row in r["lowf_auroc"].items():
                print(f"    held {fam:12s} evid={row['evidence_only']:.3f} "
                      f"full={row['full']:.3f}")
        print(f"  VERDICT: {r['verdict']}")

    out = HERE / "results_v2.json"
    out.write_text(json.dumps(results, indent=2))
    print(f"\nresults written: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
