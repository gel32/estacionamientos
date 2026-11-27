import io

import segno


def build_qr(url: str, fmt: str = "png", scale: int = 10) -> tuple[bytes, str]:
    """Retorna (bytes, mimetype) del código QR que apunta a la URL."""
    qr = segno.make(url, error="m")
    buf = io.BytesIO()
    if fmt == "svg":
        qr.save(buf, kind="svg", scale=scale, border=2)
        return buf.getvalue(), "image/svg+xml"
    qr.save(buf, kind="png", scale=scale, border=2)
    return buf.getvalue(), "image/png"


def qr_data_uri(url: str, scale: int = 6) -> str:
    return segno.make(url, error="m").svg_data_uri(scale=scale, border=2)
