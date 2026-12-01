from datetime import datetime

from src.extractor import extract_events
from src.models import Frame, Telemetry


def make_frame(description, zone="Garage", hhmm="12:00"):
    ts = datetime.strptime(f"2026-12-01 {hhmm}", "%Y-%m-%d %H:%M")
    telemetry = Telemetry(timestamp=ts, zone=zone, latitude=0, longitude=0,
                          altitude_m=30, battery_pct=90)
    return Frame(frame_id=1, description=description, telemetry=telemetry)


def test_truck_logged_correctly():
    events = extract_events(make_frame("Blue Ford F150 parked at the garage"))
    assert len(events) == 1
    e = events[0]
    assert (e.object_type, e.label, e.color) == ("vehicle", "blue Ford F150", "blue")
    assert e.log_line() == "Blue Ford F150 spotted at Garage, 12:00."


def test_person_and_vehicle_in_same_frame():
    events = extract_events(make_frame("Person standing next to a white car"))
    assert {e.object_type for e in events} == {"person", "vehicle"}


def test_no_activity_gives_no_events():
    assert extract_events(make_frame("No activity, fence intact")) == []


def test_generic_vehicle_label_uses_color_and_kind():
    events = extract_events(make_frame("White delivery van parked in the driveway"))
    assert events[0].label == "white van"


def test_animal_detected():
    events = extract_events(make_frame("Dog running across the back yard"))
    assert [(e.object_type, e.label) for e in events] == [("animal", "dog")]


def test_event_copies_time_and_zone_from_frame():
    event = extract_events(make_frame("Person at the gate", zone="Main Gate", hhmm="00:01"))[0]
    assert event.zone == "Main Gate"
    assert event.timestamp.strftime("%H:%M") == "00:01"


def test_vehicle_kind_supports_truck_queries():
    assert extract_events(make_frame("Blue Ford F150 parked at the garage"))[0].kind == "truck"
    assert extract_events(make_frame("White car leaving"))[0].kind == "car"


def test_plurals_are_normalised():
    cars = extract_events(make_frame("a parking lot full of cars"))
    assert [e.kind for e in cars] == ["car"]

    men = extract_events(make_frame("two men walking near the gate"))
    assert [e.kind for e in men] == ["person"]