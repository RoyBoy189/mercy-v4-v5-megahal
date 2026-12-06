"""Network-free replay of the frozen extraction-v2 capability responses."""

from __future__ import annotations

import hashlib
import inspect
import json
from pathlib import Path

from .exploratory import _sha256_file, _write_frozen_json
from .extract import MODEL, SEED
from .extract_v2 import (
    PROMPT_VERSION,
    build_extraction_prompt_v2,
    parse_extraction_response_v2,
)
from .preflight_v2 import V2_PREFLIGHT_PROTOCOL, _capability_checks, _scenarios
from .schema import ExtractionBundleV2

FROZEN_V2_PREFLIGHT_SHA256 = (
    "37df7ff6fde31e436f70e3862e7d8347643b27178f215774b76401b0c3c876bc"
)
REPLAY_PROTOCOL = "longmemeval-ku-v2-capability-replay-v1"


def _source_hash(value: object) -> str:
    return hashlib.sha256(inspect.getsource(value).encode()).hexdigest()


def _canonical_hash(value: object) -> str:
    data = json.dumps(
        value,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(data).hexdigest()


def replay_v2_capability(artifact: Path, output: Path) -> dict:
    if not artifact.is_file():
        raise FileNotFoundError("frozen V2 capability artifact is unavailable")
    artifact_hash = _sha256_file(artifact)
    if artifact_hash != FROZEN_V2_PREFLIGHT_SHA256:
        raise ValueError("frozen V2 capability artifact hash mismatch")
    source = json.loads(artifact.read_text(encoding="utf-8"))
    if source.get("protocol") != V2_PREFLIGHT_PROTOCOL:
        raise ValueError("unexpected V2 capability protocol")
    raw_by_scenario = {
        str(row["scenario"]): row
        for row in source.get("raw_generations", [])
    }
    scenarios = _scenarios()
    if set(raw_by_scenario) != {name for name, _history in scenarios}:
        raise ValueError("V2 capability artifact scenarios are incomplete")

    bundles: dict[str, ExtractionBundleV2] = {}
    for name, history in scenarios:
        raw = raw_by_scenario[name]
        telemetry = raw.get("telemetry")
        if not isinstance(telemetry, dict) or telemetry.get("model") != MODEL:
            raise ValueError("V2 capability replay model identity mismatch")
        text = telemetry.get("text")
        if not isinstance(text, str):
            raise TypeError("V2 capability replay response text is invalid")
        bundles[name] = parse_extraction_response_v2(
            history,
            text,
            model=MODEL,
            temperature=0.0,
            seed=SEED,
            cr_logprob=None,
            cr_status="missing",
            token_count=0,
        )

    checks = _capability_checks(bundles)
    replayed = {
        "checks": checks,
        "bundles": {
            name: bundle.to_dict()
            for name, bundle in sorted(bundles.items())
        },
    }
    result = {
        "protocol": REPLAY_PROTOCOL,
        "source_protocol": V2_PREFLIGHT_PROTOCOL,
        "source_artifact_sha256": artifact_hash,
        "model": MODEL,
        "prompt_version": PROMPT_VERSION,
        "prompt_source_sha256": _source_hash(build_extraction_prompt_v2),
        "parser_source_sha256": _source_hash(parse_extraction_response_v2),
        "replay_result_sha256": _canonical_hash(replayed),
        "requests": 0,
        "passed": all(checks.values()),
        **replayed,
    }
    _write_frozen_json(output, result)
    return result
