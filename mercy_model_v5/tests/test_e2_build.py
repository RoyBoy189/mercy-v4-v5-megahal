import json

from experiments.e2.build import build_population, roy_sample


def _corpus(path, prefix, n=125):
    rows = []
    for i in range(n):
        rows.append(
            {
                "persona": f"{prefix}{i % 4}",
                "s": i % 7,
                "i": i,
                "them": f"partner {prefix} turn {i}",
                "mercy": f"mercy {prefix} line {i}",
            }
        )
    rows.insert(5, {"persona": prefix, "s": 0, "i": 999, "them": "[looks away]", "mercy": "stage answer"})
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_population_is_deterministic_balanced_and_contextual(tmp_path):
    historical, fl_ask = tmp_path / "historical.jsonl", tmp_path / "fl.jsonl"
    _corpus(historical, "h")
    _corpus(fl_ask, "f")
    real1, packet1, report1 = build_population([historical], [fl_ask])
    real2, packet2, report2 = build_population([historical], [fl_ask])
    assert (real1, packet1, report1) == (real2, packet2, report2)
    assert len(real1) == 200 and len(packet1) == 220
    assert report1["historical_turns"] == report1["fl_ask_turns"] == 100
    assert report1["invalid_controls"] == 20
    assert report1["bracketed_excluded"] == 2
    assert all(len(row["context"]) <= 2 for row in real1)
    sample = roy_sample(real1)
    assert len(sample) == 40
    assert sum(row["source_group"] == "historical" for row in sample) == 20


def test_loader_preserves_run_identity_and_marks_next_turn_endings(tmp_path):
    historical, fl_ask = tmp_path / "historical.jsonl", tmp_path / "fl.jsonl"
    rows = [
        {"s": 1, "i": 0, "them": "still here", "mercy": "okay"},
        {"s": 1, "i": 1, "them": "[leaves]", "mercy": "bye"},
    ]
    historical.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    _corpus(fl_ask, "f")
    from experiments.e2.build import load_corpora

    loaded, _ = load_corpora([historical], "historical")
    assert loaded[0]["ended_next"] is True
    assert loaded[0]["run_id"] == historical.parent.name
    assert loaded[0]["persona"] == "historical"

