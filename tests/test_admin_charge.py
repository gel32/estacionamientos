"""Pantalla de cobro del operador: resumen, pago en efectivo y pago web."""
from datetime import timedelta

from app.extensions import db
from app.models import Payment, PaymentStatus, Stay, StayStatus

RUT = "12.345.678-5"


def _login_and_stay(client, minutes=10):
    client.post("/admin/login", data={"password": "secreto"})
    client.post("/checkin", data={"plate": "BBCD12", "rut": RUT})
    stay = Stay.query.one()
    stay.checkin_at -= timedelta(minutes=minutes, seconds=5)
    db.session.commit()
    return stay


def test_charge_requires_login(client):
    client.post("/checkin", data={"plate": "BBCD12", "rut": RUT})
    stay = Stay.query.one()
    assert client.get(f"/admin/estadias/{stay.id}/cobro").status_code == 302
    assert client.post(f"/admin/estadias/{stay.id}/cobro").status_code == 302
    assert Stay.query.one().status == StayStatus.ACTIVE
    assert client.get(f"/admin/api/estadias/{stay.id}").status_code == 401


def test_charge_screen_shows_summary_and_options(client):
    stay = _login_and_stay(client)
    r = client.post(f"/admin/estadias/{stay.id}/cobro")
    assert r.headers["Location"].endswith(f"/admin/estadias/{stay.id}/cobro")
    db.session.refresh(stay)
    assert stay.status == StayStatus.PENDING_PAYMENT and stay.amount == 330

    r = client.get(r.headers["Location"])
    html = r.data.decode()
    assert r.status_code == 200
    assert "BBCD12" in html and "12.345.678-5" in html and "$330" in html
    assert "Recibí $330 en efectivo" in html
    for label in ("MercadoPago", "Flow", "Webpay", "Transferencia"):
        assert label in html
    assert 'class="pay-qr"' in html


def test_cash_payment_closes_stay(client):
    stay = _login_and_stay(client)
    client.post(f"/admin/estadias/{stay.id}/cobro")
    r = client.post(f"/admin/estadias/{stay.id}/cerrar", data={"action": "paid"}, follow_redirects=True)
    assert "cobrada en efectivo: $330".encode() in r.data
    db.session.refresh(stay)
    assert stay.status == StayStatus.PAID and not stay.is_open
    pay = Payment.query.one()
    assert pay.provider == "efectivo" and pay.amount == 330 and pay.status == PaymentStatus.APPROVED
    assert "Efectivo".encode() in client.get("/admin").data  # historial con nombre legible

    # Un segundo envío no crea otro pago
    client.post(f"/admin/estadias/{stay.id}/cerrar", data={"action": "paid"})
    assert Payment.query.count() == 1


def test_web_payment_from_charge_screen_is_detected(client):
    stay = _login_and_stay(client)
    client.post(f"/admin/estadias/{stay.id}/cobro")
    assert client.get(f"/admin/api/estadias/{stay.id}").get_json()["open"] is True

    r = client.post(f"/pagar/webpay/{stay.public_token}")
    client.post(r.headers["Location"], data={"action": "approve"})

    data = client.get(f"/admin/api/estadias/{stay.id}").get_json()
    assert data["open"] is False and data["provider"] == "Webpay (Transbank)"
    r = client.get(f"/admin/estadias/{stay.id}/cobro")
    assert r.headers["Location"].endswith("/admin/")


def test_stale_quote_is_recalculated(client):
    stay = _login_and_stay(client)
    client.post(f"/admin/estadias/{stay.id}/cobro")
    stay.checkout_at -= timedelta(minutes=20)
    db.session.commit()
    r = client.get(f"/admin/estadias/{stay.id}/cobro")
    assert "recalculado".encode() in r.data


def test_charge_closed_stay_redirects(client):
    stay = _login_and_stay(client)
    client.post(f"/admin/estadias/{stay.id}/cerrar", data={"action": "cancel"})
    r = client.post(f"/admin/estadias/{stay.id}/cobro")
    assert r.headers["Location"].endswith("/admin/")
