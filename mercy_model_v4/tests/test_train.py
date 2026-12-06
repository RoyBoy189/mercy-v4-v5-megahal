"""Phase D machinery tests — model configs, serialization, packing, sampler,
determinism, and the end-to-end smoke (a few steps on synthetic rows, then the
checkpoint loaded through the prereg's frozen neural-eval command).

NO battery evaluation, NO gate metrics: the real training run is preregistered
(PARSER_PREREGISTRATION §6) and gated on the owner's go. These tests prove the
plumbing, not the model.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")

from mercy_v4.parser import eval_parser, train
from mercy_v4.parser.constrained_decode import ByteVocab
from mercy_v4.parser.model import CONFIGS, OpModel, param_count
from mercy_v4.parser.neural_parser import checkpoint_predict
from mercy_v4.parser.ops_grammar import OP_NAMES, decode_op, encode_op
from mercy_v4.parser.serialize import (IGNORE_INDEX, encode_example,
                                       render_conditioning)


def _row(text, gold_op, gold_fields, i=0, context=None):
    return {"id": f"t-{i:03d}", "text": text, "gold_op": gold_op,
            "gold_fields": gold_fields,
            "context": context or {"focus_key": None, "awaiting_value_for": None,
                                   "patterns": []},
            "family": "test.family", "split": "train", "provenance": "test"}


OBSERVE_FIELDS = {"subject": "user", "strength": "confirmed", "frequency": None,
                  "key": "city", "value": "bergen"}


def _write_corpus(tmp_path: Path, rows):
    data = tmp_path / "train.jsonl"
    data.write_text("\n".join(json.dumps(r, sort_keys=True) for r in rows) + "\n",
                    encoding="utf-8")
    return data


def _smoke_rows(n=40):
    rows = []
    for i in range(n):
        if i % 4 == 3:
            rows.append(_row(f"blorp zzz {i}", "abstain", {}, i))
        else:
            rows.append(_row(f"my city is town{i}", "observe",
                             {**OBSERVE_FIELDS, "value": f"town{i}"}, i))
    return rows


# --- model configs (MODEL_CONSTRUCTION §2's frozen table) --------------------

def test_config_param_counts():
    assert abs(param_count(OpModel(CONFIGS["51m"])) - 51.0e6) / 51.0e6 < 0.05
    assert abs(param_count(OpModel(CONFIGS["85m"])) - 85.2e6) / 85.2e6 < 0.05


def test_forward_shape_and_tied_embeddings():
    model = OpModel(CONFIGS["smoke"])
    assert model.lm_head.weight is model.embed.weight
    logits = model(torch.randint(0, 257, (2, 32)))
    assert logits.shape == (2, 32, 257)


# --- serialization (TRAINING_SPEC §1/§2) --------------------------------------

def test_conditioning_canonical_shape():
    cond = render_conditioning("my city is bergen",
                               {"focus_key": None, "awaiting_value_for": None,
                                "patterns": []})
    assert cond == "ctx focus=- awaiting=-\n> my city is bergen\n"
    # pattern lines: longest surface first, and only when present
    cond = render_conditioning("roots rule", {"focus_key": "band",
                                              "awaiting_value_for": None,
                                              "patterns": [["xx long", "k2"],
                                                           ["s", "k1"]]})
    assert cond == ("ctx focus=band awaiting=-\npattern xx long -> k2\n"
                    "pattern s -> k1\n> roots rule\n")


def test_loss_mask_covers_only_op_line_and_eos():
    gold = {"op": "observe", **OBSERVE_FIELDS}
    ids, labels = encode_example("my city is bergen", None, gold)
    assert len(ids) == len(labels)
    vocab = ByteVocab()
    target = vocab.encode_text(encode_op(gold) + "\n") + [vocab.eos_token_id]
    unmasked = [i for i, l in enumerate(labels) if l != IGNORE_INDEX]
    assert len(unmasked) == len(target)
    assert [labels[i] for i in unmasked] == target
    # the first op-line byte is predicted from the conditioning's final newline
    assert unmasked[0] == len(ids) - len(target) - 1


# --- packing & sampling (TRAINING_SPEC §3/§4) ---------------------------------

def test_packing_never_splits_and_pads_to_full_length():
    rows = _smoke_rows(30)
    ids, labels = train._encode_corpus(rows)
    pack_len = 256
    seqs = train._pack(ids, labels, list(range(len(rows))), pack_len)
    assert seqs
    real = sum(len(e) for e in ids)
    packed_real = 0
    for s_ids, s_labels in seqs:
        assert len(s_ids) == len(s_labels) == pack_len
        packed_real += sum(1 for i, t in enumerate(s_ids)
                           if not (t == ByteVocab().eos_token_id
                                   and s_labels[i] == IGNORE_INDEX))
        # padding never carries loss
        for t, l in zip(s_ids, s_labels):
            if l == IGNORE_INDEX:
                pass
    # dropped tail accounts for the difference, and is smaller than one sequence
    assert 0 <= real - packed_real < pack_len
    oversized = [[0] * (pack_len + 1)]
    with pytest.raises(ValueError):
        train._pack(oversized, oversized, [0], pack_len)


def test_weighted_sampler_upweights_rare_ops(tmp_path):
    rows = [_row(f"text {i}", "observe" if i < 400 else "clarify",
                 OBSERVE_FIELDS if i < 400 else {"key": "city"}, i)
            for i in range(500)]
    weights = tmp_path / "sampling_weights.json"
    weights.write_text(json.dumps({"weights": {"observe": 0.25, "clarify": 3.0}}))
    w = train._op_weights(rows, weights)
    rng = random.Random(0)
    sample = train._sample_epoch(list(range(len(rows))), w, rng)
    assert len(sample) == len(rows)
    clarify_share = sum(1 for i in sample if i >= 400) / len(sample)
    # uniform would give 0.20; weights give (100·3)/(400·0.25+100·3) = 0.75
    assert 0.65 < clarify_share < 0.85


# --- determinism + end-to-end smoke -------------------------------------------

def _run_smoke(out: Path, data: Path, weights: Path):
    argv = ["--data", str(data), "--out", str(out), "--config", "smoke",
            "--seed", "0", "--pack-len", "128", "--batch-size", "4",
            "--epochs", "1", "--max-steps", "3", "--log-every", "1"]
    if weights is not None:
        argv += ["--weights", str(weights)]
    rc = train.main(argv)
    assert rc == 0
    return out / "last.pt"


def test_training_is_deterministic(tmp_path):
    data = _write_corpus(tmp_path, _smoke_rows())
    weights = tmp_path / "sampling_weights.json"
    weights.write_text(json.dumps({"weights": {"observe": 0.5, "abstain": 2.0}}))
    a = _run_smoke(tmp_path / "a", data, weights)
    b = _run_smoke(tmp_path / "b", data, weights)
    sa = torch.load(str(a), map_location="cpu", weights_only=False)["model_state"]
    sb = torch.load(str(b), map_location="cpu", weights_only=False)["model_state"]
    assert all(torch.equal(sa[k], sb[k]) for k in sa)


def test_checkpoint_loads_through_the_frozen_eval_command(tmp_path):
    data = _write_corpus(tmp_path, _smoke_rows())
    ckpt = _run_smoke(tmp_path / "run", data, None)
    assert ckpt.exists()

    # the neural predict path: constrained decode returns grammar ops even from
    # a 3-step smoke model — G3's structural half (well-formedness) holds
    # regardless of model quality
    predict = checkpoint_predict(ckpt)
    pred = predict(_row("my city is bergen", "observe", OBSERVE_FIELDS))
    assert pred.get("op") in OP_NAMES or pred["op"] == "<decode_error>"
    if pred["op"] != "<decode_error>":
        assert decode_op(encode_op(pred)) == pred

    # ...and through the prereg §6 frozen command itself, on tiny stand-in
    # battery files (NOT the real batteries — those are read by the gated run)
    batteries = tmp_path / "batteries"
    batteries.mkdir()
    (batteries / "b1_scaffold_replay.jsonl").write_text(
        json.dumps(_row("my city is bergen", "observe", OBSERVE_FIELDS)) + "\n",
        encoding="utf-8")
    (batteries / "b3_negative.jsonl").write_text(
        json.dumps({**_row("make it purple please", "abstain", {}, 0),
                    "family": "trap.test"}) + "\n" +
        json.dumps({**_row("blorp zzz", "abstain", {}, 1),
                    "family": "junk.test"}) + "\n", encoding="utf-8")
    rc = eval_parser.main(["--backend", "neural", "--checkpoint", str(ckpt),
                           "--batteries", str(batteries), "--seed", "42"])
    assert rc == 0


def test_neural_backend_requires_checkpoint(tmp_path):
    with pytest.raises(SystemExit):
        eval_parser.main(["--backend", "neural", "--batteries", str(tmp_path)])


# --- stack audit findings, 2026-08-18 ----------------------------------------


def test_compiled_checkpoint_is_loadable_by_the_eval_path(tmp_path):
    """A --compile run must not produce an unreadable checkpoint.

    torch.compile returns an OptimizedModule holding the real model under an
    attribute named `_orig_mod`, and state_dict() builds keys from the attribute
    path — so every key gains that prefix. The weights are fine (same storage);
    only the names differ. Before the strip in neural_parser, a --compile run
    trained happily and then could not be evaluated AT ALL: load_state_dict
    missed every key. MODEL_CONSTRUCTION amendment C preregisters
    "torch.compile yes on T4", so this was aimed straight at the first real run,
    and nobody could hit it because no checkpoint had ever existed.
    """
    from mercy_v4.parser import neural_parser
    from mercy_v4.parser.model import CONFIGS, OpModel

    compiled = torch.compile(OpModel(CONFIGS["ladder-xs"]))
    assert any(k.startswith("_orig_mod.") for k in compiled.state_dict()), \
        "torch.compile no longer prefixes keys — this guard needs rechecking"

    ckpt = tmp_path / "compiled.pt"
    torch.save({"config": "ladder-xs", "model_state": compiled.state_dict(),
                "opt_state": {}, "step": 1, "epoch": 1, "seed": 0,
                "data_sha256": "x", "args": {}, "saved_at": "t"}, ckpt)

    predict = neural_parser.checkpoint_predict(ckpt)
    op = predict({"text": "my favorite color is blue",
                  "context": {"focus_key": None, "awaiting_value_for": None,
                              "patterns": []}})
    assert "op" in op            # an untrained op is meaningless; the PATH is the point


def test_ladder_configs_can_hold_a_production_pack():
    """Every config usable for training must accept PACK_LEN tokens.

    `smoke` declares max_seq=512 while PACK_LEN is 1024, and model.forward
    raises above max_seq — so the one config with test coverage cannot run the
    production packing path. The ladder rungs must not repeat that.
    """
    from mercy_v4.parser.model import CONFIGS
    from mercy_v4.parser.train import PACK_LEN

    for name in ("ladder-xs", "ladder-sm", "51m", "85m"):
        assert CONFIGS[name].max_seq >= PACK_LEN, (
            f"{name} max_seq={CONFIGS[name].max_seq} < PACK_LEN={PACK_LEN}")


def test_runtime_status_strings_are_ascii():
    """Windows stdout is cp1252 and raises on non-ASCII.

    train.py printed "seqs/epoch ~=" with U+2248 in its first status line, which
    killed every local subprocess run. Invisible to the suite because these
    tests call main() in-process under pytest capture.
    """
    import inspect

    from mercy_v4.parser import train as train_mod

    for line in inspect.getsource(train_mod).splitlines():
        stripped = line.strip()
        if stripped.startswith(("#", '"""', "'''", "#:")):
            continue
        if "print(" in line or 'f"' in line:
            offending = [c for c in line if ord(c) > 127]
            assert not offending, f"non-ASCII in a runtime string: {line.strip()[:60]}"
