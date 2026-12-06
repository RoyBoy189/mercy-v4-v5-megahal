"""F2a — is the record ever informative about the key?

Record-conditioning can only help when the key is ALREADY held. A first mention
has nothing to condition on. So: across real conversations, what share of
belief-bearing utterances concern a key mentioned EARLIER in the same session?

STOP (preregistered): < 25% -> the record is usually empty on the key that
matters, and conditioning is a niche optimisation rather than the mechanism.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))


def sessions():
    """(name, [ops-bearing turns in order]) for every real transcript."""
    out = []
    for p in sorted((REPO / "experiments" / "dialogue").glob("log-*.jsonl")):
        rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()
                if l.strip()]
        turns = [r for r in rows if "turn" in r]
        if turns:
            out.append((p.name, turns))
    for p in sorted(REPO.glob("*.traces.jsonl")):
        rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()
                if l.strip()]
        out.append((p.name, rows))
    return out


def main() -> int:
    total = repeat = 0
    per_session = []
    for name, turns in sessions():
        seen: set = set()
        n = r = 0
        for t in turns:
            ops = t.get("ops")
            if not ops or not isinstance(ops, dict):
                continue
            key = ops.get("key")
            if not key:
                continue
            n += 1
            if key in seen:
                r += 1
            seen.add(key)
        if n:
            per_session.append((name, n, r))
            total += n
            repeat += r

    print("F2a — does a belief-bearing turn concern an ALREADY-HELD key?\n")
    print(f"{'session':58s} {'keyed turns':>11s} {'repeat':>7s} {'share':>7s}")
    for name, n, r in per_session:
        print(f"  {name[:56]:56s} {n:11d} {r:7d} {r/n:6.0%}")
    share = repeat / total if total else 0.0
    print(f"\n  TOTAL  keyed turns {total}   on an already-held key {repeat} = {share:.1%}")
    print(f"  STOP CONDITION: < 25%")
    print(f"  VERDICT: {'PROCEED' if share >= 0.25 else 'STOP'}")

    dest = Path(__file__).resolve().parent / "f2a_results.json"
    dest.write_text(json.dumps(
        {"keyed_turns": total, "on_held_key": repeat, "share": share,
         "stop_condition": 0.25,
         "verdict": "PROCEED" if share >= 0.25 else "STOP",
         "per_session": [{"session": n, "keyed": k, "repeat": r}
                         for n, k, r in per_session]},
        indent=2, sort_keys=True), encoding="utf-8")
    print(f"\nwrote {dest.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
