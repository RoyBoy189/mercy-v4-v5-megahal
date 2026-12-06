"""Operational-identity extraction with deterministic slot compilation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace

from experiments.longmemeval_ku.extract import MODEL, _json_object
from experiments.longmemeval_ku.schema import ExtractionBundleV2, ObservationV2, TurnEnvelopeV2
from mercy_v4.perception import canonical_key

from .corpus_v6 import SEED_V6
from .schema_v6 import KnownSlotV6, OperationalSessionV6, SlotProposalV6

PROMPT_VERSION_V6 = "mercy-perception-v6-operational-slot-reference"
EXTRACT_MAX_TOKENS_V6 = 4096
ROOT_FIELDS_V6 = {"turn_count", "facts"}
FACT_FIELDS_V6 = {"turn", "slot", "value"}
GENERIC_LABELS = frozenset({"fact", "information", "memory", "thing", "unknown", "value"})
WEAK_CUES_V6 = (
    "i guess",
    "i think",
    "maybe",
    "might",
    "could be",
    "not sure",
    "perhaps",
    "possibly",
    "probably",
    "seems",
)


@dataclass(frozen=True)
class CompiledProposalV6:
    proposal: SlotProposalV6
    observation: ObservationV2


@dataclass(frozen=True)
class ExtractionDiagnosticsV6:
    fact_candidate_count: int
    compiled_fact_count: int
    implicit_abstention_count: int
    malformed_turn_count: int
    identical_duplicates_removed: int
    new_slot_count: int
    known_slot_count: int
    global_session_failure: bool

    def to_dict(self) -> dict:
        return {
            "fact_candidate_count": self.fact_candidate_count,
            "compiled_fact_count": self.compiled_fact_count,
            "implicit_abstention_count": self.implicit_abstention_count,
            "malformed_turn_count": self.malformed_turn_count,
            "identical_duplicates_removed": self.identical_duplicates_removed,
            "new_slot_count": self.new_slot_count,
            "known_slot_count": self.known_slot_count,
            "global_session_failure": self.global_session_failure,
        }


@dataclass(frozen=True)
class ExtractionResultV6:
    bundle: ExtractionBundleV2
    compiled: tuple[CompiledProposalV6, ...]
    diagnostics: ExtractionDiagnosticsV6


def build_extraction_prompt_v6(
    session: OperationalSessionV6,
    known_slots: tuple[KnownSlotV6, ...],
) -> str:
    payload = json.dumps(session.prompt_dict(known_slots), ensure_ascii=False, sort_keys=True)
    return f"""You extract durable atomic facts and attach them to stable memory slots.

Return exactly one JSON object:
{{"turn_count":12,"facts":[{{"turn":2,"slot":{{"kind":"new","label":"desk plant"}},"value":"fern"}},{{"turn":7,"slot":{{"kind":"known","index":0}},"value":"orchid"}}]}}

Rules:
- turn_count exactly equals the supplied turn count.
- Every fact has exactly turn, slot, and value.
- value is a nonempty case-sensitive substring copied from that turn.
- Use {{"kind":"known","index":N}} whenever the fact repeats or updates a KNOWN_SLOT.
- Use {{"kind":"new","label":"short attribute name"}} only for a genuinely new attribute.
- A new label names the attribute, not its value; keep it concise and readable.
- Extract every simultaneous durable personal fact as a separate item.
- Omit advice, filler, greetings, commands, questions, and unsupported implications.
- Omitted turns are no-write abstentions.
- Do not emit strength; trusted code assigns evidence strength.
- Emit no markdown, commentary, or additional fields.

PROMPT_VERSION: {PROMPT_VERSION_V6}
SESSION_JSON:
{payload}
"""


def _all_failures(
    session: OperationalSessionV6,
    kind: str,
    reason: str,
) -> tuple[TurnEnvelopeV2, ...]:
    constructor = TurnEnvelopeV2.error if kind == "error" else TurnEnvelopeV2.malformed
    return tuple(constructor(turn.turn_id, reason) for turn in session.turns)


def _bundle(
    session: OperationalSessionV6,
    envelopes: tuple[TurnEnvelopeV2, ...],
    *,
    model: str,
    temperature: float,
    seed: int,
    cr_logprob: float | None,
    cr_status: str,
    token_count: int,
) -> ExtractionBundleV2:
    return ExtractionBundleV2(
        session.session_id,
        envelopes,
        model,
        PROMPT_VERSION_V6,
        temperature,
        seed,
        cr_logprob,
        cr_status,
        token_count,
    )


def _usable_index(value: object, count: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if 0 <= value < count else None


def _safe_new_label(label: object, value: str, known_slots: tuple[KnownSlotV6, ...]) -> str | None:
    if not isinstance(label, str):
        return None
    display = label.strip()
    slot_key = canonical_key(display)
    if (
        not 2 <= len(display) <= 64
        or not slot_key
        or len(display.split()) > 8
        or any(ord(character) < 32 for character in display)
        or slot_key in GENERIC_LABELS
        or slot_key == canonical_key(value)
        or slot_key in {slot.slot_key for slot in known_slots}
    ):
        return None
    return display


def _weak_at_occurrence(content: str, start: int, value_length: int) -> bool:
    left = max(0, start - 96)
    right = min(len(content), start + value_length + 32)
    for boundary in ("\n", ".", "!", "?"):
        position = content.rfind(boundary, left, start)
        if position >= 0:
            left = max(left, position + 1)
    following = [
        position
        for boundary in ("\n", ".", "!", "?")
        if (position := content.find(boundary, start + value_length, right)) >= 0
    ]
    if following:
        right = min(following)
    window = content[left:right]
    lowered = " ".join(window.casefold().split())
    return any(re.search(rf"\b{re.escape(cue)}\b", lowered) for cue in WEAK_CUES_V6)


def derive_strength_v6(content: str, value: str, known: KnownSlotV6 | None) -> str:
    starts = [match.start() for match in re.finditer(re.escape(value), content)]
    if not starts:
        raise ValueError("source_span_not_literal")
    weak_results = {_weak_at_occurrence(content, start, len(value)) for start in starts}
    if len(weak_results) != 1:
        raise ValueError("ambiguous_value_context")
    if weak_results == {True}:
        return "weak"
    if known is not None and canonical_key(known.active_value) != canonical_key(value):
        return "correction"
    return "confirmed"


def _parse_slot(
    raw: object,
    value: str,
    known_slots: tuple[KnownSlotV6, ...],
) -> tuple[str, int | None, str | None, KnownSlotV6 | None, str] | None:
    if not isinstance(raw, dict) or "kind" not in raw:
        return None
    kind = raw.get("kind")
    if kind == "new" and set(raw) == {"kind", "label"}:
        label = _safe_new_label(raw.get("label"), value, known_slots)
        if label is None:
            return None
        return "new", None, label, None, label
    if kind == "known" and set(raw) == {"kind", "index"}:
        index = _usable_index(raw.get("index"), len(known_slots))
        if index is None or known_slots[index].index != index:
            return None
        known = known_slots[index]
        return "known", index, None, known, known.display_key
    return None


def _compile(
    session: OperationalSessionV6,
    facts: list[object],
    known_slots: tuple[KnownSlotV6, ...],
) -> tuple[tuple[TurnEnvelopeV2, ...], tuple[CompiledProposalV6, ...], int, bool]:
    indexed: dict[int, list[dict]] = {}
    seen: set[str] = set()
    duplicates = 0
    for fact in facts:
        if not isinstance(fact, dict):
            return _all_failures(session, "malformed", "unusable_fact_index"), (), duplicates, True
        index = _usable_index(fact.get("turn"), len(session.turns))
        if index is None:
            return _all_failures(session, "malformed", "unusable_fact_index"), (), duplicates, True
        fingerprint = json.dumps(fact, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        if fingerprint in seen:
            duplicates += 1
            continue
        seen.add(fingerprint)
        indexed.setdefault(index, []).append(fact)

    envelopes: list[TurnEnvelopeV2] = []
    compiled: list[CompiledProposalV6] = []
    for turn_index, turn in enumerate(session.turns):
        raw_facts = indexed.get(turn_index, [])
        if not raw_facts:
            envelopes.append(TurnEnvelopeV2.abstain(turn.turn_id))
            continue
        turn_compiled: list[CompiledProposalV6] = []
        failure: str | None = None
        for fact in raw_facts:
            if set(fact) != FACT_FIELDS_V6:
                failure = "unexpected_fact_fields"
                break
            value = fact.get("value")
            if not isinstance(value, str) or not value or value not in turn.content:
                failure = "source_span_not_literal"
                break
            parsed_slot = _parse_slot(fact.get("slot"), value, known_slots)
            if parsed_slot is None:
                failure = "invalid_slot_reference"
                break
            kind, slot_index, label, known, display_key = parsed_slot
            try:
                strength = derive_strength_v6(turn.content, value, known)
            except ValueError as exc:
                failure = str(exc)
                break
            observation = ObservationV2(
                turn_id=turn.turn_id,
                subject=turn.role,
                slot_key=canonical_key(display_key),
                display_key=display_key,
                value=value,
                strength=strength,
                timestamp=turn.timestamp,
                source_span=value,
            )
            proposal = SlotProposalV6(turn_index, kind, slot_index, label, value)
            turn_compiled.append(CompiledProposalV6(proposal, observation))
        keys = [item.observation.slot_key for item in turn_compiled]
        if failure is None and len(keys) != len(set(keys)):
            failure = "duplicate_slot_within_turn"
        if failure is not None:
            envelopes.append(TurnEnvelopeV2.malformed(turn.turn_id, failure))
        else:
            turn_compiled.sort(key=lambda item: item.observation.canonical_signature)
            compiled.extend(turn_compiled)
            envelopes.append(
                TurnEnvelopeV2.observed(
                    turn.turn_id,
                    tuple(item.observation for item in turn_compiled),
                )
            )
    return tuple(envelopes), tuple(compiled), duplicates, False


def parse_extraction_response_v6(
    session: OperationalSessionV6,
    known_slots: tuple[KnownSlotV6, ...],
    text: str,
    *,
    model: str = MODEL,
    temperature: float = 0.0,
    seed: int = SEED_V6,
    cr_logprob: float | None = None,
    cr_status: str = "missing",
    token_count: int = 0,
    completion_reason: str | None = None,
) -> ExtractionResultV6:
    facts: list[object] = []
    compiled: tuple[CompiledProposalV6, ...] = ()
    duplicates = 0
    global_failure = False
    if completion_reason is not None and completion_reason != "stop":
        envelopes = _all_failures(session, "malformed", f"generation_{completion_reason}")
        global_failure = True
    else:
        root = _json_object(text)
        if root is None or set(root) != ROOT_FIELDS_V6:
            envelopes = _all_failures(session, "malformed", "invalid_json_root")
            global_failure = True
        elif (
            isinstance(root.get("turn_count"), bool)
            or not isinstance(root.get("turn_count"), int)
            or root["turn_count"] != len(session.turns)
        ):
            envelopes = _all_failures(session, "malformed", "turn_count_mismatch")
            global_failure = True
        elif not isinstance(root.get("facts"), list):
            envelopes = _all_failures(session, "malformed", "invalid_facts")
            global_failure = True
        else:
            facts = root["facts"]
            envelopes, compiled, duplicates, global_failure = _compile(
                session, facts, known_slots
            )
    bundle = _bundle(
        session,
        envelopes,
        model=model,
        temperature=temperature,
        seed=seed,
        cr_logprob=cr_logprob,
        cr_status=cr_status,
        token_count=token_count,
    )
    diagnostics = ExtractionDiagnosticsV6(
        fact_candidate_count=len(facts),
        compiled_fact_count=len(compiled),
        implicit_abstention_count=sum(
            envelope.valid and not envelope.observations for envelope in bundle.envelopes
        ),
        malformed_turn_count=sum(not envelope.valid for envelope in bundle.envelopes),
        identical_duplicates_removed=duplicates,
        new_slot_count=sum(item.proposal.slot_kind == "new" for item in compiled),
        known_slot_count=sum(item.proposal.slot_kind == "known" for item in compiled),
        global_session_failure=global_failure,
    )
    return ExtractionResultV6(bundle, compiled, diagnostics)


def advance_known_slots_v6(
    known_slots: tuple[KnownSlotV6, ...],
    compiled: tuple[CompiledProposalV6, ...],
) -> tuple[KnownSlotV6, ...]:
    slots = list(known_slots)
    for item in compiled:
        proposal = item.proposal
        observation = item.observation
        if proposal.slot_kind == "known":
            assert proposal.slot_index is not None
            slots[proposal.slot_index] = replace(
                slots[proposal.slot_index], active_value=observation.value
            )
        else:
            slots.append(
                KnownSlotV6(
                    index=len(slots),
                    subject=observation.subject,
                    slot_key=observation.slot_key,
                    display_key=observation.display_key,
                    active_value=observation.value,
                )
            )
    return tuple(slots)


def error_result_v6(
    session: OperationalSessionV6,
    error_type: str,
    *,
    temperature: float = 0.0,
    seed: int = SEED_V6,
) -> ExtractionResultV6:
    bundle = _bundle(
        session,
        _all_failures(session, "error", error_type),
        model=MODEL,
        temperature=temperature,
        seed=seed,
        cr_logprob=None,
        cr_status="missing",
        token_count=0,
    )
    diagnostics = ExtractionDiagnosticsV6(0, 0, 0, len(session.turns), 0, 0, 0, True)
    return ExtractionResultV6(bundle, (), diagnostics)
