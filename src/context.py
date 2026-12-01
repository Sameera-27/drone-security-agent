"""Memory across frames: visits, dwell time, counts and a running summary."""
from collections import Counter, deque
from dataclasses import dataclass
from datetime import datetime, timedelta

from src.models import Event

# Seen again after more than this gap = a new visit; within it = same presence.
VISIT_GAP = timedelta(minutes=10)


@dataclass
class Sighting:
    """What we remember about one object label (e.g. 'blue Ford F150')."""
    label: str
    object_type: str
    zone: str
    first_seen: datetime   # start of the current continuous presence in this zone
    last_seen: datetime
    visits: int = 1


class ContextManager:
    def __init__(self, recent_size: int = 20):
        self.sightings: dict[str, Sighting] = {}
        self.recent_events: deque[Event] = deque(maxlen=recent_size)  # keeps only the latest N
        self.counts: Counter = Counter()  # detections per object type

    def update(self, event: Event) -> Sighting:
        """Record an event, update memory, and fill in event.visit_count."""
        s = self.sightings.get(event.label)
        if s is None:
            # First time we see this label today.
            s = Sighting(event.label, event.object_type, event.zone,
                         first_seen=event.timestamp, last_seen=event.timestamp)
            self.sightings[event.label] = s
        elif event.timestamp - s.last_seen > VISIT_GAP:
            # Gone for a while and came back: a new visit.
            s.visits += 1
            s.first_seen = event.timestamp
        elif event.zone != s.zone:
            # Same visit, but it moved to another zone: dwell time restarts.
            s.first_seen = event.timestamp

        s.zone = event.zone
        s.last_seen = event.timestamp

        # Only vehicles have attributes (colour/model) that make "same object" plausible.
        if event.object_type == "vehicle":
            event.visit_count = s.visits

        self.counts[event.object_type] += 1
        self.recent_events.append(event)
        return s

    def dwell_minutes(self, label: str) -> float:
        """How long the label has been continuously in its current zone."""
        s = self.sightings.get(label)
        if s is None:
            return 0.0
        return (s.last_seen - s.first_seen).total_seconds() / 60

    def summary(self) -> str:
        """Short text summary of everything seen so far (used by the agent later)."""
        if not self.counts:
            return "No activity observed yet."
        parts = [f"{n} {obj} detection(s)" for obj, n in self.counts.items()]
        text = "Observed so far: " + ", ".join(parts) + "."
        repeats = [f"{s.label} ({s.visits} visits)" for s in self.sightings.values()
                   if s.object_type == "vehicle" and s.visits > 1]
        if repeats:
            text += " Repeat vehicles: " + ", ".join(repeats) + "."
        return text