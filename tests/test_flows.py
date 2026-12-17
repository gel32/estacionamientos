import re
from datetime import timedelta

from app.extensions import db
from app.models import Payment, PaymentStatus, Stay, StayStatus

RUT = "12.345.678-5"


def _token_from(location: str) -> str:
    return location.rstrip("/").rsplit("/", 1)[-1]


def test_full_flow(client, app):
    # Check-in
    r = client.post("/checkin", data={"plate": "bb-cd-12", "rut": RUT})
    assert r.status_code == 302
    r = client.get(r.headers["Location"])
    assert b"BBCD12" in r.data and b"Ingreso registrado" in r.data

    stay = Stay.query.one()
    assert stay.plate == "BBCD12" and stay.owner_rut == "123456785" and stay.is_open

    # Duplicado rechazado
    r = client.post("/checkin", data={"plate": "BBCD12", "rut": RUT})
    assert r.status_code == 422
    assert "ya tiene una estadía activa".encode() in r.data

    # Simula 10 min 5 s de estadía -> 11 minutos -> $330
    stay.checkin_at -= timedelta(minutes=10, seconds=5)
    db.session.commit()

    r = client.post("/checkout", data={"plate": "BBCD12", "rut": RUT})
    assert r.status_code == 302
    token = _token_from(r.headers["Location"])
    r = client.get(r.headers["Location"])
    assert b"$330" in r.data
    for label in (b"MercadoPago", b"Flow", b"Webpay", b"Transferencia"):
        assert label in r.data

    db.session.refresh(stay)
    assert stay.status == StayStatus.PENDING_PAYMENT and stay.minutes == 11 and stay.amount == 330

    # Pago simulado con Webpay
    r = client.post(f"/pagar/webpay/{token}")
    assert r.status_code == 302 and "/pagar/simular/" in r.headers["Location"]
    r = client.post(r.headers["Location"], data={"action": "approve"})
    assert r.status_code == 302
    r = client.get(r.headers["Location"])
    assert b"Pago confirmado" in r.data

    db.session.refresh(stay)
    assert stay.status == StayStatus.PAID and not stay.is_open
    assert Payment.query.one().status == PaymentStatus.APPROVED

    # Nuevo ingreso permitido tras cerrar
    r = client.post("/checkin", data={"plate": "BBCD12", "rut": RUT})
    assert r.status_code == 302
    assert Stay.query.filter_by(plate="BBCD12", is_open=True).count() == 1


def test_rejected_payment_keeps_stay_open(client):
    client.post("/checkin", data={"plate": "AB1234", "rut": RUT})
    r = client.post("/checkout", data={"plate": "AB1234", "rut": RUT})
    token = _token_from(r.headers["Location"])
    r = client.post(f"/pagar/mercadopago/{token}")
    r = client.post(r.headers["Location"], data={"action": "reject"})
    assert Stay.query.one().is_open
    assert Payment.query.one().status == PaymentStatus.REJECTED


def test_transfer_simulated(client):
    client.post("/checkin", data={"plate": "BBB12", "rut": RUT})
    r = client.post("/checkout", data={"plate": "BBB12", "rut": RUT})
    token = _token_from(r.headers["Location"])
    r = client.post(f"/pagar/transfer/{token}")
    assert r.status_code == 200 and "Ya transferí".encode() in r.data
    action = re.search(rb'action="(/pagar/simular/[^"]+)"', r.data).group(1).decode()
    client.post(action, data={"action": "approve"})
    assert Stay.query.one().status == StayStatus.PAID


def test_validation_errors(client):
    assert client.post("/checkin", data={"plate": "XXX", "rut": RUT}).status_code == 422
    assert client.post("/checkin", data={"plate": "BBCD12", "rut": "12.345.678-9"}).status_code == 422
    assert client.post("/checkout", data={"plate": "BBCD12", "rut": RUT}).status_code == 404


def test_admin_requires_login_and_shows_qr(client):
    assert client.get("/admin").status_code == 302
    assert client.get("/admin/api/activas").status_code == 401
    r = client.post("/admin/login", data={"password": "mala"})
    assert "Contraseña incorrecta".encode() in r.data

    client.post("/admin/login", data={"password": "secreto"})
    client.post("/checkin", data={"plate": "BBCD12", "rut": RUT})
    r = client.get("/admin")
    assert r.status_code == 200 and b"BBCD12" in r.data and b"http://localhost/checkin" in r.data

    data = client.get("/admin/api/activas").get_json()
    assert data["count"] == 1 and data["stays"][0]["amount"] == 30

    r = client.get("/admin/qr/checkin.png")
    assert r.status_code == 200 and r.mimetype == "image/png"
    assert client.get("/admin/qr/checkout.svg").mimetype == "image/svg+xml"

    stay = Stay.query.one()
    client.post(f"/admin/estadias/{stay.id}/cerrar", data={"action": "paid"})
    db.session.refresh(stay)
    assert stay.status == StayStatus.PAID and stay.amount == 30


def test_base_url_used_for_qr(app, client):
    app.config["BASE_URL"] = "https://estacionamiento.example.cl"
    client.post("/admin/login", data={"password": "secreto"})
    r = client.get("/admin")
    assert b"https://estacionamiento.example.cl/checkout" in r.data
