"""Runs the pipeline on a scenario: simulate -> extract -> remember -> alert -> index.

Usage:
    python -m src.main data/scenarios/day_patrol.json --delay 0.3
"""
import argparse

from src.alerts import AlertEngine
from src.context import ContextManager
from src.extractor import extract_events
from src.indexer import Indexer
from src.models import Alert, Event, Frame
from src.simulator import build_frames, load_scenario, stream_frames


def process_frame(frame: Frame, context: ContextManager, engine: AlertEngine,
                  indexer: Indexer | None = None) -> tuple[list[Event], list[Alert]]:
    """All per-frame work: extract events, update memory, check rules, store."""
    events = extract_events(frame)
    for event in events:
        context.update(event)          # must run first: rules use visit counts / dwell time
    alerts = engine.check(frame, events, context)
    if indexer is not None:
        indexer.add_frame(frame, events, alerts)
    return events, alerts


def main():
    parser = argparse.ArgumentParser(description="Run the drone security pipeline.")
    parser.add_argument("scenario", help="Path to a scenario JSON file")
    parser.add_argument("--delay", type=float, default=0.3, help="Seconds between frames")
    parser.add_argument("--db", default="patrol.db", help="SQLite file to store the index")
    args = parser.parse_args()

    frames = build_frames(load_scenario(args.scenario))
    context, engine = ContextManager(), AlertEngine()
    indexer = Indexer(args.db)
    indexer.reset()                    # each run starts a fresh patrol
    total_alerts = 0

    for frame in stream_frames(frames, args.delay):
        print(f"\n[Frame {frame.frame_id}] {frame.timestamp:%H:%M} {frame.zone}: {frame.description}")
        events, alerts = process_frame(frame, context, engine, indexer)
        if not events:
            print("   (no objects detected)")
        for event in events:
            print(f"   LOG: {event.log_line()}")
        for alert in alerts:
            print(f"   >>> {alert}")
        total_alerts += len(alerts)

    print("\n" + context.summary())
    print(f"Total alerts: {total_alerts}")
    print(f"Indexed {indexer.stats()['frames']} frames into {args.db}")
    indexer.close()


if __name__ == "__main__":
    main()