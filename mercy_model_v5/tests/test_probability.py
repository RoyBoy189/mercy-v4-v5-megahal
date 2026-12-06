import pytest

from mercy_v5.probability import binary_probability, pitman_yor


def test_probability_public_helper_matches_v4_py_arithmetic():
    result = pitman_yor(
        {"a": 2, "b": 1}, {"a": 0.5, "b": 0.5}, ["a", "b"]
    )
    assert result == pytest.approx({"a": 0.625, "b": 0.375})
    assert sum(result.values()) == pytest.approx(1.0)


def test_probability_empty_row_is_exact_base_and_binary_is_smoothed():
    assert pitman_yor({}, {"a": 0.8, "b": 0.2}, ["a", "b"]) == {
        "a": 0.8,
        "b": 0.2,
    }
    assert binary_probability({"end": 1}, 0.5) == pytest.approx(0.625)


def test_probability_rejects_incomplete_base():
    with pytest.raises(ValueError, match="exactly"):
        pitman_yor({}, {"a": 1.0}, ["a", "b"])
