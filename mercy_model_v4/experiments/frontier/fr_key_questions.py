"""FR-C — the key-shaped questions Mercy already asks, and throws the answers away.

Two replies in the live tree ask the speaker WHICH KEY something belongs to, and both
carry `ops["key"] = None` and arm no slot, so the answer is structurally unconsumable:

  agent.py:512-516  "<Value> is recorded under several things (a, b) — which one?"
  agent.py:530      "Which thing is wrong? Name it and I'll fix it."

This is the cheapest possible evidence about key-asking: the question is already being
posed live and the next turn is already recorded. Nothing new is built and nothing is
proposed - this counts what happened.

    py -3 experiments/frontier/fr_key_questions.py

PURE LOG READ. Touches no store, no model, no source. Reads runs/**/day_*.jsonl only.

Prereg: experiments/frontier/PREREGISTRATION_LEARN.md (frozen before this ran).
  FR-C1 - the two fire >=10 times across all runs/, and >=3 get a next partner turn
          that names a key Mercy holds or could hold.
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "truth"))

import tr0_correctness as tr0  # noqa: E402

OUT_ROOT = HERE / "out"

#: The two unconsumable key-questions, matched on their invariant prose.
SEVERAL = re.compile(r"recorded under several things", re.I)
WHICH_THING = re.compile(r"which thing is wrong", re.I)

#: The canonical conversational vocabulary `_maybe_ask` itself uses (agent.py:664-665),
#: plus the declared seed-pack keys. Used only to ask "does the reply name a key?"
CANON_KEYS = {"name", "city", "hobby", "favorite color", "favorite coffee",
              "job", "work", "pet", "birthday"}

_TOK = re.compile(r"[a-z][a-z'-]{2,}")


def day_files():
    return sorted(REPO.glob("runs/*/*/*/day_*.jsonl"))


def turns_of(path):
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        if "turn" in r:
            out.append(r)
    return out


def main() -> int:
    pack = json.loads(tr0.SEED_PACK.read_text(encoding="utf-8"))
    declared, _ = tr0.parse_declared(pack["facts"])
    key_vocab = set(CANON_KEYS)
    for k in declared:
        key_vocab.update(_TOK.findall(str(k).lower()))
    key_vocab = {k for k in key_vocab if len(k) > 2}

    hits = []
    total_turns = 0
    for f in day_files():
        turns = turns_of(f)
        total_turns += len(turns)
        for i, r in enumerate(turns):
            m = str(r.get("mercy") or "")
            kind = ("several" if SEVERAL.search(m)
                    else "which_thing" if WHICH_THING.search(m) else None)
            if not kind:
                continue
            nxt = turns[i + 1] if i + 1 < len(turns) else None
            reply = str(nxt.get("them") or "") if nxt else ""
            toks = set(_TOK.findall(reply.lower()))
            named = sorted(toks & key_vocab)
            hits.append({
                "run": f.parts[-4], "cell": "%s/%s" % (f.parts[-3], f.parts[-2]),
                "day": r.get("day"), "turn": r.get("turn"), "kind": kind,
                "them": str(r.get("them") or ""), "mercy": m,
                "ops_key": (r.get("ops") or {}).get("key", "<no ops>"),
                "next_them": reply,
                "next_act": (nxt or {}).get("act"),
                "names_key": named,
            })

    n = len(hits)
    by_kind = Counter(h["kind"] for h in hits)
    answered = [h for h in hits if h["names_key"]]
    print("=" * 86)
    print("FR-C  key-shaped questions with an unconsumable answer")
    print("=" * 86)
    print("  turns scanned            %d" % total_turns)
    print("  key-question firings     %d   %s" % (n, dict(by_kind)))
    print("  ops.key on those turns   %s"
          % dict(Counter(str(h["ops_key"]) for h in hits)))
    print("  next turn names a key    %d" % len(answered))
    print()

    if hits:
        print("  EVERY FIRING, WITH WHAT CAME BACK")
        print("  " + "-" * 82)
        for h in hits:
            print("  [%s d%s t%s] %s" % (h["kind"], h["day"], h["turn"], h["cell"]))
            print("     them   : %r" % h["them"][:72])
            print("     mercy  : %r" % h["mercy"][:72])
            print("     next   : %r   act=%s" % (h["next_them"][:72], h["next_act"]))
            print("     names a key: %s" % (h["names_key"] or "-"))
            print()

    fr_c1 = n >= 10 and len(answered) >= 3
    print("=" * 86)
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 86)
    print("  FR-C1  fires >=10 AND >=3 replies name a key   %-6s   fired %d, named %d"
          % ("HELD" if fr_c1 else "BROKEN", n, len(answered)))
    print()
    print("  Both questions carry ops.key=None and arm no slot: whatever came back,")
    print("  the shipped tree could not have consumed it.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-keyq-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "FR_C_unconsumable_key_questions",
        "turns_scanned": total_turns, "firings": n, "by_kind": dict(by_kind),
        "replies_naming_a_key": len(answered), "key_vocab": sorted(key_vocab),
        "hits": hits, "scored": {"FR-C1": fr_c1},
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
