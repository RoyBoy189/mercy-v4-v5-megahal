"""MA1 dream-quieting pins: a dead topic must not be offered forever.

Measured threshold (2026-09-15, real mirror transcript): key re-mention gaps
p75=5, p90=10 turns. focus_misses reaching the threshold must release the
topic from ladder replies.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mercy_v4.agent import Agent
from mercy_v4 import genesis


def test_focus_quiets_after_threshold():
    a = Agent()
    genesis(a.store)
    a.handle("my favorite color is blue")          # sets focus
    # One miss re-asks the focus; many misses must release it.
    texts = [a.handle("zzq blorp nish").text for _ in range(2)]
    for _ in range(12):
        r = a.handle("zzq blorp nish")
    assert "Moving on from that" in r.text         # threshold passed


def test_focus_hold_when_conversation_turns():
    a = Agent()
    genesis(a.store)
    a.handle("my favorite color is blue")
    # Two live turns keep the focus warm between misses
    for _ in range(3):
        a.handle("my city is leeds")               # non-abstain: resets
        a.handle("zzq blorp")                      # miss
        a.handle("what is my favorite color")      # live turn touching focus
    r = a.handle("zzq blorp nish")
    assert "moving on from that" not in r.text.lower()


def test_reset_keeps_ladder_honest():
    a = Agent()
    genesis(a.store)
    a.handle("zzq one")
    a.handle("zzq two")
    a.handle("zzq three")
    a.handle("my city is leeds")                    # success resets the run
    r = a.handle("zzq four")
    # run length 1: the count was reset — not "missed several" / not "lost"
    assert "lost" not in r.text.lower() and "missed several" not in r.text.lower()
