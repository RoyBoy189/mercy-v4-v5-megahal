from __future__ import annotations

import hashlib
import importlib
import json
import socket
from pathlib import Path

import numpy as np
import pytest
import torch

from experiments.chronological_learning.data import (
    DialogueTriple,
    SupplyCandidate,
    SupplyTurn,
    parse_casey_day,
    select_supply_turns,
)
from experiments.chronological_learning.models import ChronologicalLearner, state_digest
from experiments.chronological_learning.tool import (
    _assert_hash_file,
    _night_update,
    network_blocked,
)


def test_import_has_no_model_or_network_side_effect(monkeypatch):
    called = False

    def fail(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("network attempted during import")

    monkeypatch.setattr(socket.socket, "connect", fail)
    importlib.reload(importlib.import_module("experiments.chronological_learning.data"))
    importlib.reload(importlib.import_module("experiments.chronological_learning.models"))
    assert called is False


def test_casey_parser_is_chronological_and_excludes_future(tmp_path: Path):
    source = tmp_path / "day.md"
    source.write_text(
        """# day
## Conversation
### Turn 1
User: first partner
Mercy: first mercy
### Turn 2
User: second partner
Mercy: second mercy
### Turn 3
User: future partner
Mercy: future mercy
## Assessment
{}""",
        encoding="utf-8",
    )
    triples = parse_casey_day(source, 4)
    assert len(triples) == 2
    assert triples[0].next_partner_line == "second partner"
    assert "future partner" not in triples[0].history
    assert triples[1].next_partner_line == "future partner"
    assert triples[1].source_id == "casey:day-4:turn-2"


def test_adapter_is_identity_and_fit_head_is_restart_stable():
    learner = ChronologicalLearner(torch.eye(384))
    raw = torch.randn(5, 384)
    raw = torch.nn.functional.normalize(raw, dim=-1)
    assert torch.allclose(learner.adapter(raw), raw, atol=1e-7)
    before = state_digest(learner.fit)
    restored = ChronologicalLearner(torch.eye(384))
    restored.load_state_dict(learner.state_dict())
    assert state_digest(restored.fit) == before
    assert state_digest(restored) == state_digest(learner)


def test_nightly_update_cannot_modify_fit_head():
    learner = ChronologicalLearner(torch.eye(384))
    rows = [
        DialogueTriple("a", "d", 1, "h1", "c1", "r1"),
        DialogueTriple("b", "d", 1, "h2", "c2", "r2"),
    ]
    human = [DialogueTriple("x", "x", 0, "h3", "c3", "r3")]
    texts = ["h1", "c1", "r1", "h2", "c2", "r2", "h3", "c3", "r3"]
    rng = np.random.default_rng(9)
    values = rng.normal(size=(len(texts), 384)).astype(np.float32)
    values /= np.linalg.norm(values, axis=1, keepdims=True)
    lookup = {text: index for index, text in enumerate(texts)}
    before = state_digest(learner.fit)
    _night_update(learner, rows, human, values, lookup, 1, "cpu")
    assert state_digest(learner.fit) == before
    assert all(not parameter.requires_grad for parameter in learner.fit.parameters())


def test_supply_selection_balances_strata_and_excludes_casey():
    candidates = tuple(
        SupplyCandidate("ED", index, f"candidate {index}", f"ed:train:{index}")
        for index in range(20)
    )
    turns = []
    for kind in ("ASKED", "STATEMENT"):
        for index in range(12):
            turns.append(
                SupplyTurn(
                    tid=len(turns),
                    kind=kind,
                    message=("Casey says no" if index == 0 else f"message {kind} {index}"),
                    previous="previous",
                    context=f"context {kind} {index}",
                    candidates=candidates,
                )
            )
    selected = select_supply_turns(turns)
    assert len(selected) == 20
    assert sum(turn.kind == "ASKED" for turn in selected) == 10
    assert sum(turn.kind == "STATEMENT" for turn in selected) == 10
    assert all("casey" not in turn.message.lower() for turn in selected)


def test_hash_tampering_refusal(tmp_path: Path):
    source = tmp_path / "source.txt"
    source.write_text("frozen", encoding="utf-8")
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    _assert_hash_file(source, expected, "fixture")
    source.write_text("tampered", encoding="utf-8")
    with pytest.raises(RuntimeError, match="hash mismatch"):
        _assert_hash_file(source, expected, "fixture")


def test_network_canary_denies_connections():
    with network_blocked(), pytest.raises(RuntimeError, match="network disabled"):
        socket.create_connection(("127.0.0.1", 9))


def test_source_has_no_production_imports():
    root = Path(__file__).parents[1] / "experiments" / "chronological_learning"
    sources = "\n".join(
        path.read_text(encoding="utf-8") for path in root.glob("*.py")
    )
    assert "from mercy_v5" not in sources
    assert "import mercy_v5" not in sources


def test_design_freeze_is_machine_readable():
    root = Path(__file__).parents[1] / "experiments" / "chronological_learning"
    frozen = json.loads((root / "DESIGN_HASHES.json").read_text(encoding="utf-8"))
    assert frozen["frozen_before_code"] is True
    assert set(frozen["files"]) == {
        "EXPOSURE_LEDGER.md",
        "PREDICTIONS.md",
        "PREREG.md",
        "SOURCE_MANIFEST.json",
    }

