import json

from experiments.w0.evaluate import completed_e1, evaluate


def test_w0_write_authorisation_invariant() -> None:
    receipt = evaluate(sequence_authorized=True)
    assert receipt["pass"] is True
    assert receipt["counts"]["allowed_routes_exercised"] == 4
    assert all(value == 0 for key, value in receipt["counts"].items() if key != "allowed_routes_exercised")


def test_w0_cannot_be_official_before_e1() -> None:
    receipt = evaluate()
    assert receipt["mechanical_invariant_held"] is True
    assert receipt["official_after_e1"] is False
    assert receipt["pass"] is False


def test_w0_accepts_completed_e1_with_human_waiver(tmp_path) -> None:
    path = tmp_path / "e1.json"
    path.write_text(
        json.dumps(
            {
                "schema": "mercy.e1.result.v1",
                "status": "COMPLETE_WITH_HUMAN_AGREEMENT_UNAVAILABLE",
                "verdict": "VALIDATED",
            }
        ),
        encoding="utf-8",
    )
    complete, digest = completed_e1(path)
    assert complete is True
    assert len(digest) == 64

