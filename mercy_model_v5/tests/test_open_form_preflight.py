import importlib
import inspect
from pathlib import Path

import pytest

from experiments.open_form_preflight import representation, runner, sources
from experiments.open_form_preflight.representation import Morphology


@pytest.fixture(scope="module")
def frozen_resources():
    sources.verify_design()
    words, frames = sources.morphology_data()
    return sources.frozen_closed_class(), Morphology(words, frames)


def test_frozen_tokenization_and_sentences():
    assert representation.tokens("Dana's can't") == ["dana", "'s", "can't"]
    assert representation.sentences("One thing. Two things? Three — four") == [
        "One thing.",
        "Two things?",
        "Three",
        "four",
    ]


@pytest.mark.parametrize("arm", runner.ARMS)
def test_all_arms_reconstruct_and_keep_joint_instances(arm, frozen_resources):
    closed, morphology = frozen_resources
    first = representation.skeletonize_clause(
        "my sister works at the kiosk", arm, closed=closed, morphology=morphology, source_id="a"
    )
    second = representation.skeletonize_clause(
        "my brother shops at the market", arm, closed=closed, morphology=morphology, source_id="b"
    )
    assert representation.reconstruct(first) == first.tokens
    assert representation.reconstruct(second) == second.tokens
    assert first.source_id == "a" and second.source_id == "b"
    assert all(filler.surface not in {"brother", "market"} for filler in first.fillers)
    assert all(filler.surface not in {"sister", "kiosk"} for filler in second.fillers)


def test_morph_arm_splits_inflected_verbs_but_respects_ambiguous_nouns(frozen_resources):
    closed, morphology = frozen_resources
    verb = representation.skeletonize_clause(
        "she works near bristol", "MORPH", closed=closed, morphology=morphology
    )
    noun = representation.skeletonize_clause(
        "my works near bristol", "MORPH", closed=closed, morphology=morphology
    )
    assert any(filler.surface == "works" for filler in verb.fillers)
    assert any("works" in filler.tokens for filler in noun.fillers)


def test_multiword_and_variable_length_replacement(frozen_resources):
    closed, morphology = frozen_resources
    target = representation.skeletonize_clause(
        "i live in new york", "RUN", closed=closed, morphology=morphology
    )
    reply = representation.skeletonize_clause(
        "no i live in bristol", "RUN", closed=closed, morphology=morphology
    )
    assert representation.exact_object_slot(target, "new york") is not None
    assert representation.aligned_replacement(target, reply, "new york", "bristol") is not None


def test_temporal_and_multi_value_strata_are_kept_separate():
    temporal = runner._stratum("monday morning", "tuesday night", "no, tuesday night")
    multi = runner._stratum("tea", "tea and coffee", "no, tea and coffee")
    assert temporal["temporal"] is True
    assert temporal["variable_length"] is False
    assert multi["multi_value"] is True
    assert multi["variable_length"] is True


@pytest.mark.parametrize(
    ("text", "tag"),
    [
        ("what do you read?", "question"),
        ("i do not live there", "negated"),
        ("if i moved i would choose leeds", "hypothetical"),
        ("[walks away]", "stage_direction"),
        ("you keep repeating that", "mercy_addressed"),
    ],
)
def test_eligibility_controls(text, tag):
    assert tag in representation.eligibility_tags(text, representation.tokens(text))


def test_correction_detector_prefers_changed_filler(frozen_resources):
    closed, morphology = frozen_resources
    result = representation.detect_correction(
        "you live in bristol", "no i live in leeds", "RUN", closed=closed, morphology=morphology
    )
    assert result.verdict == "correction"
    assert result.new_value == "leeds"


def test_explicit_negation_requires_an_aligned_target_slot(frozen_resources):
    closed, morphology = frozen_resources
    related = representation.detect_correction(
        "you live in bristol", "no i do not live in bristol", "RUN", closed=closed, morphology=morphology
    )
    unrelated = representation.detect_correction(
        "you live in bristol", "no i like tea", "RUN", closed=closed, morphology=morphology
    )
    assert related.verdict == "correction"
    assert unrelated.verdict == "unresolved"


@pytest.mark.parametrize("reply", ["yes", "okay", "i also like parks", ""])
def test_correction_detector_leaves_non_corrections_unresolved(reply, frozen_resources):
    closed, morphology = frozen_resources
    result = representation.detect_correction(
        "you live in bristol", reply, "RUN", closed=closed, morphology=morphology
    )
    assert result.verdict == "unresolved"


def test_exact_power_is_deterministic_and_below_gate():
    first = runner.exact_mcnemar_power(33, 0.30, 0.18)
    second = runner.exact_mcnemar_power(33, 0.30, 0.18)
    assert first == second
    assert 0.0 < first < 0.80


def test_hash_tampering_refusal(tmp_path):
    path = tmp_path / "pinned.txt"
    path.write_text("original", encoding="utf-8")
    expected = sources.sha256(path)
    path.write_text("tampered", encoding="utf-8")
    with pytest.raises(sources.IntegrityError, match="hash mismatch"):
        sources._assert_hash(path, expected, "test fixture")


def test_imports_are_side_effect_free():
    before = set(Path(sources.HERE).iterdir())
    importlib.reload(representation)
    importlib.reload(sources)
    after = set(Path(sources.HERE).iterdir())
    assert after == before


def test_experiment_has_no_network_or_production_imports():
    text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in Path(sources.HERE).glob("*.py")
    )
    assert "requests" not in text
    assert "urllib" not in text
    assert "from mercy_v5" not in text
    assert "import mercy_v5" not in text
    assert "from mercy_v4" not in text
    assert "import mercy_v4" not in text


def test_design_hashes_and_transitive_sources_verify():
    result = sources.verify_design()
    assert result["design"] == "VERIFIED"
    assert result["corpora"] == 84


def test_gold_b_is_not_opened_until_after_arm_selection():
    source = inspect.getsource(runner.k1)
    assert source.index("selected = max") < source.index("gold_B.json")
