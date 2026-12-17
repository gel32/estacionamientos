from dotenv import load_dotenv
from flask import Flask

from .config import load_config
from .extensions import csrf, db


def create_app(config_overrides: dict | None = None) -> Flask:
    load_dotenv()  # variables desde .env (las del entorno tienen prioridad)

    app = Flask(__name__)
    app.config.update(load_config())
    if config_overrides:
        app.config.update(config_overrides)

    if app.config["BASE_URL"].startswith("https://"):
        app.config["SESSION_COOKIE_SECURE"] = True

    db.init_app(app)
    csrf.init_app(app)

    from . import models  # noqa: F401  (registra las tablas)
    from .blueprints.admin import bp as admin_bp
    from .blueprints.identity import bp as identity_bp
    from .blueprints.payments import bp as payments_bp
    from .blueprints.public import bp as public_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(payments_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(identity_bp)

    _register_template_helpers(app)
    _register_error_pages(app)
    _register_cli(app)

    if app.config.get("AUTO_CREATE_DB", True):
        with app.app_context():
            db.create_all()

    return app


# Mensajes simples (público objetivo: personas mayores) en vez de las páginas en inglés de Werkzeug.
_ERROR_MESSAGES = {
    404: ("No encontramos esta página", "Puede que el enlace esté incompleto o ya no exista."),
    400: ("No pudimos procesar tu solicitud",
          "Quizás la página estuvo abierta mucho tiempo. Vuelve atrás e inténtalo de nuevo."),
    405: ("No pudimos procesar tu solicitud",
          "Quizás la página estuvo abierta mucho tiempo. Vuelve atrás e inténtalo de nuevo."),
    500: ("Algo salió mal", "Tuvimos un problema al procesar tu solicitud. Inténtalo de nuevo en unos minutos."),
}


def _register_error_pages(app: Flask) -> None:
    from flask import render_template, request
    from werkzeug.exceptions import HTTPException

    def wants_html() -> bool:
        # APIs JSON del panel y webhooks de pasarelas conservan la respuesta estándar.
        return "/api/" not in request.path and "/webhooks/" not in request.path

    @app.errorhandler(HTTPException)
    def http_error(e: HTTPException):
        if not wants_html() or e.code is None or e.code < 400:
            return e
        title, message = _ERROR_MESSAGES.get(e.code, _ERROR_MESSAGES[400 if e.code < 500 else 500])
        return render_template("error.html", code=e.code, title=title, message=message), e.code


def _register_template_helpers(app: Flask) -> None:
    from .utils.money import format_clp
    from .utils.rut import format_rut, mask_rut
    from .utils.timeutil import fmt_local

    app.jinja_env.filters["clp"] = format_clp
    app.jinja_env.filters["local_dt"] = fmt_local
    app.jinja_env.filters["local_time"] = lambda dt: fmt_local(dt, "%H:%M:%S")
    app.jinja_env.filters["rut"] = format_rut
    app.jinja_env.filters["mask_rut"] = mask_rut
    app.jinja_env.filters["provider_label"] = _provider_label
    from .utils.plate import plate_html
    app.jinja_env.globals["plate_html"] = plate_html

    @app.context_processor
    def inject_globals():
        return {
            "RATE_PER_MINUTE": app.config["RATE_PER_MINUTE"],
            "PAYMENT_MODE": app.config["PAYMENT_MODE"],
        }


# Medios de pago registrados por el operador (no son pasarelas).
_MANUAL_PROVIDERS = {"efectivo": "Efectivo", "manual": "Caja"}


def _provider_label(name: str | None) -> str:
    """Nombre legible de un medio de pago para mostrar en el panel."""
    if not name:
        return "—"
    from .services.payments import get_provider

    provider = get_provider(name)
    return provider.label if provider else _MANUAL_PROVIDERS.get(name, name)


def _register_cli(app: Flask) -> None:
    @app.cli.command("init-db")
    def init_db():
        """Crea las tablas si no existen."""
        db.create_all()
        print("Tablas creadas/verificadas.")
