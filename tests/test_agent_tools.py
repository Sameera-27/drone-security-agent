import pytest

from src.agent import SYSTEM_PROMPT, build_tools
from src.alerts import AlertEngine
from src.context import ContextManager
from src.indexer import Indexer
from src.main import process_frame
from src.simulator import build_frames

FRAMES = [
    {"time": "00:00", "zone": "Main Gate", "description": "Person standing near the main gate"},
    {"time": "00:03", "zone": "Main Gate", "description": "Person standing at the main gate"},
    {"time": "12:00", "zone": "Garage",    "description": "Blue Ford F150 parked at the garage"},
    {"time": "17:30", "zone": "Garage",    "description": "Blue Ford F150 entering the garage"},
    {"time": "23:40", "zone": "Back Yard", "description": "Person climbing over the back yard fence"},
]


@pytest.fixture
def tools():
    scenario = {"date": "2026-12-01", "start_battery_pct": 100, "frames": FRAMES}
    idx, ctx, engine = Indexer(":memory:"), ContextManager(), AlertEngine()
    for frame in build_frames(scenario):
        process_frame(frame, ctx, engine, idx)
    yield {t.name: t for t in build_tools(idx)}   # look tools up by name
    idx.close()


def test_find_truck_events(tools):
    out = tools["find_events"].invoke({"kind": "truck"})
    assert "12:00 | Garage | blue Ford F150 (visit 1)" in out
    assert "17:30 | Garage | blue Ford F150 (visit 2)" in out


def test_find_events_with_time_window(tools):
    out = tools["find_events"].invoke({"start_time": "23:00", "end_time": "23:59"})
    assert "23:40" in out and "12:00" not in out


def test_bad_time_format_returns_error_message_not_crash(tools):
    out = tools["find_events"].invoke({"start_time": "10 PM"})
    assert out.startswith("Error")


def test_high_alerts(tools):
    out = tools["find_alerts"].invoke({"severity": "HIGH"})
    assert "loitering" in out.lower() and "intrusion" in out.lower()


def test_overview_includes_repeat_vehicle_and_counts(tools):
    out = tools["patrol_overview"].invoke({})
    assert "blue Ford F150 (2 visits)" in out
    assert "5 frames" in out


def test_empty_result_is_explicit(tools):
    assert tools["search_descriptions"].invoke({"text": "helicopter"}) == "No results."


def test_system_prompt_keeps_grounding_rule():
    # Guards against someone accidentally deleting the anti-hallucination rule.
    assert "ONLY from tool results" in SYSTEM_PROMPT



def test_night_window_wrapping_midnight(tools):
    # Regression: 22:00-05:00 used to return nothing (start > end on the same day).
    out = tools["find_alerts"].invoke({"start_time": "22:00", "end_time": "05:00"})
    assert "00:00" in out and "23:40" in out
    assert "17:30" not in out