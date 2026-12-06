"""Bounded rendering from typed move plans only."""

from __future__ import annotations

import string
from collections.abc import Mapping

from .contracts import Emission, MovePlan, OutputClass, RetirementDecision


class Emitter:
    def __init__(self, templates: Mapping[str, str]):
        if any(not key or not isinstance(value, str) for key, value in templates.items()):
            raise ValueError("templates require non-empty identities and string text")
        self._templates = dict(templates)
        self._retired: set[str] = set()

    @property
    def retired_identities(self) -> frozenset[str]:
        return frozenset(self._retired)

    def retire(self, move_identity: str) -> None:
        if not move_identity:
            raise ValueError("move identity is required")
        self._retired.add(move_identity)

    def emit(self, plan: MovePlan) -> Emission:
        if not isinstance(plan, MovePlan):
            raise TypeError("Emitter.emit accepts only a typed MovePlan")
        if plan.output_class is OutputClass.ABSTAIN:
            return self._abstain(
                plan, RetirementDecision.EXPLICIT_ABSTENTION, "explicit_abstention"
            )
        if plan.move_identity in self._retired:
            return self._abstain(plan, RetirementDecision.RETIRED, "move_identity_retired")
        template = self._templates.get(plan.template_identity)
        if template is None:
            return self._abstain(
                plan, RetirementDecision.TEMPLATE_UNAVAILABLE, "template_unavailable"
            )
        required = {
            field_name
            for _, field_name, _, _ in string.Formatter().parse(template)
            if field_name is not None
        }
        if required != set(plan.slots):
            return self._abstain(plan, RetirementDecision.INVALID_SLOTS, "invalid_slots")
        try:
            text = template.format_map(plan.slots)
        except (KeyError, ValueError):
            return self._abstain(plan, RetirementDecision.INVALID_SLOTS, "invalid_slots")
        return Emission(
            text=text,
            move_identity=plan.move_identity,
            output_class=plan.output_class,
            provenance=plan.source_event_ids,
            retirement_decision=RetirementDecision.AVAILABLE,
            template_identity=plan.template_identity,
        )

    @staticmethod
    def _abstain(plan: MovePlan, decision: RetirementDecision, reason: str) -> Emission:
        return Emission(
            text="",
            move_identity=plan.move_identity,
            output_class=OutputClass.ABSTAIN,
            provenance=plan.source_event_ids,
            retirement_decision=decision,
            template_identity=plan.template_identity,
            abstained=True,
            reason=reason,
        )
