"""Fechas en BD: UTC *naive*. Se convierten a hora local (America/Santiago) sólo al mostrar."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import current_app, has_app_context

DEFAULT_TZ = "America/Santiago"


def local_tz() -> ZoneInfo:
    name = current_app.config.get("TIMEZONE", DEFAULT_TZ) if has_app_context() else DEFAULT_TZ
    return ZoneInfo(name)


def now_utc() -> datetime:
    """UTC naive (portable entre SQLite, PostgreSQL y SQL Server)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_local(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(local_tz())


def fmt_local(dt: datetime | None, fmt: str = "%d-%m-%Y %H:%M:%S") -> str:
    local = to_local(dt)
    return local.strftime(fmt) if local else "—"


def local_day_bounds_utc() -> tuple[datetime, datetime]:
    """Inicio/fin del día local actual, expresados en UTC naive."""
    tz = local_tz()
    start_local = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    end_local = (start_local + timedelta(days=1)).replace(hour=0)
    to_utc = lambda d: d.astimezone(timezone.utc).replace(tzinfo=None)  # noqa: E731
    return to_utc(start_local), to_utc(end_local)
