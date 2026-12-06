"""E2 — do the 8 discourse-state turns gain a computable anchor?

Preregistered in `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` §7a Amendment 2.
Predictions (frozen): >= 7 of 8 state turns gain a SPECIFIC anchor; the miss is
"I had a rough day at work" (token overlap cannot connect "work" -> the stored key
"job"); every demo reply scores SER 0.

What is and is not being claimed
--------------------------------
This measures anchor AVAILABILITY. An anchor is not a reply — turning one into a
reply needs a frame, and frames are the speaker line's. The demo frames below are
throwaway, live only in this file, and exist to show the anchor->reply step is real
and grounded. **Nothing here claims the speaker's 35% has moved.**

The bucket test
---------------
E6 split the deflects into 8 needing discourse STATE and 9 needing new FRAMES. If
that split is real, the two buckets should differ in WHICH anchor kinds fire —
state turns anchoring on the conversation (`last_turn`, `focus_history`), frame
turns only on the store (`gap`, `speaker`, `core`). If both buckets look the same,
the split is a story and this probe should say so.

    py -3 experiments/generator/discourse_probe.py
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List

MERCY = Path(__file__).resolve().parents[2]
ROOT = MERCY.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mercy_v4 import discourse                      # noqa: E402
from mercy_v4.layer import BeliefLayer              # noqa: E402
from mercy_speaker.speaker import Speaker           # noqa: E402

import ser as ser_mod                               # noqa: E402

USER = "user:roy"

#: A conversation that builds real state — beliefs, a revision, a focus history.
SETUP = [
    "my name is Roy",
    "my favorite color is teal",
    "actually, it's jade",
    "my job is research",
    "my city is oslo",
]

STATE_TURNS = [
    ("continuation", "yeah, exactly"),
    ("continuation", "go on"),
    ("continuation", "hmm, interesting"),
    ("continuation", "right"),
    ("continuation", "makes sense"),
    ("episodic", "I had a rough day at work"),
    ("episodic", "tell me about our last conversation"),
    ("episodic", "remember when I mentioned the deadline?"),
]

FRAME_TURNS = [
    ("opinion", "what do you think about jazz?"),
    ("opinion", "do you like my idea?"),
    ("opinion", "should I take the job?"),
    ("opinion", "is that a good name for a cat?"),
    ("opinion", "what would you do?"),
    ("emotional", "I'm feeling pretty low today"),
    ("emotional", "that's frustrating"),
    ("emotional", "I'm really excited about this"),
    ("emotional", "ugh, I'm exhausted"),
]

#: THROWAWAY demo frames — one per specific anchor kind. They interpolate ONLY
#: anchor fields, so SER 0 is structural. These are not production frames and do
#: not belong in `mercy_speaker/lexicon.py`.
DEMO = {
    "last_turn":     "Right — we were on your {key}.",
    "focus_history": "Before that we were talking about your {key}.",
    "revision":      "You changed your mind about {key} — it was {value}.",
    "gap":           "I don't have anything on {key}.",
    "key_match":     "Is this about your {key}? I have {value}.",
    "conflict":      "Your {key} is still unsettled — {value} is on record too.",
}


#: Anchors that depend on THIS TURN'S TEXT. The rest (`last_turn`,
#: `focus_history`, `revision`, `conflict`) are properties of conversational state
#: and fire identically for every turn — so they cannot discriminate between turns
#: and must be reported separately from the ones that can.
TEXT_DEPENDENT = frozenset({"gap", "key_match"})

#: Which anchor to realize when several fire: turn-specific first.
PREFERENCE = ["gap", "key_match", "last_turn", "focus_history",
              "revision", "conflict"]


def pick(spec):
    for kind in PREFERENCE:
        for a in spec:
            if a.kind == kind:
                return a
    return spec[0] if spec else None


def realize(a: discourse.Anchor) -> str:
    f = DEMO[a.kind]
    return f.replace("{key}", str(a.key or "")).replace("{value}", str(a.value or ""))


def frame_words(a: discourse.Anchor) -> set:
    """The literal words of the demo frame that realized this anchor.

    `ser.score`'s `added` detector licenses words from `agent.py`'s templates,
    which know nothing about these throwaway demo frames. Scoring against it
    would count every demo connective as hallucination — using the instrument
    outside its validated domain. So `added` is not read here; only `missed` is,
    which needs no lexicon.
    """
    import re as _re
    return set(_re.findall(r"[a-z]+", DEMO[a.kind].lower()))


def build():
    layer = BeliefLayer.genesis(about=USER)
    speaker = Speaker(layer, run_seed=20260906)
    for t in SETUP:
        speaker.hear(t)
    return layer, speaker


def snapshot(store) -> tuple:
    return tuple(sorted(b.snapshot() for b in store.by_id.values()))


def main() -> None:
    print("=" * 74)
    print("E2 · DISCOURSE ANCHORS")
    print("=" * 74)
    layer, speaker = build()
    store = layer.store
    recent = list(speaker.trace)
    print(f"setup: {len(SETUP)} turns  ->  {len(store.by_id)} beliefs, "
          f"{len(recent)} trace records")

    # ------------------------------------------------- CONTROL: mutation-free
    before = snapshot(store)
    for _c, t in STATE_TURNS + FRAME_TURNS:
        discourse.anchors(store, USER, recent, t)
    after = snapshot(store)
    print(f"\nCONTROL — anchors() mutation-free : "
          f"{'PASS' if before == after else 'FAIL'}")
    if before != after:
        print("  store changed; every number below is void.")
        return

    # ------------------------------------------------------- the 8 state turns
    print()
    print("-" * 74)
    print("THE 8 STATE-DEPENDENT TURNS")
    print("-" * 74)
    hits = td_hits = 0
    missed_total = slots_total = 0
    state_kinds = Counter()
    for cat, text in STATE_TURNS:
        found = discourse.anchors(store, USER, recent, text)
        spec = discourse.specific(found)
        td = [a for a in spec if a.kind in TEXT_DEPENDENT]
        state_kinds.update(discourse.kinds(spec))
        if spec:
            hits += 1
        if td:
            td_hits += 1
        mark = "TEXT-DEP" if td else ("state-only" if spec else "  none  ")
        print(f"  [{mark:10}] [{cat}] {text!r}")
        a = pick(spec)
        if a is not None:
            reply = realize(a)
            plan = {k: v for k, v in
                    (("key", a.key), ("value", a.value)) if v}
            r = ser_mod.score(plan, reply)
            missed_total += r.missed
            slots_total += r.slots
            print(f"      kinds : {', '.join(discourse.kinds(spec))}")
            print(f"      demo  : {reply!r}   missed={r.missed}/{r.slots}")
        else:
            print(f"      kinds : (fallbacks only: "
                  f"{', '.join(discourse.kinds(found))})")

    n = len(STATE_TURNS)
    print()
    print(f"  any specific anchor      : {hits}/{n}   (prediction: >= 7)  "
          f"{'HELD' if hits >= 7 else 'BROKEN'}")
    print(f"  TEXT-DEPENDENT anchor    : {td_hits}/{n}")
    print(f"  demo replies missed slots: {missed_total}/{slots_total}  "
          f"(prediction: 0)  {'HELD' if missed_total == 0 else 'BROKEN'}")
    print("  (`added` is not scored: ser.py licenses words from agent.py's")
    print("   templates, which know nothing about these demo frames.)")

    # -------------------------------------------------- the bucket comparison
    print()
    print("-" * 74)
    print("BUCKET TEST — do the two buckets differ in WHICH kinds fire?")
    print("-" * 74)
    frame_hits = frame_td = 0
    frame_kinds = Counter()
    for cat, text in FRAME_TURNS:
        found = discourse.anchors(store, USER, recent, text)
        spec = discourse.specific(found)
        frame_kinds.update(discourse.kinds(spec))
        if spec:
            frame_hits += 1
        if [a for a in spec if a.kind in TEXT_DEPENDENT]:
            frame_td += 1

    ns, nf = len(STATE_TURNS), len(FRAME_TURNS)
    print(f"  any specific anchor   : state {hits}/{ns}   frame {frame_hits}/{nf}")
    print(f"  TEXT-DEPENDENT anchor : state {td_hits}/{ns}   frame {frame_td}/{nf}")
    print()
    print(f"  {'kind':16} {'state':>7} {'frame':>7}  text-dependent?")
    for k in sorted(set(state_kinds) | set(frame_kinds)):
        td = "yes" if k in TEXT_DEPENDENT else "no  <- fires for every turn"
        print(f"  {k:16} {state_kinds[k]:7} {frame_kinds[k]:7}  {td}")

    print()
    print("  READING: `last_turn`, `focus_history` and `revision` are properties")
    print("  of conversational STATE, not of the turn — they fire identically")
    print("  whatever the user said. So 'has an anchor' is near-vacuous, and the")
    print("  two buckets can only be told apart by TEXT-DEPENDENT anchors, which")
    print("  is the paraphrase-association problem all over again.")

    print()
    print("-" * 74)
    print("WHAT THE FRAME BUCKET STILL LACKS")
    print("-" * 74)
    print("  My demo set has frames for topic reference, revision, gap, conflict.")
    print("  It has NO emotional-reception frame and NO opinion-deflection frame,")
    print("  so it fits 0/9 by construction — a property of the frame set, not a")
    print("  measurement. Those 9 turns are handed to the speaker line.")


if __name__ == "__main__":
    main()
