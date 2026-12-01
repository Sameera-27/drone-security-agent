"""Runs the pipeline on a scenario: simulate -> extract -> remember -> log.

Usage:
    python -m src.main data/scenarios/day_patrol.json --delay 0.3
"""
import argparse

from src.context import ContextManager
from src.extractor import extract_events
from src.models import Event, Frame
from src.simulator import build_frames, load_scenario, stream_frames


def process_frame(frame: Frame, context: ContextManager) -> list[Event]:
    """All per-frame work happens here (later phases add alerts and indexing)."""
    events = extract_events(frame)
    for event in events:
        context.update(event)
    return events


def main():
    parser = argparse.ArgumentParser(description="Run the drone security pipeline.")
    parser.add_argument("scenario", help="Path to a scenario JSON file")
    parser.add_argument("--delay", type=float, default=0.3, help="Seconds between frames")
    args = parser.parse_args()

    frames = build_frames(load_scenario(args.scenario))
    context = ContextManager()

    for frame in stream_frames(frames, args.delay):
        print(f"\n[Frame {frame.frame_id}] {frame.timestamp:%H:%M} {frame.zone}: {frame.description}")
        events = process_frame(frame, context)
        if not events:
            print("   (no objects detected)")
        for event in events:
            print(f"   LOG: {event.log_line()}")

    print("\n" + context.summary())


if __name__ == "__main__":
    main()