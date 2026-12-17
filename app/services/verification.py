"""Reglas de verificación de conductores (identidad) y vehículos (patente) en el ingreso.

Flujo del check-in con IDENTITY_MODE activo:
  1. Se validan patente y RUT, y se consulta la patente en el registro de vehículos.
  2. Si el RUT ya fue verificado y la verificación sigue vigente, el ingreso es inmediato.
  3. Si no, se crea una `IdentityVerification` pendiente (guarda la patente) y el conductor
     pasa por la pantalla de consentimiento y luego por el flujo del proveedor externo.
  4. Cuando el proveedor aprueba (webhook firmado, o la página simulada), se registra el
     conductor como verificado y se completa el ingreso con la patente guardada.

Modos (variables de entorno): IDENTITY_MODE y VEHICLE_LOOKUP_MODE = off | simulated | live.
"""
import math
from datetime import timedelta

from flask import current_app
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import Driver, IdentityVerification, Stay, VehicleCheck, VerificationStatus
from ..utils.rut import clean_rut
from ..utils.timeutil import now_utc
from . import identity, parking, vehicles
from .parking import ParkingError

# Tiempo para completar una verificación iniciada (consentimiento + proveedor).
VERIFICATION_TTL = timedelta(minutes=30)


# ---------------------------------------------------------------- configuración

def identity_mode() -> str:
    return current_app.config.get("IDENTITY_MODE", "off")


def vehicle_mode() -> str:
    return current_app.config.get("VEHICLE_LOOKUP_MODE", "off")


def identity_provider() -> identity.IdentityProvider | None:
    mode = identity_mode()
    if mode == "simulated":
        return identity.get_provider("simulado")
    if mode == "live":
        return identity.get_provider(current_app.config.get("IDENTITY_PROVIDER", "externo"))
    return None


def _vehicle_provider() -> vehicles.VehicleLookupProvider | None:
    mode = vehicle_mode()
    if mode == "simulated":
        return vehicles.get_provider("simulado")
    if mode == "live":
        return vehicles.get_provider(current_app.config.get("VEHICLE_PROVIDER", "externo"))
    return None


# ---------------------------------------------------------------- conductores

def find_driver(rut: str) -> Driver | None:
    return Driver.query.filter_by(rut=rut).first()


def driver_is_verified(rut: str) -> bool:
    driver = find_driver(rut)
    return bool(driver and driver.is_valid())


def verified_ruts(ruts: list[str]) -> set[str]:
    """RUTs con verificación vigente (para el panel, en una sola consulta)."""
    if not ruts:
        return set()
    now = now_utc()
    rows = Driver.query.filter(Driver.rut.in_(set(ruts)), Driver.expires_at > now).all()
    return {d.rut for d in rows}


def _mark_driver_verified(rut: str, provider: str, external_id: str | None) -> None:
    now = now_utc()
    ttl = timedelta(days=current_app.config.get("IDENTITY_TTL_DAYS", 365))
    driver = find_driver(rut)
    if not driver:
        driver = Driver(rut=rut)
        db.session.add(driver)
    driver.verified_at = now
    driver.expires_at = now + ttl
    driver.provider = provider
    driver.external_id = external_id


# ---------------------------------------------------------------- vehículos

def lookup_vehicle(plate: str, rut: str) -> tuple[str, vehicles.VehicleInfo] | None:
    """Consulta la patente. None si la consulta está desactivada o el proveedor falla.

    Si el proveedor no responde no se bloquea el ingreso: la consulta es una capa extra.
    """
    provider = _vehicle_provider()
    if not provider:
        return None
    try:
        return provider.name, provider.lookup(plate, driver_rut=rut)
    except Exception as exc:  # noqa: BLE001 (proveedor externo: cualquier fallo es "sin datos")
        current_app.logger.warning("Consulta de patente %s no disponible: %s", plate, exc)
        return None


def _record_vehicle_check(stay: Stay, lookup: tuple[str, vehicles.VehicleInfo] | None) -> None:
    if not lookup:
        return
    provider, info = lookup
    check = VehicleCheck(
        stay=stay,
        provider=provider,
        found=info.found,
        vehicle_type=info.vehicle_type,
        description=info.description,
        owner_matches=(clean_rut(info.owner_rut) == stay.owner_rut) if info.owner_rut else None,
        alert=info.alert,
    )
    db.session.add(check)
    db.session.commit()
    if info.alert:
        current_app.logger.warning("ALERTA %s en patente %s (estadía %s)", info.alert, stay.plate, stay.id)


def _ensure_vehicle_exists(plate: str, lookup) -> None:
    if lookup and not lookup[1].found:
        raise ParkingError(
            f"La patente {plate} no figura en el registro de vehículos. "
            "Revisa que esté bien escrita o acércate al operador."
        )


# ---------------------------------------------------------------- ingreso

def start_check_in(plate_raw: str, rut_raw: str) -> Stay | IdentityVerification:
    """Ingreso con verificaciones. Retorna la estadía creada o una verificación pendiente."""
    plate, _, rut = parking.validate_entry(plate_raw, rut_raw)
    lookup = lookup_vehicle(plate, rut)
    _ensure_vehicle_exists(plate, lookup)

    provider = identity_provider()
    if provider and not driver_is_verified(rut):
        verification = IdentityVerification(rut=rut, plate=plate, provider=provider.name)
        db.session.add(verification)
        db.session.commit()
        return verification

    stay = parking.check_in(plate, rut)
    _record_vehicle_check(stay, lookup)
    return stay


def verification_expired(verification: IdentityVerification) -> bool:
    return (
        verification.status == VerificationStatus.PENDING
        and now_utc() - verification.created_at > VERIFICATION_TTL
    )


def seconds_until_skip(verification: IdentityVerification) -> int | None:
    """Segundos que faltan para ofrecer "Continuar sin verificar". None si no se ofrece."""
    limit = current_app.config.get("IDENTITY_SKIP_AFTER_SECONDS", 180)
    if limit <= 0 or verification.status != VerificationStatus.PENDING:
        return None
    elapsed = (now_utc() - verification.created_at).total_seconds()
    return max(0, math.ceil(limit - elapsed))


def skip_verification(verification: IdentityVerification) -> Stay:
    """La verificación demoró: se registra el ingreso sin verificar.

    Disponibilidad por sobre bloqueo: el conductor no queda detenido en la entrada, pero
    el panel muestra la estadía como "Sin verificar" y en su próximo ingreso se le vuelve
    a pedir la verificación. Si el proveedor aprueba más tarde, se registra igual.
    """
    remaining = seconds_until_skip(verification)
    if remaining is None or remaining > 0 or verification_expired(verification):
        raise ParkingError("Todavía no es posible continuar sin verificar.")
    lookup = lookup_vehicle(verification.plate, verification.rut)
    _ensure_vehicle_exists(verification.plate, lookup)
    stay = parking.check_in(verification.plate, verification.rut)
    _record_vehicle_check(stay, lookup)
    verification.status = VerificationStatus.SKIPPED
    verification.detail = "el conductor continuó sin verificar (demora)"
    verification.completed_at = now_utc()
    verification.stay_id = stay.id
    db.session.commit()
    current_app.logger.info("Ingreso sin verificar: %s (estadía %s)", stay.plate, stay.id)
    return stay


def begin_provider_flow(verification: IdentityVerification, return_url: str, notify_url: str) -> str:
    """Registra el consentimiento e inicia la sesión en el proveedor. Retorna la URL a seguir.

    Lanza IdentityNotConfigured si el proveedor no tiene credenciales.
    """
    provider = identity.get_provider(verification.provider)
    if not provider:
        raise identity.IdentityNotConfigured(f"Proveedor desconocido: {verification.provider}")
    verification.consent_at = now_utc()
    try:
        start = provider.start_verification(verification, return_url, notify_url)
    except identity.IdentityNotConfigured as exc:
        verification.status = VerificationStatus.REJECTED
        verification.detail = "proveedor no configurado"
        verification.completed_at = now_utc()
        db.session.commit()
        raise exc
    if start.external_id:
        verification.external_id = start.external_id
    db.session.commit()
    return start.redirect_url


def find_verification(result: identity.VerificationResult) -> IdentityVerification | None:
    verification = None
    if result.verification_token:
        verification = IdentityVerification.query.filter_by(public_token=result.verification_token).first()
    if not verification and result.external_id:
        verification = IdentityVerification.query.filter_by(external_id=result.external_id).first()
    return verification


def apply_result(result: identity.VerificationResult | None) -> IdentityVerification | None:
    """Aplica el resultado del proveedor y, si se aprueba, completa el ingreso. Idempotente."""
    if not result:
        return None
    verification = find_verification(result)
    if not verification:
        return None

    # SKIPPED: el conductor ya entró sin esperar; un resultado tardío igual se registra.
    if verification.status in (VerificationStatus.PENDING, VerificationStatus.SKIPPED):
        approved = result.approved
        detail = result.detail
        # El proveedor debe haber verificado la cédula del MISMO RUT que se ingresó.
        if approved and clean_rut(result.rut) != verification.rut:
            approved = False
            detail = "el RUT de la cédula no coincide con el RUT ingresado"
        verification.status = VerificationStatus.APPROVED if approved else VerificationStatus.REJECTED
        verification.detail = (detail or "")[:200] or None
        verification.completed_at = now_utc()
        if result.external_id:
            verification.external_id = result.external_id
        if approved:
            _mark_driver_verified(verification.rut, verification.provider, verification.external_id)
        try:
            db.session.commit()
        except IntegrityError:
            # Carrera: otra verificación creó el mismo conductor; se reintenta como actualización.
            db.session.rollback()
            return apply_result(result)

    if verification.status == VerificationStatus.APPROVED and verification.stay_id is None:
        try:
            lookup = lookup_vehicle(verification.plate, verification.rut)
            stay = parking.check_in(verification.plate, verification.rut)
            _record_vehicle_check(stay, lookup)
            verification.stay_id = stay.id
        except ParkingError as exc:
            verification.detail = str(exc)[:200]
        db.session.commit()
    return verification
