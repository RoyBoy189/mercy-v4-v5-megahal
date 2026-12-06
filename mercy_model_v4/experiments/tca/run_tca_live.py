"""TCA-L — the proposition gate, live cells.

Runs the frozen TCA1-L design (`PREREGISTRATION.md`, frozen 2026-09-16):

    py -3 experiments/tca/run_tca_live.py --allow-cloud

Two arms x 2 replicates x day 0 of the mirror study, 40 turns, seed persona.
The arms differ in the agent ONLY: `shipped` runs the current `agent.py`
Agent; `check` runs the TCA1 `CheckFirstAgent` subclass. Partner, seed pack,
persona source, opener and turn count are identical. Output lands in
`runs/tca-cloud-<stamp>/<arm>/repN/day_00.jsonl` in the same schema
`tr0_correctness.py` reads, so the same scorer works here.

Per Amendment A6 this is REMOTE INFERENCE: turns leave the machine, the run
directory and manifest say `remote_inference: true`, and every number is
not-comparable to the llama-run record. Scored between the two arms only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MIRC = REPO / "experiments" / "mirror"
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(MIRC))
sys.path.insert(0, str(REPO / "experiments" / "dialogue"))

from run_mirror import OPENER_0, log, snapshot          # noqa: E402
from partner import make_partner                        # noqa: E402
from persona import seed_system                         # noqa: E402

from mercy_v4 import BeliefStore, genesis               # noqa: E402
from mercy_v4.agent import Agent                        # noqa: E402

from tca1_replay import CheckFirstAgent                 # noqa: E402

RUNS = REPO / "runs"
PARTNER = "ollama:gemma4:31b-cloud"
TURNS = 40
REPS = 2
SEEDS = (20260913, 20260914)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-cloud", action="store_true")
    ap.add_argument("--reps", type=int, default=REPS)
    args = ap.parse_args()
    # Case-insensitive anywhere in the spec: the hyphen guard defect
    # (`:cloud` never matched `gemma4:31b-cloud`) is corrected here the way
    # run_study.py corrected it.
    if not re.search(r"cloud", PARTNER, re.I) or not args.allow_cloud:
        print("REFUSED: remote partner requires --allow-cloud (A6).")
        return 2

    pack = json.loads((MIRC / "seed_pack.json").read_text(encoding="utf-8"))
    sha = hashlib.sha256((MIRC / "seed_pack.json").read_bytes()).hexdigest()[:16]
    stamp = time.strftime("%Y%m%dT%H%M%SZ")
    root = RUNS / ("tca-cloud-%s" % stamp)
    root.mkdir(parents=True)
    manifest = {"started": stamp, "experiment": "TCA1-L_proposition_gate",
                "partner": PARTNER, "days": 0, "turns": TURNS,
                "remote_inference": True,
                "amendment": "A6 (2026-09-15) opt-in remote partner",
                "not_comparable_to": "anything measured on llama3.2:1b, "
                                     "and to the A6 bridge cell",
                "seed_pack_sha": sha, "cells": []}

    t0 = time.time()
    total = 2 * args.reps
    done = 0
    for arm, cls in (("shipped", Agent), ("check", CheckFirstAgent)):
        for rep in range(args.reps):
            seed = SEEDS[rep % len(SEEDS)]
            cell = root / arm / ("rep%d" % rep)
            cell.mkdir(parents=True)
            store = BeliefStore(capacity=512)
            genesis(store)
            agent = cls(store, speaker="roy")
            system = seed_system(pack)
            day_log = cell / "day_00.jsonl"
            log(day_log, {"day": 0,
                          "t": datetime.now(timezone.utc).isoformat(),
                          "kind": "day_open", "seed_pack_sha": sha,
                          "partner_spec": PARTNER, "turns_planned": TURNS,
                          "persona_mode": "seed", "seed": seed,
                          "arm": arm, "agent_class": cls.__name__,
                          "boot_snapshot": snapshot(store), "system": system})
            partner = make_partner(PARTNER, system, seed=seed)
            incoming = OPENER_0
            for i in range(TURNS):
                utterance = None
                for attempt in range(3):
                    try:
                        utterance = partner.say(
                            incoming if attempt == 0 else incoming + " (still there?)")
                    except Exception as exc:
                        log(day_log, {"day": 0, "turn": i, "attempt": attempt,
                                      "partner_error": str(exc)})
                        utterance = None
                    if utterance:
                        break
                if not utterance:
                    log(day_log, {"day": 0, "turn": i, "partner_gave_up": True})
                    break
                utterance = utterance.strip().strip('"').split("\n")[0][:300]
                reply = agent.handle(utterance)
                log(day_log, {"day": 0, "turn": i, "them": utterance,
                              "act": reply.act, "ops": reply.ops,
                              "mercy": reply.text,
                              "understood": reply.ops is not None,
                              "proposition_in_play": bool(
                                  (agent.session.awaiting_value_for is not None)
                                  and arm == "check") and
                                  (reply.act == "clarify")})
                incoming = reply.text
            log(day_log, {"day": 0, "kind": "day_end",
                          "belief_snapshot": snapshot(store),
                          "partner_tokens": {"prompt": partner.prompt_tokens,
                                             "completion": partner.completion_tokens}})
            manifest["cells"].append({"arm": arm, "rep": rep, "seed": seed,
                                      "dir": str(cell), "complete": True})
            done += 1
            print("[%d/%d] %-8s rep%d  %5.1fs elapsed"
                  % (done, total, arm, rep, time.time() - t0), flush=True)

    manifest["elapsed_s"] = round(time.time() - t0, 1)
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2),
                                        encoding="utf-8")
    print("run: %s" % root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
