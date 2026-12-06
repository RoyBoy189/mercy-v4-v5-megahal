"""Forensic decomposition of the 20260823_041119 judged-dream run.

Questions this answers, from rebuilt state only (no new model calls):
  D1  For each wrong-active gold pair: WHO put the losing value there?
      (parser turn / judge-link fragment / judge-mint fragment)
  D2  Of the judge's 11 LINK verdicts: how many targeted the row's own
      gold key? (link quality independent of staging pollution)
  D3  Where did the +18 yielded captures come from (link/mint/parser)?
  D4  Junk-span share: what fraction of staged judge contributions were
      single-token or stoplist-adjacent spans?
  D5  Slot crowding: judged contributions per anchored slot, and did any
      slot's committed value FLIP vs the pure staged_dream baseline?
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
import f1_f3_candidates                                 # noqa: E402

sys.path.insert(0, str(REPO / "experiments" / "dream_state"))
from run_arms import (                                   # noqa: E402
    build_sessions, load_unpinned, ARM_CLASSES, SUBJECT,
)

OUT = Path(__file__).resolve().parent / "out"


def main() -> int:
    sessions = build_sessions(load_unpinned())

    # --- replay judged arm with a staging spy -----------------------------
    arm = ARM_CLASSES["judged_dream"]()
    judged_staged = []            # every judge contribution
    orig_stage = arm._stage_judged

    def spy(ref, key, spans):
        for s in spans:
            judged_staged.append({
                "ref": ref, "key": key, "span": s,
                "canon": P.canonical_key(s),
                "words": len(s.split()),
            })
        orig_stage(ref, key, spans)

    arm._stage_judged = spy

    verdicts_by_inst = {}
    for si, sess in enumerate(sessions):
        for ri, row in enumerate(sess):
            vrec = arm.cache.get((si, ri))
            if vrec:
                verdicts_by_inst[(si, ri)] = vrec
        arm.run_text(si, sess)
    arm.finalize()

    # --- D1/D3: per-gold outcome with provenance of committed value ------
    outcomes = []
    for si, sess in enumerate(sessions):
        for ri, row in enumerate(sess):
            b = arm.store.active_for(row["key"], SUBJECT)
            got = None if b is None else b.value
            y = got is not None and \
                P.canonical_key(got) == P.canonical_key(row["value"])
            rec = {"si": si, "ri": ri, "key": row["key"],
                   "gold": row["value"], "got": got, "yielded": bool(y)}
            if got is not None and not y:
                # who owns the committed wrong value?
                slot = arm.state.slots.get((SUBJECT, row["key"]), {})
                cand = slot.get(P.canonical_key(got))
                src = "?"
                if cand:
                    kinds = set()
                    for c in cand.contributions:
                        for part in c["ref"].split("j")[0].split(","):
                            kinds.add("parser" if part.endswith("t")
                                      else "judge")
                    src = "+".join(sorted(kinds))
                rec.update({"committed_wrong": got, "source": src,
                            "supporting_refs": len(cand.contributions)
                            if cand else 0})
                vrec = verdicts_by_inst.get((si, ri))
                if vrec:
                    rec["own_verdict"] = vrec["verdict"]["decision"]
            outcomes.append(rec)

    wrong = [o for o in outcomes if o.get("committed_wrong")]
    by_source = defaultdict(int)
    for w in wrong:
        by_source[w.get("source", "?")] += 1

    # --- D2: link quality -------------------------------------------------
    links = []
    for (si, ri), vrec in sorted(verdicts_by_inst.items()):
        v = vrec["verdict"]
        if v["decision"] != "link":
            continue
        row = sessions[si][ri]
        anchors = vrec["anchors"]
        tgt = anchors[v["slot"]]["key"] if v["slot"] < len(anchors) else None
        links.append({"si": si, "ri": ri, "target_key": tgt,
                      "gold_key": row["key"], "match": tgt == row["key"]})
    link_match = sum(l["match"] for l in links)

    # --- D3: capture paths -------------------------------------------------
    yielded = [o for o in outcomes if o["yielded"]]
    cap_paths = defaultdict(int)
    for o in yielded:
        vrec = verdicts_by_inst.get((o["si"], o["ri"]))
        own = vrec["verdict"]["decision"] if vrec else "parsed"
        cap_paths[own] += 1

    # --- D4: junk share ----------------------------------------------------
    junk = [j for j in judged_staged if j["words"] <= 1]
    multi = [j for j in judged_staged if j["words"] >= 2]

    # --- D5: slot crowding --------------------------------------------------
    crowd = defaultdict(int)
    for j in judged_staged:
        crowd[j["key"]] += 1
    top_crowded = sorted(crowd.items(), key=lambda kv: -kv[1])[:10]

    report = {
        "D1_wrong_total": len(wrong),
        "D1_wrong_by_source": dict(by_source),
        "D1_samples": wrong[:12],
        "D2_links": len(links), "D2_link_gold_match": link_match,
        "D2_detail": links,
        "D3_capture_paths": dict(cap_paths),
        "D4_judge_contributions": len(judged_staged),
        "D4_single_token": len(junk),
        "D4_multi_token": len(multi),
        "D5_top_crowded_slots": top_crowded,
    }
    out = OUT / "diagnosis_041119.json"
    out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    print(f"D1 wrong-actives: {len(wrong)}  by source: {dict(by_source)}")
    for w in wrong[:8]:
        print(f"   s{w['si']}r{w['ri']} {w['key']!r}: gold={w['gold']!r} "
              f"got={w['committed_wrong']!r} src={w.get('source')} "
              f"(refs={w.get('supporting_refs')}) own_verdict="
              f"{w.get('own_verdict')}")
    print(f"D2 links={len(links)} targeting row's own gold key: "
          f"{link_match}")
    for l in links:
        print(f"   s{l['si']}r{l['ri']} target={l['target_key']!r} "
              f"gold={l['gold_key']!r} match={l['match']}")
    print(f"D3 capture paths of {len(yielded)} yields: {dict(cap_paths)}")
    print(f"D4 judge contributions: {len(judged_staged)} "
          f"(single-token {len(junk)}, multi-token {len(multi)})")
    print(f"D5 most crowded slots: {top_crowded}")
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
