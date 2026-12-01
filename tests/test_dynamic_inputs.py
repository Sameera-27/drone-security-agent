"""Dynamic-input tests: random (but seeded, repeatable) data and odd edge cases.
Instead of checking exact outputs, we check invariants that must ALWAYS hold."""
from datetime import datetime

import pytest

from src.alerts import COOLDOWN, AlertEngine, is_night
from src.context import ContextManager
from src.extractor import extract_events
from src.indexer import Indexer
from src.main import process_frame
from src.models import SEVERITIES
from src.scale_test import generate_frames
from src.simulator import build_frames


def run_frames(frames):
    idx, ctx, engine = Indexer(":memory:"), ContextManager(), AlertEngine()
    alerts = []
    for frame in frames:
        _, new_alerts = process_frame(frame, ctx, engine, idx)
        alerts.extend(new_alerts)
    return idx, ctx, alerts


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_random_day_invariants(seed):
    idx, ctx, alerts = run_frames(generate_frames(2000, seed=seed))

    assert idx.stats()["frames"] == 2000                          # every frame indexed
    assert all(a.severity in SEVERITIES for a in alerts)          # only valid severities
    assert all(is_night(a.timestamp) for a in alerts
               if a.rule_name == "night_person")                  # night rule only at night
    assert len(ctx.recent_events) <= 20                           # memory stays bounded

    last_fired = {}                                               # cooldown never broken
    for row in idx.get_alerts(limit=100_000):
        key = (row["rule_name"], row["zone"])
        t = datetime.fromisoformat(row["timestamp"])
        if key in last_fired:
            assert t - last_fired[key] >= COOLDOWN
        last_fired[key] = t
    idx.close()


def frames_from(*items):
    """Shorthand: (time, zone, description) tuples -> Frames."""
    return build_frames({"date": "2026-12-01", "start_battery_pct": 100,
                         "frames": [{"time": t, "zone": z, "description": d} for t, z, d in items]})


def test_empty_scenario_produces_nothing():
    idx, _, alerts = run_frames(frames_from())
    assert idx.stats()["frames"] == 0 and alerts == []


def test_messy_text_is_still_understood():
    frame = frames_from(("14:00", "Main Gate", "PERSON!!! at the GATE..."))[0]
    assert [e.kind for e in extract_events(frame)] == ["person"]


def test_unknown_objects_and_empty_descriptions_do_not_crash():
    for frame in frames_from(("14:00", "Garage", "a helicopter flying overhead"),
                             ("14:01", "Garage", "")):
        assert extract_events(frame) == []