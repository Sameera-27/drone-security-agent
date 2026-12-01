"""Emergency scenarios: several serious things happening at once."""
from src.alerts import AlertEngine
from src.context import ContextManager
from src.main import process_frame
from src.simulator import build_frames


def run(frames, start_battery=100):
    scenario = {"date": "2026-12-01", "start_battery_pct": start_battery, "frames": frames}
    ctx, engine, alerts = ContextManager(), AlertEngine(), []
    built = build_frames(scenario)
    for frame in built:
        alerts.extend(process_frame(frame, ctx, engine)[1])
    return built, alerts


def test_intrusions_in_two_zones_both_alert_despite_cooldown():
    # Cooldown is per (rule, zone): a second zone must NOT be silenced.
    _, alerts = run([
        {"time": "23:00", "zone": "Back Yard",       "description": "Person climbing over the fence"},
        {"time": "23:02", "zone": "Perimeter Fence", "description": "Person climbing the fence"},
    ])
    intrusion_alerts = [a for a in alerts if a.rule_name == "intrusion"]
    assert len(intrusion_alerts) == 2


def test_low_battery_and_intrusion_in_same_frame_both_alert():
    _, alerts = run([{"time": "14:00", "zone": "Garage",
                      "description": "Person breaking the garage door", "battery_pct": 10}])
    assert {a.rule_name for a in alerts} == {"low_battery", "intrusion"}


def test_long_patrol_drains_battery_to_zero_without_crashing():
    frames = [{"time": f"{i // 60:02d}:{i % 60:02d}", "zone": "Garage", "description": "No activity"}
              for i in range(250)]                 # 250 frames * 0.5% drain > 100%
    built, alerts = run(frames)
    assert built[-1].telemetry.battery_pct == 0.0  # clamped, never negative
    assert any(a.rule_name == "low_battery" for a in alerts)