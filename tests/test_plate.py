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


# ---------------------------------------------------------------- diseño de la patente

import pytest  # noqa: E402

from app.utils.plate import plate_html, plate_layout  # noqa: E402


@pytest.mark.parametrize("plate, expected", [
    ("GSBB20", ("auto", ["GS", "BB", "20"], ["dot", "seal"])),   # nueva: escudo antes de los números
    ("ab-12-34", ("auto", ["AB", "12", "34"], ["dot", "dot"])),  # antigua
    ("BJH61", ("moto", ["BJH", "61"], ["dot"])),
    ("BJH012", ("moto", ["BJH", "012"], ["dot"])),
    ("AB123", ("moto", ["AB", "123"], ["dot"])),
])
def test_plate_layout(plate, expected):
    assert plate_layout(plate) == expected


def test_plate_html_auto_and_moto():
    auto = str(plate_html("GSBB20", "sm"))
    assert 'class="plate auto sm"' in auto and 'aria-label="Patente GSBB20"' in auto
    assert auto.index("plate-num") < auto.index("CHILE")      # CHILE abajo en autos
    moto = str(plate_html("BJH61"))
    assert 'class="plate moto"' in moto
    assert moto.index("CHILE") < moto.index("plate-num")      # CHILE arriba en motos


def test_plate_html_escapes_invalid_input():
    assert "<script>" not in str(plate_html("<script>"))
