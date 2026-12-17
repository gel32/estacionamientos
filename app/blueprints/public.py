from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..models import IdentityVerification, Stay
from ..services import parking, verification
from ..services.payments import all_providers
from ..utils.plate import validate_plate
from ..utils.rut import validate_rut

bp = Blueprint("public", __name__)


@bp.get("/")
def index():
    return render_template("public/index.html")


@bp.get("/healthz")
def healthz():
    return {"status": "ok"}


@bp.route("/checkin", methods=["GET", "POST"])
def checkin():
    form = {"plate": "", "rut": ""}
    if request.method == "POST":
        form = {"plate": request.form.get("plate", ""), "rut": request.form.get("rut", "")}
        try:
            result = verification.start_check_in(form["plate"], form["rut"])
        except parking.ParkingError as exc:
            flash(str(exc), "error")
            return render_template("public/checkin.html", form=form), 422
        if isinstance(result, IdentityVerification):
            # Primera vez de este RUT: verificar identidad antes de completar el ingreso.
            return redirect(url_for("identity.consent", token=result.public_token))
        return redirect(url_for("public.receipt", token=result.public_token))
    return render_template("public/checkin.html", form=form)


@bp.get("/comprobante/<token>")
def receipt(token):
    stay = Stay.query.filter_by(public_token=token).first_or_404()
    return render_template("public/checkin_ok.html", stay=stay,
                           identity_verified=verification.driver_is_verified(stay.owner_rut))


@bp.route("/checkout", methods=["GET", "POST"])
def checkout():
    form = {"plate": "", "rut": ""}
    if request.method == "POST":
        form = {"plate": request.form.get("plate", ""), "rut": request.form.get("rut", "")}
        ok_plate, _, plate = validate_plate(form["plate"])
        ok_rut, rut = validate_rut(form["rut"])
        if not ok_plate:
            flash("La patente ingresada no tiene un formato chileno válido.", "error")
            return render_template("public/checkout.html", form=form), 422
        if not ok_rut:
            flash("El RUT ingresado no es válido (revise el dígito verificador).", "error")
            return render_template("public/checkout.html", form=form), 422
        stay = parking.find_open_stay_for(plate, rut)
        if not stay:
            # Mismo mensaje si la patente no existe o el RUT no coincide: no revela qué patentes están dentro.
            flash(f"No encontramos una estadía activa para la patente {plate} con ese RUT. "
                  "Usa el mismo RUT con el que registraste el ingreso.", "error")
            return render_template("public/checkout.html", form=form), 404
        parking.quote_checkout(stay)
        return redirect(url_for("public.checkout_summary", token=stay.public_token))
    return render_template("public/checkout.html", form=form)


@bp.get("/checkout/<token>")
def checkout_summary(token):
    stay = Stay.query.filter_by(public_token=token).first_or_404()
    if not stay.is_open:
        return redirect(url_for("payments.result", token=stay.public_token))
    if not stay.checkout_at:
        abort(404)
    if not parking.quote_is_fresh(stay):
        parking.quote_checkout(stay)
        flash("La cotización expiró y fue recalculada con la hora actual.", "info")
    return render_template(
        "public/checkout_resumen.html", stay=stay, providers=all_providers()
    )
