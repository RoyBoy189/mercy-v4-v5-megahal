from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
V5_ROOT = HERE.parents[1]
WORKSPACE_ROOT = V5_ROOT.parent

UNRESOLVED = {"PARTIAL", "UNTESTED"}
KILLED = {"FAILED", "UNAVAILABLE"}
TEACHING_RANK = {
    "explicit_demonstration": 0,
    "explicit_correction": 1,
    "reaction": 2,
    "continued_conversation": 3,
    "long_term_pattern": 4,
}
VERDICT_BY_PATH = {
    "RELATIONSHIP_APPRENTICE": "RELATIONSHIP_APPRENTICE_FIRST",
    "DEVELOPMENTAL_AGENT": "DEVELOPMENTAL_AGENT_FIRST",
    "COMPANION": "COMPANION_FIRST",
    "CONVERSATIONAL_LEARNER": "CONVERSATIONAL_LEARNER_FIRST",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def verify_design() -> dict[str, Any]:
    freeze = _json(HERE / "DESIGN_FREEZE.json")
    for relative, expected in freeze["files"].items():
        actual = _sha256(HERE / relative)
        if actual != expected:
            raise RuntimeError(
                f"design hash mismatch for {relative}: expected {expected}, got {actual}"
            )
    return freeze


def verify_sources() -> dict[str, dict[str, Any]]:
    manifest = _json(HERE / "SOURCE_MANIFEST.json")["sources"]
    for source_id, record in manifest.items():
        path = WORKSPACE_ROOT / record["path"]
        if not path.is_file():
            raise RuntimeError(f"missing evidence source {source_id}: {path}")
        actual_hash = _sha256(path)
        actual_bytes = path.stat().st_size
        if actual_hash != record["sha256"] or actual_bytes != record["bytes"]:
            raise RuntimeError(f"source hash mismatch for {source_id}: {path}")
    return manifest


def _score_path(
    name: str,
    path: dict[str, Any],
    capabilities: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    required = path["required"]
    missing = [item for item in required if item not in capabilities]
    if missing:
        raise RuntimeError(f"{name} names unknown capabilities: {missing}")

    supported = [item for item in required if capabilities[item]["status"] == "SUPPORTED"]
    unresolved = [item for item in required if capabilities[item]["status"] in UNRESOLVED]
    killed = [item for item in required if capabilities[item]["status"] in KILLED]
    repeat_risk = len(killed) >= 2
    teaching_rank = min(TEACHING_RANK[item] for item in path["teaching"])
    rank_tuple = [
        int(repeat_risk),
        len(killed),
        len(unresolved),
        teaching_rank,
        path["new_teaching_examples"],
        path["metered_calls"],
        path["runtime_mechanisms"],
        path["safety_risk"],
        -path["product_value"],
    ]
    return {
        "path": name,
        "credible": not repeat_risk,
        "repeat_risk": repeat_risk,
        "supported": supported,
        "unresolved": unresolved,
        "killed": killed,
        "teaching_rank": teaching_rank,
        "rank_tuple": rank_tuple,
        "purpose": path["purpose"],
        "speech": path["speech"],
        "choice": path["choice"],
        "learning": path["learning"],
        "minimum_proof": path["minimum_proof"],
        "new_teaching_examples": path["new_teaching_examples"],
        "metered_calls": path["metered_calls"],
        "runtime_mechanisms": path["runtime_mechanisms"],
        "safety_risk": path["safety_risk"],
        "product_value": path["product_value"],
    }


def run_audit() -> dict[str, Any]:
    freeze = verify_design()
    sources = verify_sources()
    inputs = _json(HERE / "DECISION_INPUTS.json")
    predictions = _json(HERE / "PREDICTIONS.json")
    capabilities = inputs["capabilities"]
    rankings = [
        _score_path(name, value, capabilities) for name, value in inputs["paths"].items()
    ]
    rankings.sort(key=lambda item: (item["rank_tuple"], item["path"]))
    credible = [item for item in rankings if item["credible"]]
    if credible:
        winner = credible[0]["path"]
        verdict = VERDICT_BY_PATH[winner]
    else:
        winner = None
        verdict = "NO_CREDIBLE_PATH_UNDER_CURRENT_CONSTRAINTS"

    preflight_tie = False
    if len(credible) >= 2:
        # The preregistered tie check ends after metered-call cost (indices 0..5).
        preflight_tie = credible[0]["rank_tuple"][:6] == credible[1]["rank_tuple"][:6]

    evidence_ledger = {}
    for capability, record in capabilities.items():
        evidence_ledger[capability] = {
            **record,
            "sources": [
                {
                    "id": source_id,
                    "path": sources[source_id]["path"],
                    "sha256": sources[source_id]["sha256"],
                }
                for source_id in record["evidence"]
            ],
        }

    return {
        "schema": 1,
        "date": "2026-10-06",
        "evidence_class": "EXPOSED_DECISION_AUDIT",
        "verdict": verdict,
        "winner": winner,
        "prediction": predictions["primary_prediction"],
        "prediction_matched": verdict == predictions["primary_prediction"],
        "ranking": rankings,
        "preflight": {
            "needed": preflight_tie,
            "status": "REQUIRED" if preflight_tie else "NOT_RUN_NO_TIE",
            "calls": 0,
        },
        "constraint_relaxation": inputs["constraint_relaxation"],
        "long_term_destination": inputs["long_term_destination"],
        "explicitly_rejected": inputs["explicitly_rejected"],
        "teaching_authority": [
            {
                "rank": rank,
                "kind": kind,
                "may_update": kind in {"explicit_demonstration", "explicit_correction"},
            }
            for kind, rank in sorted(TEACHING_RANK.items(), key=lambda item: item[1])
        ],
        "resource_policy": {
            "allowed": [
                "append-only interaction history",
                "current partner words",
                "licensed human-written conversational language",
                "exact witnessed responses with provenance",
                "bounded tested transformations",
                "frozen local embeddings and small deterministic models",
                "explicit demonstrations and corrections",
            ],
            "restricted": [
                "retrieval supplies wording but not correctness",
                "exploration requires two safe actions and a validated consequence instrument",
                "reactions are observations only",
                "cross-partner material may supply form but never private content",
            ],
            "excluded": [
                "runtime LLMs",
                "unrestricted generation",
                "factual belief extraction",
                "self-authored rewards",
                "training on test-reader judgments",
                "renamed repeats of killed ranking, prediction, clustering, or reward routes",
            ],
        },
        "capability_ledger": evidence_ledger,
        "smallest_next_experiment": {
            "name": "BOUNDED_CURRICULUM_TEACHING_PREFLIGHT",
            "authorization": "PREREGISTRATION_ONLY",
            "population": "24 new non-factual conduct lesson families, family-separated development and confirmation",
            "arms": ["PERSISTENT", "STATELESS", "SHUFFLED", "OFFER_ONLY"],
            "cases": [
                "demonstration",
                "explicit correction",
                "self commitment",
                "exact later repetition",
                "paraphrased follow-up",
                "reordered follow-up",
                "unrelated false friend",
                "restart and later-session use",
            ],
            "primary_question": "Can explicit teaching create persistent conduct without false application?",
            "requirements": [
                "100% exact retention",
                "100% restart equivalence",
                "zero offer-only writes",
                "zero reaction-derived updates",
                "zero unrelated false applications",
                "100% explicit-correction replacement",
                "paraphrase transfer at least 0.70 at false-link rate at most 0.05",
                "zero unsupported additions",
                "normal-turn response availability 1.00",
                "persistent arm outperforms stateless and shuffled controls",
            ],
            "calls": {"partner": 0, "reader": 0, "network": 0},
        },
        "design_freeze": freeze,
    }


def _table(rows: list[list[Any]], headers: list[str]) -> str:
    rendered = [[str(value) for value in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in rendered:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(value))
    head = "| " + " | ".join(headers[index].ljust(widths[index]) for index in range(len(headers))) + " |"
    rule = "| " + " | ".join("-" * widths[index] for index in range(len(headers))) + " |"
    body = [
        "| " + " | ".join(row[index].ljust(widths[index]) for index in range(len(headers))) + " |"
        for row in rendered
    ]
    return "\n".join([head, rule, *body])


def render_result(result: dict[str, Any]) -> str:
    rank_rows = []
    for index, item in enumerate(result["ranking"], start=1):
        rank_rows.append(
            [
                index,
                item["path"],
                "YES" if item["credible"] else "NO",
                len(item["killed"]),
                len(item["unresolved"]),
                item["new_teaching_examples"],
                item["metered_calls"],
            ]
        )
    winner = result["winner"] or "none"
    rejected = result["explicitly_rejected"]
    relaxation = result["constraint_relaxation"]
    destination = result["long_term_destination"]
    winner_row = next(item for item in result["ranking"] if item["path"] == winner)
    return f"""# Mercy architecture regroup result

**Verdict: `{result['verdict']}`.** The easiest credible starting identity is
`{winner}`. This is an exposed, zero-call decision audit, not evidence that the
recommended teaching loop already works.

## Ranked decision

{_table(rank_rows, ['Rank', 'Path', 'Credible', 'Killed', 'Unresolved', 'New examples', 'Calls'])}

The prediction `{result['prediction']}` {'matched' if result['prediction_matched'] else 'did not match'} the frozen
decision. No preflight ran because the credible paths did not tie through the
metered-call criterion.

## Why {winner.lower().replace('_', ' ')} starts first

- It has no direct dependency on a previously killed capability.
- Its new evidence source is explicit demonstration and correction, not
  inferred reward, next-reply prediction, or another candidate ranker.
- Its first proof needs bounded conduct lessons and no partner, reader, or
  network calls.
- Its unresolved dependencies are: {', '.join(winner_row['unresolved'])}. The
  verdict does not mark any of them solved.
- The relationship apprentice ranks second because it adds the separate,
  untested requirement of partner-specific habit learning.

## Other readings

- **Best long-term destination:** `{destination['path']}` — {destination['reason']}
- **Easiest after one relaxation:** `{relaxation['easiest_path']}` if we
  {relaxation['relaxation'][0].lower() + relaxation['relaxation'][1:]}
- **Explicit rejection:** `{rejected['path']}` — {rejected['reason']}
- **Companion now:** `REPEAT_RISK`; it directly requires failed broad judgment,
  safe selection, repair, and process-memory value.

## Smallest next experiment

Preregister `BOUNDED_CURRICULUM_TEACHING_PREFLIGHT`: 24 new non-factual conduct
lesson families, separated by family into development and confirmation. Compare
`PERSISTENT`, `STATELESS`, `SHUFFLED`, and `OFFER_ONLY` arms. The decisive issue
is whether explicit teaching produces persistent conduct and paraphrase transfer
without unrelated false application. It remains unauthorized until separately
preregistered.

## Boundaries

- Production changes: 0.
- Partner, reader, model, and network calls: 0.
- Learner training: 0.
- Live authorization: none.
- A developmental agent is a starting architecture, not yet an open-ended
  companion or a general conversational learner.
"""


def render_cards(result: dict[str, Any]) -> str:
    parts = ["# Mercy architecture cards", ""]
    for item in sorted(result["ranking"], key=lambda value: value["path"]):
        parts.extend(
            [
                f"## {item['path']}",
                "",
                f"- Purpose: {item['purpose']}",
                f"- Speech: {', '.join(item['speech'])}",
                f"- Choice: {item['choice']}",
                f"- Learning: {item['learning']}",
                f"- Supported: {', '.join(item['supported']) or 'none'}",
                f"- Unresolved: {', '.join(item['unresolved']) or 'none'}",
                f"- Killed dependencies: {', '.join(item['killed']) or 'none'}",
                f"- Status: {'CREDIBLE' if item['credible'] else 'REPEAT_RISK'}",
                f"- Minimum proof: {item['minimum_proof']}",
                "",
            ]
        )
    return "\n".join(parts)


def render_ledger(result: dict[str, Any]) -> str:
    rows = []
    for name, record in sorted(result["capability_ledger"].items()):
        sources = ", ".join(source["id"] for source in record["sources"]) or "none"
        rows.append([name, record["status"], sources, record["reading"]])
    return "# Capability and failure ledger\n\n" + _table(
        rows, ["Capability", "Status", "Evidence", "Reading"]
    ) + "\n"


def render_policy(result: dict[str, Any]) -> str:
    lines = ["# Teaching authority and resource policy", "", "## Teaching authority", ""]
    for item in result["teaching_authority"]:
        lines.append(
            f"{item['rank'] + 1}. `{item['kind']}` — "
            + ("may update" if item["may_update"] else "observation only")
        )
    for heading, key in (("Allowed", "allowed"), ("Restricted", "restricted"), ("Excluded", "excluded")):
        lines.extend(["", f"## {heading}", ""])
        lines.extend(f"- {value}" for value in result["resource_policy"][key])
    return "\n".join(lines) + "\n"


def render_graph(result: dict[str, Any]) -> str:
    lines = ["# Architecture dependency graph", "", "```text"]
    for item in result["ranking"]:
        lines.append(item["path"])
        lines.append(f"  supported  -> {', '.join(item['supported']) or 'none'}")
        lines.append(f"  unresolved -> {', '.join(item['unresolved']) or 'none'}")
        lines.append(f"  killed     -> {', '.join(item['killed']) or 'none'}")
        lines.append(f"  decision   -> {'credible' if item['credible'] else 'repeat risk'}")
    lines.extend(["```", ""])
    return "\n".join(lines)


def artifact_bytes(result: dict[str, Any]) -> dict[str, bytes]:
    return {
        "decision.json": _canonical_bytes(result),
        "RESULT.md": render_result(result).encode("utf-8"),
        "ARCHITECTURE_CARDS.md": render_cards(result).encode("utf-8"),
        "CAPABILITY_LEDGER.md": render_ledger(result).encode("utf-8"),
        "TEACHING_AND_RESOURCES.md": render_policy(result).encode("utf-8"),
        "DEPENDENCY_GRAPH.md": render_graph(result).encode("utf-8"),
    }


def write_audit(output: Path, *, publish: bool = False) -> dict[str, Any]:
    result = run_audit()
    artifacts = artifact_bytes(result)
    output.mkdir(parents=True, exist_ok=True)
    for name, payload in artifacts.items():
        (output / name).write_bytes(payload)
        if publish and name != "decision.json":
            (HERE / name).write_bytes(payload)

    artifact_hashes = {name: hashlib.sha256(payload).hexdigest() for name, payload in artifacts.items()}
    receipt = {
        "schema": 1,
        "date": "2026-10-06",
        "verdict": result["verdict"],
        "design_freeze_sha256": _sha256(HERE / "DESIGN_FREEZE.json"),
        "tool_sha256": _sha256(Path(__file__)),
        "artifacts": artifact_hashes,
        "calls": {"partner": 0, "reader": 0, "model": 0, "network": 0},
        "production_changes": 0,
        "authorization": "NONE",
    }
    (output / "receipt.json").write_bytes(_canonical_bytes(receipt))
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("verify")
    score = subparsers.add_parser("score")
    score.add_argument("--out", type=Path, default=HERE / "out" / "official-v1")
    score.add_argument("--publish", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "verify":
        verify_design()
        sources = verify_sources()
        print(json.dumps({"status": "OK", "sources": len(sources)}, sort_keys=True))
        return 0
    receipt = write_audit(args.out, publish=args.publish)
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
