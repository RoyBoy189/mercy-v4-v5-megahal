"""Partner-teaches-Keys proof of the loop.

The claim being tested cheaply before it's an experiment: a partner that
watches for aborts and then states the mapping ("teach:") can turn Mercy's
own induction channel into an on-line curriculum — keys taught by the
partner, not by a hand-written list.

  py -3 experiments/partner_teaches/probe.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4 import genesis  # noqa: E402

# The partner's own teaching script: it speaks, it waits for abstain, then
# it teaches the missing key — in Mercy's own phrase-language.
# Sequence: utter (missed) -> teach -> utter again (now lands)
STEPS = [
    ("i have a cat", "teach: \"i have a x\" -> pet", "i have a cat"),
    ("i don't have a car", "teach: \"i don't have a x\" -> lacks",
     "i don't have a car"),
    ("i live in leeds", None, None),               # already parses
    ("i've been working late", None, None),        # nothing: stays a miss
    ("i work as a researcher", "teach: \"i work as a x\" -> job",
     "i work as a researcher"),
]


def main():
    a = Agent()
    genesis(a.store)
    for utter, teach, again in STEPS:
        r1 = a.handle(utter)
        print(f"say   {utter!r:35} -> {r1.act}")
        if teach and r1.act == "abstain":
            r2 = a.handle(teach)
            print(f"teach ... -> {r2.act}")
            r3 = a.handle(again)
            print(f"again {again!r:35} -> {r3.act}")
    print("\nfinal beliefs:")
    for key in ("pet", "lacks", "city", "job"):
        b = a.store.active_for(key, a.about)
        print(f"  {key:10} =", b.value if b else "(never learned)")
    print()
    # does the taught rule actually fire on its own now?
    r = a.handle("i have a dog")
    print(f"post-teach 'i have a dog' -> {r.act}")
    print(f"pet =", a.store.active_for("pet", a.about).value)


if __name__ == "__main__":
    main()
