"""F2b — does the RECORD beat a prior at picking the key?

The component we don't have: given an utterance the rules missed and a value
candidate, decide WHICH KEY it belongs to, using the belief record.

TEST DESIGN (the honest one): replay real conversations in order. For each turn
the rules DID understand -- so gold (key, value) is known -- pretend the rules
missed it, hand the ranker only the value plus the record built from EARLIER
turns, and ask whether it recovers the key.

This uses real sequences and real gold, and never lets the ranker see the turn
it is being scored on.

BASELINES, fixed in the prereg before any number:
  uniform            1 / |keys seen so far|
  most-frequent-key  the key mentioned most often so far
Record-ranking must beat BOTH or it adds nothing over a prior.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import perception as P  # noqa: E402


class Record:
    """What the being holds, built turn by turn."""

    def __init__(self) -> None:
        self.values: dict[str, set[str]] = {}     # key -> canonical values
        self.mentions: Counter = Counter()        # key -> times mentioned
        self.order: list[str] = []                # keys, most recent last

    def add(self, key: str, value: str) -> None:
        self.values.setdefault(key, set()).add(P.canonical_key(value))
        self.mentions[key] += 1
        if key in self.order:
            self.order.remove(key)
        self.order.append(key)

    def rank(self, value: str) -> list[tuple[str, float]]:
        """Score every known key for this value. Higher is better."""
        cv = P.canonical_key(value)
        out = []
        for i, key in enumerate(self.order):
            score = 0.0
            if cv in self.values.get(key, ()):        # this exact value lives here
                score += 10.0
            score += 1.0 * (i + 1) / len(self.order)  # recency
            score += 0.25 * self.mentions[key]        # how often discussed
            out.append((key, score))
        return sorted(out, key=lambda kv: -kv[1])


def sessions():
    out = []
    for p in sorted((REPO / "experiments" / "dialogue").glob("log-*.jsonl")):
        rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()
                if l.strip()]
        turns = [r for r in rows if "turn" in r]
        if turns:
            out.append((p.name, turns))
    for p in sorted(REPO.glob("*.traces.jsonl")):
        out.append((p.name, [json.loads(l) for l in
                             p.read_text(encoding="utf-8").splitlines() if l.strip()]))
    return out


def main() -> int:
    n = rec_hit = mfk_hit = uni_sum = 0
    rec_top3 = 0
    for _, turns in sessions():
        record = Record()
        for t in turns:
            ops = t.get("ops")
            if not isinstance(ops, dict):
                continue
            key, value = ops.get("key"), ops.get("value")
            if not key or not value:
                continue
            if record.order:                       # only scoreable once non-empty
                n += 1
                ranked = record.rank(value)
                if ranked and ranked[0][0] == key:
                    rec_hit += 1
                if key in [k for k, _ in ranked[:3]]:
                    rec_top3 += 1
                mfk = record.mentions.most_common(1)[0][0]
                if mfk == key:
                    mfk_hit += 1
                uni_sum += 1.0 / len(record.order)
            record.add(key, value)

    print("F2b — can the record pick the key, given only the value?\n")
    print(f"  scoreable turns (record non-empty): {n}\n")
    print(f"  {'method':22s} {'top-1':>8s}")
    print(f"  {'uniform (expected)':22s} {uni_sum/n:8.1%}")
    print(f"  {'most-frequent-key':22s} {mfk_hit/n:8.1%}")
    print(f"  {'RECORD ranking':22s} {rec_hit/n:8.1%}")
    print(f"  {'RECORD top-3':22s} {rec_top3/n:8.1%}")
    beats = rec_hit / n > max(mfk_hit / n, uni_sum / n)
    print(f"\n  must beat BOTH baselines -> {'PASS' if beats else 'FAIL'}")

    dest = Path(__file__).resolve().parent / "f2b_results.json"
    dest.write_text(json.dumps({
        "n": n, "uniform": uni_sum / n, "most_frequent_key": mfk_hit / n,
        "record_top1": rec_hit / n, "record_top3": rec_top3 / n,
        "beats_both_baselines": beats}, indent=2, sort_keys=True), encoding="utf-8")
    print(f"wrote {dest.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
