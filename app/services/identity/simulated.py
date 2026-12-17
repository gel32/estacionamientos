from flask import url_for

from .base import IdentityProvider, VerificationResult, VerificationStart


class SimulatedIdentityProvider(IdentityProvider):
    """Proveedor de demostración: una página permite aprobar o rechazar la verificación."""

    name = "simulado"
    label = "el servicio de verificación de demostración"

    def is_configured(self) -> bool:
        return True

    def start_verification(self, verification, return_url, notify_url) -> VerificationStart:
        return VerificationStart(
            redirect_url=url_for("identity.simulate", token=verification.public_token),
            external_id=f"SIM-ID-{verification.public_token[:8]}",
        )

    def simulate(self, verification, approved: bool) -> VerificationResult:
        return VerificationResult(
            verification_token=verification.public_token,
            external_id=verification.external_id,
            approved=approved,
            rut=verification.rut,
            detail="simulado: aprobado" if approved else "simulado: rechazado",
        )
