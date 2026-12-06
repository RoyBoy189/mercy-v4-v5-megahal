"""Named-fact session extractor compiled into the existing v2 observation schema."""

from __future__ import annotations

import json
from dataclasses import dataclass

from experiments.longmemeval_ku.extract import MODEL, SEED, _json_object
from experiments.longmemeval_ku.schema import (
    ExtractionBundleV2,
    HistoryInput,
    ObservationV2,
    TurnEnvelopeV2,
)
from mercy_v4.perception import canonical_key

from .schema import SessionCase

PROMPT_VERSION = "mercy-perception-v5-session-named-facts"
EXTRACT_MAX_TOKENS = 4096
ROOT_FIELDS = {"turn_count", "facts"}
FACT_FIELDS = {"turn", "key", "value", "strength"}
VALID_STRENGTHS = {"weak", "confirmed", "correction"}


@dataclass(frozen=True)
class ExtractionDiagnosticsV5:
    fact_candidate_count: int
    compiled_fact_count: int
    referenced_turn_count: int
    implicit_abstention_count: int
    malformed_turn_count: int
    identical_duplicates_removed: int
    global_session_failure: bool

    def to_dict(self) -> dict:
        return {
            "fact_candidate_count": self.fact_candidate_count,
            "compiled_fact_count": self.compiled_fact_count,
            "referenced_turn_count": self.referenced_turn_count,
            "implicit_abstention_count": self.implicit_abstention_count,
            "malformed_turn_count": self.malformed_turn_count,
            "identical_duplicates_removed": self.identical_duplicates_removed,
            "global_session_failure": self.global_session_failure,
        }


def build_extraction_prompt_v5(case: SessionCase) -> str:
    payload = json.dumps(case.prompt_dict(), ensure_ascii=False, sort_keys=True)
    return f"""You convert one conversation session into durable atomic memory.

Return exactly one JSON object with named fact fields:
{{"turn_count":12,"facts":[{{"turn":2,"key":"desk plant","value":"fern","strength":"confirmed"}}]}}

Rules:
- turn_count must equal the number of supplied turns.
- Each fact has exactly turn, key, value, and strength.
- turn is the exact numeric index supplied with the source turn.
- value is an identical case-sensitive substring copied from that turn.
- key is a short stable attribute name, not a nested object or list.
- If a fact updates KNOWN_SLOTS, copy that slot's display_key exactly.
- Different simultaneous attributes need distinct keys.
- Emit byte-identical duplicate facts at most once.
- strength is exactly weak, confirmed, or correction.
- correction means an explicit update to an earlier value.
- weak means hedged or uncertain; otherwise use confirmed.
- Omit advice, filler, greetings, unsupported implications, and questions with no stated fact.
- Omitted turns are no-write abstentions.
- Emit no markdown, commentary, or additional fields.

PROMPT_VERSION: {PROMPT_VERSION}
SESSION_JSON:
{payload}
"""


def _history(case: SessionCase) -> HistoryInput:
    return HistoryInput(case.case_id, case.turns)


def _all_failures(case: SessionCase, kind: str, reason: str) -> tuple[TurnEnvelopeV2, ...]:
    constructor = TurnEnvelopeV2.error if kind == "error" else TurnEnvelopeV2.malformed
    return tuple(constructor(turn.turn_id, reason) for turn in case.turns)


def _bundle(
    case: SessionCase,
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
        case.case_id,
        envelopes,
        model,
        PROMPT_VERSION,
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


def _compile(case: SessionCase, facts: list[object]) -> tuple[tuple[TurnEnvelopeV2, ...], int]:
    indexed: dict[int, list[dict]] = {}
    seen: set[str] = set()
    duplicates = 0
    for fact in facts:
        if not isinstance(fact, dict):
            return _all_failures(case, "malformed", "unusable_fact_index"), duplicates
        index = _usable_index(fact.get("turn"), len(case.turns))
        if index is None:
            return _all_failures(case, "malformed", "unusable_fact_index"), duplicates
        fingerprint = json.dumps(fact, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        if fingerprint in seen:
            duplicates += 1
            continue
        seen.add(fingerprint)
        indexed.setdefault(index, []).append(fact)

    envelopes: list[TurnEnvelopeV2] = []
    for index, turn in enumerate(case.turns):
        raw_facts = indexed.get(index, [])
        if not raw_facts:
            envelopes.append(TurnEnvelopeV2.abstain(turn.turn_id))
            continue
        observations: list[ObservationV2] = []
        failure: str | None = None
        for fact in raw_facts:
            if set(fact) != FACT_FIELDS:
                failure = "unexpected_fact_fields"
                break
            key, value, strength = fact.get("key"), fact.get("value"), fact.get("strength")
            if not all(isinstance(item, str) for item in (key, value, strength)):
                failure = "invalid_fact_type"
                break
            display_key = key.strip()
            slot_key = canonical_key(display_key)
            if not display_key or not slot_key:
                failure = "invalid_key"
                break
            if not value or value not in turn.content:
                failure = "source_span_not_literal"
                break
            if strength not in VALID_STRENGTHS:
                failure = "invalid_strength"
                break
            observations.append(
                ObservationV2(
                    turn_id=turn.turn_id,
                    subject=turn.role,
                    slot_key=slot_key,
                    display_key=display_key,
                    value=value,
                    strength=strength,
                    timestamp=turn.timestamp,
                    source_span=value,
                )
            )
        keys = [observation.slot_key for observation in observations]
        if failure is None and len(keys) != len(set(keys)):
            failure = "duplicate_key_within_turn"
        envelopes.append(
            TurnEnvelopeV2.malformed(turn.turn_id, failure)
            if failure is not None
            else TurnEnvelopeV2.observed(turn.turn_id, tuple(observations))
        )
    return tuple(envelopes), duplicates


def parse_extraction_response_v5(
    case: SessionCase,
    text: str,
    *,
    model: str = MODEL,
    temperature: float = 0.0,
    seed: int = SEED,
    cr_logprob: float | None = None,
    cr_status: str = "missing",
    token_count: int = 0,
    completion_reason: str | None = None,
) -> tuple[ExtractionBundleV2, ExtractionDiagnosticsV5]:
    duplicates = 0
    candidates: list[object] = []
    referenced: set[int] = set()
    global_failure = False
    if completion_reason is not None and completion_reason != "stop":
        envelopes = _all_failures(case, "malformed", f"generation_{completion_reason}")
        global_failure = True
    else:
        root = _json_object(text)
        if root is None or set(root) != ROOT_FIELDS:
            envelopes = _all_failures(case, "malformed", "invalid_json_root")
            global_failure = True
        elif (
            isinstance(root.get("turn_count"), bool)
            or not isinstance(root.get("turn_count"), int)
            or root["turn_count"] != len(case.turns)
        ):
            envelopes = _all_failures(case, "malformed", "turn_count_mismatch")
            global_failure = True
        elif not isinstance(root.get("facts"), list):
            envelopes = _all_failures(case, "malformed", "invalid_facts")
            global_failure = True
        else:
            candidates = root["facts"]
            referenced = {
                index
                for fact in candidates
                if isinstance(fact, dict)
                and (index := _usable_index(fact.get("turn"), len(case.turns))) is not None
            }
            envelopes, duplicates = _compile(case, candidates)
            global_failure = bool(envelopes) and all(
                envelope.kind == "malformed"
                and envelope.error_type == "unusable_fact_index"
                for envelope in envelopes
            )
    bundle = _bundle(
        case,
        envelopes,
        model=model,
        temperature=temperature,
        seed=seed,
        cr_logprob=cr_logprob,
        cr_status=cr_status,
        token_count=token_count,
    )
    diagnostics = ExtractionDiagnosticsV5(
        fact_candidate_count=len(candidates),
        compiled_fact_count=len(bundle.observations),
        referenced_turn_count=len(referenced),
        implicit_abstention_count=sum(
            envelope.valid and not envelope.observations for envelope in bundle.envelopes
        ),
        malformed_turn_count=sum(not envelope.valid for envelope in bundle.envelopes),
        identical_duplicates_removed=duplicates,
        global_session_failure=global_failure,
    )
    return bundle, diagnostics


def error_bundle_v5(
    case: SessionCase,
    error_type: str,
    *,
    temperature: float = 0.0,
    seed: int = SEED,
) -> ExtractionBundleV2:
    return _bundle(
        case,
        _all_failures(case, "error", error_type),
        model=MODEL,
        temperature=temperature,
        seed=seed,
        cr_logprob=None,
        cr_status="missing",
        token_count=0,
    )
