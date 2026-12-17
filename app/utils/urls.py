from flask import current_app, url_for


def public_url(endpoint: str, **values) -> str:
    """URL absoluta pública: usa BASE_URL si está definida; si no, el host de la petición
    (p. ej. http://192.168.1.119:5050 si el panel se abre desde la red local)."""
    base = current_app.config.get("BASE_URL")
    if base:
        return base + url_for(endpoint, **values)
    return url_for(endpoint, _external=True, **values)
