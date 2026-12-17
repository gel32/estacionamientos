from datetime import timedelta

from app.extensions import db
from app.models import Stay, StayStatus
from app.services import parking
from app.utils.timeutil import local_day_bounds_utc, now_utc, to_local


def _stay(plate, checkin, checkout=None):
    stay = Stay(plate=plate, owner_rut="111111111", rate_per_minute=30, checkin_at=checkin,
                checkout_at=checkout, status=StayStatus.PAID if checkout else StayStatus.ACTIVE,
                is_open=checkout is None)
    db.session.add(stay)
    db.session.commit()
    return stay


def test_counts_each_hour_the_vehicle_was_parked(app):
    today_start, _ = local_day_bounds_utc()
    yesterday = today_start - timedelta(days=1)
    # Ayer de 14:10 a 15:20 hora de Chile -> ocupa los bloques 14 y 15.
    _stay("BBCD12", yesterday + timedelta(hours=14, minutes=10), yesterday + timedelta(hours=15, minutes=20))

    week = parking.hourly_occupancy(7)
    counts = {h["hour"]: h["count"] for h in week["hours"]}
    assert len(week["hours"]) == 24
    assert counts[14] == 1 and counts[15] == 1
    assert sum(counts.values()) == 2
    assert week["peak"]["hour"] == 14

    today = parking.hourly_occupancy(1)  # la estadía de ayer queda fuera
    assert sum(h["count"] for h in today["hours"]) == 0
    assert today["peak"] is None


def test_exact_hour_checkout_does_not_count_next_hour(app):
    today_start, _ = local_day_bounds_utc()
    yesterday = today_start - timedelta(days=1)
    _stay("BBCD12", yesterday + timedelta(hours=9), yesterday + timedelta(hours=10))
    counts = {h["hour"]: h["count"] for h in parking.hourly_occupancy(7)["hours"]}
    assert counts[9] == 1 and counts[10] == 0


def test_open_stay_counts_until_now(app):
    start = now_utc() - timedelta(minutes=5)
    _stay("KXJW45", start)
    counts = {h["hour"]: h["count"] for h in parking.hourly_occupancy(1)["hours"]}
    # Puede caer justo en un cambio de día; al menos la hora actual debe contarse.
    assert counts[to_local(now_utc()).hour] == 1


def test_old_stays_outside_period_are_ignored(app):
    today_start, _ = local_day_bounds_utc()
    old = today_start - timedelta(days=40)
    _stay("BBCD12", old, old + timedelta(hours=2))
    data = parking.hourly_occupancy(30)
    assert data["stays"] == 0 and data["peak"] is None


def test_occupancy_api(client):
    assert client.get("/admin/api/ocupacion").status_code == 401
    client.post("/admin/login", data={"password": "secreto"})
    data = client.get("/admin/api/ocupacion?dias=30").get_json()
    assert data["days"] == 30 and len(data["hours"]) == 24
    assert client.get("/admin/api/ocupacion?dias=99").get_json()["days"] == 7  # período no válido
    assert "Ocupación por hora" in client.get("/admin/").get_data(as_text=True)
