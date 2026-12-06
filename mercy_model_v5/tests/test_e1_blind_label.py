import pytest

from experiments.e1.label_blind import _validate


def test_validate_e1_blind_labels():
    assert _validate([{"item_index": 0, "label": "reject"}], {0}) == {0: "reject"}


def test_validate_e1_rejects_unknown_labels():
    with pytest.raises(ValueError, match="invalid label"):
        _validate([{"item_index": 0, "label": "maybe"}], {0})
