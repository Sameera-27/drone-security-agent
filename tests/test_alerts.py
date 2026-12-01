from datetime import datetime
from pathlib import Path

from src.alerts import AlertEngine, is_night
from src.context import ContextManager
from src.main import process_frame
from src.simulator import build_frames, load_scenario

SCENARIOS = Path(__file__).parent.parent / "data" / "scenarios"


def f(time, zone, description, **extra):
    """Shorthand for one scenario frame."""
    return {"time": time, "zone": zone, "description": description, **extra}


def run(frames, start_battery=100):
    """Run frames through the real pipeline and return all alerts raised."""
    scenario = {"date": "2026-12-01", "start_battery_pct": start_battery, "frames": frames}
    return run_scenario(scenario)


def run_scenario(scenario):
    context, engine = ContextManager(), AlertEngine()
    alerts = []
    for frame in build_frames(scenario):
        _, new_alerts = process_frame(frame, context, engine)
        alerts.extend(new_alerts)
    return alerts


def test_night_window_wraps_past_midnight():
    at = lambda hhmm: datetime.strptime(f"2026-12-01 {hhmm}", "%Y-%m-%d %H:%M")
    assert is_night(at("23:40")) and is_night(at("00:01")) and is_night(at("04:59"))
    assert not is_night(at("05:00")) and not is_night(at("21:59"))


def test_alert_triggered_at_midnight():
    alerts = run([f("00:00", "Main Gate", "Person standing near the main gate")])
    assert [(a.rule_name, a.severity) for a in alerts] == [("night_person", "MEDIUM")]
    assert str(alerts[0]) == "ALERT [MEDIUM] Person detected at Main Gate at night, 00:00."


def test_person_in_daytime_raises_no_alert():
    assert run([f("15:45", "Main Gate", "Person delivering a package")]) == []


def test_loitering_fires_only_after_threshold():
    alerts = run([
        f("00:00", "Main Gate", "Person standing near the main gate"),
        f("00:01", "Main Gate", "Person still standing near the main gate"),
        f("00:03", "Main Gate", "Person standing at the main gate"),
    ])
    loitering = [a for a in alerts if a.rule_name == "loitering"]
    assert len(loitering) == 1
    assert loitering[0].timestamp.strftime("%H:%M") == "00:03"   # not at 00:01 (only 1 min)
    assert loitering[0].severity == "HIGH"


def test_cooldown_prevents_duplicate_alerts():
    alerts = run([
        f("00:00", "Main Gate", "Person at the gate"),
        f("00:01", "Main Gate", "Person at the gate"),
        f("00:03", "Main Gate", "Person at the gate"),
    ])
    assert [a.rule_name for a in alerts].count("night_person") == 1


def test_repeat_vehicle_alert_on_second_visit():
    alerts = run([
        f("12:00", "Garage", "Blue Ford F150 parked at the garage"),
        f("17:30", "Garage", "Blue Ford F150 entering the garage"),
    ])
    assert len(alerts) == 1
    assert alerts[0].rule_name == "repeat_vehicle"
    assert "visit 2 today" in alerts[0].message


def test_intrusion_detected_from_suspicious_action():
    alerts = run([f("14:00", "Back Yard", "Person climbing over the back yard fence")])
    assert [(a.rule_name, a.severity) for a in alerts] == [("intrusion", "HIGH")]


def test_low_battery_threshold():
    assert [a.rule_name for a in run([f("10:00", "Garage", "No activity", battery_pct=19)])] == ["low_battery"]
    assert run([f("10:00", "Garage", "No activity", battery_pct=20)]) == []


def test_day_patrol_scenario_end_to_end():
    alerts = run_scenario(load_scenario(SCENARIOS / "day_patrol.json"))
    found = {(a.rule_name, a.timestamp.strftime("%H:%M")) for a in alerts}
    assert ("night_person", "00:00") in found
    assert ("loitering", "00:03") in found
    assert ("repeat_vehicle", "17:30") in found
    assert ("intrusion", "23:40") in found


def test_emergency_scenario_raises_all_serious_alerts():
    alerts = run_scenario(load_scenario(SCENARIOS / "emergency.json"))
    rule_names = {a.rule_name for a in alerts}
    assert {"night_person", "intrusion", "loitering", "low_battery"} <= rule_names
    assert any(a.severity == "HIGH" for a in alerts)