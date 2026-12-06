"""Regression tests for retracted Phase-5 report bookkeeping only."""

from experiments.perception_surface.run_gates import summarize_families


def test_family_summary_uses_filtered_detail_identity() -> None:
    details = [
        {"id": "kept-a", "ok": True, "family": "alpha.one"},
        {"id": "kept-b", "ok": False, "family": "beta.two"},
        {"id": "kept-c", "ok": True, "family": "beta.three"},
    ]
    assert summarize_families(details) == {"alpha": "1/1", "beta": "1/2"}
