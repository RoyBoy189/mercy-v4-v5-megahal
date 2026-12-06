"""Statistics for the v2 hazard measurement.

Everything here obeys two frozen rules:
  * splitting is by SEED (GroupKFold), never by spell;
  * uncertainty is a seed-clustered bootstrap, and every delta between arms is a
    *paired* bootstrap (the same resampled seeds applied to both scores).
"""

from __future__ import annotations

import hashlib
from typing import Dict, List, Sequence, Tuple

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold

RANDOM_STATE = 20260831
N_BOOTSTRAP = 500
CONTROL_NEG_TOL = 0.05

PATH_PREREG = "experiments/belief_hazard_v2/PREREGISTRATION_V2.md"


def prereg_sha256(path: str = PATH_PREREG) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def forest() -> RandomForestClassifier:
    return RandomForestClassifier(n_estimators=300, random_state=RANDOM_STATE,
                                  class_weight="balanced")


def grouped_oof(X: np.ndarray, y: np.ndarray, seeds: np.ndarray,
                n_splits: int = 5) -> np.ndarray:
    """Pooled out-of-fold positive-class scores under a seed-grouped split."""
    gkf = GroupKFold(n_splits=n_splits)
    oof = np.full(len(y), np.nan)
    for tr, te in gkf.split(X, y, groups=seeds):
        m = forest()
        m.fit(X[tr], y[tr])
        oof[te] = m.predict_proba(X[te])[:, 1]
    return oof


def auroc(y, s) -> float:
    if np.unique(y).size < 2 or np.unique(s).size < 2:
        return float("nan")
    return roc_auc_score(y, s)


def auprc(y, s) -> float:
    if np.unique(y).size < 2 or np.unique(s).size < 2:
        return float("nan")
    return average_precision_score(y, s)


def cluster_bootstrap_auroc(y: np.ndarray, score: np.ndarray, seeds: np.ndarray,
                            n_boot: int = N_BOOTSTRAP) -> Tuple[float, float]:
    """Seed-clustered percentile CI for a pooled-AUROC score."""
    rng = np.random.RandomState(RANDOM_STATE)
    uniq = np.unique(seeds)
    vals = []
    for _ in range(n_boot):
        pick = rng.choice(uniq, size=len(uniq), replace=True)
        mask = np.isin(seeds, pick)
        v = auroc(y[mask], score[mask])
        if not np.isnan(v):
            vals.append(v)
    if not vals:
        return float("nan"), float("nan")
    lo, hi = np.percentile(vals, [2.5, 97.5])
    return float(lo), float(hi)


def paired_delta_bootstrap(y: np.ndarray, score_a: np.ndarray, score_b: np.ndarray,
                           seeds: np.ndarray, n_boot: int = N_BOOTSTRAP
                           ) -> Tuple[float, float]:
    """Paired seed-clustered bootstrap for AUROC(a) - AUROC(b)."""
    rng = np.random.RandomState(RANDOM_STATE)
    uniq = np.unique(seeds)
    vals = []
    for _ in range(n_boot):
        pick = rng.choice(uniq, size=len(uniq), replace=True)
        mask = np.isin(seeds, pick)
        a, b = auroc(y[mask], score_a[mask]), auroc(y[mask], score_b[mask])
        if not np.isnan(a) and not np.isnan(b):
            vals.append(a - b)
    if not vals:
        return float("nan"), float("nan")
    lo, hi = np.percentile(vals, [2.5, 97.5])
    return float(lo), float(hi)


def lowf_table(X: np.ndarray, y: np.ndarray, fams: Sequence[str],
               feature_cols: Dict[str, List[int]]) -> Dict[str, Dict[str, float]]:
    """Leave-one-family-out: train on 3 families, test on the held-out one."""
    families = sorted(set(fams))
    fams = np.asarray(fams)
    out: Dict[str, Dict[str, float]] = {}
    for held in families:
        tr, te = fams != held, fams == held
        if np.unique(y[te]).size < 2:
            out[held] = {name: float("nan") for name in feature_cols}
            continue
        row = {}
        for name, cols in feature_cols.items():
            m = forest()
            m.fit(X[tr][:, cols], y[tr])
            row[name] = auroc(y[te], m.predict_proba(X[te][:, cols])[:, 1])
        out[held] = row
    return out
