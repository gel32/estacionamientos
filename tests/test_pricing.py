from datetime import datetime, timedelta

import pytest

from app.services.pricing import billable_minutes, compute_amount

T0 = datetime(2026, 1, 1, 12, 0, 0)


@pytest.mark.parametrize("delta,minutes", [
    (timedelta(seconds=0), 1),
    (timedelta(seconds=1), 1),
    (timedelta(seconds=59), 1),
    (timedelta(seconds=60), 1),
    (timedelta(seconds=61), 2),
    (timedelta(minutes=45, seconds=0, microseconds=1), 46),
    (timedelta(hours=2), 120),
])
def test_billable_minutes(delta, minutes):
    assert billable_minutes(T0, T0 + delta) == minutes


def test_compute_amount():
    assert compute_amount(46, 30) == 1380
