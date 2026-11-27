import math
from datetime import datetime


def billable_minutes(start: datetime, end: datetime) -> int:
    """Minutos cobrables: fracciones de minuto hacia arriba, mínimo 1."""
    seconds = (end - start).total_seconds()
    return max(1, math.ceil(seconds / 60))


def compute_amount(minutes: int, rate_per_minute: int) -> int:
    return int(minutes) * int(rate_per_minute)
