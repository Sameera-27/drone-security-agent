import json
from pathlib import Path

import pytest

from src.simulator import build_frames, load_scenario, stream_frames

SCENARIO_PATH = Path(__file__).parent.parent / "data" / "scenarios" / "day_patrol.json"


def small_scenario(frames):
    """Helper: build a minimal scenario dict for focused tests."""
    return {"date": "2026-12-01", "start_battery_pct": 100, "frames": frames}


def test_day_patrol_loads_all_frames_with_sequential_ids():
    frames = build_frames(load_scenario(SCENARIO_PATH))
    assert len(frames) == 12
    assert [f.frame_id for f in frames] == list(range(1, 13))


def test_time_zone_and_description_are_parsed():
    frames = build_frames(small_scenario([
        {"time": "00:01", "zone": "Main Gate", "description": "Person at gate"},
    ]))
    frame = frames[0]
    assert frame.timestamp.strftime("%Y-%m-%d %H:%M") == "2026-12-01 00:01"
    assert frame.zone == "Main Gate"
    assert frame.description == "Person at gate"
    assert frame.telemetry.altitude_m == 30.0


def test_battery_drains_each_frame():
    frames = build_frames(small_scenario([
        {"time": "10:00", "zone": "Garage", "description": "a"},
        {"time": "10:01", "zone": "Garage", "description": "b"},
        {"time": "10:02", "zone": "Garage", "description": "c"},
    ]))
    assert [f.telemetry.battery_pct for f in frames] == [100.0, 99.5, 99.0]


def test_battery_can_be_overridden_in_scenario():
    frames = build_frames(small_scenario([
        {"time": "10:00", "zone": "Garage", "description": "a", "battery_pct": 15},
    ]))
    assert frames[0].telemetry.battery_pct == 15.0


def test_unknown_zone_raises_error():
    with pytest.raises(ValueError, match="unknown zone"):
        build_frames(small_scenario([
            {"time": "10:00", "zone": "Main Gat", "description": "typo"},
        ]))


def test_out_of_order_times_raise_error():
    with pytest.raises(ValueError, match="earlier than"):
        build_frames(small_scenario([
            {"time": "10:05", "zone": "Garage", "description": "a"},
            {"time": "10:00", "zone": "Garage", "description": "b"},
        ]))


def test_stream_yields_frames_in_order(tmp_path):
    # tmp_path is a temporary folder pytest creates (and cleans up) for this test.
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(small_scenario([
        {"time": "09:00", "zone": "Driveway", "description": "first"},
        {"time": "09:05", "zone": "Garage", "description": "second"},
    ])))
    frames = build_frames(load_scenario(path))
    streamed = list(stream_frames(frames, delay_s=0))
    assert [f.description for f in streamed] == ["first", "second"]