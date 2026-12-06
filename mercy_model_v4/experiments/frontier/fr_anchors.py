"""FR-D — the dead-systems census, executable. Does Mercy compute signal it discards?

`discourse.py` has NO call site in `src/` and computes "everything this turn could
honestly be answered against". It is a PURE READ over (store, subject, recent, text),
and a working driver already exists at `experiments/generator/discourse_probe.py`,
mutation control included. This copies that pattern rather than rebuilding it.

Driven over the live abstentions - the 88.8% where Mercy says "I don't follow" - to ask
whether it already knows what the turn is about.

SCORED ON TEXT-DEPENDENT KINDS ONLY. discourse_probe.py:92-96 warns that last_turn,
focus_history, revision and conflict fire identically for every turn given the same
state, so "has an anchor" is near-vacuous. Only `gap` and `key_match` depend on the text.

    py -3 experiments/frontier/fr_anchors.py

READ-ONLY. Reads src/ and runs/; writes only this directory's out/.

Prereg: experiments/frontier/PREREGISTRATION_LEARN.md
  FR-D1  `gap` fires on <10% of abstentions (it is gated on ASKING turns)
  FR-D2  `key_match` names a key the store genuinely holds on >15% of abstentions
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
sys.path.insert(0, str(REPO / "experiments" / "truth"))

from mercy_v4 import discourse, genesis, residue  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

import tr0_correctness as tr0  # noqa: E402
from tr6_open_keys import classify, pack_lines  # noqa: E402

OUT_ROOT = HERE / "out"
TEXT_DEPENDENT = ("gap", "key_match")
TRUE_CLASSES = ("declared-correct", "open-key-true-strict", "open-key-true-loose")


def cells():
    out = {}
    for p in sorted(REPO.glob("runs/mirror*/*/*/day_*.jsonl")):
        out.setdefault(p.parent, []).append(p)
    return out


def turns_of(paths):
    rows = []
    for p in sorted(paths):
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if "turn" in r:
                    rows.append(r)
    return rows


def snapshot(store):
    return sorted((b.bid, b.key, b.value, b.status) for b in store.by_id.values())


def main() -> int:
    pack = json.loads(tr0.SEED_PACK.read_text(encoding="utf-8"))
    declared, _ = tr0.parse_declared(pack["facts"])
    lines = pack_lines(pack)

    abstentions = 0
    kind_hits = Counter()
    gap_on_asking = 0
    km_true = 0
    km_any = 0
    samples = []
    mutation_ok = True
    restless_nonempty = parked_nonempty = 0
    checked = 0

    for cell, paths in sorted(cells().items()):
        turns = turns_of(paths)
        store = BeliefStore(capacity=4096)
        genesis(store)
        a = Agent(store, speaker="roy")
        recent = []                      # reconstructed: Agent keeps no turn trace
        for i, r in enumerate(turns):
            text = str(r.get("them") or "")
            reply = a.handle(text)
            recent.append({"turn": i, "focus_key": a.focus_key, "cited": []})
            recent[:] = recent[-8:]      # discourse.HISTORY_DEPTH
            if reply.act != "abstain":
                continue
            abstentions += 1

            before = snapshot(store)
            anchors = discourse.anchors(store, a.about, recent, text)
            if snapshot(store) != before:
                mutation_ok = False
            checked += 1

            kinds = set(discourse.kinds(anchors))
            for k in kinds:
                kind_hits[k] += 1
            if "gap" in kinds and discourse.asks(text):
                gap_on_asking += 1

            kms = [x for x in anchors if x.kind == "key_match"]
            if kms:
                km_any += 1
                if any(classify(str(x.key), str(x.value), declared, lines) in TRUE_CLASSES
                       for x in kms):
                    km_true += 1
                    if len(samples) < 12:
                        samples.append({"turn": i, "them": text[:70],
                                        "keys": [(x.key, x.value) for x in kms[:3]]})

            if residue.parked(store, a.about):
                parked_nonempty += 1
            if residue.restless(store):
                restless_nonempty += 1

    print("=" * 84)
    print("FR-D  what discourse.py computes on the turns Mercy abstains on")
    print("=" * 84)
    print("  CONTROL  anchors() mutation-free over %d calls : %s"
          % (checked, "PASS" if mutation_ok else "*** FAIL ***"))
    if not mutation_ok:
        print("  Harness suspect - discourse.anchors mutated the store. Nothing below reads.")
        return 1
    print("  abstentions examined      %d" % abstentions)
    print()
    print("  anchor kind                fired      share   text-dependent?")
    print("  " + "-" * 62)
    for k, n in kind_hits.most_common():
        print("  %-24s %7d   %7.1f%%   %s"
              % (k, n, 100.0 * n / abstentions, "YES" if k in TEXT_DEPENDENT else "no (vacuous)"))
    print()
    print("  residue.parked non-empty  %7d   %5.1f%%" % (parked_nonempty, 100.0*parked_nonempty/abstentions))
    print("  residue.restless non-empty %6d   %5.1f%%" % (restless_nonempty, 100.0*restless_nonempty/abstentions))
    print()

    gap_share = kind_hits["gap"] / abstentions
    km_true_share = km_true / abstentions
    print("  key_match naming a TRUE stored key: %d / %d = %.1f%%"
          % (km_true, abstentions, 100 * km_true_share))
    for s in samples[:8]:
        print("     t%-4d %r" % (s["turn"], s["them"]))
        print("            -> %s" % s["keys"])
    print()

    fr_d1 = gap_share < 0.10
    fr_d2 = km_true_share > 0.15
    print("=" * 84)
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 84)
    print("  FR-D1  gap fires on <10%% of abstentions      %-6s   %.1f%%"
          % ("HELD" if fr_d1 else "BROKEN", 100 * gap_share))
    print("  FR-D2  key_match names a TRUE key >15%%       %-6s   %.1f%%"
          % ("HELD" if fr_d2 else "BROKEN", 100 * km_true_share))
    print()
    print("  `recent` is RECONSTRUCTED during replay (Agent keeps no turn trace and")
    print("  Session holds a scalar focus_key, not a ring). `_from_key_match` is exact")
    print("  token intersection and will not connect 'work' to `job` - reported as the")
    print("  baseline its own docstring says it is, never beaten.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-anchors-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "FR_D_dead_systems_census",
        "abstentions": abstentions, "mutation_free": mutation_ok,
        "kind_hits": dict(kind_hits),
        "gap_share": gap_share, "gap_on_asking_turns": gap_on_asking,
        "key_match_any": km_any, "key_match_true": km_true,
        "key_match_true_share": km_true_share,
        "residue_parked_nonempty": parked_nonempty,
        "residue_restless_nonempty": restless_nonempty,
        "samples": samples,
        "scored": {"FR-D1": fr_d1, "FR-D2": fr_d2},
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
