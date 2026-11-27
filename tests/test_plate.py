import pytest

from app.utils.plate import normalize_plate, validate_plate


def test_normalize():
    assert normalize_plate(" bb-cd 12 ") == "BBCD12"
    assert normalize_plate("ab·12.34") == "AB1234"


@pytest.mark.parametrize("raw,vtype", [
    ("BBCD12", "auto"),
    ("gh-jk-34", "auto"),
    ("AB1234", "auto"),
    ("BBB12", "moto"),
    ("BBB012", "moto"),
    ("AB123", "moto"),
])
def test_valid_plates(raw, vtype):
    ok, t, _ = validate_plate(raw)
    assert ok and t == vtype


@pytest.mark.parametrize("raw", ["", "ABCD12", "BBCD123", "1234AB", "A1234", "BB-CD", "MMNN12"])
def test_invalid_plates(raw):
    assert validate_plate(raw)[0] is False
