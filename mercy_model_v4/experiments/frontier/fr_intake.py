"""INTAKE — what is the 88.8% actually MADE OF? A failure-mode decomposition.

Every lane this session converged on the same wall: intake. Nobody has measured its
SHAPE, so every proposed fix has been aimed at a guess, and every one came back +0
true beliefs. This counts the failure modes so a fix can be aimed at the biggest one.

The oracle is `parser_corpus/v1/paraphrases_*.jsonl` — 17,436 rows carrying an
adjudicated gold `{op, key, value}`, produced for corpus construction before this
question was asked.

CRITICAL — these pools are RAW, not vetted. `corpus_build._vet_paraphrase` runs at
BUILD time (corpus_build.py:366) producing `train.jsonl`; it has NOT been applied
here. Confirmed by the presence of 517 critic-"disagree" rows, which vetting drops.
This is what makes the pool usable: measuring the parser on a corpus filtered BY that
parser is the construction artifact that made "fail-closed" a false finding
(`cascade.py`'s 2,646/2,646). Rows are partitioned by critic verdict so the reader can
see how much of any number rests on rows whose gold an independent re-read could not
recover.

    py -3 experiments/frontier/fr_intake.py

READ-ONLY. Nothing under src/ or parser_corpus/ is written.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import extent  # noqa: E402
from mercy_v4.parser import cascade  # noqa: E402
from mercy_v4.parser.eval_parser import _norm  # noqa: E402

OUT_ROOT = HERE / "out"
CORPUS = REPO / "parser_corpus" / "v1"
POOLS = ("paraphrases_train.jsonl", "paraphrases_b2.jsonl",
         "paraphrases_b2_promptv1.jsonl")


def classify(gold, pred):
    """The failure mode of one row. Ordered so the FIRST thing that went wrong
    is what gets counted — a row with both a wrong key and a wrong value is a
    key failure, because fixing the value would not save it."""
    g_op = gold.get("op")
    p_op = pred.get("op")
    if p_op != g_op:
        # The op itself is wrong. Abstaining when the gold commits is the
        # 88.8%; committing when the gold abstains is the opposite hazard.
        if p_op in (None, "abstain"):
            return "MISS_abstained"
        if g_op in (None, "abstain"):
            return "FALSE_COMMIT"
        return "OP_confused"
    if g_op != "observe":
        return "HIT"                      # non-observe ops carry no key/value
    gk, pk = _norm(gold.get("key")), _norm(pred.get("key"))
    gv, pv = _norm(gold.get("value")), _norm(pred.get("value"))
    if gk != pk:
        return "KEY_wrong"
    if gv == pv:
        return "HIT"
    if gv and gv in pv:
        return "VALUE_over"               # captured too much; gold is inside
    if pv and pv in gv:
        return "VALUE_under"              # captured too little
    return "VALUE_disjoint"


ORDER = ["HIT", "MISS_abstained", "KEY_wrong", "VALUE_over", "VALUE_under",
         "VALUE_disjoint", "OP_confused", "FALSE_COMMIT"]


def main() -> int:
    print("=" * 96)
    print("INTAKE — failure-mode decomposition against adjudicated gold")
    print("=" * 96)

    grand = Counter()
    by_family = defaultdict(Counter)
    by_critic = defaultdict(Counter)
    key_examples = Counter()
    pool_tot = {}

    for fn in POOLS:
        p = CORPUS / fn
        if not p.exists():
            continue
        c = Counter()
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            gold = r.get("gold") or {}
            pred = cascade.rule_predict({"text": r["text"],
                                         "context": r.get("context") or {}})
            # the shipped agent repairs the span before storing; include it so
            # this measures INTAKE, not the parser in isolation
            if pred.get("op") == "observe" and pred.get("value"):
                pred = dict(pred, value=extent.repair(r["text"], str(pred["value"])))
            mode = classify(gold, pred)
            c[mode] += 1
            grand[mode] += 1
            by_family[r.get("family") or "?"][mode] += 1
            by_critic[(r.get("bootstrap") or {}).get("critic") or "none"][mode] += 1
            if mode == "KEY_wrong":
                key_examples[(str(gold.get("key"))[:24],
                              str(pred.get("key"))[:24])] += 1
        pool_tot[fn] = c
        n = sum(c.values())
        print()
        print("  %s   (%d rows)" % (fn, n))
        print("  " + "-" * 62)
        for m in ORDER:
            if c[m]:
                print("    %-18s %6d  %5.1f%%" % (m, c[m], 100.0 * c[m] / n))

    N = sum(grand.values())
    print()
    print("=" * 96)
    print("POOLED — %d rows across %d pools" % (N, len(pool_tot)))
    print("=" * 96)
    for m in ORDER:
        if grand[m]:
            print("  %-18s %7d  %5.1f%%" % (m, grand[m], 100.0 * grand[m] / N))

    fails = N - grand["HIT"]
    print()
    print("  Of the %d FAILURES (%.1f%% of rows), the composition is:" % (fails, 100.0 * fails / N))
    for m in ORDER:
        if m != "HIT" and grand[m]:
            print("    %-18s %7d  %5.1f%% of failures" % (m, grand[m], 100.0 * grand[m] / fails))

    # --- where the failures live -------------------------------------------
    print()
    print("  BY FAMILY — worst 14 by failure count")
    print("  %-26s %7s %7s %8s   %s" % ("family", "rows", "fails", "fail%", "dominant mode"))
    print("  " + "-" * 82)
    fam_rank = sorted(by_family.items(),
                      key=lambda kv: -(sum(kv[1].values()) - kv[1]["HIT"]))
    for fam, c in fam_rank[:14]:
        n = sum(c.values())
        f = n - c["HIT"]
        dom = max((m for m in ORDER if m != "HIT" and c[m]),
                  key=lambda m: c[m], default="-")
        print("  %-26s %7d %7d %7.1f%%   %s (%d)" % (fam[:26], n, f, 100.0 * f / n, dom, c[dom]))

    print()
    print("  BY CRITIC VERDICT — how much rests on rows whose gold an independent")
    print("  re-read could not recover:")
    print("  %-12s %8s %8s %8s" % ("critic", "rows", "fails", "fail%"))
    print("  " + "-" * 40)
    for v, c in sorted(by_critic.items(), key=lambda kv: -sum(kv[1].values())):
        n = sum(c.values())
        f = n - c["HIT"]
        print("  %-12s %8d %8d %7.1f%%" % (v, n, f, 100.0 * f / n))

    print()
    print("  MOST COMMON KEY CONFUSIONS (gold -> predicted), top 15")
    print("  " + "-" * 62)
    for (gk, pk), n in key_examples.most_common(15):
        print("    %5d   %-24s -> %s" % (n, gk, pk))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-intake-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "INTAKE_failure_mode_decomposition",
        "note": "RAW pools; corpus_build._vet_paraphrase NOT applied",
        "pooled": dict(grand), "rows": N,
        "per_pool": {k: dict(v) for k, v in pool_tot.items()},
        "by_family": {k: dict(v) for k, v in by_family.items()},
        "by_critic": {k: dict(v) for k, v in by_critic.items()},
        "key_confusions": [{"gold": g, "pred": p, "n": n}
                           for (g, p), n in key_examples.most_common(60)],
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
