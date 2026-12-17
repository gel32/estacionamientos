"""Verificación de identidad (proveedor externo) y consulta de patentes."""
import json
from datetime import timedelta

import pytest

from app.extensions import db
from app.models import Driver, IdentityVerification, Stay, VehicleCheck, VerificationStatus
from app.services.identity.external import SIGNATURE_HEADER, sign
from app.utils.timeutil import now_utc

RUT = "12.345.678-5"
RUT_CLEAN = "123456785"


def _token(location: str) -> str:
    return location.rstrip("/").rsplit("/", 1)[-1]


@pytest.fixture
def identity_on(app):
    app.config.update(IDENTITY_MODE="simulated", VEHICLE_LOOKUP_MODE="simulated")
    return app


def _start(client, plate="BBCD12", rut=RUT):
    r = client.post("/checkin", data={"plate": plate, "rut": rut})
    assert r.status_code == 302 and "/verificacion/" in r.headers["Location"]
    return _token(r.headers["Location"])


# ---------------------------------------------------------------- checkout con RUT

def test_checkout_requires_matching_rut(client):
    client.post("/checkin", data={"plate": "BBCD12", "rut": RUT})
    r = client.post("/checkout", data={"plate": "BBCD12", "rut": "11.111.111-1"})
    assert r.status_code == 404 and "con ese RUT".encode() in r.data
    assert Stay.query.one().status == "ACTIVE"  # no se cotizó
    r = client.post("/checkout", data={"plate": "BBCD12", "rut": "12345678-5"})
    assert r.status_code == 302


def test_checkout_invalid_rut(client):
    client.post("/checkin", data={"plate": "BBCD12", "rut": RUT})
    assert client.post("/checkout", data={"plate": "BBCD12", "rut": "123"}).status_code == 422


# ---------------------------------------------------------------- identidad

def test_identity_off_checks_in_directly(client):
    r = client.post("/checkin", data={"plate": "BBCD12", "rut": RUT})
    assert "/comprobante/" in r.headers["Location"]
    assert IdentityVerification.query.count() == 0


def test_first_checkin_requires_verification_then_completes(client, identity_on):
    token = _start(client)
    assert Stay.query.count() == 0  # aún no hay ingreso

    r = client.get(f"/verificacion/{token}")
    assert r.status_code == 200 and "no recibe ni guarda".encode() in r.data

    # Sin consentimiento no se avanza
    assert client.post(f"/verificacion/{token}", data={}).status_code == 422

    r = client.post(f"/verificacion/{token}", data={"consent": "1"})
    assert "/verificacion/simular/" in r.headers["Location"]
    r = client.post(r.headers["Location"], data={"action": "approve"})
    assert "/comprobante/" in r.headers["Location"]

    stay = Stay.query.one()
    assert stay.plate == "BBCD12" and stay.owner_rut == RUT_CLEAN
    driver = Driver.query.one()
    assert driver.rut == RUT_CLEAN and driver.is_valid()
    v = IdentityVerification.query.one()
    assert v.status == VerificationStatus.APPROVED and v.stay_id == stay.id and v.consent_at

    r = client.get(r.headers["Location"])
    assert "Verificada".encode() in r.data


def test_verified_driver_skips_verification(client, identity_on):
    token = _start(client)
    client.post(f"/verificacion/{token}", data={"consent": "1"})
    client.post(f"/verificacion/simular/{token}", data={"action": "approve"})
    client.post("/checkout", data={"plate": "BBCD12", "rut": RUT})
    Stay.query.one().is_open = False
    db.session.commit()

    r = client.post("/checkin", data={"plate": "AB1234", "rut": RUT})
    assert "/comprobante/" in r.headers["Location"]
    assert IdentityVerification.query.count() == 1


def test_expired_driver_verifies_again(client, identity_on):
    db.session.add(Driver(rut=RUT_CLEAN, provider="simulado",
                          verified_at=now_utc() - timedelta(days=400),
                          expires_at=now_utc() - timedelta(days=35)))
    db.session.commit()
    _start(client)


def test_rejected_verification_does_not_check_in(client, identity_on):
    token = _start(client)
    client.post(f"/verificacion/{token}", data={"consent": "1"})
    r = client.post(f"/verificacion/simular/{token}", data={"action": "reject"})
    assert r.headers["Location"].endswith("/checkin")
    assert Stay.query.count() == 0 and Driver.query.count() == 0
    # La página simulada ya no permite cambiar el resultado
    r = client.post(f"/verificacion/simular/{token}", data={"action": "approve"})
    assert Stay.query.count() == 0


def test_simulator_requires_consent_first(client, identity_on):
    token = _start(client)
    r = client.post(f"/verificacion/simular/{token}", data={"action": "approve"})
    assert r.headers["Location"].endswith(f"/verificacion/{token}")
    assert Stay.query.count() == 0


def test_expired_verification(client, identity_on):
    token = _start(client)
    v = IdentityVerification.query.one()
    v.created_at -= timedelta(minutes=31)
    db.session.commit()
    r = client.get(f"/verificacion/{token}")
    assert r.headers["Location"].endswith("/checkin")


def test_simulator_disabled_outside_simulated_mode(client, app, identity_on):
    token = _start(client)
    app.config["IDENTITY_MODE"] = "live"
    assert client.get(f"/verificacion/simular/{token}").status_code == 404


def test_live_without_credentials_fails_closed(client, app, identity_on):
    app.config["IDENTITY_MODE"] = "live"
    token = _start(client)
    r = client.post(f"/verificacion/{token}", data={"consent": "1"})
    assert r.headers["Location"].endswith("/checkin")
    assert IdentityVerification.query.one().status == VerificationStatus.REJECTED
    assert Stay.query.count() == 0


# ---------------------------------------------------------------- webhook firmado (modo live)

@pytest.fixture
def live(app, identity_on):
    app.config.update(IDENTITY_MODE="live", IDENTITY_API_URL="https://proveedor.example",
                      IDENTITY_API_KEY="k", IDENTITY_WEBHOOK_SECRET="secreto-webhook")
    return app


def _webhook(client, payload, secret="secreto-webhook"):
    body = json.dumps(payload).encode()
    return client.post("/verificacion/webhooks/externo", data=body,
                       headers={SIGNATURE_HEADER: sign(body, secret), "Content-Type": "application/json"})


def test_signed_webhook_approves_and_checks_in(client, live):
    token = _start(client)
    payload = {"reference": token, "id": "EXT-1", "status": "approved", "document_number": "12345678-5"}
    assert _webhook(client, payload).get_json() == {"received": True}
    assert Stay.query.one().plate == "BBCD12"
    assert _webhook(client, payload).status_code == 200  # repetido: idempotente
    assert Stay.query.count() == 1

    # El conductor vuelve desde el proveedor y ve su comprobante
    r = client.get(f"/verificacion/retorno/externo?ref={token}")
    assert "/comprobante/" in r.headers["Location"]


def test_webhook_with_bad_signature_is_ignored(client, live):
    token = _start(client)
    r = _webhook(client, {"reference": token, "status": "approved", "document_number": RUT_CLEAN},
                 secret="otra-clave")
    assert r.status_code == 400
    assert IdentityVerification.query.one().status == VerificationStatus.PENDING
    assert Stay.query.count() == 0


def test_webhook_rut_mismatch_is_rejected(client, live):
    token = _start(client)
    _webhook(client, {"reference": token, "status": "approved", "document_number": "11111111-1"})
    v = IdentityVerification.query.one()
    assert v.status == VerificationStatus.REJECTED and "no coincide" in v.detail
    assert Stay.query.count() == 0 and Driver.query.count() == 0


def test_return_url_cannot_approve(client, live):
    token = _start(client)
    r = client.get(f"/verificacion/retorno/externo?ref={token}&status=approved")
    assert f"/verificacion/estado/{token}" in r.headers["Location"]
    assert IdentityVerification.query.one().status == VerificationStatus.PENDING


# ---------------------------------------------------------------- patentes

def test_vehicle_not_in_registry_is_rejected(client, app):
    app.config["VEHICLE_LOOKUP_MODE"] = "simulated"
    r = client.post("/checkin", data={"plate": "ZZBC12", "rut": RUT})
    assert r.status_code == 422 and "no figura en el registro".encode() in r.data
    assert Stay.query.count() == 0


def test_vehicle_check_recorded_and_flags_in_admin(client, app):
    app.config["VEHICLE_LOOKUP_MODE"] = "simulated"
    client.post("/checkin", data={"plate": "BBCD99", "rut": RUT})   # encargo por robo (simulado)
    client.post("/checkin", data={"plate": "PBCD12", "rut": RUT})   # dueño distinto
    client.post("/checkin", data={"plate": "BBCD12", "rut": RUT})   # normal

    checks = {c.stay.plate: c for c in VehicleCheck.query.all()}
    assert checks["BBCD99"].alert == "ENCARGO"
    assert checks["PBCD12"].owner_matches is False
    assert checks["BBCD12"].owner_matches is True
    assert checks["BBCD12"].description.endswith("(simulado)")

    client.post("/admin/login", data={"password": "secreto"})
    data = client.get("/admin/api/activas").get_json()
    assert data["alerts"] == ["BBCD99: Encargo por robo"]
    labels = {s["plate"]: [f["label"] for f in s["flags"]] for s in data["stays"]}
    assert labels["PBCD12"] == ["Dueño distinto"] and labels["BBCD12"] == []
    r = client.get("/admin")
    assert "Atención, vehículo con alerta".encode() in r.data


def test_vehicle_lookup_failure_does_not_block(client, app):
    app.config["VEHICLE_LOOKUP_MODE"] = "live"  # sin credenciales: el proveedor falla
    r = client.post("/checkin", data={"plate": "BBCD12", "rut": RUT})
    assert "/comprobante/" in r.headers["Location"]
    assert VehicleCheck.query.count() == 0


def test_admin_shows_verified_identity(client, identity_on):
    token = _start(client)
    client.post(f"/verificacion/{token}", data={"consent": "1"})
    client.post(f"/verificacion/simular/{token}", data={"action": "approve"})
    client.post("/admin/login", data={"password": "secreto"})
    stay = client.get("/admin/api/activas").get_json()["stays"][0]
    assert "✓ Identidad" in [f["label"] for f in stay["flags"]]


# ---------------------------------------------------------------- continuar sin verificar

def _age(seconds):
    v = IdentityVerification.query.one()
    v.created_at = now_utc() - timedelta(seconds=seconds)
    db.session.commit()


def test_skip_not_available_before_delay(client, identity_on):
    token = _start(client)
    r = client.get(f"/verificacion/{token}")
    assert b"data-skip-in=\"180\"" in r.data or b"data-skip-in=\"179\"" in r.data
    r = client.post(f"/verificacion/{token}/sin-verificar")
    assert r.headers["Location"].endswith(f"/verificacion/{token}")
    assert Stay.query.count() == 0


def test_skip_after_delay_checks_in_unverified(client, identity_on):
    token = _start(client)
    _age(181)
    r = client.get(f"/verificacion/{token}")
    assert "Continuar sin verificar".encode() in r.data
    r = client.post(f"/verificacion/{token}/sin-verificar")
    assert "/comprobante/" in r.headers["Location"]

    stay = Stay.query.one()
    v = IdentityVerification.query.one()
    assert v.status == VerificationStatus.SKIPPED and v.stay_id == stay.id
    assert Driver.query.count() == 0
    assert stay.vehicle_check is not None  # la consulta de patente se hace igual

    client.post("/admin/login", data={"password": "secreto"})
    flags = client.get("/admin/api/activas").get_json()["stays"][0]["flags"]
    assert {"level": "warn", "label": "Sin verificar"} in flags

    # Una segunda petición no crea otro ingreso
    client.post(f"/verificacion/{token}/sin-verificar")
    assert Stay.query.count() == 1


def test_skipped_driver_must_verify_next_time(client, identity_on):
    token = _start(client)
    _age(200)
    client.post(f"/verificacion/{token}/sin-verificar")
    Stay.query.one().is_open = False
    db.session.commit()
    _start(client, plate="AB1234")  # vuelve a pedir verificación


def test_skip_disabled_with_zero(client, app, identity_on):
    app.config["IDENTITY_SKIP_AFTER_SECONDS"] = 0
    token = _start(client)
    _age(600)
    assert b"data-skip-in" not in client.get(f"/verificacion/{token}").data
    client.post(f"/verificacion/{token}/sin-verificar")
    assert Stay.query.count() == 0


def test_skip_still_rejects_unregistered_plate(client, app, identity_on):
    app.config["VEHICLE_LOOKUP_MODE"] = "off"
    token = _start(client, plate="ZZBC12")
    app.config["VEHICLE_LOOKUP_MODE"] = "simulated"
    _age(200)
    client.post(f"/verificacion/{token}/sin-verificar")
    assert Stay.query.count() == 0


def test_late_approval_after_skip_marks_driver_verified(client, live):
    token = _start(client)
    _age(200)
    client.post(f"/verificacion/{token}/sin-verificar")
    _webhook(client, {"reference": token, "status": "approved", "document_number": RUT_CLEAN})
    assert Driver.query.one().rut == RUT_CLEAN
    assert Stay.query.count() == 1  # no duplica el ingreso
    assert IdentityVerification.query.one().status == VerificationStatus.APPROVED
