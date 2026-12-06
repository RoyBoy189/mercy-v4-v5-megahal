"""Compact positional extraction contract for LongMemEval-KU v3."""

from __future__ import annotations

import json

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

PROMPT_VERSION = "longmemeval-ku-extract-v3-compact-positional"
EXTRACT_MAX_TOKENS = 4096
ROOT_FIELDS = {"turns"}
VALID_STRENGTHS: tuple[Strength, ...] = ("weak", "confirmed", "correction")


def build_extraction_prompt_v3(history: HistoryInput) -> str:
    payload = json.dumps(history.prompt_dict(), ensure_ascii=False, sort_keys=True)
    return f"""You convert conversation turns into durable atomic memory.

Return exactly one compact JSON object. The turns array is positional: output
index i describes input turn index i. It must contain exactly one array for
every input turn. Each turn array contains zero or more candidates:
{{"turns":[[],[["short stable attribute","literal substring","confirmed"]]]}}

Each candidate is exactly [key, value, strength].

Rules:
- Do not output turn IDs, subjects, timestamps, source_span, or commentary.
- An empty turn array means abstain for that turn.
- Emit every durable personal fact stated by that turn's speaker.
- value must be an identical, case-sensitive substring copied from that turn.
- Keys within one turn must be unique after normalization.
- Reuse the same short key when a later turn updates the same attribute.
- For simultaneous related values, use distinct role-specific keys or one
  composite literal span. Never emit two values for the same key in one turn.
- strength is exactly weak, confirmed, or correction.
- Use correction only when the speaker explicitly changes an earlier value.
- Use weak for hedged or uncertain facts; otherwise use confirmed.
- Advice, greetings, questions without a stated fact, and model filler use [].

PROMPT_VERSION: {PROMPT_VERSION}
HISTORY_JSON:
{payload}
"""


def _all_failures_v3(
    history: HistoryInput,
    kind: str,
    reason: str,
) -> tuple[TurnEnvelopeV2, ...]:
    constructor = TurnEnvelopeV2.error if kind == "error" else TurnEnvelopeV2.malformed
    return tuple(constructor(turn.turn_id, reason) for turn in history.turns)


def _bundle_v3(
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


def _parse_turn_candidates(turn: TurnInput, raw_candidates: object) -> TurnEnvelopeV2:
    if not isinstance(raw_candidates, list):
        return TurnEnvelopeV2.malformed(turn.turn_id, "invalid_turn_candidates")
    if not raw_candidates:
        return TurnEnvelopeV2.abstain(turn.turn_id)

    observations: list[ObservationV2] = []
    for candidate in raw_candidates:
        if not isinstance(candidate, list) or len(candidate) != 3:
            return TurnEnvelopeV2.malformed(turn.turn_id, "invalid_candidate_shape")
        key, value, strength = candidate
        if not all(isinstance(item, str) for item in candidate):
            return TurnEnvelopeV2.malformed(turn.turn_id, "invalid_candidate_type")
        display_key = key.strip()
        slot_key = canonical_key(display_key)
        if not display_key or not slot_key:
            return TurnEnvelopeV2.malformed(turn.turn_id, "invalid_key")
        if not value or value not in turn.content:
            return TurnEnvelopeV2.malformed(turn.turn_id, "source_span_not_literal")
        if strength not in VALID_STRENGTHS:
            return TurnEnvelopeV2.malformed(turn.turn_id, "invalid_strength")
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
    if len(keys) != len(set(keys)):
        return TurnEnvelopeV2.malformed(turn.turn_id, "duplicate_key_within_turn")
    return TurnEnvelopeV2.observed(turn.turn_id, tuple(observations))


def parse_extraction_response_v3(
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
        return _bundle_v3(
            history,
            _all_failures_v3(
                history,
                "malformed",
                f"generation_{completion_reason}",
            ),
            model=model,
            temperature=temperature,
            seed=seed,
            cr_logprob=cr_logprob,
            cr_status=cr_status,
            token_count=token_count,
        )

    root = _json_object(text)
    if root is None or set(root) != ROOT_FIELDS or not isinstance(root.get("turns"), list):
        envelopes = _all_failures_v3(history, "malformed", "invalid_json_root")
    elif len(root["turns"]) != len(history.turns):
        envelopes = _all_failures_v3(history, "malformed", "turn_count_mismatch")
    else:
        envelopes = tuple(
            _parse_turn_candidates(turn, candidates)
            for turn, candidates in zip(history.turns, root["turns"], strict=True)
        )
    return _bundle_v3(
        history,
        envelopes,
        model=model,
        temperature=temperature,
        seed=seed,
        cr_logprob=cr_logprob,
        cr_status=cr_status,
        token_count=token_count,
    )


def error_bundle_v3(
    history: HistoryInput,
    error_type: str,
    *,
    model: str = MODEL,
    temperature: float = 0.0,
    seed: int = SEED,
) -> ExtractionBundleV2:
    return _bundle_v3(
        history,
        _all_failures_v3(history, "error", error_type),
        model=model,
        temperature=temperature,
        seed=seed,
        cr_logprob=None,
        cr_status="missing",
        token_count=0,
    )
