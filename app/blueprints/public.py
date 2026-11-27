from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..models import Stay
from ..services import parking
from ..services.payments import all_providers
from ..utils.plate import validate_plate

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
            stay = parking.check_in(form["plate"], form["rut"])
        except parking.ParkingError as exc:
            flash(str(exc), "error")
            return render_template("public/checkin.html", form=form), 422
        return redirect(url_for("public.receipt", token=stay.public_token))
    return render_template("public/checkin.html", form=form)


@bp.get("/comprobante/<token>")
def receipt(token):
    stay = Stay.query.filter_by(public_token=token).first_or_404()
    return render_template("public/checkin_ok.html", stay=stay)


@bp.route("/checkout", methods=["GET", "POST"])
def checkout():
    plate_input = ""
    if request.method == "POST":
        plate_input = request.form.get("plate", "")
        ok, _, plate = validate_plate(plate_input)
        if not ok:
            flash("La patente ingresada no tiene un formato chileno válido.", "error")
            return render_template("public/checkout.html", plate=plate_input), 422
        stay = parking.find_open_stay(plate)
        if not stay:
            flash(f"No encontramos una estadía activa para la patente {plate}.", "error")
            return render_template("public/checkout.html", plate=plate_input), 404
        parking.quote_checkout(stay)
        return redirect(url_for("public.checkout_summary", token=stay.public_token))
    return render_template("public/checkout.html", plate=plate_input)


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
