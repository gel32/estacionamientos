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

    __table_args__ = (
        # Garantiza a nivel de BD una sola estadía abierta por patente (incluso con
        # varias instancias de Cloud Run). Índice parcial/filtrado según el motor.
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
