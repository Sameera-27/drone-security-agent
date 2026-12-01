import pytest

from src.alerts import AlertEngine
from src.context import ContextManager
from src.indexer import Indexer
from src.main import process_frame
from src.simulator import build_frames

FRAMES = [
    {"time": "00:00", "zone": "Main Gate", "description": "Person standing near the main gate"},
    {"time": "00:03", "zone": "Main Gate", "description": "Person standing at the main gate"},
    {"time": "12:00", "zone": "Garage",    "description": "Blue Ford F150 parked at the garage"},
    {"time": "12:30", "zone": "Back Yard", "description": "Dog running across the back yard"},
    {"time": "17:30", "zone": "Garage",    "description": "Blue Ford F150 entering the garage"},
    {"time": "23:40", "zone": "Back Yard", "description": "Person climbing over the back yard fence"},
]


@pytest.fixture
def index():
    """A fresh in-memory index filled by the real pipeline. Runs before each test that asks for it."""
    scenario = {"date": "2026-12-01", "start_battery_pct": 100, "frames": FRAMES}
    idx, ctx, engine = Indexer(":memory:"), ContextManager(), AlertEngine()
    for frame in build_frames(scenario):
        process_frame(frame, ctx, engine, idx)
    yield idx
    idx.close()


def test_every_frame_stored_with_timestamp(index):
    frames = index.get_frames()
    assert len(frames) == 6
    assert frames[0]["timestamp"] == "2026-12-01 00:00:00"
    assert frames[0]["battery_pct"] == 100.0


def test_show_all_truck_events(index):
    trucks = index.get_events(kind="truck")
    assert [(e["label"], e["timestamp"][11:16]) for e in trucks] == [
        ("blue Ford F150", "12:00"), ("blue Ford F150", "17:30")]
    assert trucks[1]["visit_count"] == 2


def test_query_by_time_range(index):
    events = index.get_events(start="2026-12-01 12:00", end="2026-12-01 18:00")
    assert [e["kind"] for e in events] == ["truck", "dog", "truck"]


def test_zone_filter_is_case_insensitive(index):
    assert len(index.get_events(zone="main gate")) == 2


def test_high_alerts_queryable(index):
    high = index.get_alerts(severity="high")
    assert {a["rule_name"] for a in high} == {"loitering", "intrusion"}


def test_text_search_on_descriptions(index):
    results = index.search_frames("fence")
    assert len(results) == 1 and results[0]["zone"] == "Back Yard"


def test_stats_counts(index):
    stats = index.stats()
    assert stats["frames"] == 6
    assert stats["events"] == 6
    assert stats["events_by_type"] == {"person": 3, "vehicle": 2, "animal": 1}


def test_reset_clears_everything(index):
    index.reset()
    assert index.stats()["frames"] == 0 and index.stats()["alerts"] == 0


def test_index_usable_from_another_thread(index):
    # Regression test: the agent calls tools from worker threads.
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor() as pool:
        rows = pool.submit(index.get_events, kind="truck").result()
    assert len(rows) == 2