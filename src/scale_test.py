"""Scalability test: push a full simulated day through the pipeline and time it.

Usage:
    python -m src.scale_test                 # 17,280 frames = 24 h at 1 frame / 5 s
    python -m src.scale_test --frames 100000
"""
import argparse
import os
import random
import time
from datetime import datetime, timedelta

from src.alerts import AlertEngine
from src.context import ContextManager
from src.indexer import Indexer
from src.main import process_frame
from src.models import Frame, Telemetry
from src.simulator import ZONE_COORDS

# (description template, relative frequency) - mostly quiet, like a real property
TEMPLATES = [
    ("No activity near the {zone}", 70),
    ("Person walking near the {zone}", 10),
    ("{color} car parked near the {zone}", 8),
    ("{color} truck entering through the {zone}", 5),
    ("Dog running across the {zone}", 5),
    ("Person climbing near the {zone}", 2),
]
COLORS = ["red", "blue", "white", "black", "silver"]


def generate_frames(n: int, seed: int = 42):
    """Yield n synthetic frames spread evenly over one day. Seeded = repeatable."""
    rng = random.Random(seed)
    start = datetime(2026, 12, 1)
    step = timedelta(seconds=86400 / n)
    zones = list(ZONE_COORDS)
    texts = [t for t, _ in TEMPLATES]
    weights = [w for _, w in TEMPLATES]
    for i in range(n):
        zone = rng.choice(zones)
        text = rng.choices(texts, weights)[0].format(zone=zone.lower(), color=rng.choice(COLORS))
        lat, lon = ZONE_COORDS[zone]
        telemetry = Telemetry(start + i * step, zone, lat, lon, 30.0, 80.0)
        yield Frame(frame_id=i + 1, description=text, telemetry=telemetry)


def timed(fn):
    t0 = time.perf_counter()
    result = fn()
    return result, (time.perf_counter() - t0) * 1000   # milliseconds


def main():
    p = argparse.ArgumentParser(description="Scalability test")
    p.add_argument("--frames", type=int, default=17280)
    p.add_argument("--db", default="scale_test.db")
    args = p.parse_args()

    if os.path.exists(args.db):
        os.remove(args.db)
    idx, ctx, engine = Indexer(args.db), ContextManager(), AlertEngine()

    print(f"Ingesting {args.frames:,} frames...")
    t0 = time.perf_counter()
    for frame in generate_frames(args.frames):
        events, alerts = process_frame(frame, ctx, engine)      # no indexer: we batch below
        idx.add_frame(frame, events, alerts, commit=False)
        if frame.frame_id % 1000 == 0:
            idx.commit()                                         # batch commits = much faster
    idx.commit()
    seconds = time.perf_counter() - t0

    stats = idx.stats()
    print(f"Done in {seconds:.2f} s  ->  {args.frames / seconds:,.0f} frames/sec")
    print(f"Stored: {stats['frames']:,} frames, {stats['events']:,} events, {stats['alerts']:,} alerts")
    print(f"Database size: {os.path.getsize(args.db) / 1_000_000:.1f} MB\n")

    queries = [
        ("All truck events",              lambda: idx.get_events(kind="truck", limit=1_000_000)),
        ("Events 22:00-23:00",            lambda: idx.get_events(start="2026-12-01 22:00",
                                                                 end="2026-12-01 23:00", limit=1_000_000)),
        ("HIGH alerts",                   lambda: idx.get_alerts(severity="HIGH", limit=1_000_000)),
        ("Text search 'climbing' (scan)", lambda: idx.search_frames("climbing", limit=1_000_000)),
    ]
    print("Query timings:")
    for name, fn in queries:
        rows, ms = timed(fn)
        print(f"  {name:<32} {len(rows):>7,} rows  {ms:8.2f} ms")

    plan = idx.conn.execute("EXPLAIN QUERY PLAN SELECT * FROM events WHERE kind = 'truck'").fetchall()
    print(f"\nQuery plan for kind='truck': {plan[0][-1]}")
    print(f"\nContext memory after full day: {len(ctx.recent_events)} recent events kept (bounded), "
          f"{len(ctx.sightings)} tracked labels")
    idx.close()


if __name__ == "__main__":
    main()