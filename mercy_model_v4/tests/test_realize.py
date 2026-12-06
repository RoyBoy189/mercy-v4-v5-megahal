"""The voice seam (realize.py): the guard is the feature.

A realizer may only reword the plan. These tests pin the fail-closed
contract: hallucinated content is rejected and the template speaks instead;
transport failure is silent template fallback; template backend is the
byte-identical default.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mercy_v4 import realize
from mercy_v4.agent import Agent
from mercy_v4 import genesis


PLAN = realize.Plan(act="commit_active_new",
                    text="Noted — your favorite color is teal. (evidence 0.75)",
                    key="favorite color", value="teal", confidence=0.75)


def test_template_backend_is_identity():
    assert realize.render(PLAN, backend="template") == PLAN.text
    assert realize.render(PLAN) == PLAN.text


def test_guard_accepts_clean_rewording():
    assert realize.guard(PLAN, "I've noted it — your favorite color is teal.")


def test_guard_rejects_new_content():
    assert not realize.guard(PLAN, "Your favorite color is teal, which suits a gardener.")


def test_guard_rejects_invented_number():
    assert not realize.guard(PLAN, "Your favorite color is teal. Confidence: 99%.")


def test_guard_rejects_empty_and_blob():
    assert not realize.guard(PLAN, "")
    assert not realize.guard(PLAN, "x " * 500)


def test_ollama_backend_falls_back_when_model_hallucinates():
    plan = realize.Plan(act="no_write", text="I already believe your city is leeds.",
                        key="city", value="leeds")
    out = realize.render(plan, backend="ollama:definitely-not-running:9")
    assert out == plan.text      # transport failure must be silent


def test_agent_voice_changes_words_never_contents():
    a = Agent(voice="ollama:definitely-offline:9")
    genesis(a.store)
    r = a.respond("my favorite color is teal")
    assert "teal" in r.text                          # guard keeps the fact
    # self-report stays canonical regardless of voice
    r2 = a.respond("what have you changed your mind about?")
    assert r2.act.startswith("self")
