"""Multi-observation extraction contract for LongMemEval-KU capability work."""

from __future__ import annotations

import json
from collections import Counter

from mercy_v4.perception import canonical_key

from .extract import CS_FLOOR, MODEL, SEED, _json_object
from .schema import (
    ExtractionBundleV2,
    HistoryInput,
    ObservationV2,
    StabilityResult,
    TurnEnvelopeV2,
    TurnInput,
    TurnStabilityV2,
)

PROMPT_VERSION = "longmemeval-ku-extract-v2-multifact"
OBSERVATION_FIELDS = {"key", "value", "source_span", "strength"}
ENVELOPE_FIELDS = {"turn_id", "observations"}


def build_extraction_prompt_v2(history: HistoryInput) -> str:
    payload = json.dumps(history.prompt_dict(), ensure_ascii=False, sort_keys=True)
    return f"""You convert conversation turns into durable atomic memory.

Return one JSON object with exactly one envelope per input turn, in the same
order. Each envelope has a turn_id and an observations array:
{{"turns":[{{"turn_id":"...","observations":[
{{"key":"short stable attribute","value":"literal substring copied from
this turn","source_span":"the exact same literal substring",
"strength":"weak|confirmed|correction"}}
]}}]}}

Rules:
- Do not infer a future question; none is available.
- An empty observations array means abstain for that turn.
- Emit every durable personal fact stated by that turn's speaker.
- value and source_span must be identical exact substrings of the source turn.
- Observation keys within one turn must be unique after normalization.
- For related values, use distinct roles such as old camera lens and current
  camera lens, or one composite literal span. Never emit two simultaneous
  values for the same key.
- Reuse the same short key when a later turn updates the same attribute.
- Use strength correction when the speaker explicitly changes an earlier
  value. correction is a strength, never an operation or envelope type.
- Use weak for hedged or uncertain facts; otherwise use confirmed.
- Advice, greetings, questions without a stated fact, and model filler use an
  empty observations array.
- Emit no commentary and no fields not shown above.

PROMPT_VERSION: {PROMPT_VERSION}
HISTORY_JSON:
{payload}
"""


def _all_failures_v2(
    history: HistoryInput,
    kind: str,
    reason: str,
) -> tuple[TurnEnvelopeV2, ...]:
    constructor = TurnEnvelopeV2.error if kind == "error" else TurnEnvelopeV2.malformed
    return tuple(constructor(turn.turn_id, reason) for turn in history.turns)


def _bundle(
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


def _parse_turn_observations(
    turn: TurnInput,
    item: dict,
) -> TurnEnvelopeV2:
    if set(item) != ENVELOPE_FIELDS:
        return TurnEnvelopeV2.malformed(turn.turn_id, "unexpected_envelope_fields")
    raw_observations = item.get("observations")
    if not isinstance(raw_observations, list):
        return TurnEnvelopeV2.malformed(turn.turn_id, "invalid_observations_array")
    if not raw_observations:
        return TurnEnvelopeV2.abstain(turn.turn_id)

    observations: list[ObservationV2] = []
    failure: str | None = None
    for raw in raw_observations:
        if not isinstance(raw, dict) or set(raw) != OBSERVATION_FIELDS:
            failure = "invalid_observation_fields"
            break
        key, value = raw.get("key"), raw.get("value")
        span, strength = raw.get("source_span"), raw.get("strength")
        display_key = key.strip() if isinstance(key, str) else ""
        slot_key = canonical_key(display_key)
        if not display_key or not slot_key:
            failure = "invalid_key"
            break
        if not isinstance(value, str) or not isinstance(span, str) or value != span:
            failure = "value_span_mismatch"
            break
        if not value or value not in turn.content:
            failure = "source_span_not_literal"
            break
        if strength not in ("weak", "confirmed", "correction"):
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
                source_span=span,
            )
        )
    if failure:
        return TurnEnvelopeV2.malformed(turn.turn_id, failure)
    keys = [observation.slot_key for observation in observations]
    if len(keys) != len(set(keys)):
        return TurnEnvelopeV2.malformed(turn.turn_id, "duplicate_key_within_turn")
    return TurnEnvelopeV2.observed(turn.turn_id, tuple(observations))


def parse_extraction_response_v2(
    history: HistoryInput,
    text: str,
    *,
    model: str = MODEL,
    temperature: float = 0.0,
    seed: int = SEED,
    cr_logprob: float | None = None,
    cr_status: str = "missing",
    token_count: int = 0,
) -> ExtractionBundleV2:
    root = _json_object(text)
    if root is None or set(root) != {"turns"} or not isinstance(root.get("turns"), list):
        return _bundle(
            history,
            _all_failures_v2(history, "malformed", "invalid_json_root"),
            model=model,
            temperature=temperature,
            seed=seed,
            cr_logprob=cr_logprob,
            cr_status=cr_status,
            token_count=token_count,
        )

    raw_envelopes = root["turns"]
    if not all(isinstance(item, dict) for item in raw_envelopes):
        envelopes = _all_failures_v2(history, "malformed", "invalid_turn_envelope")
        return _bundle(
            history,
            envelopes,
            model=model,
            temperature=temperature,
            seed=seed,
            cr_logprob=cr_logprob,
            cr_status=cr_status,
            token_count=token_count,
        )
    expected = {turn.turn_id: turn for turn in history.turns}
    expected_ids = tuple(expected)
    ids = [item.get("turn_id") for item in raw_envelopes]
    if any(turn_id not in expected for turn_id in ids) or len(ids) != len(set(ids)):
        envelopes = _all_failures_v2(
            history, "malformed", "unexpected_or_duplicate_turn_id"
        )
        return _bundle(
            history,
            envelopes,
            model=model,
            temperature=temperature,
            seed=seed,
            cr_logprob=cr_logprob,
            cr_status=cr_status,
            token_count=token_count,
        )
    if set(ids) == set(expected_ids) and tuple(ids) != expected_ids:
        envelopes = _all_failures_v2(history, "malformed", "turn_envelope_order_mismatch")
        return _bundle(
            history,
            envelopes,
            model=model,
            temperature=temperature,
            seed=seed,
            cr_logprob=cr_logprob,
            cr_status=cr_status,
            token_count=token_count,
        )

    by_id = {item["turn_id"]: item for item in raw_envelopes}
    envelopes = tuple(
        TurnEnvelopeV2.malformed(turn.turn_id, "missing_turn_envelope")
        if turn.turn_id not in by_id
        else _parse_turn_observations(turn, by_id[turn.turn_id])
        for turn in history.turns
    )
    return _bundle(
        history,
        envelopes,
        model=model,
        temperature=temperature,
        seed=seed,
        cr_logprob=cr_logprob,
        cr_status=cr_status,
        token_count=token_count,
    )


def error_bundle_v2(
    history: HistoryInput,
    error_type: str,
    *,
    model: str = MODEL,
    temperature: float = 0.0,
    seed: int = SEED,
) -> ExtractionBundleV2:
    return _bundle(
        history,
        _all_failures_v2(history, "error", error_type),
        model=model,
        temperature=temperature,
        seed=seed,
        cr_logprob=None,
        cr_status="missing",
        token_count=0,
    )


def compute_bundle_cs_v2(
    bundles: list[ExtractionBundleV2] | tuple[ExtractionBundleV2, ...],
    floor: float = CS_FLOOR,
) -> StabilityResult:
    if not 0.0 <= floor <= 1.0:
        raise ValueError("CS floor must be between zero and one")
    if not bundles:
        return StabilityResult(0.0, False, None, 0, 0, 0)
    if len({bundle.question_id for bundle in bundles}) != 1:
        raise ValueError("CS bundles must describe one question")
    signatures = [bundle.canonical_signature for bundle in bundles]
    counts = Counter(signature for signature in signatures if signature is not None)
    if counts:
        winning_count = max(counts.values())
        majority = min(signature for signature, count in counts.items() if count == winning_count)
    else:
        winning_count, majority = 0, None
    total = len(bundles)
    valid = sum(signature is not None for signature in signatures)
    cs = winning_count / total
    return StabilityResult(cs, cs >= floor, majority, total, valid, total - valid)


def compute_turn_stability_v2(
    bundles: list[ExtractionBundleV2] | tuple[ExtractionBundleV2, ...],
    floor: float = CS_FLOOR,
) -> TurnStabilityV2:
    if not 0.0 <= floor <= 1.0:
        raise ValueError("CS floor must be between zero and one")
    if not bundles:
        return TurnStabilityV2(0.0, 0.0, 0, 0)
    if len({bundle.question_id for bundle in bundles}) != 1:
        raise ValueError("turn-level CS bundles must describe one question")
    reference_ids = tuple(envelope.turn_id for envelope in bundles[0].envelopes)
    if not reference_ids or any(
        tuple(envelope.turn_id for envelope in bundle.envelopes) != reference_ids
        for bundle in bundles
    ):
        raise ValueError("turn-level CS requires aligned envelopes")
    scores: list[float] = []
    total = len(bundles)
    for index in range(len(reference_ids)):
        signatures = [bundle.envelopes[index].canonical_signature for bundle in bundles]
        counts = Counter(signature for signature in signatures if signature is not None)
        scores.append((max(counts.values()) if counts else 0) / total)
    return TurnStabilityV2(
        sum(scores) / len(scores),
        min(scores),
        len(scores),
        sum(score < floor for score in scores),
    )
