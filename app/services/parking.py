"""Reglas de negocio de estadías: check-in, cotización de checkout y cierre."""
from datetime import timedelta

from flask import current_app
from sqlalchemy import false, or_
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import Payment, PaymentStatus, Stay, StayStatus
from ..utils.plate import validate_plate
from ..utils.rut import validate_rut
from ..utils.timeutil import local_day_bounds_utc, now_utc, to_local
from .pricing import billable_minutes, compute_amount

# Tiempo máximo entre la cotización del checkout y el inicio del pago.
QUOTE_TTL = timedelta(minutes=15)


class ParkingError(Exception):
    """Error de negocio con mensaje apto para mostrar al usuario."""


def find_open_stay(plate: str) -> Stay | None:
    return (
        Stay.query.filter_by(plate=plate, is_open=True)
        .order_by(Stay.checkin_at.desc())
        .first()
    )


def find_open_stay_for(plate: str, rut: str) -> Stay | None:
    """Estadía abierta de la patente sólo si el RUT coincide con el del ingreso.

    Así, conocer una patente no basta para cotizar o pagar la salida de otro vehículo.
    """
    stay = find_open_stay(plate)
    return stay if stay and stay.owner_rut == rut else None


def validate_entry(plate_raw: str, rut_raw: str) -> tuple[str, str, str]:
    """Valida patente y RUT de un ingreso. Retorna (patente, tipo_vehiculo, rut) normalizados."""
    ok_plate, vtype, plate = validate_plate(plate_raw)
    if not ok_plate:
        raise ParkingError("La patente ingresada no tiene un formato chileno válido.")
    ok_rut, rut = validate_rut(rut_raw)
    if not ok_rut:
        raise ParkingError("El RUT ingresado no es válido (revise el dígito verificador).")
    if find_open_stay(plate):
        raise ParkingError(f"La patente {plate} ya tiene una estadía activa abierta.")
    return plate, vtype, rut


def check_in(plate_raw: str, rut_raw: str) -> Stay:
    plate, vtype, rut = validate_entry(plate_raw, rut_raw)

    stay = Stay(
        plate=plate,
        vehicle_type=vtype,
        owner_rut=rut,
        checkin_at=now_utc(),
        rate_per_minute=current_app.config["RATE_PER_MINUTE"],
        status=StayStatus.ACTIVE,
        is_open=True,
    )
    db.session.add(stay)
    try:
        db.session.commit()
    except IntegrityError:
        # Carrera: otra petición abrió una estadía para la misma patente.
        db.session.rollback()
        raise ParkingError(f"La patente {plate} ya tiene una estadía activa abierta.")
    return stay


def quote_checkout(stay: Stay) -> Stay:
    """Congela hora de salida, minutos y monto. Se recalcula en cada consulta mientras no esté pagada."""
    if not stay.is_open:
        raise ParkingError("Esta estadía ya fue cerrada.")
    end = now_utc()
    stay.checkout_at = end
    stay.minutes = billable_minutes(stay.checkin_at, end)
    stay.amount = compute_amount(stay.minutes, stay.rate_per_minute)
    stay.status = StayStatus.PENDING_PAYMENT
    db.session.commit()
    return stay


def quote_is_fresh(stay: Stay) -> bool:
    return bool(stay.checkout_at) and now_utc() - stay.checkout_at <= QUOTE_TTL


def live_minutes(stay: Stay) -> int:
    return billable_minutes(stay.checkin_at, now_utc())


def live_amount(stay: Stay) -> int:
    return compute_amount(live_minutes(stay), stay.rate_per_minute)


def approve_payment(payment: Payment, external_id: str | None = None, raw: str | None = None) -> Stay:
    """Marca el pago como aprobado y cierra la estadía. Idempotente (webhooks repetidos)."""
    stay = payment.stay
    if payment.status != PaymentStatus.APPROVED:
        payment.status = PaymentStatus.APPROVED
        payment.confirmed_at = now_utc()
        if external_id:
            payment.external_id = external_id
        if raw:
            payment.raw_response = raw
    if stay.is_open:
        stay.status = StayStatus.PAID
        stay.is_open = False
    db.session.commit()
    return stay


def reject_payment(payment: Payment, raw: str | None = None) -> None:
    if payment.status == PaymentStatus.PENDING:
        payment.status = PaymentStatus.REJECTED
        payment.confirmed_at = now_utc()
        if raw:
            payment.raw_response = raw
        db.session.commit()


def admin_close(stay: Stay, mark_paid: bool, provider: str = "efectivo") -> Stay:
    """Cierre manual desde el panel: cobrado por el operador (efectivo) o anulado."""
    if not stay.is_open:
        return stay
    if mark_paid:
        if stay.status != StayStatus.PENDING_PAYMENT or not quote_is_fresh(stay):
            quote_checkout(stay)
        payment = Payment(stay=stay, provider=provider, amount=stay.amount)
        db.session.add(payment)
        return approve_payment(payment)
    stay.status = StayStatus.CANCELLED
    stay.is_open = False
    if not stay.checkout_at:
        stay.checkout_at = now_utc()
    db.session.commit()
    return stay


def open_stays() -> list[Stay]:
    return Stay.query.filter_by(is_open=True).order_by(Stay.checkin_at.asc()).all()


def closed_stays_today() -> list[Stay]:
    start, end = local_day_bounds_utc()
    return (
        Stay.query.filter(
            # "= 0" y no "IS 0": SQL Server no acepta IS con booleanos (BIT).
            Stay.is_open == false(),
            Stay.checkout_at >= start,
            Stay.checkout_at < end,
        )
        .order_by(Stay.checkout_at.desc())
        .all()
    )


OCCUPANCY_PERIODS = (1, 7, 30)  # días: hoy, última semana, último mes


def hourly_occupancy(days: int = 7) -> dict:
    """Vehículos estacionados en cada hora del día (hora de Chile) durante los últimos `days` días.

    Una estadía suma 1 en cada bloque horario (p. ej. 14:00–15:00 de un día dado) en que
    estuvo dentro, aunque sea un minuto. Los totales por hora se acumulan entre días, así
    que el gráfico muestra en qué horas suele haber más vehículos. Incluye estadías aún
    abiertas (hasta ahora) y anuladas (ocuparon el espacio igual).
    """
    if days not in OCCUPANCY_PERIODS:
        days = 7
    day_start, now_day_end = local_day_bounds_utc()
    start = day_start - timedelta(days=days - 1)
    now = now_utc()

    stays = Stay.query.filter(
        Stay.checkin_at < now_day_end,
        or_(Stay.checkout_at.is_(None), Stay.checkout_at >= start),
    ).all()

    counts = [0] * 24
    for stay in stays:
        begin = max(stay.checkin_at, start)
        finish = min(stay.checkout_at or now, now_day_end)
        # Chile usa offsets de hora completa: truncar en UTC equivale a truncar en hora local.
        slot = begin.replace(minute=0, second=0, microsecond=0)
        while slot < finish:
            counts[to_local(slot).hour] += 1
            slot += timedelta(hours=1)

    hours = [{"hour": h, "label": f"{h:02d}:00", "count": c} for h, c in enumerate(counts)]
    peak = max(hours, key=lambda x: x["count"]) if any(counts) else None
    return {"days": days, "hours": hours, "peak": peak, "stays": len(stays)}
