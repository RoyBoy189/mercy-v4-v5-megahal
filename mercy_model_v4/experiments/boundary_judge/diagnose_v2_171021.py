"""Forensic decomposition of the judged_dream_v2 run (out/20260823_171021).

Same questions as diagnose_041119, adapted to the v2 flow:
  D1 wrong-actives by staging source (parser / judge-link / judge-mint)
     and by whether the harmed row was itself judged
  D2 link verdict quality: target key vs row gold key
  D3 capture paths of yielded golds
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments" / "fragments"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mercy_v4 import perception as P                    # noqa: E402
from mercy_v4.parser import cascade                     # noqa: E402

sys.path.insert(0, str(REPO / "experiments" / "dream_state"))
from run_arms import build_sessions, load_unpinned, ARM_CLASSES, SUBJECT  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"


def main() -> int:
    sessions = build_sessions(load_unpinned())
    arm = ARM_CLASSES["judged_dream_v2"]()
    arm.prepare(sessions)
    judged_staged = []
    orig = arm._stage_single

    def spy(*a):
        # v2 signature: (ref, key, span, vc[, stamp])
        ref, key, span = a[0], a[1], a[2]
        judged_staged.append({"ref": ref, "key": key,
                              "span": span,
                              "canon": P.canonical_key(span)})
        orig(*a)

    arm._stage_single = spy

    meta = {}
    for si, sess in enumerate(sessions):
        for ri, row in enumerate(sess):
            vrec = arm.cache.get((si, ri))
            if vrec:
                meta[(si, ri)] = {
                    "decision": vrec["verdict"]["decision"],
                    "target_key": (vrec["anchors"][vrec["verdict"]["slot"]]
                                   ["key"])
                    if vrec["verdict"]["decision"] == "link"
                    and vrec["verdict"]["slot"] < len(vrec["anchors"])
                    else (vrec["verdict"].get("key_name") if
                          vrec["verdict"]["decision"] == "mint" else None),
                }
    for si, sess in enumerate(sessions):
        arm.run_text(si, sess)
    arm.finalize()

    outcomes = []
    for si, sess in enumerate(sessions):
        for ri, row in enumerate(sess):
            b = arm.store.active_for(row["key"], SUBJECT)
            got = None if b is None else b.value
            y = got is not None and \
                P.canonical_key(got) == P.canonical_key(row["value"])
            rec = {"si": si, "ri": ri, "key": row["key"], "gold": row["value"],
                   "got": got, "yielded": bool(y)}
            m = meta.get((si, ri))
            rec["own_decision"] = m["decision"] if m else None
            rec["own_target"] = m["target_key"] if m else None
            if got is not None and not y:
                slot = arm.state.slots.get((SUBJECT, row["key"]), {})
                cand = slot.get(P.canonical_key(got))
                src = "?"
                if cand:
                    kinds = set()
                    for c in cand.contributions:
                        base = c["ref"].split("j")[0]
                        kinds.add("parser" if base.endswith("t") else "judge")
                    src = "+".join(sorted(kinds))
                rec.update({"committed_wrong": got, "source": src})
            outcomes.append(rec)

    wrong = [o for o in outcomes if o.get("committed_wrong")]
    by_source = defaultdict(int)
    unjudged_harmed = 0
    for w in wrong:
        by_source[w.get("source", "?")] += 1
        if w.get("own_decision") is None:
            unjudged_harmed += 1

    links = [{"si": m2[0] if False else si_, "ri": ri_,
              "target": mm["target_key"], "gold": sessions[si_][ri_]["key"],
              "match": mm["target_key"] == sessions[si_][ri_]["key"]}
             for (si_, ri_), mm in sorted(meta.items())
             if mm["decision"] == "link"]
    link_match = sum(l["match"] for l in links)

    yielded_paths = defaultdict(int)
    for o in outcomes:
        if o["yielded"]:
            m = meta.get((o["si"], o["ri"]))
            yielded_paths[m["decision"] if m else "parsed"] += 1

    report = {
        "wrong_total": len(wrong),
        "wrong_by_source": dict(by_source),
        "unjudged_rows_harmed": unjudged_harmed,
        "links": len(links), "links_target_gold_match": link_match,
        "link_detail": links,
        "capture_paths_of_yields": dict(yielded_paths),
        "judge_contributions": len(judged_staged),
        "samples_wrong": wrong[:14],
    }
    out = OUT / "diagnosis_v2_171021.json"
    out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    print(f"D1 wrong={len(wrong)} sources={dict(by_source)} "
          f"unjudged-harmed={unjudged_harmed}")
    for w in wrong[:10]:
        print(f"   s{w['si']}r{w['ri']} {w['key']!r}: gold={w['gold']!r} "
              f"got={w['committed_wrong']!r} own={w.get('own_decision')}"
              f"->{w.get('own_target')}")
    print(f"D2 links={len(links)} match_own_gold={link_match}")
    print(f"D3 yield paths: {dict(yielded_paths)}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
