"""LR2 — does the learning loop transfer on the one corpora that contain lessons?

LR1 measured the mirror runs and found the loop starves there: ZERO
BindingExamples formed in 10,000+ archived turns, because the channel's only
input source — an answered need-key question — occurs nowhere in them
(receipt `experiments/learning_loop/out/lr1-20260921T210827Z`). The channel
wasn't BROKEN by that; it was never switched on.

This measures the channel where it actually fires: the coverage packet's
archived adaptive-pilot inputs (`coverage_experiments_20260920/inputs/`),
whose training halves carry genuine answer->"my work"->binding chains.

Frozen predictions (before running):

  LR2a  Training half: each cell forms >= 1 BindingExample from the authored
        answer chains (the mechanism is not dead on its own data).
  LR2b  Run half: >= 1 suggestion fires in at least half of retained cells;
        the CLEARED arm (examples purged before the run phase) fires NONE —
        the attribution chain is causal, not decorative.
  LR2c  (DESCOPEd before running — no honest partner-side label for
        "accepted" exists from reply text; outcome is reported
        descriptively, not gated).

Non-adaptive replay of CURRENT tree over archived transcripts, both arms.
No API calls, no `src/` changes, no edits to the coverage packet.
Receipt: out/lr2-<ts>/receipt.json
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
COVERAGE = MERCY.parent / "coverage_experiments_20260920"
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.persistence import from_dict  # noqa: E402


def replay_cell(run_dir: Path, training_file: Path, person: str, clear: bool):
    """Train the way the archive did, then play the run; split at the
    restart boundary exactly where the archive split it."""
    initial = json.loads((run_dir / "initial_state.json").read_text(encoding="utf-8"))
    a = Agent(from_dict(initial), speaker=person)
    events = {"examples_added": [], "suggestions": [], "answered": [],
              "disputed_after": []}
    for t in json.loads(training_file.read_text(encoding="utf-8"))["turns"]:
        a.handle(t["input"], event_id=t["event_id"])
    if clear:
        a.store.learning.examples.clear()   # attribution scrubbed at the boundary
    textf = (run_dir / "turns.jsonl").read_text(encoding="utf-8")
    turn_rows = [json.loads(l) for l in textf.splitlines() if l.strip()]
    for t in turn_rows:
        r = a.handle(t["input"], event_id=t["event_id"])
        diags = getattr(r, "diagnostics", []) or []
        for d in diags:
            if d.get("event") == "learning" and d.get("disposition") == "added":
                events["examples_added"].append(t["event_id"])
            if d.get("event") == "question" and d.get("suggestion"):
                events["suggestions"].append(
                    {"turn": t["event_id"], "span": d.get("value"),
                     "suggested_key": d["suggestion"].get("key")})
    return events


def main():
    inputs = COVERAGE / "inputs"
    persons = {}
    for run_dir in sorted((inputs / "runs").iterdir()):
        if not run_dir.is_dir():
            continue
        person = run_dir.name.split("_")[0]
        persons.setdefault(person, []).append(run_dir)

    report = {}
    for person, cells in sorted(persons.items()):
        training = inputs / ("training_%s.json" % person)
        if not training.exists():
            continue
        for cell in cells:
            for clear in (False, True):
                label = "%s/%s/%s" % (person, cell.name,
                                      "cleared" if clear else "retained")
                ev = replay_cell(cell, training, person, clear)
                report[label] = ev
                print("%-50s  examples %d  suggestions %d"
                      % (label, len(ev["examples_added"]),
                         len(ev["suggestions"])))
                for s in ev["suggestions"][:4]:
                    print("      turn %s: span=%r -> key=%r"
                          % (s["turn"], s["span"], s["suggested_key"]))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("lr2-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps(report, indent=2, default=str),
                                      encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))


if __name__ == "__main__":
    main()
