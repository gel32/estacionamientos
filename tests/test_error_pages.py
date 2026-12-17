def test_404_is_friendly_spanish_page(client):
    r = client.get("/no-existe")
    assert r.status_code == 404
    body = r.get_data(as_text=True)
    assert "No encontramos esta página" in body
    assert "Volver al inicio" in body


def test_405_is_friendly(client):
    r = client.get("/pagar/transfer/token-inexistente")  # ruta sólo POST
    assert r.status_code == 405
    assert "No pudimos procesar tu solicitud" in r.get_data(as_text=True)


def test_api_errors_keep_standard_response(client):
    r = client.get("/admin/api/activas")
    assert r.status_code == 401
    assert r.get_json() == {"error": "unauthorized"}
    r = client.get("/admin/api/no-existe")
    assert r.status_code == 404
    assert "No encontramos esta página" not in r.get_data(as_text=True)
