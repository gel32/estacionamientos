from flask import (
    Blueprint, abort, current_app, flash, redirect, render_template, request, url_for,
)

from ..extensions import csrf, db
from ..models import Payment, PaymentStatus, Stay
from ..services import parking
from ..services.payments import PaymentNotConfigured, PaymentResult, get_provider
from ..utils.urls import public_url

bp = Blueprint("payments", __name__, url_prefix="/pagar")


def _simulated() -> bool:
    return current_app.config["PAYMENT_MODE"] == "simulated"


@bp.post("/<provider_name>/<token>")
def start(provider_name, token):
    provider = get_provider(provider_name)
    if not provider:
        abort(404)
    stay = Stay.query.filter_by(public_token=token).first_or_404()
    if not stay.is_open:
        return redirect(url_for("payments.result", token=stay.public_token))
    if not parking.quote_is_fresh(stay):
        flash("La cotización expiró. Revise el nuevo monto antes de pagar.", "info")
        return redirect(url_for("public.checkout_summary", token=stay.public_token))

    payment = Payment(stay=stay, provider=provider.name, amount=stay.amount)
    db.session.add(payment)
    db.session.commit()

    if _simulated():
        if provider.name == "transfer":
            intent = provider.create_payment(payment, "", "")
            return render_template(intent.template, payment=payment, stay=stay,
                                   provider=provider, simulated=True, **intent.context)
        return redirect(url_for("payments.simulate", token=payment.public_token))

    try:
        intent = provider.create_payment(
            payment,
            return_url=public_url("payments.provider_return", provider_name=provider.name),
            notify_url=public_url("payments.webhook", provider_name=provider.name),
        )
    except PaymentNotConfigured as exc:
        parking.reject_payment(payment, raw=str(exc))
        flash(f"{provider.label} no está disponible en este momento.", "error")
        current_app.logger.warning("Pago no configurado: %s", exc)
        return redirect(url_for("public.checkout_summary", token=stay.public_token))

    if intent.external_id:
        payment.external_id = intent.external_id
        db.session.commit()
    if intent.redirect_url:
        return redirect(intent.redirect_url)
    return render_template(intent.template, payment=payment, stay=stay,
                           provider=provider, simulated=False, **intent.context)


@bp.route("/simular/<token>", methods=["GET", "POST"])
def simulate(token):
    """Pasarela simulada: permite aprobar/rechazar el pago para cerrar la estadía."""
    if not _simulated():
        abort(404)
    payment = Payment.query.filter_by(public_token=token).first_or_404()
    stay = payment.stay
    provider = get_provider(payment.provider)
    if request.method == "POST":
        if request.form.get("action") == "approve":
            parking.approve_payment(payment, external_id=f"SIM-{payment.id}", raw="simulated")
            return redirect(url_for("payments.result", token=stay.public_token))
        parking.reject_payment(payment, raw="simulated-reject")
        flash("El pago fue rechazado. Puede intentar con otro medio de pago.", "error")
        return redirect(url_for("public.checkout_summary", token=stay.public_token))
    return render_template("public/pago_simulado.html", payment=payment, stay=stay, provider=provider)


@bp.get("/resultado/<token>")
def result(token):
    stay = Stay.query.filter_by(public_token=token).first_or_404()
    if stay.is_open:
        pending = any(p.status == PaymentStatus.PENDING for p in stay.payments)
        return render_template("public/pago_pendiente.html", stay=stay, pending=pending)
    return render_template("public/pago_ok.html", stay=stay, payment=stay.approved_payment)


def _apply(result: PaymentResult | None) -> Payment | None:
    if not result:
        return None
    payment = None
    if result.payment_token:
        payment = Payment.query.filter_by(public_token=result.payment_token).first()
    if not payment and result.external_id:
        payment = Payment.query.filter_by(external_id=result.external_id).first()
    if not payment:
        return None
    if result.approved:
        parking.approve_payment(payment, external_id=result.external_id, raw=result.raw)
    else:
        parking.reject_payment(payment, raw=result.raw)
    return payment


@bp.route("/retorno/<provider_name>", methods=["GET", "POST"])
@csrf.exempt
def provider_return(provider_name):
    provider = get_provider(provider_name) or abort(404)
    payment = _apply(provider.handle_return(request))
    if not payment:
        flash("No pudimos confirmar el pago. Si se realizó el cargo, acérquese al operador.", "error")
        return redirect(url_for("public.checkout"))
    return redirect(url_for("payments.result", token=payment.stay.public_token))


@bp.post("/webhooks/<provider_name>")
@csrf.exempt
def webhook(provider_name):
    provider = get_provider(provider_name) or abort(404)
    _apply(provider.handle_webhook(request))
    return {"received": True}
