"""E-T1 boundary-clustering probe (preregistered 2026-09-10).

Question: are state-reorganizing events ("shocks": supersede / resolve /
retract) uniformly distributed over turns in real dialogue traces, or bursty?
Bursty (dispersion >> 1, permutation p < 0.01) means event-boundary structure
exists and an episode mechanism is worth building; uniform kills the branch.

Method: per-log shock indicator over turns; dispersion index D = var/mean of
inter-shock gap counts is ill-defined for tiny counts, so the primary
statistic is the *variance of shocks-per-window* across equal windows per
log (index of dispersion of the counting process), tested by within-log
permutation of the shock indicators (10k shuffles, fixed seed). Logs are grouped
by partner model family; the per-family statistic is the sum of observed
dispersion indices, compared against the sum of the same sum recomputed on the
pooled null. Two shock tiers: primary (revisions: supersede/resolve/retract)
and secondary (primary + challenged: create_needs_check_preserve_active).

Negative control: a synthetic Poisson process at the pooled observed rate
must come out uniform (p > 0.01 fails the instrument, not the data).

Read-only over logs. Stdlib only.

  py -3 experiments/boundaries/analyze.py
"""

import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIALOGUE = ROOT / "experiments" / "dialogue"
REGRET = ROOT / "experiments" / "regret" / "traces_scripted.jsonl"
ROY = ROOT / "roy.traces.jsonl"

PRIMARY_SHOCKS = {"supersede_active", "resolve_needs_check_to_active", "retract"}
CHALLENGED = {"create_needs_check_preserve_active"}
SEED = 20260910
SHUFFLES = 10_000
MIN_EVENTS_PER_FAMILY = 5  # below this, report "too thin" instead of a verdict


def load_turns(path: Path):
    """Yield acts from a log file, skipping non-turn records (summary headers)."""
    acts = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            act = rec.get("act")
            if isinstance(act, str):
                acts.append(act)
    return acts


def family_of(path: Path) -> str:
    name = path.name
    for tag in ("gemma4_31b", "llama3.2_1b", "nemotron"):
        if tag in name:
            return tag
    return "other"


def count_dispersion(indicators, n_windows=4):
    """Index of dispersion: variance/mean of windowed event counts.

    Windows are equal-count bins over the full turn sequence. n_windows is
    reduced when logs are short so each window has >= 2 turns.
    """
    n = len(indicators)
    if n < 4:
        return None
    nw = max(2, min(n_windows, n // 2))
    w = n / nw
    counts = []
    for i in range(nw):
        lo, hi = round(i * w), round((i + 1) * w)
        counts.append(sum(indicators[lo:hi]))
    mean = sum(counts) / len(counts)
    if mean == 0:
        return None
    var = sum((c - mean) ** 2 for c in counts) / len(counts)
    return var / mean


def permutation_p(logs, shock_set, rng):
    """Pooled permutation test over a family: observed sum of dispersions vs
    the distribution from shuffling shock indicators within each log."""
    per_log = []
    for acts in logs:
        ind = [1 if a in shock_set else 0 for a in acts]
        if sum(ind) == 0:
            continue
        per_log.append(ind)
    if sum(sum(i) for i in per_log) < MIN_EVENTS_PER_FAMILY:
        return None  # too thin
    obs = [count_dispersion(ind) for ind in per_log]
    obs_pairs = [(ind, d) for ind, d in zip(per_log, obs) if d is not None]
    if not obs_pairs:
        return None
    obs_sum = sum(d for _, d in obs_pairs)
    exceed = 0
    for _ in range(SHUFFLES):
        s = 0.0
        for ind, _ in obs_pairs:
            sh = ind[:]
            rng.shuffle(sh)
            d = count_dispersion(sh)
            if d is not None:
                s += d
        if s >= obs_sum:
            exceed += 1
    return {
        "observed_dispersion_sum": round(obs_sum, 3),
        "p": (exceed + 1) / (SHUFFLES + 1),
        "n_logs": len(obs_pairs),
        "n_shocks": sum(sum(i) for i, _ in obs_pairs),
    }


def poisson_control_direct(rng, rate, n_turns=20, n_logs=30):
    """Same control without the set-membership hack: indicators direct."""
    per_log = []
    for _ in range(n_logs):
        ind = [1 if rng.random() < rate else 0 for _ in range(n_turns)]
        if sum(ind) > 0:
            per_log.append(ind)
    obs = [(ind, count_dispersion(ind)) for ind in per_log]
    obs = [(i, d) for i, d in obs if d is not None]
    obs_sum = sum(d for _, d in obs)
    exceed = 0
    for _ in range(SHUFFLES):
        s = 0.0
        for ind, _ in obs:
            sh = ind[:]
            rng.shuffle(sh)
            d = count_dispersion(sh)
            if d is not None:
                s += d
        if s >= obs_sum:
            exceed += 1
    return {"observed_dispersion_sum": round(obs_sum, 3),
            "p": (exceed + 1) / (SHUFFLES + 1)}


def main():
    rng = random.Random(SEED)
    logs = {}  # path -> acts
    for f in sorted(DIALOGUE.glob("*.jsonl")):
        logs[f] = load_turns(f)
    for f in (REGRET, ROY):
        if f.exists():
            logs[f] = load_turns(f)

    families = {}
    for path, acts in logs.items():
        fam = family_of(path)
        families.setdefault(fam, []).append(acts)

    report = {"seed": SEED, "shuffles": SHUFFLES, "n_logs_total": len(logs),
              "families": {}, "tier2_families": {}}
    for fam, fam_logs in sorted(families.items()):
        report["families"][fam] = permutation_p(fam_logs, PRIMARY_SHOCKS, rng)
        report["tier2_families"][fam] = permutation_p(
            fam_logs, PRIMARY_SHOCKS | CHALLENGED, rng)

    # negative control at the pooled observed primary rate
    total_turns = sum(len(a) for a in logs.values())
    total_shocks = sum(sum(1 for act in a if act in PRIMARY_SHOCKS)
                       for a in logs.values())
    rate = total_shocks / total_turns if total_turns else 0.0
    report["pooled_rate"] = round(rate, 4)
    report["negative_control_poisson"] = poisson_control_direct(rng, rate)

    out = Path(__file__).with_name("results.json")
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))

    # frozen decision rule
    print("\n== decision rule (frozen 2026-09-10) ==")
    strata = report["families"]
    tested = {k: v for k, v in strata.items() if v is not None}
    thin = [k for k, v in strata.items() if v is None]
    if report["negative_control_poisson"]["p"] < 0.01:
        print("INSTRUMENT INVALID: Poisson control reads clustered. No verdict.")
        sys.exit(2)
    for k in thin:
        print(f"  stratum '{k}': TOO THIN (< {MIN_EVENTS_PER_FAMILY} shocks)")
    clust = [k for k, v in tested.items() if v["p"] < 0.01]
    if len(clust) > len(tested) / 2 and tested:
        print(f"VERDICT: CLUSTERED ({len(clust)}/{len(tested)} strata p<0.01)")
    elif not tested:
        print("VERDICT: DATA TOO THIN — no stratum testable")
    else:
        print(f"VERDICT: UNIFORM ({len(clust)}/{len(tested)} strata p<0.01)")


if __name__ == "__main__":
    main()
