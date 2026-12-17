import secrets

from sqlalchemy import Index, text

from .extensions import db
from .utils.timeutil import now_utc


def _token() -> str:
    return secrets.token_urlsafe(16)


class StayStatus:
    ACTIVE = "ACTIVE"                    # vehículo dentro
    PENDING_PAYMENT = "PENDING_PAYMENT"  # checkout cotizado, esperando pago
    PAID = "PAID"                        # pagado y cerrado
    CANCELLED = "CANCELLED"              # anulado por operador

    LABELS = {
        ACTIVE: "Activa",
        PENDING_PAYMENT: "Esperando pago",
        PAID: "Pagada",
        CANCELLED: "Anulada",
    }


class PaymentStatus:
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class Stay(db.Model):
    __tablename__ = "stays"

    id = db.Column(db.Integer, primary_key=True)
    public_token = db.Column(db.String(32), unique=True, nullable=False, default=_token)
    plate = db.Column(db.String(8), nullable=False, index=True)
    vehicle_type = db.Column(db.String(5), nullable=False, default="auto")
    owner_rut = db.Column(db.String(12), nullable=False)
    checkin_at = db.Column(db.DateTime, nullable=False, default=now_utc, index=True)
    checkout_at = db.Column(db.DateTime, nullable=True, index=True)
    minutes = db.Column(db.Integer, nullable=True)
    rate_per_minute = db.Column(db.Integer, nullable=False)
    amount = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(20), nullable=False, default=StayStatus.ACTIVE, index=True)
    is_open = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now_utc)
    updated_at = db.Column(db.DateTime, nullable=False, default=now_utc, onupdate=now_utc)

    payments = db.relationship(
        "Payment", back_populates="stay", lazy="select", order_by="Payment.created_at"
    )
    vehicle_check = db.relationship("VehicleCheck", back_populates="stay", uselist=False)

    __table_args__ = (
        # Garantiza a nivel de BD una sola estadía abierta por patente (incluso con
        # peticiones simultáneas). Índice parcial/filtrado según el motor.
        Index(
            "uq_stays_open_plate",
            "plate",
            unique=True,
            sqlite_where=text("is_open = 1"),
            postgresql_where=text("is_open"),
            mssql_where=text("is_open = 1"),
        ),
    )

    @property
    def status_label(self) -> str:
        return StayStatus.LABELS.get(self.status, self.status)

    @property
    def approved_payment(self):
        return next((p for p in self.payments if p.status == PaymentStatus.APPROVED), None)

    def __repr__(self) -> str:
        return f"<Stay {self.plate} {self.status}>"


class Payment(db.Model):
    __tablename__ = "payments"

    id = db.Column(db.Integer, primary_key=True)
    public_token = db.Column(db.String(32), unique=True, nullable=False, default=_token)
    stay_id = db.Column(db.Integer, db.ForeignKey("stays.id"), nullable=False, index=True)
    provider = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default=PaymentStatus.PENDING)
    external_id = db.Column(db.String(120), nullable=True, index=True)
    raw_response = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now_utc)
    confirmed_at = db.Column(db.DateTime, nullable=True)

    stay = db.relationship("Stay", back_populates="payments")

    def __repr__(self) -> str:
        return f"<Payment {self.provider} {self.amount} {self.status}>"


# ---------------------------------------------------------------------------
# Verificación de identidad y de vehículos (proveedores externos).
# Son tablas nuevas: create_all() las agrega sin modificar stays/payments.
# Nunca se guardan fotos de cédula ni datos biométricos: sólo el resultado.
# ---------------------------------------------------------------------------

class VerificationStatus:
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SKIPPED = "SKIPPED"  # demoró y el conductor entró sin verificar (el panel lo marca)


class Driver(db.Model):
    """Conductor cuya identidad fue verificada por un proveedor externo."""
    __tablename__ = "drivers"

    id = db.Column(db.Integer, primary_key=True)
    rut = db.Column(db.String(12), unique=True, nullable=False)
    verified_at = db.Column(db.DateTime, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    provider = db.Column(db.String(30), nullable=False)
    external_id = db.Column(db.String(120), nullable=True)

    def is_valid(self, now=None) -> bool:
        return self.expires_at > (now or now_utc())

    def __repr__(self) -> str:
        return f"<Driver {self.rut} hasta {self.expires_at:%Y-%m-%d}>"


class IdentityVerification(db.Model):
    """Un intento de verificación. Guarda la patente para completar el ingreso al aprobarse."""
    __tablename__ = "identity_verifications"

    id = db.Column(db.Integer, primary_key=True)
    public_token = db.Column(db.String(32), unique=True, nullable=False, default=_token)
    rut = db.Column(db.String(12), nullable=False, index=True)
    plate = db.Column(db.String(8), nullable=False)
    provider = db.Column(db.String(30), nullable=False)
    status = db.Column(db.String(20), nullable=False, default=VerificationStatus.PENDING)
    external_id = db.Column(db.String(120), nullable=True, index=True)
    detail = db.Column(db.String(200), nullable=True)
    consent_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now_utc)
    completed_at = db.Column(db.DateTime, nullable=True)
    stay_id = db.Column(db.Integer, db.ForeignKey("stays.id"), nullable=True)

    stay = db.relationship("Stay")

    def __repr__(self) -> str:
        return f"<IdentityVerification {self.rut} {self.status}>"


class VehicleCheck(db.Model):
    """Resultado de consultar la patente en el registro de vehículos al momento del ingreso."""
    __tablename__ = "vehicle_checks"

    ALERT_LABELS = {"ENCARGO": "Encargo por robo"}

    id = db.Column(db.Integer, primary_key=True)
    stay_id = db.Column(db.Integer, db.ForeignKey("stays.id"), unique=True, nullable=False)
    provider = db.Column(db.String(30), nullable=False)
    found = db.Column(db.Boolean, nullable=False)
    vehicle_type = db.Column(db.String(10), nullable=True)
    description = db.Column(db.String(120), nullable=True)
    owner_matches = db.Column(db.Boolean, nullable=True)  # None = el proveedor no lo informa
    alert = db.Column(db.String(30), nullable=True)
    checked_at = db.Column(db.DateTime, nullable=False, default=now_utc)

    stay = db.relationship("Stay", back_populates="vehicle_check")

    @property
    def alert_label(self) -> str | None:
        return self.ALERT_LABELS.get(self.alert, self.alert) if self.alert else None
