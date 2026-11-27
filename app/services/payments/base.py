"""Interfaz común para pasarelas de pago.

Para integrar una pasarela real:
  1. Implementar `create_payment` (crear preferencia/transacción y devolver `redirect_url`).
  2. Implementar `handle_return` (usuario vuelve desde la pasarela) y/o `handle_webhook`
     (notificación servidor-a-servidor). Ambos deben devolver un `PaymentResult`.
  3. La capa web (blueprints/payments.py) aplica el resultado con
     `parking.approve_payment` / `parking.reject_payment`, que son idempotentes.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from flask import current_app

if TYPE_CHECKING:  # pragma: no cover
    from flask import Request

    from ...models import Payment


class PaymentNotConfigured(Exception):
    pass


@dataclass
class PaymentIntent:
    """Qué hacer después de crear el pago: redirigir o mostrar instrucciones."""
    redirect_url: str | None = None
    template: str | None = None
    context: dict = field(default_factory=dict)
    external_id: str | None = None


@dataclass
class PaymentResult:
    payment_token: str | None = None   # Payment.public_token
    external_id: str | None = None     # id en la pasarela
    approved: bool = False
    raw: str | None = None


class PaymentProvider(ABC):
    name: str = ""
    label: str = ""
    description: str = ""

    @property
    def simulated(self) -> bool:
        return current_app.config.get("PAYMENT_MODE", "simulated") == "simulated"

    @abstractmethod
    def is_configured(self) -> bool:
        """True si existen credenciales para operar en modo real."""

    @abstractmethod
    def create_payment(self, payment: "Payment", return_url: str, notify_url: str) -> PaymentIntent:
        """Inicia el pago en la pasarela."""

    def handle_return(self, request: "Request") -> PaymentResult | None:
        """Usuario regresa desde la pasarela. Por defecto no hace nada."""
        return None

    def handle_webhook(self, request: "Request") -> PaymentResult | None:
        """Notificación asíncrona de la pasarela. Por defecto no hace nada."""
        return None


_REGISTRY: dict[str, PaymentProvider] = {}


def register(provider: PaymentProvider) -> PaymentProvider:
    _REGISTRY[provider.name] = provider
    return provider


def get_provider(name: str) -> PaymentProvider | None:
    return _REGISTRY.get(name)


def all_providers() -> list[PaymentProvider]:
    return list(_REGISTRY.values())
