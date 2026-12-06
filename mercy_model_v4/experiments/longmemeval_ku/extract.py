"""Question-independent extraction and Claire-style bundle stability."""

from __future__ import annotations

import json
from collections import Counter

from mercy_v4.perception import canonical_key

from .schema import (
    ExtractionBundle,
    HistoryInput,
    Observation,
    StabilityResult,
    TurnOutcome,
)

PROMPT_VERSION = "longmemeval-ku-extract-v1"
MODEL = "gemma4:31b-cloud"
SEED = 20260825
CS_FLOOR = 0.60


def build_extraction_prompt(history: HistoryInput) -> str:
    payload = json.dumps(history.prompt_dict(), ensure_ascii=False, sort_keys=True)
    return f"""You convert conversation turns into durable atomic memory.

For every input turn, return exactly one outcome in the same order. Return one
JSON object only:
{{"outcomes":[{{"turn_id":"...","op":"abstain"}} or
{{"turn_id":"...","op":"observe","key":"short stable attribute",
"value":"literal substring copied from this turn","source_span":"the exact
same literal substring","strength":"weak|confirmed|correction"}}]}}

Rules:
- Do not infer a future question; none is available.
- Observe only durable personal facts stated by that turn's speaker.
- value and source_span must be identical exact substrings of the source turn.
- Reuse the same short key when a later turn updates the same attribute.
- correction means the speaker explicitly changes an earlier value.
- weak means hedged or uncertain; otherwise use confirmed.
- Advice, greetings, questions without a stated fact, and model filler abstain.
- Emit no commentary and no fields not shown above.

HISTORY_JSON:
{payload}
"""


def _all_failures(history: HistoryInput, kind: str, reason: str) -> tuple[TurnOutcome, ...]:
    constructor = TurnOutcome.error if kind == "error" else TurnOutcome.malformed
    return tuple(constructor(turn.turn_id, reason) for turn in history.turns)


def _json_object(text: str) -> dict | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        cleaned = "\n".join(lines[1:-1]).strip() if len(lines) >= 3 else ""
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            value = json.loads(cleaned[start:end + 1])
        except json.JSONDecodeError:
            return None
    return value if isinstance(value, dict) else None


def parse_extraction_response(
    history: HistoryInput,
    text: str,
    *,
    model: str = MODEL,
    temperature: float = 0.0,
    seed: int = SEED,
    cr_logprob: float | None = None,
    cr_status: str = "missing",
    token_count: int = 0,
) -> ExtractionBundle:
    root = _json_object(text)
    if root is None or not isinstance(root.get("outcomes"), list):
        outcomes = _all_failures(history, "malformed", "invalid_json_root")
        return ExtractionBundle(
            history.question_id, outcomes, model, PROMPT_VERSION, temperature, seed,
            cr_logprob, cr_status, token_count,
        )

    expected = {turn.turn_id: turn for turn in history.turns}
    raw_outcomes = root["outcomes"]
    ids = [item.get("turn_id") for item in raw_outcomes if isinstance(item, dict)]
    if any(turn_id not in expected for turn_id in ids) or len(ids) != len(set(ids)):
        outcomes = _all_failures(history, "malformed", "unexpected_or_duplicate_turn_id")
        return ExtractionBundle(
            history.question_id, outcomes, model, PROMPT_VERSION, temperature, seed,
            cr_logprob, cr_status, token_count,
        )

    by_id = {item["turn_id"]: item for item in raw_outcomes if isinstance(item, dict)}
    outcomes: list[TurnOutcome] = []
    for turn in history.turns:
        item = by_id.get(turn.turn_id)
        if item is None:
            outcomes.append(TurnOutcome.malformed(turn.turn_id, "missing_turn_outcome"))
            continue
        op = item.get("op")
        if op == "abstain":
            outcomes.append(TurnOutcome.abstain(turn.turn_id))
            continue
        if op != "observe":
            outcomes.append(TurnOutcome.malformed(turn.turn_id, "invalid_operation"))
            continue

        key, value = item.get("key"), item.get("value")
        span, strength = item.get("source_span"), item.get("strength")
        if not isinstance(key, str) or not canonical_key(key):
            outcomes.append(TurnOutcome.malformed(turn.turn_id, "invalid_key"))
            continue
        if not isinstance(value, str) or not isinstance(span, str) or value != span:
            outcomes.append(TurnOutcome.malformed(turn.turn_id, "value_span_mismatch"))
            continue
        if not value or value not in turn.content:
            outcomes.append(TurnOutcome.malformed(turn.turn_id, "source_span_not_literal"))
            continue
        if strength not in ("weak", "confirmed", "correction"):
            outcomes.append(TurnOutcome.malformed(turn.turn_id, "invalid_strength"))
            continue
        observation = Observation(
            turn.turn_id, turn.role, canonical_key(key), value, strength,
            turn.timestamp, span,
        )
        outcomes.append(TurnOutcome.observe(observation))

    return ExtractionBundle(
        history.question_id, tuple(outcomes), model, PROMPT_VERSION, temperature, seed,
        cr_logprob, cr_status, token_count,
    )


def error_bundle(
    history: HistoryInput,
    error_type: str,
    *,
    model: str = MODEL,
    temperature: float = 0.0,
    seed: int = SEED,
) -> ExtractionBundle:
    return ExtractionBundle(
        history.question_id,
        _all_failures(history, "error", error_type),
        model,
        PROMPT_VERSION,
        temperature,
        seed,
    )


def compute_bundle_cs(
    bundles: list[ExtractionBundle] | tuple[ExtractionBundle, ...],
    floor: float = CS_FLOOR,
) -> StabilityResult:
    if not 0.0 <= floor <= 1.0:
        raise ValueError("CS floor must be between zero and one")
    if not bundles:
        return StabilityResult(0.0, False, None, 0, 0, 0)
    question_ids = {bundle.question_id for bundle in bundles}
    if len(question_ids) != 1:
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
