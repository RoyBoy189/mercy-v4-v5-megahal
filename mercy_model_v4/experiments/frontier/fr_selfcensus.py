"""SELF-CENSUS — what does Mercy's first person consist of, and what of it fires?

Design frozen in PREREGISTRATION_SELFCENSUS.md before this file existed and before any
channel had been counted.

    py -3 experiments/frontier/fr_selfcensus.py

ZERO metered calls; must never import urllib.request. NO `src/` change, and NO
instrumentation added to the agent — this observes existing outputs only. A channel that
cannot be seen from outside is reported UNOBSERVABLE, never estimated.

WHY. Every gate failure in this repo is intake or instrumentation; the store has never
failed one. So: the store adjudicates, but what is Mercy's FIRST PERSON made of? 46 `SELF`
references exist in agent.py and nobody has measured which do anything.

THE OCCASION. `PolicyState.get(speaker, behavior)` has one axis -- whose preference -- and
none for whose CONDUCT, so "i need to stop repeating" (the partner about themself) lands as
a policy governing Mercy. Two text-level person guards were measured net-negative on 5,367
utterances tonight. The structural fix is a subject on the conduct channel, but that is only
worth building if the first person it joins is coherent.

FREQUENCY IS NOT IMPORTANCE (prereg S4, predicted to fail). Channel 1 fires on nearly every
reply and changes nothing held; channel 5 fires rarely and is why `logic = the roaster` was
caught. Do not rank by count. The ablation is the follow-up.
"""
from __future__ import annotations

import collections
import glob
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
WORKSPACE = REPO.parent
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import BeliefStore, genesis, perception, view  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.subject import SELF  # noqa: E402

#: Channel 1 renders "my" where a second-person subject would render "your".
_MINE = re.compile(r"\bmy\b", re.I)


def corpora():
    """Every archived conversational corpus, newest naming first."""
    pats = [
        (REPO / "experiments/frontier/out", "*/*.jsonl"),
        (WORKSPACE / "adaptive_conversation_pilot_20260920/runs", "*/turns.jsonl"),
        (REPO / "experiments/live_pilot/runs", "*/*/*.jsonl"),
        (REPO / "experiments/mirror/out", "*/*.jsonl"),
        (REPO / "experiments/asking_live/out", "*/*.jsonl"),
    ]
    out = []
    for root, pat in pats:
        if root.exists():
            out.extend(sorted(glob.glob(str(root / pat))))
    return out


def utterances():
    """(source, text) for every partner turn on disk."""
    for f in corpora():
        try:
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    r = json.loads(line)
                    t = r.get("them") or r.get("input") or ""
                    if t:
                        yield os.path.basename(os.path.dirname(f)), str(t)
        except Exception:
            continue


def main() -> int:
    fires = collections.Counter()
    seen = 0
    unobservable = {
        4: "blame/credit of premise rules — needs a premise_bid on the turn, not logged",
        6: "divergence note — needs a core key held AND a diverging user belief mid-run",
    }

    # replay: a fresh being per corpus file keeps sessions honest
    per_source = collections.Counter()
    store = BeliefStore(capacity=512)
    genesis(store)
    agent = Agent(store, hint=False, speaker="roy")
    last_src = None

    for src, text in utterances():
        if src != last_src:                       # new conversation -> new being
            store = BeliefStore(capacity=512)
            genesis(store)
            agent = Agent(store, hint=False, speaker="roy")
            last_src = src
        seen += 1
        per_source[src] += 1

        # -- channels observable from the TEXT alone, before handling
        if perception.self_assertion(text) is not None:
            fires[2] += 1
        if perception.teaching(text) is not None:
            fires[3] += 1
        if perception.self_query(text) is not None:
            fires[8] += 1

        reply = agent.handle(text)

        # -- channels observable from the REPLY / ops
        if reply.text and _MINE.search(reply.text):
            fires[1] += 1
        ops = reply.ops or {}
        if ops.get("op") == "dispute" and ops.get("about") == "self":
            fires[5] += 1
        if reply.act and str(reply.act).startswith("self:"):
            fires[7] += 1

    # -- what does the being actually HOLD about itself at the end?
    held_self = [b for b in store.by_id.values()
                 if b.subject == SELF and b.status == "VALIDATED"]
    core = view.held_by_constitution(store, SELF)

    NAMES = {1: "pronoun rendering ('my')", 2: "self-assertion routing",
             3: "learned patterns as SELF competence", 4: "blame/credit of premise rules",
             5: "dispute about self", 6: "divergence note vs a core key",
             7: "self-report / introspection", 8: "query subject resolution"}

    print("=" * 78)
    print("SELF-CENSUS — PREREGISTRATION_SELFCENSUS.md, frozen before this instrument")
    print("and before any channel was counted.  Counts, NOT importance (S4).")
    print("=" * 78)
    print()
    print("  partner turns replayed : %d   across %d conversations"
          % (seen, len(per_source)))
    print()
    print("  %-3s %-40s %8s %8s" % ("#", "channel", "fires", "% turns"))
    print("  " + "-" * 62)
    for ch in range(1, 9):
        if ch in unobservable:
            print("  %-3d %-40s %8s   %s" % (ch, NAMES[ch][:40], "UNOBS", ""))
            continue
        n = fires[ch]
        print("  %-3d %-40s %8d %7.2f%%" % (ch, NAMES[ch][:40], n, 100.0 * n / max(1, seen)))
    print()
    for ch, why in unobservable.items():
        print("  UNOBSERVABLE %d: %s" % (ch, why))

    epistemic = sum(fires[c] for c in (2, 3, 5, 7, 8))
    print()
    print("  channel 1 (rendering)          %d" % fires[1])
    print("  channels 2,3,5,7,8 (epistemic) %d" % epistemic)

    print()
    print("  what the being HOLDS about itself at the end of the last conversation:")
    print("     VALIDATED SELF beliefs : %d" % len(held_self))
    print("     of which constitutional: %d" % len(core))
    noncore = [b for b in held_self if b not in core]
    for b in noncore[:10]:
        print("        %s = %r" % (b.key[:34], str(b.value)[:30]))
    if not noncore:
        print("        (none beyond the constitution)")

    print()
    print("=" * 78)
    print("  S1  some channel fires ZERO times     %s"
          % ("HELD  " if any(fires[c] == 0 for c in (1, 2, 3, 5, 7, 8)) else "BROKEN"))
    print("  S2  rendering > all others combined   %s   (%d vs %d)"
          % ("HELD  " if fires[1] > epistemic else "BROKEN", fires[1], epistemic))
    print("  S3  dispute-about-self under 1%%       %s   (%.2f%%)"
          % ("HELD  " if 100.0 * fires[5] / max(1, seen) < 1.0 else "BROKEN",
             100.0 * fires[5] / max(1, seen)))
    print()
    print("  S4 was PREDICTED TO FAIL: frequency is NOT load-bearing. Channel 1 fires")
    print("     constantly and changes nothing held; channel 5 fires rarely and is why")
    print("     `logic = the roaster` was caught. Do not rank by count. The ablation")
    print("     (experiments/causal/ablations.py's device) is the follow-up.")
    print()
    print("  S5 counter: if the first person is mostly channel 1, then adding a conduct")
    print("     axis to PolicyState joins a first person that is largely RENDERING —")
    print("     an argument against that schema change, not for it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
