from dotenv import load_dotenv
from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import load_config
from .extensions import csrf, db


def create_app(config_overrides: dict | None = None) -> Flask:
    load_dotenv()  # .env local; en Cloud Run se usan las variables del servicio

    app = Flask(__name__)
    app.config.update(load_config())
    if config_overrides:
        app.config.update(config_overrides)

    # Cloud Run termina TLS antes del contenedor: respetar X-Forwarded-Proto/Host
    # para que url_for(..., _external=True) genere https://<host-de-cloud-run>.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    if app.config["BASE_URL"].startswith("https://"):
        app.config["SESSION_COOKIE_SECURE"] = True

    db.init_app(app)
    csrf.init_app(app)

    from . import models  # noqa: F401  (registra las tablas)
    from .blueprints.admin import bp as admin_bp
    from .blueprints.payments import bp as payments_bp
    from .blueprints.public import bp as public_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(payments_bp)
    app.register_blueprint(admin_bp)

    _register_template_helpers(app)
    _register_cli(app)

    if app.config.get("AUTO_CREATE_DB", True):
        with app.app_context():
            db.create_all()

    return app


def _register_template_helpers(app: Flask) -> None:
    from .utils.money import format_clp
    from .utils.rut import format_rut, mask_rut
    from .utils.timeutil import fmt_local

    app.jinja_env.filters["clp"] = format_clp
    app.jinja_env.filters["local_dt"] = fmt_local
    app.jinja_env.filters["local_time"] = lambda dt: fmt_local(dt, "%H:%M:%S")
    app.jinja_env.filters["rut"] = format_rut
    app.jinja_env.filters["mask_rut"] = mask_rut

    @app.context_processor
    def inject_globals():
        return {
            "RATE_PER_MINUTE": app.config["RATE_PER_MINUTE"],
            "PAYMENT_MODE": app.config["PAYMENT_MODE"],
        }


def _register_cli(app: Flask) -> None:
    @app.cli.command("init-db")
    def init_db():
        """Crea las tablas si no existen."""
        db.create_all()
        print("Tablas creadas/verificadas.")
