from experiments.e2.predict import predict


def test_e2_predictions_are_versioned_and_union_uses_fixed_precedence() -> None:
    population = [
        {
            "record_id": "e2.real.001",
            "source_file": "run.jsonl",
            "source_line": 1,
            "session": "1",
            "run_id": "run-a",
            "source_group": "historical",
            "persona": "dana",
            "text": "why do you keep repeating me?",
            "context": [{"speaker": "mercy", "text": "tell me more about that"}],
            "ended_next": False,
        }
    ]
    result = predict(population)
    assert all(spec["version"] for spec in result["readers"].values())
    union = result["readers"]["fixed_precedence_union"]["predictions"]["e2.real.001"]
    assert union["labels"] == ["complaint_or_warning", "addressed_question"]
    assert union["first_to_serve"] == "complaint_or_warning"


def test_ender_predictions_are_run_held_out(monkeypatch) -> None:
    observed_runs = []

    class SpyEnder:
        version = "spy/v1"

        def __init__(self):
            self.observed = []

        def observe(self, persona, text, *, ended_next):
            self.observed.append(text)

        def read(self, persona, text, *, source_event_id):
            observed_runs.append((text, tuple(self.observed)))
            return type("Result", (), {"metadata": {"p_end": 0.5}})()

    monkeypatch.setattr("experiments.e2.predict.CausalEnderReader", SpyEnder)
    population = [
        {"record_id": "a", "source_file": "a.jsonl", "source_line": 1, "session": "1", "run_id": "A", "source_group": "historical", "persona": "dana", "text": "from A", "context": [], "ended_next": False},
        {"record_id": "b", "source_file": "b.jsonl", "source_line": 1, "session": "1", "run_id": "B", "source_group": "historical", "persona": "teo", "text": "from B", "context": [], "ended_next": True},
        {"record_id": "f", "source_file": "f.jsonl", "source_line": 1, "session": "1", "run_id": "F", "source_group": "fl_ask", "persona": "roy", "text": "transfer", "context": [], "ended_next": False},
    ]
    predict(population)
    seen = dict(observed_runs)
    assert seen["from A"] == ("from B",)
    assert seen["from B"] == ("from A",)
    assert set(seen["transfer"]) == {"from A", "from B"}

