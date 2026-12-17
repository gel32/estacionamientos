import hmac
from functools import wraps

from flask import (
    Blueprint, Response, abort, current_app, flash, redirect, render_template,
    request, session, url_for,
)
from sqlalchemy import true

from ..extensions import db
from ..models import Payment, PaymentStatus, Stay
from ..services import parking
from ..services.qr import build_qr, qr_data_uri
from ..utils.money import format_clp
from ..utils.rut import format_rut
from ..utils.timeutil import fmt_local, now_utc
from ..utils.urls import public_url

bp = Blueprint("admin", __name__, url_prefix="/admin")

QR_TARGETS = {
    "checkin": ("public.checkin", "INGRESO", "Escanee al llegar"),
    "checkout": ("public.checkout", "SALIDA Y PAGO", "Escanee al retirarse"),
}


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            if request.path.startswith("/admin/api/"):
                return {"error": "unauthorized"}, 401
            return redirect(url_for("admin.login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


@bp.route("/login", methods=["GET", "POST"])
def login():
    configured = bool(current_app.config["ADMIN_PASSWORD"])
    if request.method == "POST":
        password = request.form.get("password", "")
        if configured and hmac.compare_digest(password, current_app.config["ADMIN_PASSWORD"]):
            session.clear()
            session["is_admin"] = True
            next_url = request.args.get("next", "")
            # Evita redirecciones abiertas: sólo rutas internas.
            if not next_url.startswith("/") or next_url.startswith("//"):
                next_url = url_for("admin.dashboard")
            return redirect(next_url)
        flash("Contraseña incorrecta." if configured else "Configure ADMIN_PASSWORD.", "error")
    return render_template("admin/login.html", configured=configured)


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("admin.login"))


def _qr_urls() -> dict:
    return {key: public_url(endpoint) for key, (endpoint, _, _) in QR_TARGETS.items()}


def _active_payload() -> dict:
    stays = parking.open_stays()
    rows = []
    total = 0
    for s in stays:
        minutes = parking.live_minutes(s)
        amount = parking.live_amount(s)
        total += amount
        rows.append({
            "id": s.id,
            "plate": s.plate,
            "vehicle_type": s.vehicle_type,
            "rut": format_rut(s.owner_rut),
            "checkin": fmt_local(s.checkin_at, "%H:%M:%S"),
            "minutes": minutes,
            "amount": amount,
            "amount_fmt": format_clp(amount),
            "status": s.status,
            "status_label": s.status_label,
        })
    return {
        "count": len(rows),
        "accrued": total,
        "accrued_fmt": format_clp(total),
        "stays": rows,
        "updated_at": fmt_local(now_utc(),"%H:%M:%S"),
    }


@bp.get("")
@bp.get("/")
@login_required
def dashboard():
    closed = parking.closed_stays_today()
    revenue = sum(s.amount or 0 for s in closed if s.status == "PAID")
    pending_transfers = (
        Payment.query.filter_by(provider="transfer", status=PaymentStatus.PENDING)
        .join(Stay).filter(Stay.is_open == true()).all()  # "= 1": válido en SQL Server
    )
    urls = _qr_urls()
    return render_template(
        "admin/dashboard.html",
        active=_active_payload(),
        closed=closed,
        revenue=revenue,
        pending_transfers=pending_transfers,
        occupancy=parking.hourly_occupancy(7),
        occupancy_periods=parking.OCCUPANCY_PERIODS,
        qr={k: {"url": urls[k], "img": qr_data_uri(urls[k]), "title": v[1]}
            for k, v in QR_TARGETS.items()},
    )


@bp.get("/api/activas")
@login_required
def api_active():
    return _active_payload()


@bp.get("/api/ocupacion")
@login_required
def api_occupancy():
    return parking.hourly_occupancy(request.args.get("dias", 7, type=int))


@bp.get("/qr/<target>.<fmt>")
@login_required
def qr_image(target, fmt):
    if target not in QR_TARGETS or fmt not in ("png", "svg"):
        abort(404)
    data, mimetype = build_qr(public_url(QR_TARGETS[target][0]), fmt=fmt, scale=12)
    resp = Response(data, mimetype=mimetype)
    if request.args.get("download"):
        resp.headers["Content-Disposition"] = f'attachment; filename="qr-{target}.{fmt}"'
    return resp


@bp.get("/qr/imprimir")
@login_required
def qr_print():
    urls = _qr_urls()
    posters = [
        {"key": k, "url": urls[k], "img": qr_data_uri(urls[k], scale=10), "title": t, "subtitle": st}
        for k, (_, t, st) in QR_TARGETS.items()
    ]
    return render_template("admin/qr_print.html", posters=posters)


@bp.post("/estadias/<int:stay_id>/cerrar")
@login_required
def close_stay(stay_id):
    stay = db.get_or_404(Stay, stay_id)
    action = request.form.get("action")
    if action not in ("paid", "cancel"):
        abort(400)
    parking.admin_close(stay, mark_paid=action == "paid")
    flash(f"Estadía {stay.plate} {'cobrada en caja' if action == 'paid' else 'anulada'}.", "success")
    return redirect(url_for("admin.dashboard"))


@bp.post("/pagos/<int:payment_id>/aprobar")
@login_required
def approve_payment(payment_id):
    payment = db.get_or_404(Payment, payment_id)
    parking.approve_payment(payment, raw="aprobado manualmente por operador")
    flash(f"Pago de {payment.stay.plate} confirmado.", "success")
    return redirect(url_for("admin.dashboard"))
