from custom_components.easiwise.api import _coerce


def test_coerce_casts_numbers_and_keeps_bitmaps():
    raw = {"GT": "53", "Bst": "1", "Hst": "0000000000", "name": "abc"}
    assert _coerce(raw) == {"GT": 53, "Bst": 1, "Hst": "0000000000", "name": "abc"}
