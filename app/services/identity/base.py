"""Interfaz común para proveedores externos de verificación de identidad.

La verificación (foto de la cédula, selfie / prueba de vida, consulta al Registro Civil)
ocurre en la plataforma del proveedor. Este sistema nunca recibe imágenes ni datos
biométricos: sólo el resultado (aprobado o rechazado) y el RUT que el proveedor verificó.

Para integrar un proveedor real (Autentia, CheckID, Acepta, IDOK, etc.):
  1. Implementar `start_verification`: crear la sesión en el proveedor y devolver la URL
     de su flujo web (redirect) en un `VerificationStart`.
  2. Implementar `handle_webhook`: validar la FIRMA de la notificación y devolver un
     `VerificationResult`. Es la única vía que puede aprobar una verificación.
  3. `handle_return` sólo identifica la verificación al volver el usuario; nunca aprueba,
     porque los parámetros de la URL los puede manipular cualquiera.
  4. La capa web aplica el resultado con `services.verification.apply_result`, que es
     idempotente (los webhooks pueden repetirse).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from flask import Request

    from ...models import IdentityVerification


class IdentityNotConfigured(Exception):
    pass


@dataclass
class VerificationStart:
    redirect_url: str
    external_id: str | None = None


@dataclass
class VerificationResult:
    verification_token: str | None = None  # IdentityVerification.public_token
    external_id: str | None = None          # id de la sesión en el proveedor
    approved: bool = False
    rut: str | None = None                  # RUT que el proveedor verificó en la cédula
    detail: str | None = None               # motivo breve (sin datos personales)


class IdentityProvider(ABC):
    name: str = ""
    label: str = ""

    @abstractmethod
    def is_configured(self) -> bool:
        """True si existen credenciales para operar en modo real."""

    @abstractmethod
    def start_verification(
        self, verification: "IdentityVerification", return_url: str, notify_url: str
    ) -> VerificationStart:
        """Crea la sesión de verificación en el proveedor."""

    def handle_return(self, request: "Request") -> str | None:
        """El usuario vuelve desde el proveedor: retorna el public_token de la verificación."""
        return request.args.get("ref") or None

    def handle_webhook(self, request: "Request") -> VerificationResult | None:
        """Notificación firmada del proveedor con el resultado."""
        return None


_REGISTRY: dict[str, IdentityProvider] = {}


def register(provider: IdentityProvider) -> IdentityProvider:
    _REGISTRY[provider.name] = provider
    return provider


def get_provider(name: str) -> IdentityProvider | None:
    return _REGISTRY.get(name)
