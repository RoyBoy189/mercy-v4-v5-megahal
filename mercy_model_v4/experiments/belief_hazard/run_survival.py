"""Run the belief-hazard measurement (PREREGISTRATION.md).

Builds the survival panel, then for each outcome target reports five arms on a fixed
held-out split:

  1. negative control  — permuted expectation      (must be ~0.50 AUROC)
  2. positive control  — oracle label              (must be ~1.00 AUROC)
  3. null arm          — expectation only          (the store-native signal)
  4. proposed arm      — RandomForest on all features
  5. importance        — drop-column for features beyond evidence

Two targets are produced by ``panel.simulate_world``:
  * ``event``      — reversed within K slot-observations (short horizon)
  * ``event_any``  — reversed at any point before the horizon (right-censored; the
    truest form of "will this belief ever be wrong").

Frozen constants are imported from panel.py; edit only there (and the prereg).
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split

from .panel import build_panel, K_DEFAULT, N_SLOTS_DEFAULT, T_DEFAULT

N_SEEDS = 240
RANDOM_STATE = 20260831

FEATURES = [
    "expectation", "confidence", "frequency", "evidence", "confirmations",
    "secondhand", "is_core", "challengers", "pressure", "prior_activations",
]
NON_EVIDENCE = ["secondhand", "is_core", "challengers", "pressure", "prior_activations"]


def _scores(y_true, score):
    if np.unique(y_true).size < 2 or np.unique(score).size < 2:
        return float("nan"), float("nan")
    return roc_auc_score(y_true, score), average_precision_score(y_true, score)


def _arms(rows, labels):
    X = np.array([[rows[f][i] for f in FEATURES] for i in range(len(labels))], dtype=float)
    y = np.array(labels, dtype=int)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.35,
                                          random_state=RANDOM_STATE, stratify=y)
    feature_index = {f: i for i, f in enumerate(FEATURES)}
    truth = yte.astype(float)
    prng = np.random.RandomState(RANDOM_STATE)

    neg = _scores(truth, prng.permutation(Xte[:, feature_index["expectation"]]))[0]
    pos = _scores(truth, truth)[0]
    null = _scores(yte, Xte[:, feature_index["expectation"]])
    nc = Xte[:, feature_index["is_core"]] < 0.5
    null_nc = _scores(yte[nc], Xte[nc, feature_index["expectation"]])[0] if nc.sum() > 20 else float("nan")

    model = RandomForestClassifier(n_estimators=400, random_state=RANDOM_STATE,
                                   class_weight="balanced")
    model.fit(Xtr, ytr)
    prop = model.predict_proba(Xte)[:, 1]
    prop_auc, prop_auprc = _scores(yte, prop)

    imps = {}
    for f in NON_EVIDENCE:
        keep = [i for i, fi in enumerate(FEATURES) if fi != f]
        m = RandomForestClassifier(n_estimators=400, random_state=RANDOM_STATE,
                                   class_weight="balanced")
        m.fit(Xtr[:, keep], ytr)
        sc = m.predict_proba(Xte[:, keep])[:, 1]
        imps[f] = _scores(yte, sc)[0]

    return {"neg": neg, "pos": pos, "null": null, "null_nc": null_nc,
            "prop_auc": prop_auc, "prop_auprc": prop_auprc, "imps": imps,
            "n": len(labels), "n_events": int(y.sum())}


def main():
    seeds0 = list(range(N_SEEDS))
    spells, summary = build_panel(seeds0, N_SLOTS_DEFAULT, T_DEFAULT, K_DEFAULT)

    print("== panel summary (per family) ==")
    for fam, d in summary.items():
        print(f"  {fam:12s} events(K)={d.get('events', 0):5d} survivors={d.get('survivors', 0):5d} "
              f"dropped={d.get('dropped', 0)}")

    results = {}
    for target in ("event", "event_any"):
        rows = defaultdict(list)
        labels = []
        for s in spells:
            lab = getattr(s, target)
            if lab is not None:
                for f in FEATURES:
                    rows[f].append(s.features[f])
                labels.append(lab)
        results[target] = _arms(rows, labels)

    for target, r in results.items():
        name = "reversed within K (short horizon)" if target == "event" else "reversed ever (right-censored)"
        print(f"\n===== TARGET: {name} =====  (n={r['n']}, events={r['n_events']})")
        print(f"  1 negative control (perm exp): AUROC={r['neg']:6.3f}  (ref ~0.50)")
        print(f"  2 positive control (oracle):   AUROC={r['pos']:6.3f}  (ref ~1.00)")
        print(f"  3 null (expectation):          AUROC={r['null'][0]:6.3f} AUPRC={r['null'][1]:6.3f}")
        print(f"  3b null (non-core spells only):AUROC={r['null_nc']:6.3f}")
        print(f"  4 proposed (all features):     AUROC={r['prop_auc']:6.3f} AUPRC={r['prop_auprc']:6.3f}")
        print("  drop-column (features beyond evidence), test AUROC loss:")
        for f, auc in r["imps"].items():
            print(f"      drop {f:18s} AUROC={auc:6.3f} delta={auc - r['prop_auc']:+.3f}")

    print("\n===== VERDICTS vs prereg bar (bar: gap >= +0.05, controls hold) =====")
    for target in ("event", "event_any"):
        r = results[target]
        neg_ok = abs(r["neg"] - 0.5) < 0.05
        pos_ok = r["pos"] >= 0.98
        gap = r["prop_auc"] - r["null"][0]
        name = "event (K)" if target == "event" else "event_any (ever)"
        max_contrib = max((r["prop_auc"] - auc) for auc in r["imps"].values())
        print(f"  [{name}] neg_ok={neg_ok} pos_ok={pos_ok} gap={gap:+.3f} "
              f"max_feature_contrib={max_contrib:+.3f} -> "
              f"{'SUPPORTED' if (gap >= 0.05 and pos_ok) else 'NOT SUPPORTED'}")


if __name__ == "__main__":
    main()