from datetime import datetime

import pytest

from src.models import Alert, Event, Frame, Telemetry

T = datetime(2026, 12, 1, 0, 1)  # 00:01, reused by every test


def make_telemetry(**overrides):
    """Helper: valid telemetry, with any field overridable for a test."""
    data = dict(timestamp=T, zone="Main Gate", latitude=18.52,
                longitude=73.85, altitude_m=30.0, battery_pct=78.0)
    data.update(overrides)
    return Telemetry(**data)


def test_frame_exposes_time_and_zone_from_telemetry():
    frame = Frame(frame_id=1, description="Person at gate", telemetry=make_telemetry())
    assert frame.timestamp == T
    assert frame.zone == "Main Gate"
    assert frame.source == "simulated"  # default value


def test_invalid_battery_is_rejected():
    with pytest.raises(ValueError):
        make_telemetry(battery_pct=150)


def test_event_log_line_matches_sample_format():
    event = Event(frame_id=5, timestamp=datetime(2026, 12, 1, 12, 0), zone="Garage",
                  object_type="vehicle", label="blue Ford F150", color="blue")
    assert event.log_line() == "Blue Ford F150 spotted at Garage, 12:00."


def test_event_log_line_shows_repeat_visits():
    event = Event(frame_id=9, timestamp=T, zone="Garage", object_type="vehicle",
                  label="blue truck", visit_count=2)
    assert "seen 2 times today" in event.log_line()


def test_alert_string_format():
    alert = Alert(frame_id=1, timestamp=T, rule_name="loitering",
                  severity="HIGH", message="Person loitering at Main Gate")
    assert str(alert) == "ALERT [HIGH] Person loitering at Main Gate, 00:01."


def test_invalid_severity_is_rejected():
    with pytest.raises(ValueError):
        Alert(frame_id=1, timestamp=T, rule_name="x", severity="SUPER", message="m")