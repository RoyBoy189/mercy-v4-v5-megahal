import os
import subprocess
import sys
from pathlib import Path


def test_all_runtime_and_experiment_imports_are_side_effect_free(tmp_path) -> None:
    modules = [
        "mercy_v5",
        "mercy_v5.beliefs",
        "mercy_v5.contracts",
        "mercy_v5.choice",
        "mercy_v5.chooser",
        "mercy_v5.cli",
        "mercy_v5.emitter",
        "mercy_v5.events",
        "mercy_v5.parity",
        "mercy_v5.probability",
        "mercy_v5.process_memory",
        "mercy_v5.readers",
        "mercy_v5.things",
        "mercy_v5.retrieval",
        "mercy_v5.runtime",
        "mercy_v5.text",
        "mercy_v5.turns",
        "mercy_v5.writer",
        "experiments.e1.build",
        "experiments.e1.runner",
        "experiments.e1.score",
        "experiments.e2.build",
        "experiments.e2.predict",
        "experiments.e2.score",
        "experiments.e3.evaluate",
        "experiments.w0.evaluate",
        "experiments.ctp_hard_foil.model",
        "experiments.ctp_hard_foil.tool",
        "experiments.pool_ceiling.tool",
        "experiments.process_memory_replay.tool",
    ]
    script = ";".join(f"import {module}" for module in modules)
    env = dict(os.environ)
    root = str(Path(__file__).resolve().parents[1])
    env["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(Path(root) / "src"), root, env.get("PYTHONPATH", "")])
    )
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert list(tmp_path.iterdir()) == []


def test_no_facts_package_does_not_eagerly_import_legacy_writer(tmp_path) -> None:
    env = dict(os.environ)
    root = str(Path(__file__).resolve().parents[1])
    env["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(Path(root) / "src"), root, env.get("PYTHONPATH", "")])
    )
    script = (
        "import sys, mercy_v5; "
        "assert 'mercy_v5.writer' not in sys.modules; "
        "assert 'mercy_v5.emitter' not in sys.modules; "
        "assert mercy_v5.NoFactsRuntime"
    )
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr

