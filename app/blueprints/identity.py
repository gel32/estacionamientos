"""Verificación de identidad del conductor con un proveedor externo."""
from flask import (
    Blueprint, abort, current_app, flash, redirect, render_template, request, url_for,
)

from ..extensions import csrf
from ..models import IdentityVerification, VerificationStatus
from ..services import identity, verification as verif
from ..services.parking import ParkingError
from ..utils.urls import public_url

bp = Blueprint("identity", __name__, url_prefix="/verificacion")


def _get(token) -> IdentityVerification:
    return IdentityVerification.query.filter_by(public_token=token).first_or_404()


def _expired_redirect():
    flash("La verificación expiró. Vuelve a registrar tu ingreso.", "error")
    return redirect(url_for("public.checkin"))


def _outcome(v: IdentityVerification):
    """A dónde enviar al conductor según el estado de su verificación."""
    if v.status == VerificationStatus.APPROVED:
        if v.stay:
            return redirect(url_for("public.receipt", token=v.stay.public_token))
        flash(f"Tu identidad fue verificada, pero no pudimos registrar el ingreso: {v.detail}", "error")
        return redirect(url_for("public.checkin"))
    if v.status == VerificationStatus.REJECTED:
        flash("No pudimos verificar tu identidad. Inténtalo de nuevo o acércate al operador.", "error")
        return redirect(url_for("public.checkin"))
    return redirect(url_for("identity.status", token=v.public_token))


@bp.route("/<token>", methods=["GET", "POST"])
def consent(token):
    """Explica qué se verifica y quién lo hace, y pide consentimiento (Ley 19.628 / 21.719)."""
    v = _get(token)
    if v.status != VerificationStatus.PENDING:
        return _outcome(v)
    if verif.verification_expired(v):
        return _expired_redirect()
    provider = identity.get_provider(v.provider)
    if request.method == "POST":
        if not request.form.get("consent"):
            flash("Para continuar debes aceptar la verificación de identidad.", "error")
            return render_template("public/verificacion.html", v=v, provider=provider,
                                   skip_in=verif.seconds_until_skip(v)), 422
        try:
            url = verif.begin_provider_flow(
                v,
                return_url=public_url("identity.provider_return", provider_name=v.provider),
                notify_url=public_url("identity.webhook", provider_name=v.provider),
            )
        except identity.IdentityNotConfigured as exc:
            current_app.logger.warning("Verificación de identidad no disponible: %s", exc)
            flash("La verificación de identidad no está disponible en este momento. "
                  "Acércate al operador.", "error")
            return redirect(url_for("public.checkin"))
        return redirect(url)
    return render_template("public/verificacion.html", v=v, provider=provider,
                           skip_in=verif.seconds_until_skip(v))


@bp.route("/simular/<token>", methods=["GET", "POST"])
def simulate(token):
    """Proveedor simulado: reemplaza la página del proveedor real en la demo."""
    if verif.identity_mode() != "simulated":
        abort(404)
    v = _get(token)
    if v.status != VerificationStatus.PENDING:
        return _outcome(v)
    if not v.consent_at:
        return redirect(url_for("identity.consent", token=token))
    if verif.verification_expired(v):
        return _expired_redirect()
    if request.method == "POST":
        provider = identity.get_provider("simulado")
        result = provider.simulate(v, approved=request.form.get("action") == "approve")
        return _outcome(verif.apply_result(result))
    return render_template("public/verificacion_simulada.html", v=v, skip_in=verif.seconds_until_skip(v))


@bp.get("/estado/<token>")
def status(token):
    """Espera del webhook (modo real): la página se recarga sola cada pocos segundos."""
    v = _get(token)
    if v.status != VerificationStatus.PENDING:
        return _outcome(v)
    if verif.verification_expired(v):
        return _expired_redirect()
    return render_template("public/verificacion_pendiente.html", v=v, skip_in=verif.seconds_until_skip(v))


@bp.post("/<token>/sin-verificar")
def skip(token):
    """La verificación demoró: el conductor entra igual y el panel lo marca "Sin verificar"."""
    v = _get(token)
    if v.status != VerificationStatus.PENDING:
        return _outcome(v)
    if verif.verification_expired(v):
        return _expired_redirect()
    try:
        stay = verif.skip_verification(v)
    except ParkingError as exc:
        flash(str(exc), "error")
        return redirect(url_for("identity.consent", token=token))
    return redirect(url_for("public.receipt", token=stay.public_token))


@bp.route("/retorno/<provider_name>", methods=["GET", "POST"])
@csrf.exempt
def provider_return(provider_name):
    """El conductor vuelve desde el proveedor. No aprueba nada: sólo muestra el estado."""
    provider = identity.get_provider(provider_name) or abort(404)
    token = provider.handle_return(request)
    v = IdentityVerification.query.filter_by(public_token=token).first() if token else None
    if not v:
        flash("No pudimos identificar tu verificación. Vuelve a registrar tu ingreso.", "error")
        return redirect(url_for("public.checkin"))
    return _outcome(v)


@bp.post("/webhooks/<provider_name>")
@csrf.exempt
def webhook(provider_name):
    provider = identity.get_provider(provider_name) or abort(404)
    result = provider.handle_webhook(request)
    if result is None:
        return {"received": False}, 400
    applied = verif.apply_result(result)
    return {"received": applied is not None}
