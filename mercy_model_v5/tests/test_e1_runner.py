import json

import pytest

from experiments.e1.build import (
    GateError,
    build_items,
    canonical_sha,
    load_persona_sheets,
    sha256_path,
)
from experiments.e1.partner import GEMMA_SPEC
from experiments.e1.runner import (
    RunConfig,
    run_items,
    validate_run_gates,
    verify_frozen_dependency_hashes,
)


class FakePartner:
    def __init__(self):
        self.calls = []

    def say(self, incoming):
        self.calls.append(incoming)
        return f"reply {len(self.calls)}"


def persona_dir():
    from experiments.e1 import build

    return build.Path(build.__file__).with_name("personas")


def test_runner_uses_fresh_context_two_warmups_and_resume(tmp_path):
    sheets = load_persona_sheets(persona_dir())
    items = sorted(build_items(sheets), key=lambda row: row["order"])[:3]
    made = []

    def factory(spec, system, seed):
        assert spec == GEMMA_SPEC
        partner = FakePartner()
        made.append(partner)
        return partner

    config = RunConfig(GEMMA_SPEC, True, 9)
    out = tmp_path / "run.jsonl"
    receipt = run_items(items, sheets, out, config, factory)
    assert receipt["calls_planned"] == 9
    assert len(made) == 3
    assert all(len(partner.calls) == 3 for partner in made)
    assert all(partner.calls[-1].endswith("?") for partner in made)
    run_items(items, sheets, out, config, factory)
    assert len(made) == 3
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert sum(row["event"] == "item_completed" for row in rows) == 3


def test_runner_budget_is_reserved_before_dispatch(tmp_path):
    sheets = load_persona_sheets(persona_dir())
    item = build_items(sheets)[0]
    config = RunConfig(GEMMA_SPEC, True, 2)
    with pytest.raises(RuntimeError, match="call cap"):
        run_items([item], sheets, tmp_path / "run.jsonl", config, lambda *_: FakePartner())


def test_hash_and_roy_cap_gates_refuse_tampering(tmp_path):
    prereg = tmp_path / "prereg.md"
    predictions = tmp_path / "predictions.json"
    approval = tmp_path / "approval.json"
    builder = tmp_path / "builder.py"
    harness = tmp_path / "partner.py"
    runner = tmp_path / "runner.py"
    items = tmp_path / "items.json"
    for path, content in (
        (prereg, "frozen prereg"),
        (predictions, "{}"),
        (approval, "{}"),
        (builder, "# frozen"),
        (harness, "# frozen harness"),
        (runner, "# frozen runner"),
        (items, "[]"),
    ):
        path.write_text(content, encoding="utf-8")
    report = {
        "status": "READY",
        "items_sha256": sha256_path(items),
        "required_calls": 3,
    }
    report["manifest_identity_sha256"] = canonical_sha(report)
    freeze = tmp_path / "freeze.json"
    freeze.write_text(
        json.dumps(
            {
                "schema": "mercy.e1.freeze.v1",
                "status": "FROZEN",
                "prereg_sha256": sha256_path(prereg),
                "predictions_sha256": sha256_path(predictions),
                "persona_approval_sha256": sha256_path(approval),
                "builder_sha256": sha256_path(builder),
                "partner_harness_source_sha256": {
                    "experiments/e1/partner.py": sha256_path(harness),
                    "experiments/e1/runner.py": sha256_path(runner),
                },
            }
        ),
        encoding="utf-8",
    )
    cap = tmp_path / "cap.json"
    cap.write_text(
        json.dumps(
            {
                "schema": "mercy.e1.roy-call-cap.v1",
                "status": "APPROVED",
                "authorized_by": "Roy",
                "item_manifest_sha256": report["items_sha256"],
                "maximum_calls": 3,
            }
        ),
        encoding="utf-8",
    )
    config = RunConfig(GEMMA_SPEC, True, 3)
    kwargs = {
        "freeze_path": freeze,
        "prereg": prereg,
        "predictions": predictions,
        "approval": approval,
        "builder": builder,
        "harness": harness,
        "runner": runner,
        "items_path": items,
    }
    validate_run_gates(config, report, cap, **kwargs)
    items.write_text("[1]", encoding="utf-8")
    with pytest.raises(GateError, match="item manifest changed"):
        validate_run_gates(config, report, cap, **kwargs)

    items.write_text("[]", encoding="utf-8")
    report["items_sha256"] = sha256_path(items)
    report["manifest_identity_sha256"] = canonical_sha(
        {key: value for key, value in report.items() if key != "manifest_identity_sha256"}
    )
    cap.write_text(
        json.dumps(
            {
                "schema": "mercy.e1.roy-call-cap.v1",
                "status": "APPROVED",
                "authorized_by": "Roy",
                "item_manifest_sha256": report["items_sha256"],
                "maximum_calls": 3,
            }
        ),
        encoding="utf-8",
    )
    harness.write_text("# changed harness", encoding="utf-8")
    with pytest.raises(GateError, match="partner-harness"):
        validate_run_gates(config, report, cap, **kwargs)


def test_frozen_persona_dependencies_refuse_tampering(tmp_path):
    repo = tmp_path / "repo"
    personas = repo / "experiments" / "e1" / "personas"
    personas.mkdir(parents=True)
    sheet = personas / "dana.v2.json"
    historical = tmp_path / "old-sheet.json"
    sheet.write_text("sheet", encoding="utf-8")
    historical.write_text("old", encoding="utf-8")
    freeze = repo / "freeze.json"
    freeze.write_text(
        json.dumps(
            {
                "new_persona_sheet_sha256": {"dana": sha256_path(sheet)},
                "historical_persona_source_sha256": {
                    "../old-sheet.json": sha256_path(historical),
                },
            }
        ),
        encoding="utf-8",
    )
    verified = verify_frozen_dependency_hashes(freeze, repo, personas)
    assert set(verified) == {"persona_dana", "historical_../old-sheet.json"}
    historical.write_text("changed", encoding="utf-8")
    with pytest.raises(GateError, match="historical persona source"):
        verify_frozen_dependency_hashes(freeze, repo, personas)

