"""Adaptador genérico para un proveedor con flujo web alojado + webhook firmado.

La validación de la firma del webhook ya está implementada (HMAC-SHA256 del cuerpo con
IDENTITY_WEBHOOK_SECRET). Al elegir un proveedor concreto, ajustar `start_verification`
y el formato del webhook a su documentación.
"""
import hashlib
import hmac
import json

from flask import current_app

from .base import IdentityNotConfigured, IdentityProvider, VerificationResult, VerificationStart

SIGNATURE_HEADER = "X-Signature"


def sign(body: bytes, secret: str) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class ExternalIdentityProvider(IdentityProvider):
    name = "externo"
    label = "el proveedor de verificación de identidad"

    def _cfg(self, key: str) -> str:
        return current_app.config.get(key, "")

    def is_configured(self) -> bool:
        return all(self._cfg(k) for k in ("IDENTITY_API_URL", "IDENTITY_API_KEY", "IDENTITY_WEBHOOK_SECRET"))

    def start_verification(self, verification, return_url, notify_url) -> VerificationStart:
        if not self.is_configured():
            raise IdentityNotConfigured(
                "Faltan IDENTITY_API_URL, IDENTITY_API_KEY o IDENTITY_WEBHOOK_SECRET."
            )
        # TODO integración real (según la API del proveedor elegido), por ejemplo:
        #   resp = requests.post(f"{IDENTITY_API_URL}/sessions", timeout=10,
        #       headers={"Authorization": f"Bearer {IDENTITY_API_KEY}"},
        #       json={"document_number": verification.rut,      # RUT esperado
        #             "reference": verification.public_token,    # vuelve en el webhook
        #             "checks": ["document", "liveness", "registro_civil"],
        #             "return_url": f"{return_url}?ref={verification.public_token}",
        #             "webhook_url": notify_url})
        #   data = resp.json()
        #   return VerificationStart(redirect_url=data["url"], external_id=data["id"])
        raise IdentityNotConfigured("Integración real del proveedor de identidad pendiente.")

    def handle_webhook(self, request) -> VerificationResult | None:
        secret = self._cfg("IDENTITY_WEBHOOK_SECRET")
        received = request.headers.get(SIGNATURE_HEADER, "")
        body = request.get_data()
        if not secret or not hmac.compare_digest(sign(body, secret), received):
            current_app.logger.warning("Webhook de identidad con firma inválida: descartado")
            return None
        try:
            data = json.loads(body)
        except ValueError:
            return None
        # Formato esperado (ajustar al proveedor):
        #   {"reference": "<public_token>", "id": "<id externo>",
        #    "status": "approved" | "rejected", "document_number": "12345678K"}
        return VerificationResult(
            verification_token=data.get("reference"),
            external_id=data.get("id"),
            approved=data.get("status") == "approved",
            rut=data.get("document_number"),
            detail=str(data.get("status"))[:50],
        )
