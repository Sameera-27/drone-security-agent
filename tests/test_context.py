from datetime import datetime

from src.context import ContextManager
from src.models import Event


def ev(label, hhmm, zone="Garage", object_type="vehicle"):
    ts = datetime.strptime(f"2026-12-01 {hhmm}", "%Y-%m-%d %H:%M")
    return Event(frame_id=0, timestamp=ts, zone=zone, object_type=object_type, label=label)


def test_vehicle_returning_later_counts_as_second_visit():
    ctx = ContextManager()
    first, second = ev("blue Ford F150", "12:00"), ev("blue Ford F150", "17:30")
    ctx.update(first)
    ctx.update(second)
    assert first.visit_count == 1
    assert second.visit_count == 2
    assert "seen 2 times today" in second.log_line()


def test_continuous_presence_is_one_visit_with_dwell_time():
    ctx = ContextManager()
    for t in ["00:00", "00:01", "00:03"]:
        ctx.update(ev("person", t, zone="Main Gate", object_type="person"))
    assert ctx.sightings["person"].visits == 1
    assert ctx.dwell_minutes("person") == 3.0


def test_moving_zone_keeps_visit_but_resets_dwell():
    ctx = ContextManager()
    ctx.update(ev("white car", "08:00", zone="Driveway"))
    ctx.update(ev("white car", "08:05", zone="Garage"))
    assert ctx.sightings["white car"].visits == 1
    assert ctx.dwell_minutes("white car") == 0.0


def test_person_visit_count_not_shown_because_people_are_not_identifiable():
    ctx = ContextManager()
    first, later = ev("person", "00:00", object_type="person"), ev("person", "15:45", object_type="person")
    ctx.update(first)
    ctx.update(later)
    assert later.visit_count == 1          # we don't claim it's the same person
    assert ctx.sightings["person"].visits == 2  # but memory still tracks separate presences


def test_summary_mentions_counts_and_repeat_vehicles():
    ctx = ContextManager()
    ctx.update(ev("blue Ford F150", "12:00"))
    ctx.update(ev("blue Ford F150", "17:30"))
    summary = ctx.summary()
    assert "2 vehicle detection(s)" in summary
    assert "blue Ford F150 (2 visits)" in summary