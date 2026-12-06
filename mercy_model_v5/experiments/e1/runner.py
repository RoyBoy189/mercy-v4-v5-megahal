"""Metered E1 runner with hard authorization, hash, budget, and resume gates."""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .build import (
    GateError,
    canonical_sha,
    load_persona_sheets,
    read_json,
    sha256_path,
    verify_roy_approval,
)
from .partner import GEMMA_SPEC, Partner, make_partner

PartnerFactory = Callable[[str, str, int], Partner]


@dataclass(frozen=True)
class RunConfig:
    partner_spec: str
    allow_metered: bool
    max_calls: int | None
    seed: int = 20260928


class DurableJSONL:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, row: dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def rows(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _system_prompt(sheet: dict[str, Any]) -> str:
    facts = "\n".join(f"- {fact['statement']}" for fact in sheet["facts"])
    return (
        "You are the conversation partner described below. Stay faithful to every fact, answer naturally in one "
        "short line, and correct claims that conflict with the facts.\n" + facts
    )


def _verify_freeze(
    freeze_path: Path,
    prereg: Path,
    predictions: Path,
    approval: Path,
    builder: Path,
    harness: Path,
    runner: Path,
) -> None:
    freeze = read_json(freeze_path)
    if freeze.get("schema") != "mercy.e1.freeze.v1" or freeze.get("status") != "FROZEN":
        raise GateError("E1 freeze manifest is not FROZEN")
    actual = {
        "prereg_sha256": sha256_path(prereg),
        "predictions_sha256": sha256_path(predictions),
        "persona_approval_sha256": sha256_path(approval),
        "builder_sha256": sha256_path(builder),
    }
    if any(freeze.get(key) != value for key, value in actual.items()):
        raise GateError("E1 frozen source hash mismatch")
    harness_hashes = freeze.get("partner_harness_source_sha256", {})
    if harness_hashes.get("experiments/e1/partner.py") != sha256_path(harness):
        raise GateError("E1 frozen partner-harness hash mismatch")
    if harness_hashes.get("experiments/e1/runner.py") != sha256_path(runner):
        raise GateError("E1 frozen runner hash mismatch")


def _verify_cap(cap_path: Path, report: dict[str, Any], config: RunConfig) -> None:
    cap = read_json(cap_path)
    if cap.get("schema") != "mercy.e1.roy-call-cap.v1" or cap.get("status") != "APPROVED":
        raise GateError("Roy call-cap authorization is not APPROVED")
    if str(cap.get("authorized_by", "")).casefold() != "roy":
        raise GateError("call cap must be authorized_by Roy")
    if cap.get("item_manifest_sha256") != report.get("items_sha256"):
        raise GateError("call-cap authorization is for a different item manifest")
    approved = cap.get("maximum_calls")
    if not isinstance(approved, int) or approved <= 0:
        raise GateError("Roy's maximum_calls must be a positive integer")
    if config.max_calls is None or config.max_calls > approved:
        raise GateError("requested maximum exceeds Roy's authorized cap")
    if report.get("required_calls", 0) > config.max_calls:
        raise GateError("the complete E1 plan exceeds the requested maximum")


def validate_run_gates(
    config: RunConfig,
    report: dict[str, Any],
    cap_path: Path,
    *,
    freeze_path: Path,
    prereg: Path,
    predictions: Path,
    approval: Path,
    builder: Path,
    harness: Path,
    runner: Path,
    items_path: Path,
) -> None:
    if config.partner_spec != GEMMA_SPEC:
        raise GateError(f"E1 permits only {GEMMA_SPEC}")
    if not config.allow_metered or config.max_calls is None:
        raise GateError("live E1 requires --allow-metered and --max-calls")
    if report.get("status") != "READY":
        raise GateError("blind well-formedness preflight is incomplete")
    if report.get("items_sha256") != sha256_path(items_path):
        raise GateError("item manifest changed after build")
    if report.get("manifest_identity_sha256") != canonical_sha({k: v for k, v in report.items() if k != "manifest_identity_sha256"}):
        raise GateError("build report identity mismatch")
    _verify_freeze(freeze_path, prereg, predictions, approval, builder, harness, runner)
    _verify_cap(cap_path, report, config)


def source_hashes(paths: dict[str, Path]) -> dict[str, str]:
    return {name: sha256_path(path) for name, path in paths.items()}


def verify_frozen_dependency_hashes(
    freeze_path: Path, repo_root: Path, persona_dir: Path
) -> dict[str, Path]:
    freeze = read_json(freeze_path)
    paths: dict[str, Path] = {}
    for persona, expected in freeze.get("new_persona_sheet_sha256", {}).items():
        path = persona_dir / f"{persona}.v2.json"
        if not path.is_file() or sha256_path(path) != expected:
            raise GateError(f"E1 frozen persona sheet changed: {persona}")
        paths[f"persona_{persona}"] = path
    for relative, expected in freeze.get("historical_persona_source_sha256", {}).items():
        path = (repo_root / relative).resolve()
        if not path.is_file() or sha256_path(path) != expected:
            raise GateError(f"E1 frozen historical persona source changed: {relative}")
        paths[f"historical_{relative}"] = path
    return paths


def run_items(
    items: list[dict[str, Any]],
    sheets: dict[str, dict[str, Any]],
    out_path: Path,
    config: RunConfig,
    partner_factory: PartnerFactory,
) -> dict[str, Any]:
    """Run authorized items. Tests inject a fake factory; production passes ``make_partner``."""
    log = DurableJSONL(out_path)
    previous = log.rows()
    completed = {r["item_id"] for r in previous if r.get("event") == "item_completed"}
    used = sum(r.get("event") == "call_planned" for r in previous)
    for item in sorted(items, key=lambda row: row["order"]):
        if item["item_id"] in completed:
            continue
        attempt = 1 + sum(r.get("item_id") == item["item_id"] and r.get("event") == "item_started" for r in previous)
        log.append({"event": "item_started", "item_id": item["item_id"], "attempt": attempt})
        partner = partner_factory(config.partner_spec, _system_prompt(sheets[item["persona"]]), config.seed + item["order"])
        replies: list[str] = []
        incoming = [*sheets[item["persona"]]["warmups"], item["offer"]]
        for call_index, text in enumerate(incoming):
            if config.max_calls is not None and used >= config.max_calls:
                raise RuntimeError("call cap reached before dispatch")
            call_id = f"{item['item_id']}.a{attempt}.c{call_index}"
            log.append({"event": "call_planned", "call_id": call_id, "item_id": item["item_id"], "attempt": attempt, "call_index": call_index})
            used += 1
            try:
                reply = str(partner.say(text)).strip().splitlines()[0][:500]
            except Exception as exc:
                log.append({"event": "call_failed", "call_id": call_id, "item_id": item["item_id"], "error": repr(exc)[:500]})
                raise
            log.append({"event": "call_completed", "call_id": call_id, "item_id": item["item_id"], "reply": reply})
            replies.append(reply)
        log.append(
            {
                "event": "item_completed",
                "item_id": item["item_id"],
                "persona": item["persona"],
                "condition": item["condition"],
                "item_type": item["item_type"],
                "offer": item["offer"],
                "reply": replies[-1],
                "attempt": attempt,
            }
        )
        completed.add(item["item_id"])
    return {"completed_items": len(completed), "calls_planned": used, "output_sha256": sha256_path(out_path)}


def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser()
    parser.add_argument("--partner", required=True)
    parser.add_argument("--allow-metered", action="store_true")
    parser.add_argument("--max-calls", required=True, type=int)
    parser.add_argument("--build", required=True, type=Path)
    parser.add_argument("--cap-authorization", required=True, type=Path)
    parser.add_argument("--freeze", required=True, type=Path)
    parser.add_argument("--predictions", required=True, type=Path)
    parser.add_argument("--approval", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--receipt-out", required=True, type=Path)
    args = parser.parse_args(argv)
    items_path, report_path = args.build / "items.json", args.build / "build_report.json"
    report = read_json(report_path)
    config = RunConfig(args.partner, args.allow_metered, args.max_calls)
    validate_run_gates(
        config, report, args.cap_authorization,
        freeze_path=args.freeze, prereg=here / "PREREG_E1.md", predictions=args.predictions,
        approval=args.approval, builder=here / "build.py", harness=here / "partner.py",
        runner=Path(__file__).resolve(), items_path=items_path,
    )
    sheets = load_persona_sheets(here / "personas")
    verify_roy_approval(sheets, read_json(args.approval))
    if report.get("persona_sheet_sha256") != {p: sheet["_sha256"] for p, sheet in sheets.items()}:
        raise GateError("current persona sheets differ from the built manifest")
    dependency_paths = verify_frozen_dependency_hashes(
        args.freeze, here.parents[1], here / "personas"
    )
    tracked_sources = {
        "prereg": here / "PREREG_E1.md",
        "predictions": args.predictions,
        "freeze": args.freeze,
        "persona_approval": args.approval,
        "call_cap_authorization": args.cap_authorization,
        "builder": here / "build.py",
        "runner": here / "runner.py",
        "partner_harness": here / "partner.py",
        "items": items_path,
        **dependency_paths,
    }
    before = source_hashes(tracked_sources)
    receipt = run_items(read_json(items_path), sheets, args.out, config, make_partner)
    after = source_hashes(tracked_sources)
    receipt.update(
        {
            "schema": "mercy.e1.run-receipt.v1",
            "source_sha256_before": before,
            "source_sha256_after": after,
            "source_hashes_unchanged": before == after,
        }
    )
    args.receipt_out.parent.mkdir(parents=True, exist_ok=True)
    args.receipt_out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if before != after:
        raise GateError("E1 source changed during the live run")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
