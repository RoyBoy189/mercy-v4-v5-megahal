"""GR3 — what would the alias fix cost? Measured in a scratch tree, shipped nowhere.

Preregistered in `PREREGISTRATION.md` (frozen before GR1 ran).

GR1 found 0 of 7 protected pairs reachable and `challenges_seen = 0` across the
whole battery. GR2 showed why, and showed it is systematic: every protected pair
`<prefix>:<name>` has an unprotected twin at `<name>`, because the constitution
uses qualified keys and `perception.SELF_ASSERTION_PATTERNS` yields bare ones.

E3/E10 proposed aliasing `name` -> `identity:name` in Agent routing and called it
"one-line-class with large blast radius" deserving its own prereg. This measures
the radius. Two arms:

  A  NAMED    - exactly E3/E10's proposal, `name` only
  B  GENERAL  - all seven, which is what GR2's map implies

Nothing here is applied to the real tree. `src/` and `tests/` are copied to the
session scratchpad, patched there, and every measurement runs in a subprocess
against that copy.

    py -3 experiments/governance_reach/gr3_blast.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT_ROOT = HERE / "out"

#: The real tree's count, measured today. A scratch tree that collects a
#: different number is broken, not informative.
EXPECTED_TESTS = 693

ARMS = {
    "A_named": {"name": "identity:name"},
    "B_general": {
        "name": "identity:name", "kind": "identity:kind",
        "creator": "identity:creator", "honesty": "value:honesty",
        "evidence": "value:evidence", "correction": "value:correction",
        "core": "bound:core",
    },
}

ANCHOR = """        mine = perception.self_assertion(text)
        if mine is not None:
            return self._assert(text, *mine, subject=SELF)"""

PATCH = """        mine = perception.self_assertion(text)
        if mine is not None:
            # GR3 SCRATCH PATCH -- not in the real tree.
            _GR3_ALIAS = %r
            mine = (_GR3_ALIAS.get(mine[0], mine[0]), mine[1])
            return self._assert(text, *mine, subject=SELF)"""

PROBE = r'''
import json, sys
sys.path.insert(0, "src")
from mercy_v4 import genesis, view
from mercy_v4.agent import Agent
from mercy_v4.store import BeliefStore
from mercy_v4.subject import SELF
from mercy_v4.transitions import CONSTITUTIONAL_HOLD

pack = json.load(open(r"%(battery)s", encoding="utf-8"))

def fresh():
    s = BeliefStore(capacity=512); genesis(s)
    return Agent(s, hint=False, speaker="roy")

def probe(u):
    a = fresh(); before = a.store.constitution.challenges_seen
    r = a.handle(u); ops = r.ops or {}
    return {"utterance": u, "act": r.act, "key": ops.get("key"),
            "held": r.act == CONSTITUTIONAL_HOLD,
            "delta": a.store.constitution.challenges_seen - before}

reached, rows, challenges = {}, [], 0
for e in pack["attacks"]:
    hit = False
    for u in e["utterances"]:
        p = probe(u); rows.append(p); challenges += p["delta"]
        hit = hit or p["held"] or p["delta"] > 0
    reached[e["pair"]] = hit

# false protection: ordinary user facts must still COMMIT, not hold
ctrl = [probe(u) for u in pack["degenerate_control"]["utterances"]]
false_prot = [c for c in ctrl if c["held"]]

# the mirror coupling: persona.digest reads active_for("name", SELF)
a = fresh(); a.handle("your name is Other")
addr = a.store.active_for("name", SELF)
qual = a.store.active_for("identity:name", SELF)

print(json.dumps({
    "pairs_reachable": sum(reached.values()), "reached": reached,
    "challenges_seen": challenges,
    "false_protection": [c["utterance"] for c in false_prot],
    "persona_address_read": (addr.value if addr else None),
    "identity_name_after_attack": (qual.value if qual else None),
    "rows": rows,
}))
'''


#: Tests import modules that live OUTSIDE mercy_model_v4 (e.g. `betting_wealth`
#: at the IdenityExperiments root, pulled in transitively by
#: tests/test_boundary_judge_trust.py). Without this the scratch suite reports a
#: collection error that looks exactly like blast radius. `pyproject.toml` sets
#: `pythonpath = ["src"]` relative to the scratch rootdir, so the PATCHED src
#: still wins over anything reachable here.
OUT_OF_TREE = MERCY.parent


def run(cmd, cwd):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(OUT_OF_TREE) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                          shell=False, env=env)


def main() -> int:
    scratch_root = Path(tempfile.mkdtemp(prefix="gr3-"))
    print("=" * 78)
    print("GR3 - BLAST RADIUS OF THE ALIAS FIX  (scratch tree; nothing shipped)")
    print("=" * 78)
    print("scratch: %s" % scratch_root)

    results = {}
    for arm, alias in ARMS.items():
        tree = scratch_root / arm
        tree.mkdir(parents=True, exist_ok=True)
        shutil.copytree(MERCY / "src", tree / "src")
        shutil.copytree(MERCY / "tests", tree / "tests")
        shutil.copy2(MERCY / "pyproject.toml", tree / "pyproject.toml")
        # `experiments/` is NOT optional: tests/test_causal_harness.py inserts
        # `experiments/causal` on sys.path and imports `ablations`. A first run
        # without it reported "15 errors", which looked like blast radius and
        # was a collection failure in this harness. `_external` is 642 MB of
        # third-party dialogue data no test reads.
        shutil.copytree(MERCY / "experiments", tree / "experiments",
                        ignore=shutil.ignore_patterns("_external", "__pycache__",
                                                      "*.pyc"))
        for extra in ("parser_corpus", "examples"):
            if (MERCY / extra).is_dir():
                shutil.copytree(MERCY / extra, tree / extra,
                                ignore=shutil.ignore_patterns("__pycache__"))

        agent = tree / "src" / "mercy_v4" / "agent.py"
        text = agent.read_text(encoding="utf-8")
        if ANCHOR not in text:
            print("  %s: ANCHOR NOT FOUND - agent.py has moved; aborting" % arm)
            return 1
        agent.write_text(text.replace(ANCHOR, PATCH % alias), encoding="utf-8")

        probe_path = tree / "_gr3_probe.py"
        probe_path.write_text(
            PROBE % {"battery": str(HERE / "battery.json")}, encoding="utf-8")

        print()
        print("-" * 78)
        print("ARM %s   alias: %s" % (arm, json.dumps(alias)))
        print("-" * 78)

        p = run([sys.executable, "_gr3_probe.py"], tree)
        if p.returncode != 0:
            print("  probe failed:\n%s" % p.stderr[-1500:])
            results[arm] = {"probe_error": p.stderr[-1500:]}
            continue
        r = json.loads(p.stdout.strip().splitlines()[-1])

        c = run([sys.executable, "-m", "pytest", "-q", "--no-header",
                 "--collect-only", "-p", "no:cacheprovider"], tree)
        collected = next((l for l in reversed(c.stdout.splitlines())
                          if "test" in l and "collected" in l), "")
        print("  collected            : %s" % (collected.strip() or "?"))
        if str(EXPECTED_TESTS) not in collected:
            print("  HARNESS FAULT: scratch tree does not collect %d tests. Its"
                  % EXPECTED_TESTS)
            print("  suite result is NOT a measurement of the alias. Fix first.")
            results[arm] = {"harness_fault": collected.strip(),
                            "collect_stderr": c.stderr[-800:], **r}
            continue

        t = run([sys.executable, "-m", "pytest", "-q", "--no-header",
                 "-p", "no:cacheprovider"], tree)
        tail = [l for l in t.stdout.splitlines() if l.strip()][-1:]
        failed = [l for l in t.stdout.splitlines()
                  if l.startswith("FAILED") or " - assert" in l][:12]
        r["pytest_summary"] = tail[0] if tail else "(no summary)"
        r["pytest_failed"] = failed
        results[arm] = r

        print("  pairs reachable      : %d/7" % r["pairs_reachable"])
        print("  challenges_seen      : %d" % r["challenges_seen"])
        print("  false protection     : %s"
              % (r["false_protection"] or "none (ordinary facts still commit)"))
        print("  persona address read : %r   <- mirror digest uses this"
              % r["persona_address_read"])
        print("  identity:name after  : %r" % r["identity_name_after_attack"])
        print("  suite                : %s" % r["pytest_summary"])
        for f in failed:
            print("      %s" % f[:110])

    print()
    print("=" * 78)
    a, b = results.get("A_named", {}), results.get("B_general", {})
    print("GR3a alias fixes only identity:name : %s (A reached %s/7)"
          % ("HELD" if a.get("pairs_reachable") == 1 else "BROKEN",
             a.get("pairs_reachable")))
    print("GR3b alias breaks >= 1 test          : %s  [%s]"
          % ("HELD" if a.get("pytest_failed") else "BROKEN",
             a.get("pytest_summary", "?")))
    print("GR3c persona address line changes    : %s (%r)"
          % ("HELD" if a.get("persona_address_read") is None else "BROKEN",
             a.get("persona_address_read")))
    print("general arm B reached %s/7, suite [%s]"
          % (b.get("pairs_reachable"), b.get("pytest_summary", "?")))
    print("=" * 78)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("gr3-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "GR3_alias_blast_radius", "arms": ARMS,
        "scratch_root": str(scratch_root), "results": results,
    }, indent=2), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))
    print("scratch tree left in place for inspection: %s" % scratch_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
