"""Validación y formato de RUT chileno (módulo 11)."""
import re


def clean_rut(raw: str | None) -> str:
    if not raw:
        return ""
    return re.sub(r"[^0-9kK]", "", raw).upper()


def compute_dv(body: int | str) -> str:
    total, factor = 0, 2
    for digit in reversed(str(body)):
        total += int(digit) * factor
        factor = 2 if factor == 7 else factor + 1
    res = 11 - (total % 11)
    if res == 11:
        return "0"
    if res == 10:
        return "K"
    return str(res)


def validate_rut(raw: str | None) -> tuple[bool, str]:
    """Retorna (es_valido, rut_limpio) con rut_limpio = '12345678K'."""
    rut = clean_rut(raw)
    if len(rut) < 2:
        return False, rut
    body, dv = rut[:-1], rut[-1]
    if not body.isdigit():
        return False, rut
    number = int(body)
    if not (1_000_000 <= number <= 99_999_999):
        return False, rut
    return compute_dv(number) == dv, f"{number}{dv}"


def format_rut(raw: str | None) -> str:
    rut = clean_rut(raw)
    if len(rut) < 2:
        return rut
    body, dv = rut[:-1], rut[-1]
    try:
        body_fmt = f"{int(body):,}".replace(",", ".")
    except ValueError:
        return rut
    return f"{body_fmt}-{dv}"


def mask_rut(raw: str | None) -> str:
    """'12.345.678-K' -> '12.***.***-K' para comprobantes públicos."""
    formatted = format_rut(raw)
    if "-" not in formatted:
        return formatted
    body, dv = formatted.split("-")
    parts = body.split(".")
    return ".".join([parts[0]] + ["***"] * (len(parts) - 1)) + "-" + dv
