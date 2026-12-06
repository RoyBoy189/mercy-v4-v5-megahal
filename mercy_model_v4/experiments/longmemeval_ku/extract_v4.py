"""Sparse-indexed extraction contract for LongMemEval-KU v4."""

from __future__ import annotations

import json
from dataclasses import dataclass

from mercy_v4.perception import canonical_key

from .extract import MODEL, SEED, _json_object
from .schema import (
    ExtractionBundleV2,
    HistoryInput,
    ObservationV2,
    Strength,
    TurnEnvelopeV2,
    TurnInput,
)

PROMPT_VERSION = "longmemeval-ku-extract-v4-compact-indexed"
EXTRACT_MAX_TOKENS = 4096
ROOT_FIELDS = {"turn_count", "facts"}
VALID_STRENGTHS: tuple[Strength, ...] = ("weak", "confirmed", "correction")


@dataclass(frozen=True)
class ExtractionDiagnosticsV4:
    fact_candidate_count: int
    compiled_fact_count: int
    referenced_turn_count: int
    implicit_abstention_count: int
    malformed_turn_count: int
    global_bundle_failure: bool

    def to_dict(self) -> dict:
        return {
            "fact_candidate_count": self.fact_candidate_count,
            "compiled_fact_count": self.compiled_fact_count,
            "referenced_turn_count": self.referenced_turn_count,
            "implicit_abstention_count": self.implicit_abstention_count,
            "malformed_turn_count": self.malformed_turn_count,
            "global_bundle_failure": self.global_bundle_failure,
        }


def _prompt_payload(history: HistoryInput) -> dict:
    payload = history.prompt_dict()
    turns = [
        {"turn_index": index, **turn}
        for index, turn in enumerate(payload["turns"])
    ]
    return {"history_id": payload["history_id"], "turns": turns}


def build_extraction_prompt_v4(history: HistoryInput) -> str:
    payload = json.dumps(_prompt_payload(history), ensure_ascii=False, sort_keys=True)
    return f"""You convert conversation turns into durable atomic memory.

Return exactly one compact JSON object:
{{"turn_count":24,"facts":[[2,"desk plant","fern","confirmed"]]}}

turn_count must equal the number of input turns. Each fact is exactly
[turn_index, key, value, strength]. Omit turns with no durable fact; trusted
host code will compile those omitted indexes as no-write abstentions.

Rules:
- Use the exact numeric turn_index supplied with the source turn.
- Do not output turn IDs, subjects, timestamps, source_span, or commentary.
- Emit every durable personal fact stated by that turn's speaker.
- value must be an identical, case-sensitive substring copied from that turn.
- Keys within one turn must be unique after normalization.
- Reuse the same short key when a later turn updates the same attribute.
- For simultaneous related values, use distinct role-specific keys or one
  composite literal span. Never emit two values for the same key in one turn.
- strength is exactly weak, confirmed, or correction.
- Use correction only when the speaker explicitly changes an earlier value.
- Use weak for hedged or uncertain facts; otherwise use confirmed.
- Omit advice, greetings, questions without a stated fact, and model filler.

PROMPT_VERSION: {PROMPT_VERSION}
HISTORY_JSON:
{payload}
"""


def _all_failures_v4(
    history: HistoryInput,
    kind: str,
    reason: str,
) -> tuple[TurnEnvelopeV2, ...]:
    constructor = TurnEnvelopeV2.error if kind == "error" else TurnEnvelopeV2.malformed
    return tuple(constructor(turn.turn_id, reason) for turn in history.turns)


def _bundle_v4(
    history: HistoryInput,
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
        history.question_id,
        envelopes,
        model,
        PROMPT_VERSION,
        temperature,
        seed,
        cr_logprob,
        cr_status,
        token_count,
    )


def _usable_index(value: object, turn_count: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if 0 <= value < turn_count else None


def _observation_from_fact(
    turn: TurnInput,
    raw_fact: list[object],
) -> ObservationV2 | str:
    if len(raw_fact) != 4:
        return "invalid_fact_shape"
    _, key, value, strength = raw_fact
    if not all(isinstance(item, str) for item in (key, value, strength)):
        return "invalid_fact_type"
    display_key = key.strip()
    slot_key = canonical_key(display_key)
    if not display_key or not slot_key:
        return "invalid_key"
    if not value or value not in turn.content:
        return "source_span_not_literal"
    if strength not in VALID_STRENGTHS:
        return "invalid_strength"
    return ObservationV2(
        turn_id=turn.turn_id,
        subject=turn.role,
        slot_key=slot_key,
        display_key=display_key,
        value=value,
        strength=strength,
        timestamp=turn.timestamp,
        source_span=value,
    )


def _compile_facts(
    history: HistoryInput,
    raw_facts: list[object],
) -> tuple[TurnEnvelopeV2, ...]:
    turn_count = len(history.turns)
    indexed: dict[int, list[list[object]]] = {}
    for raw_fact in raw_facts:
        if not isinstance(raw_fact, list) or not raw_fact:
            return _all_failures_v4(history, "malformed", "unusable_fact_index")
        index = _usable_index(raw_fact[0], turn_count)
        if index is None:
            return _all_failures_v4(history, "malformed", "unusable_fact_index")
        indexed.setdefault(index, []).append(raw_fact)

    envelopes: list[TurnEnvelopeV2] = []
    for index, turn in enumerate(history.turns):
        facts = indexed.get(index)
        if not facts:
            envelopes.append(TurnEnvelopeV2.abstain(turn.turn_id))
            continue
        observations: list[ObservationV2] = []
        failure: str | None = None
        for raw_fact in facts:
            result = _observation_from_fact(turn, raw_fact)
            if isinstance(result, str):
                failure = result
                break
            observations.append(result)
        keys = [observation.slot_key for observation in observations]
        if failure is None and len(keys) != len(set(keys)):
            failure = "duplicate_key_within_turn"
        if failure is not None:
            envelopes.append(TurnEnvelopeV2.malformed(turn.turn_id, failure))
        else:
            envelopes.append(
                TurnEnvelopeV2.observed(turn.turn_id, tuple(observations))
            )
    return tuple(envelopes)


def parse_extraction_response_v4(
    history: HistoryInput,
    text: str,
    *,
    model: str = MODEL,
    temperature: float = 0.0,
    seed: int = SEED,
    cr_logprob: float | None = None,
    cr_status: str = "missing",
    token_count: int = 0,
    completion_reason: str | None = None,
) -> ExtractionBundleV2:
    if completion_reason is not None and completion_reason != "stop":
        envelopes = _all_failures_v4(
            history,
            "malformed",
            f"generation_{completion_reason}",
        )
    else:
        root = _json_object(text)
        if root is None or set(root) != ROOT_FIELDS:
            envelopes = _all_failures_v4(history, "malformed", "invalid_json_root")
        elif (
            isinstance(root.get("turn_count"), bool)
            or not isinstance(root.get("turn_count"), int)
            or root["turn_count"] != len(history.turns)
        ):
            envelopes = _all_failures_v4(history, "malformed", "turn_count_mismatch")
        elif not isinstance(root.get("facts"), list):
            envelopes = _all_failures_v4(history, "malformed", "invalid_facts")
        else:
            envelopes = _compile_facts(history, root["facts"])
    return _bundle_v4(
        history,
        envelopes,
        model=model,
        temperature=temperature,
        seed=seed,
        cr_logprob=cr_logprob,
        cr_status=cr_status,
        token_count=token_count,
    )


def extraction_diagnostics_v4(
    history: HistoryInput,
    text: str,
    bundle: ExtractionBundleV2,
) -> ExtractionDiagnosticsV4:
    root = _json_object(text)
    raw_facts = root.get("facts") if isinstance(root, dict) else None
    candidates = raw_facts if isinstance(raw_facts, list) else []
    referenced = {
        index
        for fact in candidates
        if isinstance(fact, list)
        and fact
        and (index := _usable_index(fact[0], len(history.turns))) is not None
    }
    malformed = sum(envelope.kind == "malformed" for envelope in bundle.envelopes)
    implicit = sum(
        envelope.valid and not envelope.observations for envelope in bundle.envelopes
    )
    global_reasons = {
        "invalid_json_root",
        "turn_count_mismatch",
        "invalid_facts",
        "unusable_fact_index",
    }
    global_failure = bool(bundle.envelopes) and (
        all(envelope.kind == "error" for envelope in bundle.envelopes)
        or (
            all(envelope.kind == "malformed" for envelope in bundle.envelopes)
            and len({envelope.error_type for envelope in bundle.envelopes}) == 1
            and (
                bundle.envelopes[0].error_type in global_reasons
                or str(bundle.envelopes[0].error_type).startswith("generation_")
            )
        )
    )
    return ExtractionDiagnosticsV4(
        fact_candidate_count=len(candidates),
        compiled_fact_count=len(bundle.observations),
        referenced_turn_count=len(referenced),
        implicit_abstention_count=implicit,
        malformed_turn_count=malformed,
        global_bundle_failure=global_failure,
    )


def error_bundle_v4(
    history: HistoryInput,
    error_type: str,
    *,
    model: str = MODEL,
    temperature: float = 0.0,
    seed: int = SEED,
) -> ExtractionBundleV2:
    return _bundle_v4(
        history,
        _all_failures_v4(history, "error", error_type),
        model=model,
        temperature=temperature,
        seed=seed,
        cr_logprob=None,
        cr_status="missing",
        token_count=0,
    )
