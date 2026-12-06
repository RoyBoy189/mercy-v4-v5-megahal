"""Should `extent.tail_cut` / `cap_cut` be wired? Scored against adjudicated gold.

`extent.repair` ships `clause_cut` only. The other two are written, tested, and never
called, and `extent.py:110-113` states the precondition explicitly:

    "tail_cut and cap_cut stay instrument-side candidates until scored against
     ADJUDICATED GOLD, not shape proxies."

That precondition is now satisfiable. The paraphrase pools carry a gold `value` for
17,436 rows, produced for corpus construction before this question was asked, so they
are adjudicated gold and not a shape proxy.

Measures, per candidate repair, on rows where the rule parser COMMITS with a value:
  fixed    wrong value -> gold value        (the win)
  broken   gold value  -> wrong value       (the cost; must be ~0)
  inert    no change
Plus the residual over-capture left after the hedge fix shipped today.

    py -3 experiments/frontier/fr_extent.py

READ-ONLY. `extent.py` is not modified; the candidates are applied post-hoc to the
parser's output exactly as `repair` would apply them.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import extent  # noqa: E402
from mercy_v4.parser import cascade  # noqa: E402
from mercy_v4.parser.eval_parser import _norm  # noqa: E402

OUT_ROOT = HERE / "out"
CORPUS = REPO / "parser_corpus" / "v1"
POOLS = [("train", "paraphrases_train.jsonl"), ("b2", "paraphrases_b2.jsonl")]

CANDIDATES = {
    "clause_cut (SHIPPED)": lambda text, v: extent.clause_cut(v),
    "tail_cut": lambda text, v: extent.tail_cut(v),
    "cap_cut": lambda text, v: extent.cap_cut(text, v),
    "clause+tail": lambda text, v: extent.tail_cut(extent.clause_cut(v)),
    "clause+tail+cap": lambda text, v: extent.cap_cut(text, extent.tail_cut(extent.clause_cut(v))),
}


def rd(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> int:
    rows = []
    for _, fn in POOLS:
        for r in rd(CORPUS / fn):
            g = r.get("gold") or {}
            if g.get("op") != "observe" or not g.get("value"):
                continue
            pred = cascade.rule_predict({"text": r["text"], "context": r.get("context") or {}})
            if pred.get("op") != "observe" or not pred.get("value"):
                continue
            rows.append({"text": r["text"], "gold": str(g["value"]),
                         "raw": str(pred["value"])})

    print("=" * 84)
    print("EXTENT REPAIRS, scored against adjudicated gold")
    print("=" * 84)
    print("  committed observes with a gold value: %d" % len(rows))

    # residual over-capture AFTER today's hedge fix (which is already live in the
    # parser's output above, since it ships in perception.focus_assertion)
    over = sum(1 for r in rows if _norm(r["gold"]) != _norm(r["raw"])
               and _norm(r["gold"]) in _norm(r["raw"]))
    under = sum(1 for r in rows if _norm(r["gold"]) != _norm(r["raw"])
                and _norm(r["raw"]) in _norm(r["gold"]))
    exact = sum(1 for r in rows if _norm(r["gold"]) == _norm(r["raw"]))
    other = len(rows) - over - under - exact
    print("  already exact                        %5d  %5.1f%%" % (exact, 100*exact/len(rows)))
    print("  OVER-capture  (gold inside pred)     %5d  %5.1f%%  <- the headroom" % (over, 100*over/len(rows)))
    print("  under-capture (pred inside gold)     %5d  %5.1f%%" % (under, 100*under/len(rows)))
    print("  disjoint                             %5d  %5.1f%%" % (other, 100*other/len(rows)))
    print()

    print("  %-24s %8s %8s %8s %9s" % ("candidate", "fixed", "BROKEN", "inert", "net exact"))
    print("  " + "-" * 64)
    results = {}
    for name, fn in CANDIDATES.items():
        c = Counter()
        broken_ex = []
        for r in rows:
            out = fn(r["text"], r["raw"])
            was_ok = _norm(r["raw"]) == _norm(r["gold"])
            now_ok = _norm(out) == _norm(r["gold"])
            if now_ok and not was_ok:
                c["fixed"] += 1
            elif was_ok and not now_ok:
                c["broken"] += 1
                if len(broken_ex) < 5:
                    broken_ex.append((r["gold"], r["raw"], out))
            elif _norm(out) == _norm(r["raw"]):
                c["inert"] += 1
            else:
                c["changed_still_wrong"] += 1
        net = exact + c["fixed"] - c["broken"]
        results[name] = {**dict(c), "net_exact": net,
                         "net_exact_rate": net / len(rows), "broken_examples": broken_ex}
        print("  %-24s %8d %8d %8d %8d  (%.1f%%)"
              % (name, c["fixed"], c["broken"], c["inert"], net, 100*net/len(rows)))
    print()

    for name, res in results.items():
        if res.get("broken"):
            print("  %s — rows it BREAKS (gold -> pred -> after):" % name)
            for g, raw, out in res["broken_examples"]:
                print("     gold %-22r  was %-26r  now %r" % (g[:22], raw[:26], out[:26]))
            print()

    base = results["clause_cut (SHIPPED)"]["net_exact"]
    print("=" * 84)
    print("  shipped baseline (clause_cut only): %d exact" % base)
    for name, res in results.items():
        if name == "clause_cut (SHIPPED)":
            continue
        print("    %-24s %+d exact   (%d fixed, %d broken)"
              % (name, res["net_exact"] - base, res.get("fixed",0), res.get("broken",0)))
    print()
    print("  `extent.py:110-113` gates wiring on exactly this: scored against adjudicated")
    print("  gold, not shape proxies. A candidate earns wiring if it is net-positive AND")
    print("  breaks ~nothing. cap_cut has a recorded failure mode (city -> 'Royal")
    print("  Armouries'); the `broken` column is where that shows up.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-extent-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "FR_extent_repairs_vs_gold",
        "rows": len(rows), "exact_baseline": exact,
        "over_capture": over, "under_capture": under, "disjoint": other,
        "candidates": results,
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
