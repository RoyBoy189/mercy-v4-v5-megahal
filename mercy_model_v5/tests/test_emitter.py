from __future__ import annotations

import pytest

from mercy_v5 import Emitter, MovePlan, OutputClass, RetirementDecision


def plan(**changes):
    values = {
        "output_class": OutputClass.RECALL,
        "move_identity": "recall.city.v1",
        "template_identity": "recall",
        "source_event_ids": ("event-1",),
        "slots": {"city": "Leeds"},
    }
    values.update(changes)
    return MovePlan(**values)


def test_typed_plan_renders_with_identity_and_provenance():
    emission = Emitter({"recall": "You said your city is {city}."}).emit(plan())
    assert emission.text == "You said your city is Leeds."
    assert emission.move_identity == "recall.city.v1"
    assert emission.provenance == ("event-1",)
    assert emission.retirement_decision is RetirementDecision.AVAILABLE
    assert not emission.abstained


def test_retirement_is_by_move_identity_not_surface():
    emitter = Emitter({"recall": "Same words.", "other": "Same words."})
    emitter.retire("first")
    retired = emitter.emit(plan(move_identity="first", template_identity="recall", slots={}))
    available = emitter.emit(plan(move_identity="second", template_identity="other", slots={}))
    assert retired.abstained and retired.retirement_decision is RetirementDecision.RETIRED
    assert available.text == "Same words." and not available.abstained


def test_unavailable_template_and_bad_slots_explicitly_abstain():
    emitter = Emitter({"recall": "Your city is {city}."})
    unavailable = emitter.emit(plan(template_identity="missing"))
    bad_slots = emitter.emit(plan(slots={"city": "Leeds", "extra": "no"}))
    assert unavailable.output_class is OutputClass.ABSTAIN
    assert unavailable.retirement_decision is RetirementDecision.TEMPLATE_UNAVAILABLE
    assert bad_slots.output_class is OutputClass.ABSTAIN
    assert bad_slots.retirement_decision is RetirementDecision.INVALID_SLOTS
    assert unavailable.text == bad_slots.text == ""


def test_abstention_plan_never_renders_a_template():
    emission = Emitter({"recall": "This must not render."}).emit(
        plan(output_class=OutputClass.ABSTAIN, slots={})
    )
    assert emission.text == ""
    assert emission.abstained
    assert emission.retirement_decision is RetirementDecision.EXPLICIT_ABSTENTION


def test_raw_strings_and_unprovenanced_plans_are_impossible():
    emitter = Emitter({"recall": "x"})
    with pytest.raises(TypeError, match="typed MovePlan"):
        emitter.emit("x")
    with pytest.raises(ValueError, match="provenance"):
        plan(source_event_ids=())
