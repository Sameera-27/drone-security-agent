"""Simulates a drone patrol: turns a scenario file into Frames with telemetry.

Usage:
    python -m src.simulator data/scenarios/day_patrol.json --delay 0.5
"""
import argparse
import json
import time
from datetime import datetime
from typing import Iterator

from src.models import Frame, Telemetry

# Fixed GPS position for each zone of the (imaginary) property.
ZONE_COORDS = {
    "Main Gate":       (18.5204, 73.8567),
    "Driveway":        (18.5206, 73.8569),
    "Garage":          (18.5208, 73.8572),
    "Back Yard":       (18.5211, 73.8570),
    "Perimeter Fence": (18.5213, 73.8565),
}
DEFAULT_ALTITUDE_M = 30.0
BATTERY_DRAIN_PER_FRAME = 0.5  # predictable drain keeps tests exact


def load_scenario(path: str) -> dict:
    """Read a scenario JSON file into a Python dictionary."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_frames(scenario: dict) -> list[Frame]:
    """Convert scenario entries into Frame objects with simulated telemetry."""
    frames = []
    battery = float(scenario.get("start_battery_pct", 100))
    previous_time = None

    for frame_id, item in enumerate(scenario["frames"], start=1):
        zone = item["zone"]
        if zone not in ZONE_COORDS:
            raise ValueError(f"Frame {frame_id}: unknown zone '{zone}'")

        timestamp = datetime.fromisoformat(f"{scenario['date']} {item['time']}")  # HH:MM or HH:MM:SS
        if previous_time is not None and timestamp < previous_time:
            raise ValueError(f"Frame {frame_id}: time {item['time']} is earlier than the previous frame")
        previous_time = timestamp

        # A scenario may set the battery explicitly (useful for low-battery tests).
        if "battery_pct" in item:
            battery = float(item["battery_pct"])

        lat, lon = ZONE_COORDS[zone]
        telemetry = Telemetry(
            timestamp=timestamp,
            zone=zone,
            latitude=lat,
            longitude=lon,
            altitude_m=float(item.get("altitude_m", DEFAULT_ALTITUDE_M)),
            battery_pct=max(battery, 0.0),
        )
        frames.append(Frame(frame_id=frame_id, description=item["description"],
                            telemetry=telemetry, source=scenario.get("source", "simulated")))
        battery -= BATTERY_DRAIN_PER_FRAME

    return frames


def stream_frames(frames: list[Frame], delay_s: float = 0.0) -> Iterator[Frame]:
    """Yield frames one at a time, optionally pausing to imitate a live feed."""
    for frame in frames:
        if delay_s > 0:
            time.sleep(delay_s)
        yield frame


def main():
    parser = argparse.ArgumentParser(description="Replay a simulated drone patrol.")
    parser.add_argument("scenario", help="Path to a scenario JSON file")
    parser.add_argument("--delay", type=float, default=0.5, help="Seconds between frames")
    args = parser.parse_args()

    frames = build_frames(load_scenario(args.scenario))
    for frame in stream_frames(frames, args.delay):
        t = frame.telemetry
        print(f"[Frame {frame.frame_id:>3}] {frame.timestamp:%H:%M} | {frame.zone:<15} | "
              f"alt {t.altitude_m:.0f} m | battery {t.battery_pct:.1f}% | {frame.description}")


if __name__ == "__main__":
    main()