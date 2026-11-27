"""Normalización y validación de placas patentes chilenas."""
import re

_CONS = "BCDFGHJKLPRSTVWXYZ"  # letras de patentes nuevas (sin vocales, M, N, Ñ, Q)

_PATTERNS = [
    (re.compile(rf"^[{_CONS}]{{4}}\d{{2}}$"), "auto"),   # BBBB12 (desde 2007)
    (re.compile(r"^[A-Z]{2}\d{4}$"), "auto"),            # AB1234 (antigua)
    (re.compile(rf"^[{_CONS}]{{3}}0\d{{2}}$"), "moto"),  # BBB012 (moto nueva)
    (re.compile(rf"^[{_CONS}]{{3}}\d{{2}}$"), "moto"),   # BBB12  (moto)
    (re.compile(r"^[A-Z]{2}\d{3}$"), "moto"),            # AB123  (moto antigua)
]


def normalize_plate(raw: str | None) -> str:
    """Mayúsculas, sin espacios, guiones, puntos ni '·'."""
    if not raw:
        return ""
    return re.sub(r"[\s\-\.·_]", "", raw).upper()


def validate_plate(raw: str | None) -> tuple[bool, str | None, str]:
    """Retorna (es_valida, tipo_vehiculo, patente_normalizada)."""
    plate = normalize_plate(raw)
    for pattern, vtype in _PATTERNS:
        if pattern.match(plate):
            return True, vtype, plate
    return False, None, plate
