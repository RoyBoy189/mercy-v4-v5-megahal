"""Deterministic conformal association responder — offline evaluation v1.

Frozen preregistration: docs/CONFORMAL_ASSOCIATION_PREREG_V1.md (28 checks,
A1..G4). Zero cloud calls, zero model calls, zero Mercy writes, zero
frozen-file edits. All artifacts land under the gitignored out/ tree.

Usage (from mercy_model_v4):
  python -m experiments.stable_identity.run_conformal_eval [out_dir]
"""
from __future__ import annotations

import hashlib
import json
import random
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent           # experiments/stable_identity
MERCY = HERE.parents[1]                # mercy_model_v4
WORK = HERE.parents[2]                 # workspace root
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(WORK))          # for mess_compiler.epistemic

from experiments.stable_identity import conformal_responder as cr  # noqa: E402
from experiments.stable_identity import corpus as corpus_mod  # noqa: E402
from experiments.stable_identity import metrics as si_metrics  # noqa: E402
from experiments.stable_identity import retrieval as retrieval_mod  # noqa: E402
from experiments.stable_identity.schema import ArmOutcome  # noqa: E402
from mess_compiler.epistemic import fit_calibration, p_lower  # noqa: E402

SPLIT_SEED = 20260903
CORPUS_V2_SEED = 20260904
RUN_SEED = 20260905
STUDY = "conformal-association-v1"
TAUS = {"merge_10_1": cr.TAU_MERGE, "routing_2_1": cr.TAU_ROUTING}

FROZEN_STUDY_FILES = [
    "experiments/stable_identity/association.py",
    "experiments/stable_identity/corpus.py",
    "experiments/stable_identity/gates.py",
    "experiments/stable_identity/metrics.py",
    "experiments/stable_identity/retrieval.py",
    "experiments/stable_identity/replay.py",
    "experiments/stable_identity/run.py",
    "experiments/stable_identity/schema.py",
]
EXPECTED_NEW = {
    "docs/CONFORMAL_ASSOCIATION_PREREG_V1.md",
    "docs/RESEARCH_CONFORMAL_RESPONDERS_NOTE_20260905.md",
    "experiments/stable_identity/conformal_responder.py",
    "experiments/stable_identity/run_conformal_eval.py",
}

FAILURES: list[str] = []
CHECKS = 0


def check(name, ok, detail=""):
    global CHECKS
    CHECKS += 1
    if not ok:
        FAILURES.append(f"{name}: {detail}")


def git_porcelain_snapshot():
    out = subprocess.run(["git", "-C", str(MERCY), "status", "--porcelain"],
                         capture_output=True, text=True)
    return sorted(ln for ln in out.stdout.splitlines() if ln.strip())


def git_diff_names(paths):
    out = subprocess.run(["git", "-C", str(MERCY), "diff", "--name-only", "--"] + paths,
                         capture_output=True, text=True)
    return sorted(x for x in out.stdout.splitlines() if x.strip())


def auroc(rows):
    pos = [r["raw"] for r in rows if r["is_gold"] == 1]
    neg = [r["raw"] for r in rows if r["is_gold"] == 0]
    if not pos or not neg:
        return None
    wins = ties = 0.0
    for p in pos:
        for n in neg:
            wins += float(p > n)
            ties += float(p == n)
    return (wins + 0.5 * ties) / (len(pos) * len(neg))


def slot_pair_rows(cases, split):
    rows = []
    for c in cases:
        for m in c.mentions:
            for slot, raw, feats in cr.score_mention(m, c.catalog):
                y = int(slot.slot_id == m.gold_slot_id) \
                    if m.expected_action == "known" else 0
                rows.append({
                    "case_id": c.case_id, "mention_id": m.mention_id,
                    "slot_id": slot.slot_id, "raw": raw, "features": list(feats),
                    "is_gold": y, "split": split,
                    "catalog_size": c.catalog_size, "schema_style": c.schema_style,
                    "expected_action": m.expected_action,
                })
    return rows


def process(cases, fit, qhat, tau, run_seed):
    per_case = {}
    for c in cases:
        recs = []
        for m in c.mentions:
            scored = cr.score_mention(m, c.catalog)
            rec = cr.respond(m, scored, {s.slot_id for s in c.catalog},
                             lambda s: p_lower(fit, s), qhat, tau, run_seed,
                             c.case_id)
            rec["case_id"] = c.case_id
            rec["catalog_size"] = c.catalog_size
            rec["category"] = c.category
            rec["expected_action"] = m.expected_action
            rec["is_correct"] = (rec["action_kind"] == m.expected_action and
                                 (rec["action_kind"] != "known"
                                  or rec["action_slot_id"] == m.gold_slot_id))
            recs.append(rec)
        per_case[c.case_id] = recs
    cr.apply_case_collisions(per_case)
    return per_case


def metrics_for(per_case, cases, arm_name):
    outcomes = {}
    for case_id, recs in per_case.items():
        blob = json.dumps([r["action_kind"] for r in recs]).encode()
        outcomes[case_id] = ArmOutcome(
            case_id=case_id, arm=arm_name,
            actions=tuple(cr.to_action(r) for r in recs),
            requested_model="deterministic", observed_model="deterministic",
            completion_reason="n/a", prompt_tokens=0, latency_ms=0,
            raw_response_sha256=hashlib.sha256(blob).hexdigest())
    return si_metrics.arm_metrics(tuple(cases), outcomes)


def run_evaluation(cases, fit, qhat, run_seed, instrument_cases=None):
    """The deterministic evaluation of the frozen fit/qhat over `cases`.
    Returns a fully JSON-serialisable report dict. `instrument_cases` is the
    corpus slice used for the recall@8 instrumentation rows (the FULL corpus,
    not the eval slice)."""
    records_by_tau = {}
    metrics_by_tau = {}
    for name, tau in TAUS.items():
        per_case = process(cases, fit, qhat, tau, run_seed)
        records_by_tau[name] = per_case
        metrics_by_tau[name] = metrics_for(per_case, cases, name)

    mention_map = {m.mention_id: (c, m) for c in cases for m in c.mentions}
    merge_recs = [r for recs in records_by_tau["merge_10_1"].values() for r in recs]
    known_recs = [r for r in merge_recs
                  if mention_map[r["mention_id"]][1].expected_action == "known"]
    covered = sum(
        mention_map[r["mention_id"]][1].gold_slot_id in set(r["conformal_set_ids"])
        for r in known_recs)
    set_sizes = sorted(len(r["conformal_set_ids"]) for r in merge_recs)
    n_sets = len(set_sizes)
    claims = [r for r in merge_recs if r["rung"] == "claim"]
    claim_errors = sum(1 for r in claims if not r["is_correct"])

    recall_by_size = {}
    instrument = instrument_cases if instrument_cases is not None else cases
    for size in (8, 64):
        subset = tuple(c for c in instrument if c.catalog_size == size)
        shortlists = {}
        for c in subset:
            for m in c.mentions:
                shortlists.setdefault(c.case_id, {})[m.mention_id] = \
                    retrieval_mod.retrieve_candidates(m.masked_context, c.catalog)
        recall_by_size[str(size)] = retrieval_mod.retrieval_recall_at_8(
            subset, shortlists)

    evl_pairs = slot_pair_rows(cases, "eval")
    return {
        "metrics_by_tau": metrics_by_tau,
        "records_by_tau": records_by_tau,
        "evl_pairs": evl_pairs,
        "coverage": {"covered": covered, "n": len(known_recs)},
        "set_stats": {"mean": sum(set_sizes) / max(1, n_sets),
                      "median": set_sizes[n_sets // 2] if n_sets else 0,
                      "max": set_sizes[-1] if n_sets else 0},
        "claims": {"count": len(claims), "errors": claim_errors},
        "rung_counts": {name: _rung_counts(records_by_tau[name])
                        for name in records_by_tau},
        "auroc_eval_known": auroc([r for r in evl_pairs
                                   if r["expected_action"] == "known"]),
        "recall_full_by_size": recall_by_size,
    }


def _rung_counts(per_case):
    out = {}
    for recs in per_case.values():
        for r in recs:
            out[r["rung"]] = out.get(r["rung"], 0) + 1
    return out


def _compact(rep):
    return json.dumps(
        {k: rep[k] for k in ("metrics_by_tau", "coverage", "set_stats",
                             "claims", "rung_counts", "auroc_eval_known",
                             "recall_full_by_size")},
        sort_keys=True, default=str).encode()


def _admissions(rep):
    out = {}
    for tau_map in rep["records_by_tau"].values():
        for recs in tau_map.values():
            for r in recs:
                out[r["mention_id"]] = (r["action_kind"], r["action_slot_id"],
                                        tuple(r["accepted_ids"]),
                                        tuple(r["conformal_set_ids"]))
    return out


def _write_jsonl(path, rows):
    with Path(path).open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True, default=str) + "\n")


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "out" / STUDY
    out_dir.mkdir(parents=True, exist_ok=True)
    frozen_pre = git_diff_names(FROZEN_STUDY_FILES)
    porcelain_pre = git_porcelain_snapshot()

    corpus_dir = HERE / "corpus"
    manifest_v1_pre = corpus_mod.verify_frozen_corpus(corpus_dir)
    cases = tuple(corpus_mod.load_corpus(corpus_dir / "cases.jsonl"))
    by_id = {c.case_id: c for c in cases}

    # ---------------- frozen split ----------------
    def skey(cid):
        return hashlib.sha256(f"{SPLIT_SEED}|{cid}".encode()).hexdigest()

    cells = {}
    for c in cases:
        cells.setdefault((c.category, c.catalog_size), []).append(c.case_id)
    cal_ids, evl_ids = [], []
    for _cell, ids in cells.items():
        for i, cid in enumerate(sorted(ids, key=skey)):
            (cal_ids if i % 2 == 0 else evl_ids).append(cid)
    cal_cases = tuple(by_id[i] for i in cal_ids)
    evl_cases = tuple(by_id[i] for i in evl_ids)

    cal_pairs = slot_pair_rows(cal_cases, "calibration")
    fit1 = fit_calibration([(r["raw"], r["is_gold"]) for r in cal_pairs],
                           seed="conformal-calibration-split@1")
    gold_nc = [1.0 - p_lower(fit1, r["raw"]) for r in cal_pairs if r["is_gold"] == 1]
    qinfo = cr.conformal_qhat(gold_nc)
    qhat = qinfo["qhat"]

    rep = run_evaluation(evl_cases, fit1, qhat, RUN_SEED, instrument_cases=cases)
    rep_repeat = run_evaluation(evl_cases, fit1, qhat, RUN_SEED, instrument_cases=cases)
    rep_seedshift = run_evaluation(evl_cases, fit1, qhat, RUN_SEED + 1,
                                   instrument_cases=cases)
    shuffled = list(evl_cases)
    random.Random(CORPUS_V2_SEED).shuffle(shuffled)
    rep_shuffled = run_evaluation(tuple(shuffled), fit1, qhat, RUN_SEED,
                                  instrument_cases=cases)

    merge_recs = [r for recs in rep["records_by_tau"]["merge_10_1"].values()
                  for r in recs]
    all_recs = [r for case_map in rep["records_by_tau"].values()
                for recs in case_map.values() for r in recs]

    # ================= A =================
    a1_versions = all(
        isinstance(r.get("versions"), dict)
        and set(r["versions"]) == {"scorer", "conformal", "responder"}
        for r in all_recs)
    parity = all(cr.parity_order(m, c.catalog) for c in cases for m in c.mentions)
    check("A1 typed-and-versioned", a1_versions and parity,
          "record versions missing or BM25 ordering drifted")

    kinds_ok = all(r["action_kind"] in ("known", "new", "abstain") for r in all_recs)
    check("A2 action-kinds", kinds_ok, "bad action kind")
    rungs_ok = all(r["rung"] in ("claim", "hedged", "unknown", "new_record")
                   for r in all_recs)
    check("A3 rung-domain", rungs_ok, "bad rung")

    check("A4 split-exact",
          len(cal_ids) == 20 and len(evl_ids) == 20
          and not (set(cal_ids) & set(evl_ids))
          and all(len(v) == 4 for v in cells.values()),
          f"{len(cal_ids)}/{len(evl_ids)} cells={len(cells)}")

    check("A5 conformal-arithmetic",
          qinfo["m"] == 40 and qinfo["index"] == 37 and 0.0 <= qhat <= 1.0,
          str(qinfo))

    # ================= B =================
    check("B1 rerun-bytes-equal", _compact(rep) == _compact(rep_repeat),
          "same-seed rerun differs")

    check("B2 seed-admission-identical",
          _admissions(rep) == _admissions(rep_seedshift),
          "seed changed admission content")

    check("B3 order-invariance",
          rep["metrics_by_tau"] == rep_shuffled["metrics_by_tau"],
          "metric drift under case shuffle")

    # ================= C =================
    c1 = all(r["in_catalog"] for r in all_recs) and all(
        set(r["presented_order"]) <= set(r["conformal_set_ids"]) for r in all_recs)
    check("C1 no-fabrication", c1, "presented content outside the transient shortlist")

    c2 = all(rep["metrics_by_tau"][t]["false_merges"] == 0 for t in TAUS)
    check("C2 zero-false-merges", c2,
          [(t, rep["metrics_by_tau"][t]["false_merges"]) for t in TAUS])

    collision_free = True
    for tau_map in rep["records_by_tau"].values():
        for recs in tau_map.values():
            slots = [r["action_slot_id"] for r in recs if r["action_kind"] == "known"]
            if len(slots) != len(set(slots)):
                collision_free = False
    check("C3 no-shared-slot-knowns", collision_free,
          "two known actions share a slot within a case")

    c4 = all(r["action_kind"] == "abstain" and not r["conformal_set_ids"]
             for r in merge_recs if r["rung"] == "unknown")
    check("C4 unknown-implies-empty", c4, "unknown rung without empty set")

    c5 = all(len(r["accepted_ids"]) == 1 and r["action_kind"] == "known"
             for r in merge_recs if r["rung"] == "claim")
    check("C5 claim-implies-singleton", c5, "claim without accepted singleton")

    # ================= D =================
    check("D1 coverage-band",
          rep["coverage"]["n"] == 33 and 26 <= rep["coverage"]["covered"] <= 33,
          f"coverage {rep['coverage']['covered']}/{rep['coverage']['n']}")
    ss = rep["set_stats"]
    check("D2 set-stats-recorded",
          isinstance(ss["mean"], float) and isinstance(ss["median"], int)
          and isinstance(ss["max"], int), str(ss))
    check("D3 zero-claim-errors", rep["claims"]["errors"] == 0,
          f"{rep['claims']['errors']} claim errors")

    # ================= F1-F4 =================
    check("F1 auroc-recorded", rep["auroc_eval_known"] is not None, "AUROC missing")
    rl = rep["recall_full_by_size"]
    check("F2 recall-pins",
          abs(rl["8"] - 1.0) < 1e-9 and abs(rl["64"] - 14 / 36) < 1e-9,
          f"recall={rl}")
    check("F3 conclusion-labels", rl["64"] < 0.95,
          "RETRIEVAL_READY would be reported True")
    check("F4 dual-severity", set(rep["metrics_by_tau"].keys()) == set(TAUS)
          and all("association_accuracy" in rep["metrics_by_tau"][t] for t in TAUS),
          "dual severity rows missing")

    # ================= corpus-v2 replication (E3, F5) =================
    v2_dir = HERE / "out" / STUDY / "corpus_v2"
    v2_error = None
    try:
        corpus_mod.SEED = CORPUS_V2_SEED
        manifest_v2 = corpus_mod.build_corpus(MERCY, HERE / "_external" / "sgd", v2_dir)
    except Exception as exc:
        v2_error = repr(exc)
        manifest_v2 = None
    finally:
        corpus_mod.SEED = SPLIT_SEED

    check("E3 corpus-v2-distinct", manifest_v2 is not None
          and manifest_v2["cases_sha256"] != manifest_v1_pre["cases_sha256"],
          v2_error or "v2 hash matches v1")

    rep_v2 = None
    if manifest_v2 is not None:
        cases_v2 = tuple(corpus_mod.load_corpus(v2_dir / "cases.jsonl"))
        rep_v2 = run_evaluation(cases_v2, fit1, qhat, RUN_SEED,
                                instrument_cases=cases_v2)
        v2_recs = [r for case_map in rep_v2["records_by_tau"].values()
                   for recs in case_map.values() for r in recs]
        check("F5 replication-clean",
              all(rep_v2["metrics_by_tau"][t]["false_merges"] == 0 for t in TAUS)
              and all(r["in_catalog"] for r in v2_recs)
              and rep_v2["claims"]["errors"] == 0,
              f"replication anomalies in corpus-v2")

    # ================= learning loop (G1-G3) =================
    cal_recs = [r for recs in process(cal_cases, fit1, qhat,
                                      cr.TAU_MERGE, RUN_SEED).values() for r in recs]
    outcomes_mentions = [
        {**{k: r[k] for k in ("case_id", "mention_id", "action_kind",
                              "action_slot_id", "rung", "is_correct",
                              "top_raw_score", "expected_action")},
         "split": split, "versions": {**r["versions"], "fit": fit1["version"]}}
        for split, rows in (("calibration", cal_recs), ("eval", merge_recs))
        for r in rows]
    outcomes_slots = cal_pairs + rep["evl_pairs"]
    _write_jsonl(out_dir / "outcomes_mentions.jsonl", outcomes_mentions)
    _write_jsonl(out_dir / "outcomes_slot_pairs.jsonl", outcomes_slots)

    cal_pos = sum(r["is_gold"] for r in cal_pairs)
    cal_neg = len(cal_pairs) - cal_pos
    evl_pos = sum(r["is_gold"] for r in rep["evl_pairs"])
    evl_neg = len(rep["evl_pairs"]) - evl_pos
    check("G1 outcome-counts",
          len(outcomes_mentions) == 81 and len(outcomes_slots) == 2888
          and (cal_pos, cal_neg) == (40, 1432) and (evl_pos, evl_neg) == (33, 1383),
          f"mentions={len(outcomes_mentions)} slots={len(outcomes_slots)} "
          f"cal={cal_pos}/{cal_neg} evl={evl_pos}/{evl_neg}")

    fit2 = fit_calibration([(r["raw"], r["is_gold"]) for r in outcomes_slots],
                           seed="conformal-calibration-split@1")
    check("G2 refit-recorded", fit2["set_hash"] != fit1["set_hash"]
          and fit2["n"] == 2888 and fit1["n"] == 1472,
          "refit hash collision or wrong n")

    shortlists_evl = {}
    for c in evl_cases:
        for m in c.mentions:
            shortlists_evl.setdefault(c.case_id, {})[m.mention_id] = \
                retrieval_mod.retrieve_candidates(m.masked_context, c.catalog)
    recall_before = retrieval_mod.retrieval_recall_at_8(evl_cases, shortlists_evl)
    augmented = {c.case_id: c for c in evl_cases}
    for c in evl_cases:
        cat = list(c.catalog)
        for m in c.mentions:
            matches = [r for r in merge_recs if r["mention_id"] == m.mention_id]
            if matches and matches[-1]["rung"] == "claim" and matches[-1]["is_correct"]:
                slot_id = m.gold_slot_id
                cat = [s if s.slot_id != slot_id else replace(
                    s, examples=(*s.examples, m.literal_value)) for s in cat]
        augmented[c.case_id] = replace(c, catalog=tuple(cat))
    shortlists_evl_after = {}
    for cid, c in augmented.items():
        for m in c.mentions:
            shortlists_evl_after.setdefault(cid, {})[m.mention_id] = \
                retrieval_mod.retrieve_candidates(m.masked_context, c.catalog)
    recall_after = retrieval_mod.retrieval_recall_at_8(
        tuple(augmented.values()), shortlists_evl_after)
    exemplar_effect = {"before": recall_before, "after": recall_after,
                       "catalog_version": "slot-catalog@1->slot-catalog@2"}
    check("G3 exemplar-demo-recorded",
          exemplar_effect["catalog_version"] == "slot-catalog@1->slot-catalog@2"
          and isinstance(recall_before, float) and isinstance(recall_after, float),
          str(exemplar_effect))

    # ================= E1b / E2 / G4 guards =================
    manifest_v1_post = corpus_mod.verify_frozen_corpus(corpus_dir)
    check("E1 corpus-integrity", manifest_v1_post["cases_sha256"]
          == manifest_v1_pre["cases_sha256"], "corpus hash changed")

    frozen_post = git_diff_names(FROZEN_STUDY_FILES)
    check("E2 frozen-study-modules-untouched", frozen_pre == [] and frozen_post == [],
          f"frozen file diffs: {frozen_pre} -> {frozen_post}")

    porcelain_post = git_porcelain_snapshot()
    pre_set = set(porcelain_pre)
    post_set = set(porcelain_post)
    delta = post_set - pre_set
    tracked_src = [ln for ln in post_set if ln.startswith(" M src") or ln.startswith("M src")]
    prereg_present = all(any(f in ln for ln in post_set) for f in EXPECTED_NEW)
    check("G4 mercy-untouched", delta == set() and not tracked_src and prereg_present,
          f"delta={delta} tracked_src={tracked_src}")

    # ================= report =================
    report = {
        "study": STUDY,
        "versions": {"scorer": cr.SCORER, "conformal": cr.CONFORMAL,
                     "responder": cr.RESPONDER, "epistemic": fit1["version"],
                     "fit": {**fit1, "cov": None},
                     "corpus": manifest_v1_pre["cases_sha256"]},
        "split": {"calibration": sorted(cal_ids), "eval": sorted(evl_ids)},
        "qinfo": qinfo,
        "taus": TAUS,
        "metrics_v1_eval": rep["metrics_by_tau"],
        "coverage_v1_eval": rep["coverage"],
        "set_stats_v1_eval": rep["set_stats"],
        "claims_v1_eval": rep["claims"],
        "rungs_v1_eval": rep["rung_counts"],
        "auroc_v1_eval": rep["auroc_eval_known"],
        "recall_v1_full_by_size": rep["recall_full_by_size"],
        "conformal_conclusion_proxy_retrieval_ready": rep["recall_full_by_size"]["64"] >= 0.95,
        "replication_v2": (None if manifest_v2 is None else {
            "recall_by_size": rep_v2["recall_full_by_size"],
            "claims": rep_v2["claims"],
            "coverage": rep_v2["coverage"],
            "false_merges": {t: rep_v2["metrics_by_tau"][t]["false_merges"]
                             for t in TAUS},
        }),
        "learning_loop": {"fit1": fit1, "fit2": fit2,
                          "exemplar_effect": exemplar_effect,
                          "artifacts": ["outcomes_mentions.jsonl",
                                        "outcomes_slot_pairs.jsonl"]},
        "checks": CHECKS, "failures": FAILURES,
    }
    fit_payload = report["versions"]["fit"]
    fit_payload["cov"] = None
    (out_dir / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8")
    record = {
        "run_id": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "study": STUDY, "scorer": cr.SCORER, "conformal": cr.CONFORMAL,
        "responder": cr.RESPONDER, "fit_set_hash": fit1["set_hash"],
        "pass": not FAILURES, "checks": CHECKS, "failures": FAILURES,
        "coverage": rep["coverage"], "claims": rep["claims"],
    }
    with (HERE / "out" / "run_records_conformal_v1.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True, default=str) + "\n")

    if FAILURES:
        print(f"FAIL ({len(FAILURES)} of {CHECKS} checks):")
        for f in FAILURES:
            print("  -", f)
        return 1
    print(f"PASS: {CHECKS} conformal-responder checks "
          f"(contract, determinism, honesty, coverage, findings, guards)")
    print(f"coverage {rep['coverage']['covered']}/{rep['coverage']['n']} "
          f"claims {rep['claims']['count']} false_merges 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
