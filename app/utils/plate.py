"""Normalización y validación de placas patentes chilenas."""
import re

from markupsafe import Markup, escape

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


# ---------------------------------------------------------------- presentación

# Separadores del diseño real: "·" (punto) y el pequeño escudo de las patentes nuevas.
_DOT, _SEAL = "dot", "seal"


def plate_layout(plate: str) -> tuple[str, list[str], list[str]]:
    """Cómo se dibuja una patente: (tipo, grupos, separadores entre grupos).

      BBBB12 -> auto, GS·BB▾20      AB1234 -> auto, AB·12·34
      BBB12  -> moto, BJH·61        BBB012 -> moto, BJH·012     AB123 -> moto, AB·123
    """
    ok, vtype, p = validate_plate(plate)
    if not ok:
        return "auto", [p], []
    if vtype == "auto":
        if p[2].isalpha():  # formato nuevo: 4 letras + 2 dígitos
            return "auto", [p[:2], p[2:4], p[4:]], [_DOT, _SEAL]
        return "auto", [p[:2], p[2:4], p[4:]], [_DOT, _DOT]
    split = 3 if p[2].isalpha() else 2
    return "moto", [p[:split], p[split:]], [_DOT]


def plate_html(plate: str | None, size: str = "") -> Markup:
    """HTML de una patente con el diseño chileno (auto particular o moto).

    `size`: "" (comprobantes) o "sm" (tablas del panel). Para lectores de pantalla se
    anuncia como "Patente BBCD12"; el dibujo interno se oculta.
    """
    plate = normalize_plate(plate)
    kind, groups, seps = plate_layout(plate)
    parts = [escape(groups[0])]
    for sep, group in zip(seps, groups[1:]):
        parts.append(Markup(f'<i class="plate-sep {sep}"></i>'))
        parts.append(escape(group))
    number = Markup('<span class="plate-num">') + Markup("").join(parts) + Markup("</span>")
    country = Markup('<span class="plate-country">CHILE</span>')
    inner = country + number if kind == "moto" else number + country
    classes = " ".join(c for c in ("plate", kind, size) if c)
    return (Markup(f'<span class="{classes}" role="img" aria-label="Patente ')
            + escape(plate) + Markup('"><span aria-hidden="true" class="plate-face">')
            + inner + Markup("</span></span>"))
