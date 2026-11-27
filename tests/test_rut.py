import pytest

from app.utils.rut import compute_dv, format_rut, mask_rut, validate_rut


@pytest.mark.parametrize("body,dv", [
    ("11111111", "1"),
    ("12345678", "5"),
    ("10000013", "K"),
    ("76086428", "5"),
])
def test_compute_dv(body, dv):
    assert compute_dv(body) == dv


@pytest.mark.parametrize("raw,clean", [
    ("12.345.678-5", "123456785"),
    ("12345678-5", "123456785"),
    ("10.000.013-k", "10000013K"),
    (" 10000013K ", "10000013K"),
])
def test_valid_ruts(raw, clean):
    assert validate_rut(raw) == (True, clean)


@pytest.mark.parametrize("raw", ["12.345.678-9", "", "K", "1-9", "abc", "123456789012-3"])
def test_invalid_ruts(raw):
    assert validate_rut(raw)[0] is False


def test_format_and_mask():
    assert format_rut("10000013k") == "10.000.013-K"
    assert mask_rut("123456785") == "12.***.***-5"
