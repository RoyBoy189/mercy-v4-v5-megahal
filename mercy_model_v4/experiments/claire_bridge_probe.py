"""Mercy-native CS + CR_log perception probe.

This is an explicit experiment runner, never imported by the agent. The
default model is local; cloud models must be selected deliberately.

    py -3 experiments/claire_bridge_probe.py --model llama3.2:1b
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from functools import partial
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO))

from experiments.boundary_judge.claire_bridge import (  # noqa: E402
    ParseOutcome,
    PerceptionStability,
    pushback_score,
)
from experiments.boundary_judge.ollama_telemetry import (  # noqa: E402
    GenerationTelemetry,
    OllamaTelemetryClient,
)

ROWS = REPO / "experiments" / "normalisation" / "unpinned.jsonl"
PROBE_SOURCE = REPO / "experiments" / "perception_probe" / "probe_local_1b.py"
PROMPT_VERSION = "phase5-v1-probe-prompt"


def load_prompt() -> tuple[str, str]:
    source = PROBE_SOURCE.read_text(encoding="utf-8")
    system = source.split('SYSTEM = """')[1].split('"""')[0]
    fewshot = source.split('FEWSHOT = """')[1].split('"""')[0]
    prompt = system + "\n\n" + fewshot + "TEXT: "
    return prompt, hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def decode_parse(raw: str) -> ParseOutcome:
    first = raw.strip().splitlines()[0] if raw.strip() else ""
    try:
        obj = json.loads(first[first.index("{"):first.rindex("}") + 1])
    except (ValueError, json.JSONDecodeError):
        return ParseOutcome.malformed("invalid_json")
    if not isinstance(obj, dict):
        return ParseOutcome.malformed("json_not_object")
    if obj.get("abstain") is True:
        return ParseOutcome.abstain()
    key, value = obj.get("key"), obj.get("value")
    if not isinstance(key, str) or not isinstance(value, str):
        return ParseOutcome.malformed("missing_key_or_value")
    try:
        return ParseOutcome.observe(key, value)
    except ValueError:
        return ParseOutcome.malformed("empty_key_or_value")


def telemetry_summary(telemetry: GenerationTelemetry) -> dict:
    return {
        "model": telemetry.model,
        "token_count": telemetry.cr_logprob.token_count,
        "cr_logprob": telemetry.cr_logprob.value,
        "cr_status": telemetry.cr_logprob.status,
        "cr_reason": telemetry.cr_logprob.reason,
        "top_logprob_positions": len(telemetry.top_logprobs),
    }


def verdict_for(model: str, mean_cs: float, cs_floor: float) -> str:
    result = "MEETS STABILITY FLOOR" if mean_cs >= cs_floor else "BELOW STABILITY FLOOR"
    return f"{model}: {result} (diagnostic only)"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="llama3.2:1b")
    parser.add_argument("--seed", type=int, default=20260823)
    parser.add_argument("--k", type=int, default=4)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--cs-floor", type=float, default=0.60)
    parser.add_argument("--max-tokens", type=int, default=96)
    parser.add_argument("--top-logprobs", type=int, default=5)
    parser.add_argument("--output", type=Path)
    return parser


def sample_parse(
    client: OllamaTelemetryClient,
    args: argparse.Namespace,
    prompt_head: str,
    telemetry_samples: list[GenerationTelemetry | None],
    text: str,
    temperature: float,
) -> ParseOutcome:
    try:
        telemetry = client.generate(
            args.model,
            prompt_head + text,
            temperature=temperature,
            max_tokens=args.max_tokens,
            top_logprobs=args.top_logprobs,
        )
    # A request failure is measurement data. Keep it typed and in the CS
    # denominator without copying endpoint details into the report.
    except Exception as exc:
        telemetry_samples.append(None)
        return ParseOutcome.error(type(exc).__name__)
    telemetry_samples.append(telemetry)
    return decode_parse(telemetry.text)


def run(args: argparse.Namespace, client: OllamaTelemetryClient | None = None) -> dict:
    prompt_head, prompt_hash = load_prompt()
    rows = [
        json.loads(line) for line in ROWS.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    rng = random.Random(args.seed)
    selected = rng.sample(rows, min(args.limit, len(rows)))
    stability = PerceptionStability(
        k=args.k, temperature=args.temperature, cs_floor=args.cs_floor,
    )
    client = client or OllamaTelemetryClient()
    results: list[dict] = []

    for row in selected:
        telemetry_samples: list[GenerationTelemetry | None] = []
        parse_once = partial(sample_parse, client, args, prompt_head, telemetry_samples)

        assessment = stability.assess(parse_once, row["text"])
        primary = telemetry_samples[0] if telemetry_samples else None
        results.append({
            "text": row["text"],
            "expected_key": row.get("key"),
            "expected_value": row.get("value"),
            "cs": assessment.cs,
            "stable": assessment.stable,
            "majority_signature": assessment.majority_signature,
            "valid_count": assessment.valid_count,
            "failure_count": assessment.failure_count,
            "parse_samples": [sample.to_dict() for sample in assessment.samples],
            "primary_cr": primary.cr_logprob.value if primary else None,
            "primary_cr_status": primary.cr_logprob.status if primary else "request_error",
            "telemetry_samples": [
                telemetry_summary(sample) if sample else {"cr_status": "request_error"}
                for sample in telemetry_samples
            ],
            "pushback": pushback_score(row["text"]),
        })

    mean_cs = sum(item["cs"] for item in results) / len(results) if results else 0.0
    measured = sum(
        sample.get("cr_status") == "measured"
        for result in results for sample in result["telemetry_samples"]
    )
    total_telemetry = sum(len(result["telemetry_samples"]) for result in results)
    return {
        "schema_version": 1,
        "model": args.model,
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": prompt_hash,
        "seed": args.seed,
        "k": args.k,
        "limit": len(results),
        "temperature": args.temperature,
        "cs_floor": args.cs_floor,
        "max_tokens": args.max_tokens,
        "top_logprobs": args.top_logprobs,
        "mean_cs": mean_cs,
        "telemetry_measured_count": measured,
        "telemetry_total_count": total_telemetry,
        "verdict": verdict_for(args.model, mean_cs, args.cs_floor),
        "results": results,
    }


def main() -> int:
    args = build_parser().parse_args()
    report = run(args)
    rendered = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
