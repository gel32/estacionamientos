from flask import current_app, url_for


def public_url(endpoint: str, **values) -> str:
    """URL absoluta pública: usa BASE_URL si está definida; si no, el host de la petición
    (en Cloud Run, gracias a ProxyFix, https://<servicio>.run.app)."""
    base = current_app.config.get("BASE_URL")
    if base:
        return base + url_for(endpoint, **values)
    return url_for(endpoint, _external=True, **values)
