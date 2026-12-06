"""OBJ — can Mercy learn what counts as a key FROM THE PARTNER, rather than from a list?

    py -3 experiments/frontier/fr_objection.py <run_dir> [<run_dir> ...]

THE CORRECTION THIS INSTRUMENT EXISTS FOR. The GARBAGE bake-off proposed six filters --
a stoplist, a corpus oracle, a cloud judge -- each of which puts the standard for "is this
a key" OUTSIDE Mercy. Roy's objection: Mercy is supposed to work that out itself, through
the same preference channel that already holds `prefers:<behaviour> = less` as a SELF
belief. What counts as a thing-it-can-know-about-you is part of an identity, not a gate
bolted in front of one.

That is only possible if the signal exists. This measures whether it does.

LABEL-FREE BY CONSTRUCTION, and that is the point. The bake-off died because neither
candidate label survived contact:

    CORRECTED/REAFFIRMED   labels VALUE revision, not key quality. `city` appears 11x
                           CORRECTED and 4x REAFFIRMED and is a perfectly good key;
                           `yeah that s it` is REAFFIRMED 3x and is junk.
    partner says "my <k>"  13 of 15 were ECHOES of Mercy's own prior reply -- the same
                           contamination the mirror study documented.

So this asks nothing about which keys are junk. It asks whether the partner's reaction
DEPENDS on the key at all. If reactions are uniform across keys, there is nothing to learn
from, whatever the truth about any individual key.

BASELINE ALREADY MEASURED, on the 1B: after Mercy stored a junk key, 0 of 40 following
turns showed any objection. The partner answered "gotta garden." It does not notice.
"""
from __future__ import annotations

import glob
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for p in (REPO / "src", HERE):
    sys.path.insert(0, str(p))

from mercy_v4 import preferences  # noqa: E402
from fr_inquiry_outcome import turns, FRUSTRATED  # noqa: E402

#: The partner disputing the CATEGORY rather than the value. This is the signal a
#: key-standard could be learned from: not "that's wrong" (which is about the value) but
#: "that isn't a thing you can know about me".
DISPUTE = re.compile(
    r"\bwhat do you mean\b"
    r"|\b(that|that's|thats|it)\s*(is|s)?\s*not\s+(a|an|even)\b"
    r"|\bthere'?s no such\b"
    r"|\bi never said\b|\bi didn'?t say\b"
    r"|\bthat'?s not (a )?(thing|word|real)\b"
    r"|\bwhy would (i|you) (have|say)\b"
    r"|\bmakes no sense\b|\bdoesn'?t make sense\b"
    r"|\bgibberish\b|\bnonsense\b", re.I)


def stores(rows):
    """(index, key) for every turn where Mercy recorded something about the speaker."""
    out = []
    for i, r in enumerate(rows):
        ops = r.get("ops") or {}
        if ops.get("op") == "observe" and ops.get("key"):
            out.append((i, str(ops["key"])))
    return out


def analyse(rows, label):
    st = stores(rows)
    per_key = defaultdict(lambda: [0, 0])          # key -> [reactions, events]
    tot = Counter()
    examples = []
    for i, k in st:
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        if nxt is None:
            continue
        t = nxt["them"]
        frus = bool(FRUSTRATED.search(t))
        disp = bool(DISPUTE.search(t))
        pref = bool(preferences.read(t))
        reacted = frus or disp or pref
        tot["events"] += 1
        tot["reacted"] += reacted
        tot["frustrated"] += frus
        tot["disputed"] += disp
        tot["preference"] += pref
        per_key[k][1] += 1
        per_key[k][0] += reacted
        if disp and len(examples) < 6:
            examples.append((k, " ".join(t.split())[:64]))

    n = tot["events"] or 1
    print()
    print("  %s" % label)
    print("     stores followed by a partner turn   %d" % tot["events"])
    print("     ...any objection                    %3d  (%.1f%%)"
          % (tot["reacted"], 100.0 * tot["reacted"] / n))
    print("     ...frustration marker               %3d  (%.1f%%)"
          % (tot["frustrated"], 100.0 * tot["frustrated"] / n))
    print("     ...DISPUTES THE CATEGORY            %3d  (%.1f%%)   <- the learnable one"
          % (tot["disputed"], 100.0 * tot["disputed"] / n))
    print("     ...behavioural directive            %3d  (%.1f%%)"
          % (tot["preference"], 100.0 * tot["preference"] / n))

    # Does reaction DEPEND on the key? Label-free: compare keys with >=3 events.
    busy = {k: v for k, v in per_key.items() if v[1] >= 3}
    if busy:
        rates = sorted((v[0] / float(v[1]), k, v[1]) for k, v in busy.items())
        spread = rates[-1][0] - rates[0][0]
        print("     keys with >=3 stores: %d   reaction-rate spread %.2f"
              % (len(busy), spread))
        print("       lowest  %.2f  %s (n=%d)" % rates[0])
        print("       highest %.2f  %s (n=%d)" % rates[-1])
        print("       -> a spread near 0 means the reaction carries NO information about")
        print("          which key was stored, and nothing can be learned from it.")
    for k, t in examples:
        print("       DISPUTE after %-20s %r" % (k, t))
    return tot


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__.splitlines()[2])
        return 1
    print("=" * 78)
    print("OBJ — does the partner's reaction depend on the key Mercy stored?")
    print("Label-free: asks nothing about which keys are junk.")
    print("=" * 78)
    for d in sys.argv[1:]:
        rows = []
        for p in sorted(glob.glob(str(Path(d) / "*.jsonl"))):
            rows.extend(turns(p))
        if rows:
            analyse(rows, "%s   (%d turns)" % (Path(d).name, len(rows)))
    print()
    print("  Baseline, 1B: 0 of 40 objections after a junk key. It does not notice.")
    print("  If a partner never objects, Mercy cannot learn a key standard from it —")
    print("  which is a fact about the PARTNER, not about the mechanism.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
