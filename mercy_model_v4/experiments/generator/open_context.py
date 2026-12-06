"""G9 — can gap-reports, connections and QUESTIONS make open context faithful?

G1 counted a turn "licensed" only when the store could ASSERT something, and got
41.7% (38.3% corrected). But three further reply modes are faithful on turns
where the store holds nothing to assert:

  gap report   "I don't know anything about your week."   (true, store-grounded)
  record       "That's the first you've mentioned that."   (from the store)
  question     "What do you mean?" / "Tell me more?"       (asserts NOTHING)

A question is the interesting case: it cannot be unfaithful, because it makes no
claim. So the question this experiment asks is not "can we reply" — we always
can — but "is the reply SUBSTANTIVE, merely RESPONSIVE, or a bare DEFLECTION?"

Frozen three-tier rule (written before labelling)
------------------------------------------------
  SUBSTANTIVE  the store holds content to assert about this turn.
  RESPONSIVE   nothing to assert, but a GROUNDED question or connection exists —
               it references something actually in the store or in the turn, so
               the reply engages rather than stalls.
  DEFLECT      no store hook at all; only a generic "I don't know" is possible.

The distinction that matters is RESPONSIVE vs DEFLECT. A system that answers
every unlicensed turn with a generic question is not conversational, it is
evasive; one that asks a question anchored in what it actually holds is.

    py -3 experiments/generator/open_context.py
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from availability import CORPUS              # noqa: E402

#: For each unlicensed turn: is a GROUNDED question/connection available, and
#: what would it be anchored to? Labelled by hand against the frozen rule above.
#: "" means no anchor exists -> DEFLECT.
ANCHOR: Dict[str, str] = {
    # phatic — a greeting has no store anchor, but the RELATIONSHIP does:
    # the being can open on what it holds about the speaker.
    "hi": "speaker + what is held about them",
    "hey there": "speaker + what is held about them",
    "good morning": "speaker + what is held about them",
    "how are you doing?": "own state: conflicts held, recent revisions",
    "bye for now": "session: what was learned this turn",

    # emotional — anchor on the topic under discussion, or on the person
    "I'm feeling pretty low today": "speaker; can ask what about",
    "that's frustrating": "focus_key — what is under discussion",
    "I'm really excited about this": "focus_key — what is under discussion",
    "ugh, I'm exhausted": "speaker; can ask what about",
    "thanks, that helps": "the belief just written",

    # continuation — these are pure discourse moves; the anchor is the topic
    "yeah, exactly": "focus_key",
    "go on": "focus_key",
    "hmm, interesting": "focus_key",
    "right": "focus_key",
    "makes sense": "focus_key",

    # episodic — v4 stores no events, but it DOES store revisions and
    # confirmations, which are a record of the interaction
    "I had a rough day at work": "job/work key if held; else ask",
    "tell me about our last conversation": "revision history + confirmations",
    "what were we talking about yesterday?": "revision history (not timestamped)",
    "remember when I mentioned the deadline?": "gap: nothing on 'deadline'",
    "how long have we been talking?": "no clock in the store",

    # opinion — the being holds no opinions, but it holds a CORE it can speak from
    "what do you think about jazz?": "gap + constitution (what it does hold)",
    "do you like my idea?": "",
    "should I take the job?": "job key if held",
    "is that a good name for a cat?": "cat key if held",
    "what would you do?": "constitution",

    # world knowledge — no anchor whatsoever
    "why do people explore things?": "",
    "what's the capital of Norway?": "",
    "how does a diesel engine work?": "",
    "is it going to rain tomorrow?": "",
    "who wrote Moby Dick?": "",

    # task — no capability, no anchor
    "remind me to call my mum": "",
    "write me an email to my landlord": "",
    "add milk to my shopping list": "",
    "set a timer for ten minutes": "",
    "summarise this article for me": "",

    # meta the store cannot answer (per the G1 audit)
    "what can you do?": "",
    "do you ever forget things?": "",
}


def tier(text: str, licensed: bool) -> str:
    if licensed:
        return "SUBSTANTIVE"
    return "RESPONSIVE" if ANCHOR.get(text) else "DEFLECT"


def main() -> None:
    print("=" * 74)
    print("G9 · OPEN CONTEXT — do gaps, connections and questions close the gap?")
    print("=" * 74)

    # G1's audited labels: two `meta` turns were over-licensed.
    corrected = {"what can you do?", "do you ever forget things?"}
    rows = []
    for cat, txt, lic, _m in CORPUS:
        lic = False if txt in corrected else lic
        rows.append((cat, txt, lic, tier(txt, lic)))

    n = len(rows)
    t = Counter(r[3] for r in rows)
    print()
    print("-" * 74)
    print("HEADLINE")
    print("-" * 74)
    for k in ("SUBSTANTIVE", "RESPONSIVE", "DEFLECT"):
        print(f"  {k:14} {t[k]:3}/{n}  {t[k]/n:6.1%}")
    engaged = t["SUBSTANTIVE"] + t["RESPONSIVE"]
    print()
    print(f"  G1 as measured (assert-only)     : {t['SUBSTANTIVE']/n:.1%}")
    print(f"  with gaps/connections/questions  : {engaged/n:.1%}"
          f"   (+{100 * (engaged - t['SUBSTANTIVE']) / n:.1f} pp)")

    print()
    print("-" * 74)
    print("BY CATEGORY")
    print("-" * 74)
    by: Dict[str, List] = defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
    print(f"  {'category':16} {'subst':>6} {'resp':>5} {'deflect':>8}")
    for cat in sorted(by, key=lambda c: -sum(1 for r in by[c] if r[3] != "DEFLECT")):
        rs = by[cat]
        c = Counter(r[3] for r in rs)
        print(f"  {cat:16} {c['SUBSTANTIVE']:6} {c['RESPONSIVE']:5} {c['DEFLECT']:8}")

    print()
    print("-" * 74)
    print("WHAT STAYS OUT OF REACH (DEFLECT)")
    print("-" * 74)
    for cat, txt, _l, tr in rows:
        if tr == "DEFLECT":
            print(f"  [{cat}] {txt!r}")

    print()
    print("-" * 74)
    print("WHAT THE RESPONSIVE TIER NEEDS FROM THE STORE")
    print("-" * 74)
    needs = Counter()
    for _c, txt, lic, tr in rows:
        if tr == "RESPONSIVE":
            a = ANCHOR[txt]
            if "focus_key" in a:
                needs["focus / topic under discussion"] += 1
            elif "revision history" in a or "confirmations" in a:
                needs["revision + confirmation history"] += 1
            elif "speaker" in a:
                needs["what is held about the speaker"] += 1
            elif "constitution" in a or "own state" in a:
                needs["own core / conflicts"] += 1
            else:
                needs["a specific key, if held"] += 1
    for k, c in needs.most_common():
        print(f"  {k:36} {c:3} turns")


if __name__ == "__main__":
    main()
