"""Phase 4: does any gate signal rank truth? Current-tree NON-ADAPTIVE replay of the two
mirror runs' partner turns; end-state ACTIVE user beliefs scored with the shared TR6
classifier (imported, not edited). Predictions frozen in conversation before running."""
import glob, json, os, sys, collections
from pathlib import Path
REPO = Path(r"C:\Users\roypo\OneDrive\Desktop\IdenityExperiments\mercy_model_v4")
sys.path.insert(0, str(REPO / "src")); sys.path.insert(0, str(REPO / "experiments" / "truth"))
from mercy_v4 import BeliefStore, genesis
from mercy_v4.agent import Agent
from mercy_v4.beliefs import VALIDATED
from mercy_v4.truth import truth_to_evidence
from tr6_open_keys import classify, pack_lines
from tr0_correctness import SEED_PACK, parse_declared

pack = json.loads(SEED_PACK.read_text(encoding="utf-8"))
declared, _ = parse_declared(pack["facts"]); lines = pack_lines(pack)
TRUE = {"declared-correct", "open-key-true-strict"}
FALSE = {"declared-wrong", "metalanguage", "discourse", "hedge"}

def auroc(pos, neg):
    if not pos or not neg: return float("nan")
    s = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return s / (len(pos) * len(neg))

rows = []
for run in ["mirror-20260913T042916Z", "mirror-cloud-20260915T221148Z"]:
    for cell in sorted(glob.glob(str(REPO / "runs" / run / "*" / "rep*"))):
        store = BeliefStore(capacity=512); genesis(store)
        last_label = {}
        for day in sorted(glob.glob(os.path.join(cell, "day_*.jsonl"))):
            agent = Agent(store, hint=False, speaker="roy")
            for l in open(day, encoding="utf-8"):
                r = json.loads(l)
                t = r.get("them")
                if not t: continue
                rep = agent.handle(str(t)); o = rep.ops or {}
                if o.get("op") == "observe":
                    last_label[(o["subject"], o["key"], o["value"])] = o.get("strength")
        about = agent.about
        for b in store.by_id.values():
            if b.status != VALIDATED or b.subject != about: continue
            c = classify(b.key, b.value, declared, lines)
            wp, wn = truth_to_evidence(b.truth)
            rows.append(dict(run=run.split("-")[1][:5], cell=os.path.relpath(cell, REPO / "runs"),
                             key=b.key, value=b.value, cls=c, e=b.truth.expectation(), w=wp + wn,
                             conf=b.confirmations, label=last_label.get((b.subject, b.key, b.value), "?")))

print(f"active user beliefs: {len(rows)}  cells: {len({r['cell'] for r in rows})}")
print("classes:", dict(collections.Counter(r["cls"] for r in rows)))
for run in sorted({r["run"] for r in rows}) + ["ALL"]:
    R = [r for r in rows if run == "ALL" or r["run"] == run]
    T = [r for r in R if r["cls"] in TRUE]; F = [r for r in R if r["cls"] in FALSE]
    print(f"\n[{run}] true={len(T)} false={len(F)} unknown={len(R)-len(T)-len(F)}")
    print(f"  P1 AUROC expectation   {auroc([r['e'] for r in T],[r['e'] for r in F]):.3f}")
    print(f"  P2 AUROC confirmations {auroc([r['conf'] for r in T],[r['conf'] for r in F]):.3f}")
    for lab in ("confirmed", "correction", "weak"):
        t = sum(r["label"] == lab for r in T); f = sum(r["label"] == lab for r in F)
        print(f"  P3 label={lab:10} true {t:3d} false {f:3d}  true-rate {t/(t+f) if t+f else float('nan'):.2f}")
print("\nper belief (cls, e, conf, label, key = value):")
for r in sorted(rows, key=lambda r: (r['cls'], -r['e'])):
    print(f"  {r['cls']:22} e={r['e']:.3f} conf={r['conf']:3d} {r['label']:10} {r['key']} = {str(r['value'])[:50]}")
