import pytest

from experiments.e2.label_blind import _extract_array, _validate


def test_extract_and_validate_blind_labels():
    entries = _extract_array(
        '```json\n[{"item_index":0,"labels":["addressed_question"],"cant_tell":false,'
        '"first_to_serve":"addressed_question","invalid_turn":false}]\n```'
    )
    assert _validate(entries, {0})[0]["labels"] == ["addressed_question"]


def test_validate_rejects_unknown_label():
    with pytest.raises(ValueError, match="invalid labels"):
        _validate(
            [
                {
                    "item_index": 0,
                    "labels": ["made_up"],
                    "cant_tell": False,
                    "first_to_serve": "other",
                    "invalid_turn": False,
                }
            ],
            {0},
        )
