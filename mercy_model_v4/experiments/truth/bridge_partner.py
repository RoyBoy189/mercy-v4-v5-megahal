"""Bridge — is the 1B partner why Mercy fails, or is it flattering Mercy?

Run after the operator asked to switch to a cloud model, because the 1B was
"giving me a headache". A fair question: `llama3.2:1b` loops (CB1: distinct
ratio to 15%, streaks to 38), 53.8% of MA1's measured topic-gaps are the same
sentence twice running, and 30.3% of key mentions are it echoing Mercy.

But TR0 already found the facts WERE said -- the value of 5-6 of 7 declared
facts, in every cell -- and Mercy caught one. So the prediction this settles is
the uncomfortable one:

    llama3.2:1b writes the easiest English that exists ("i live in leeds").
    A fluent partner writes "been in leeds since the phd", which abstains.
    ABSTENTION SHOULD GO UP WITH A BETTER PARTNER, NOT DOWN.

One cell each, identical everything but the partner: same seed pack (sha
bb01af7412856cbb), same `--persona seed`, same `--seed 20260913`, same 40 turns,
day 0 only so no state carries in.

    py -3 experiments/truth/bridge_partner.py --a <dir> --b <dir>
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parents[1]
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(HERE))

from tr0_correctness import (SEED_PACK, judge, parse_declared,  # noqa: E402
                             toks)


def load(day_path: Path):
    rows = [json.loads(l) for l in day_path.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    turns = [r for r in rows if "them" in r]
    end = next((r for r in rows if r.get("kind") == "day_end"), {})
    return turns, end


def streak(seq):
    best = cur = 1 if seq else 0
    for i in range(1, len(seq)):
        cur = cur + 1 if seq[i] == seq[i - 1] else 1
        best = max(best, cur)
    return best


def profile(day_path: Path, declared):
    turns, end = load(day_path)
    acts = [t.get("act") or "" for t in turns]
    them = [t.get("them") or "" for t in turns]
    mercy = [t.get("mercy") or "" for t in turns]

    blocks = []
    for lo in range(0, len(turns), 10):
        chunk = acts[lo:lo + 10]
        if chunk:
            blocks.append((lo, round(sum(1 for a in chunk if a == "abstain")
                                     / len(chunk), 3)))

    said_strict, said_loose = set(), set()
    for t in them:
        tt = toks(t)
        for dk, dv in declared.items():
            if toks(dv) <= tt:
                said_loose.add(dk)
                if toks(dk) <= tt:
                    said_strict.add(dk)

    beliefs = [b for b in end.get("belief_snapshot", [])
               if str(b.get("subject", "")).startswith("user:")]
    verdicts = Counter()
    rows = []
    for b in beliefs:
        v, hit = judge(b, declared)
        verdicts[v] += 1
        rows.append((b["key"], b["value"], v, b.get("confidence")))

    return {
        "spec": next((r.get("partner_spec") for r in
                      [json.loads(l) for l in day_path.read_text(encoding="utf-8").splitlines() if l.strip()]
                      if r.get("kind") == "day_open"), "?"),
        "turns": len(turns),
        "abstain": round(sum(1 for a in acts if a == "abstain") / max(len(acts), 1), 3),
        "blocks": blocks,
        "partner_distinct": round(len(set(them)) / max(len(them), 1), 3),
        "partner_streak": streak(them),
        "mercy_distinct": round(len(set(mercy)) / max(len(mercy), 1), 3),
        "mercy_streak": streak(mercy),
        "said_strict": sorted(said_strict),
        "said_loose": sorted(said_loose),
        "beliefs": rows,
        "verdicts": dict(verdicts),
        "mean_words": round(sum(len(t.split()) for t in them) / max(len(them), 1), 1),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default="runs/mirror-20260913T042916Z/seed/rep0")
    ap.add_argument("--b", default="runs/bridge-cloud/seed/rep0")
    args = ap.parse_args()

    pack = json.loads(SEED_PACK.read_text(encoding="utf-8"))
    declared, _ = parse_declared(pack["facts"])

    A = profile(MERCY / args.a / "day_00.jsonl", declared)
    B = profile(MERCY / args.b / "day_00.jsonl", declared)

    print("=" * 78)
    print("BRIDGE - SAME DAY 0, SAME SEED PACK, SAME SEED. ONLY THE PARTNER DIFFERS.")
    print("=" * 78)
    print("  A  %s" % A["spec"])
    print("  B  %s" % B["spec"])
    print()
    print("  %-34s %14s %14s" % ("", "A", "B"))
    for label, k in [("turns", "turns"),
                     ("ABSTENTION RATE", "abstain"),
                     ("partner distinct-reply ratio", "partner_distinct"),
                     ("partner longest identical streak", "partner_streak"),
                     ("partner mean words/turn", "mean_words"),
                     ("mercy distinct-reply ratio", "mercy_distinct"),
                     ("mercy longest identical streak", "mercy_streak")]:
        print("  %-34s %14s %14s" % (label, A[k], B[k]))

    print()
    print("  abstention by 10-turn block")
    print("  %-34s %14s %14s" % ("", "A", "B"))
    for i in range(max(len(A["blocks"]), len(B["blocks"]))):
        a = A["blocks"][i][1] if i < len(A["blocks"]) else "-"
        b = B["blocks"][i][1] if i < len(B["blocks"]) else "-"
        print("  %-34s %14s %14s" % ("turns %d-%d" % (i * 10, i * 10 + 9), a, b))

    print()
    print("  declared facts the PARTNER uttered (of %d)" % len(declared))
    print("    A  key+value %d %s   value only %d %s"
          % (len(A["said_strict"]), A["said_strict"] or "-",
             len(A["said_loose"]), A["said_loose"] or "-"))
    print("    B  key+value %d %s   value only %d %s"
          % (len(B["said_strict"]), B["said_strict"] or "-",
             len(B["said_loose"]), B["said_loose"] or "-"))

    print()
    print("  what Mercy STORED by end of day 0")
    for tag, P in (("A", A), ("B", B)):
        print("    %s  %s" % (tag, P["verdicts"] or "nothing"))
        for k, v, verdict, c in P["beliefs"]:
            print("         %-16s = %-34r %-10s c=%s" % (k, str(v)[:32], verdict, c))

    print()
    print("=" * 78)
    up = B["abstain"] > A["abstain"]
    print("PREDICTION (frozen in this file's docstring before the run):")
    print("  a better partner RAISES abstention -> %s   (%.3f -> %.3f)"
          % ("HELD" if up else "BROKEN", A["abstain"], B["abstain"]))
    print("=" * 78)

    (HERE / "out").mkdir(exist_ok=True)
    (HERE / "out" / "bridge.json").write_text(
        json.dumps({"A": A, "B": B, "prediction_abstention_rises": up},
                   indent=2, default=str), encoding="utf-8")
    print("receipt: %s" % (HERE / "out" / "bridge.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
