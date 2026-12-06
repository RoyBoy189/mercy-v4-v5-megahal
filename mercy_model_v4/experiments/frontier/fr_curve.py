"""FR — the risk-coverage curve of Mercy's rule parser, over phrasing register.

`DO_NOT_REPEAT` §6 commissions this: "Graded phrasing distances, deterministic replay,
no model - this is the cheapest decisive experiment available."

The measurement object is a RISK-COVERAGE curve (the error-reject tradeoff of selective
prediction; Chow 1970), not a single "ceiling". Two numbers at every rung, per op:
commit rate (coverage) and precision-given-commit (1 - risk). A coverage number without
a risk companion "has not solved anything" (normalisation/normalise.py:16-20).

Data is the paraphrase pool joined to the canonical scaffold each row was paraphrased
FROM, via `source_id` (17436/17436, exactly 6 paraphrases per canonical). Built for
corpus construction, before this question was asked - so it is not a corpus built to
exhibit the phenomenon.

Distance axis is deterministic and reuses extractors frozen before their own data:
`cluster.skeleton` (function-word skeleton), `cluster._jaccard` over char 4-grams, and
`perception.normalise` for contraction/lead-in presence. Register 0 is defined
MECHANICALLY as "same function-word skeleton as the canonical", never by judgement.

    py -3 experiments/frontier/fr_curve.py

READ-ONLY. Reads `parser_corpus/` and `src/`; writes only into this directory's `out/`.
Same discipline as `experiments/coverage_census/census.py:13-14`.

Prereg: experiments/frontier/PREREGISTRATION.md (frozen 2026-09-17 before this ran).
"""
from __future__ import annotations

import json
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "truth"))
sys.path.insert(0, str(REPO / "experiments" / "abstention_taxonomy"))

from mercy_v4 import perception  # noqa: E402
from mercy_v4.parser import cascade  # noqa: E402
from mercy_v4.parser.eval_parser import _fields_match, _norm  # noqa: E402

from cluster import _jaccard, _ngrams, skeleton  # noqa: E402

OUT_ROOT = HERE / "out"
CORPUS = REPO / "parser_corpus" / "v1"

#: Split-local joins ONLY. `paraphrase_requests.jsonl` is a later regeneration that
#: re-used the id namespace with different text - every source_id "resolves" into it
#: and is silently wrong (0 of 822 texts match). requests_b2 and requests_train also
#: share 640 colliding ids.
POOLS = [
    ("train", "paraphrases_train.jsonl", "paraphrase_requests_train.jsonl"),
    ("b2", "paraphrases_b2.jsonl", "paraphrase_requests_b2.jsonl"),
]

CUE_OPS = ("retract_last", "query", "clarify", "valence", "self_query", "learn_pattern")


def rd(path: Path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def gold_of(row):
    """Request rows carry gold_op+gold_fields; paraphrase rows carry gold. One adapter."""
    if "gold" in row:
        g = dict(row["gold"])
        return g.pop("op"), g
    g = dict(row["gold_fields"])
    return row["gold_op"], g


def predict(row):
    return cascade.rule_predict({"text": row["text"], "context": row.get("context") or {}})


# ---------------------------------------------------------------- the controls
def null_predict(_row):
    """Always abstains. Pre-stated shape: commit 0.000 at every rung, flat."""
    return {"op": "abstain"}


def oracle0_predict(row):
    """Commits only when the row is at rung 0 - i.e. its skeleton matches the skeleton
    of ITS OWN paired canonical - otherwise abstains.

    Pre-stated shape (amended 2026-09-17, see PREREGISTRATION.md): commit rate EQUALS
    RULE exactly at rung 0, and is 0.000 at every rung above it. It delegates to
    rule_predict, so it is bounded above by RULE and cannot exceed it; the first
    statement of this control claimed 1.000 at rung 0, which was arithmetically
    impossible, and it compared against the GLOBAL canonical skeleton set rather than
    the paired one, which is a different partition than `rung_of` uses.
    """
    if row.get("_rung") == 0:
        return cascade.rule_predict({"text": row["text"], "context": row.get("context") or {}})
    return {"op": "abstain"}


# ------------------------------------------------------------- the distance axis
def rung_of(para_text: str, canon_text: str) -> int:
    """Register distance, 0 = closest. Deterministic, from frozen extractors.

    0  same function-word skeleton as its canonical  (register 0, mechanically defined)
    1  skeleton differs, surface still very close    (jaccard >= 0.6, cluster's own MERGE_THRESHOLD)
    2  skeleton differs, moderate surface overlap    (jaccard >= 0.35)
    3  skeleton differs, low overlap                 (jaccard >= 0.15)
    4  skeleton differs, near-disjoint surface       (jaccard <  0.15)
    """
    if skeleton(para_text) == skeleton(canon_text):
        return 0
    j = _jaccard(_ngrams(para_text), _ngrams(canon_text))
    if j >= 0.60:
        return 1
    if j >= 0.35:
        return 2
    if j >= 0.15:
        return 3
    return 4


def canonical_key(k: str) -> str:
    """Equivalence class for FR-6: strip the modifier vocabulary that produces
    `favorite coffee shop` / `favorite spot for coffee` / `favorite coffee spot`
    as four slots for one concept (GENERATOR_EXPERIMENT_PREREGISTRATION.md:804-822).
    Deliberately crude: a bag of content tokens, stopworded."""
    drop = {"favorite", "favourite", "my", "the", "a", "an", "of", "for", "to", "go"}
    toks = [t for t in re.findall(r"[a-z]+", (k or "").lower()) if t not in drop]
    return " ".join(sorted(toks))


def outcome(pred, gop, g):
    """Per-item outcome, for the bimodality test (FR-1)."""
    if pred.get("op") == "abstain":
        return "abstain"
    if _fields_match(pred, gop, g):
        return "exact"
    if pred.get("op") != gop:
        return "wrong"
    # right op, at least one field wrong -> the PARTIAL band FR-1 says should be thin
    return "partial"


def partial_kind(pred, g):
    """FR-7: decompose a partial. Over-capture means the parser understood and then
    swallowed extra text into the value span."""
    gv, pv = _norm(str(g.get("value", ""))), _norm(str(pred.get("value", "")))
    gk, pk = _norm(str(g.get("key", ""))), _norm(str(pred.get("key", "")))
    if gv and pv and gv != pv:
        if gv in pv:
            return "value_over_capture"
        if pv in gv:
            return "value_under_capture"
        return "value_disjoint"
    if gk != pk:
        return "key_wrong"
    return "other_field"


def score_bucket(rows, predfn):
    """commit rate, precision|commit, false-commit, per-field | commit, outcomes."""
    n = len(rows)
    out = Counter()
    kinds = Counter()
    commits = exact = 0
    fld = Counter()
    fld_n = Counter()
    for r in rows:
        gop, g = gold_of(r)
        p = predfn(r)
        o = outcome(p, gop, g)
        out[o] += 1
        if o == "partial":
            kinds[partial_kind(p, g)] += 1
        if o == "abstain":
            continue
        commits += 1
        exact += (o == "exact")
        for f in ("key", "value", "strength"):
            if g.get(f) is not None:
                fld_n[f] += 1
                fld[f] += (_norm(str(p.get(f, ""))) == _norm(str(g[f])))
        if g.get("key") is not None:
            fld_n["key_canon"] += 1
            fld["key_canon"] += (canonical_key(str(p.get("key", ""))) == canonical_key(str(g["key"])))
    return {
        "n": n,
        "commit_rate": commits / n if n else 0.0,
        "precision_given_commit": exact / commits if commits else None,
        "false_commit_rate": (commits - exact) / n if n else 0.0,
        "exact_rate": exact / n if n else 0.0,
        "partial_share": out["partial"] / n if n else 0.0,
        "outcomes": dict(out),
        "partial_kinds": dict(kinds),
        "over_capture_share": (kinds["value_over_capture"] / sum(kinds.values())
                               if kinds else None),
        "under_capture_share": (kinds["value_under_capture"] / sum(kinds.values())
                                if kinds else None),
        "fields_given_commit": {f: (fld[f] / fld_n[f]) for f in fld_n if fld_n[f]},
    }


def main() -> int:
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    report = {"experiment": "FR_risk_coverage_curve_over_register", "pools": {}}

    for pool_name, pool_file, req_file in POOLS:
        req = {r["id"]: r for r in rd(CORPUS / req_file)}
        par = rd(CORPUS / pool_file)
        joined = [(p, req[p["source_id"]]) for p in par if p.get("source_id") in req]
        print("=" * 90)
        print("  POOL %s   paraphrases %d   canonicals %d   joined %d/%d"
              % (pool_name, len(par), len(req), len(joined), len(par)))
        print("=" * 90)

        by_rung = defaultdict(list)
        for p, c in joined:
            p["_rung"] = rung_of(p["text"], c["text"])
            by_rung[p["_rung"]].append(p)

        arms = {"RULE": predict, "NULL": null_predict, "ORACLE-0": oracle0_predict}

        # rung -1 == the canonicals themselves, the register-0 anchor. They are their
        # own canonical, so ORACLE-0 must commit on them exactly as RULE does.
        anchors = list(req.values())
        for a in anchors:
            a["_rung"] = 0
        buckets = {-1: anchors}
        buckets.update(by_rung)

        pool_res = {"joined": len(joined), "arms": {}}
        for arm, fn in arms.items():
            rows_by_rung = {k: score_bucket(v, fn) for k, v in sorted(buckets.items())}
            pool_res["arms"][arm] = rows_by_rung

        print("  %-9s %-5s %6s %8s %10s %10s %9s" %
              ("arm", "rung", "n", "commit", "prec|com", "false-com", "partial"))
        print("  " + "-" * 74)
        for arm in ("RULE", "NULL", "ORACLE-0"):
            for rung, s in sorted(pool_res["arms"][arm].items()):
                pg = s["precision_given_commit"]
                print("  %-9s %-5s %6d %8.3f %10s %10.3f %9.3f"
                      % (arm, "canon" if rung < 0 else rung, s["n"], s["commit_rate"],
                         "  —  " if pg is None else "%.3f" % pg,
                         s["false_commit_rate"], s["partial_share"]))
            print()

        # per-op curves (FR-3) — RULE arm only
        per_op = {}
        for rung, rows in sorted(buckets.items()):
            byop = defaultdict(list)
            for r in rows:
                byop[gold_of(r)[0]].append(r)
            per_op[rung] = {op: score_bucket(v, predict) for op, v in byop.items()}
        pool_res["per_op"] = per_op

        ops = sorted({op for d in per_op.values() for op in d})
        print("  per-op COMMIT RATE (RULE arm) — FR-3")
        print("  %-16s %s" % ("op", "".join("%9s" % ("canon" if r < 0 else r)
                                            for r in sorted(per_op))))
        print("  " + "-" * 74)
        for op in ops:
            cells = []
            for r in sorted(per_op):
                s = per_op[r].get(op)
                cells.append("%9s" % ("-" if not s or s["n"] < 5 else "%.3f" % s["commit_rate"]))
            print("  %-16s %s" % (op, "".join(cells)))
        print()

        # per-field | commit (FR-5, FR-6) — RULE arm
        print("  per-field accuracy GIVEN A COMMIT (RULE arm) — FR-5 / FR-6")
        print("  %-16s %s" % ("field", "".join("%9s" % ("canon" if r < 0 else r)
                                               for r in sorted(buckets))))
        print("  " + "-" * 74)
        for f in ("key", "key_canon", "value", "strength"):
            cells = []
            for r in sorted(buckets):
                v = pool_res["arms"]["RULE"][r]["fields_given_commit"].get(f)
                cells.append("%9s" % ("-" if v is None else "%.3f" % v))
            print("  %-16s %s" % (f, "".join(cells)))
        print()

        report["pools"][pool_name] = pool_res

    # ------------------------------------------------------------ scoring
    tr = report["pools"]["train"]["arms"]
    rungs = sorted(k for k in tr["RULE"] if k >= 0)

    partial_max = max(tr["RULE"][r]["partial_share"] for r in rungs)
    fr1 = partial_max < 0.15

    commits = [tr["RULE"][r]["commit_rate"] for r in rungs]
    drops = [commits[i] - commits[i + 1] for i in range(len(commits) - 1)]
    total_fall = tr["RULE"][-1]["commit_rate"] - commits[-1]
    first_drop = tr["RULE"][-1]["commit_rate"] - commits[0]
    fr2 = total_fall > 0 and (first_drop / total_fall) >= 0.50

    po = report["pools"]["train"]["per_op"]
    def spread(op):
        vals = [po[r][op]["commit_rate"] for r in sorted(po)
                if op in po[r] and po[r][op]["n"] >= 5]
        return (max(vals) - min(vals)) if len(vals) > 1 else None
    cue_spreads = {op: spread(op) for op in CUE_OPS if spread(op) is not None}
    obs_spread = spread("observe")
    fr3 = (obs_spread is not None and obs_spread > 0.50
           and all(v < 0.20 for v in cue_spreads.values()))

    pgc = [tr["RULE"][r]["precision_given_commit"] for r in rungs
           if tr["RULE"][r]["precision_given_commit"] is not None]
    fr4 = (max(pgc) - min(pgc)) < 0.15 if len(pgc) > 1 else None

    def fdrop(f):
        vals = [tr["RULE"][r]["fields_given_commit"].get(f) for r in rungs]
        vals = [v for v in vals if v is not None]
        return (vals[0] - vals[-1]) if len(vals) > 1 else None
    kd, vd = fdrop("key"), fdrop("value")
    fr5 = (kd is not None and vd is not None and vd > 0 and kd >= 3 * vd) or \
          (kd is not None and vd is not None and vd <= 0 and kd > 0)

    def kgain(r):
        a = tr["RULE"][r]["fields_given_commit"].get("key")
        b = tr["RULE"][r]["fields_given_commit"].get("key_canon")
        return None if a is None or b is None else b - a
    far = [kgain(r) for r in rungs[-2:] if kgain(r) is not None]
    near = kgain(-1)
    fr6 = (bool(far) and max(far) >= 0.05 and near is not None and near < 0.02)

    ctrl_null = all(tr["NULL"][r]["commit_rate"] == 0.0 for r in tr["NULL"])
    o0 = tr["ORACLE-0"]
    # amended shape: ORACLE-0 == RULE at rung 0 (and at the canonical anchor),
    # exactly 0.000 above it. It delegates to rule_predict so it cannot exceed RULE.
    ctrl_oracle = (
        abs(o0[-1]["commit_rate"] - tr["RULE"][-1]["commit_rate"]) < 1e-9
        and abs(o0[0]["commit_rate"] - tr["RULE"][0]["commit_rate"]) < 1e-9
        and all(o0[r]["commit_rate"] == 0.0 for r in rungs if r > 0))

    oc = [tr["RULE"][r]["over_capture_share"] for r in rungs
          if tr["RULE"][r]["over_capture_share"] is not None]
    uc = [tr["RULE"][r]["under_capture_share"] for r in rungs
          if tr["RULE"][r]["under_capture_share"] is not None]
    fr7 = bool(oc) and min(oc) > 0.50 and (not uc or max(uc) < 0.05)

    print("=" * 90)
    print("CONTROLS — shapes stated in the prereg before this ran")
    print("=" * 90)
    print("  NULL      commit 0.000 at every rung                  %s" % ("OK" if ctrl_null else "*** DEVIATED ***"))
    print("  ORACLE-0  == RULE at rung 0, exactly 0 above          %s" % ("OK" if ctrl_oracle else "*** DEVIATED ***"))
    if not (ctrl_null and ctrl_oracle):
        print("  HARNESS SUSPECT — no RULE-arm number below is readable.")
    print()
    print("=" * 90)
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 90)
    print("  FR-1 partial band <0.15 at every rung        %-6s  max partial %.3f"
          % ("HELD" if fr1 else "BROKEN", partial_max))
    print("  FR-2 first skeleton mismatch >=50%% of fall   %-6s  first %.3f of total %.3f"
          % ("HELD" if fr2 else "BROKEN", first_drop, total_fall))
    print("  FR-3 cue ops <0.20 spread, observe >0.50     %-6s  observe %s, cue %s"
          % ("HELD" if fr3 else "BROKEN",
             "n/a" if obs_spread is None else "%.3f" % obs_spread,
             {k: round(v, 3) for k, v in cue_spreads.items()}))
    print("  FR-4 precision|commit varies <0.15           %-6s  range %.3f-%.3f"
          % ("HELD" if fr4 else "BROKEN", min(pgc), max(pgc)) if pgc else "  FR-4 no commits")
    print("  FR-5 key degrades >=3x value (given commit)  %-6s  key %s value %s"
          % ("HELD" if fr5 else "BROKEN",
             "n/a" if kd is None else "%.3f" % kd, "n/a" if vd is None else "%.3f" % vd))
    print("  FR-6 canonical keys help far not near        %-6s  far %s near %s"
          % ("HELD" if fr6 else "BROKEN",
             "n/a" if not far else "%.3f" % max(far), "n/a" if near is None else "%.3f" % near))
    print("  FR-7 over-capture >0.50 of partials, under <0.05  %-2s  over %s  under %s"
          % ("HELD" if fr7 else "BROKEN",
             ["%.2f" % v for v in oc], ["%.2f" % v for v in uc]))
    print()
    print("  Rung 0 is defined MECHANICALLY (same function-word skeleton as the canonical),")
    print("  never by judgement. Paraphrases are LLM-generated: a proxy for natural register,")
    print("  not natural speech. This is a curve over REGISTER at a fixed parser, not a")
    print("  learning curve.")

    out = OUT_ROOT / ("fr-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    report["scored"] = {"FR-1": fr1, "FR-2": fr2, "FR-3": fr3,
                        "FR-4": fr4, "FR-5": fr5, "FR-6": fr6, "FR-7": fr7}
    report["controls"] = {"NULL_flat_zero": ctrl_null, "ORACLE0_step": ctrl_oracle}
    (out / "receipt.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
