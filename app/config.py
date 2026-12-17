"""Configuración leída desde variables de entorno (archivo .env en local)."""
import os


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


def database_url() -> str:
    url = _env("DATABASE_URL") or "sqlite:///estacionamientos.db"
    # Normaliza URLs PostgreSQL al driver psycopg 3.
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def load_config() -> dict:
    """Se llama dentro de create_app(), después de load_dotenv()."""
    return {
        "SECRET_KEY": _env("SECRET_KEY", "dev-insecure-change-me"),
        "SQLALCHEMY_DATABASE_URI": database_url(),
        "SQLALCHEMY_ENGINE_OPTIONS": {"pool_pre_ping": True},
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "AUTO_CREATE_DB": _env("AUTO_CREATE_DB", "1") == "1",

        "RATE_PER_MINUTE": int(_env("RATE_PER_MINUTE", "30")),
        "TIMEZONE": _env("TIMEZONE", "America/Santiago"),
        "BASE_URL": _env("BASE_URL").rstrip("/"),
        "ADMIN_PASSWORD": _env("ADMIN_PASSWORD"),
        "PAYMENT_MODE": _env("PAYMENT_MODE", "simulated"),  # simulated | live

        # Credenciales de pasarelas (placeholders para integración real)
        "MERCADOPAGO_ACCESS_TOKEN": _env("MERCADOPAGO_ACCESS_TOKEN"),
        "FLOW_API_KEY": _env("FLOW_API_KEY"),
        "FLOW_SECRET_KEY": _env("FLOW_SECRET_KEY"),
        "WEBPAY_COMMERCE_CODE": _env("WEBPAY_COMMERCE_CODE"),
        "WEBPAY_API_KEY": _env("WEBPAY_API_KEY"),

        # Verificación de identidad del conductor: off | simulated | live
        "IDENTITY_MODE": _env("IDENTITY_MODE", "off"),
        "IDENTITY_PROVIDER": _env("IDENTITY_PROVIDER", "externo"),   # adaptador usado en modo live
        "IDENTITY_TTL_DAYS": int(_env("IDENTITY_TTL_DAYS", "365")),  # vigencia de una verificación
        # Si la verificación demora más que esto, el conductor puede entrar sin verificar
        # (queda marcado en el panel). 0 = nunca: la verificación es obligatoria.
        "IDENTITY_SKIP_AFTER_SECONDS": int(_env("IDENTITY_SKIP_AFTER_SECONDS", "180")),
        "IDENTITY_API_URL": _env("IDENTITY_API_URL"),
        "IDENTITY_API_KEY": _env("IDENTITY_API_KEY"),
        "IDENTITY_WEBHOOK_SECRET": _env("IDENTITY_WEBHOOK_SECRET"),

        # Consulta de patentes en el registro de vehículos: off | simulated | live
        "VEHICLE_LOOKUP_MODE": _env("VEHICLE_LOOKUP_MODE", "off"),
        "VEHICLE_PROVIDER": _env("VEHICLE_PROVIDER", "externo"),
        "VEHICLE_API_URL": _env("VEHICLE_API_URL"),
        "VEHICLE_API_KEY": _env("VEHICLE_API_KEY"),

        # Datos para transferencia electrónica
        "TRANSFER_BANK": _env("TRANSFER_BANK", "Banco Ejemplo"),
        "TRANSFER_ACCOUNT_TYPE": _env("TRANSFER_ACCOUNT_TYPE", "Cuenta Corriente"),
        "TRANSFER_ACCOUNT": _env("TRANSFER_ACCOUNT", "00-000-00000-00"),
        "TRANSFER_RUT": _env("TRANSFER_RUT", "76.000.000-0"),
        "TRANSFER_NAME": _env("TRANSFER_NAME", "Estacionamientos SpA"),
        "TRANSFER_EMAIL": _env("TRANSFER_EMAIL", "pagos@example.cl"),

        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "WTF_CSRF_TIME_LIMIT": None,
    }
