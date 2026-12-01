"""Data models shared by every component of the pipeline.

Flow:  Telemetry + description -> Frame -> Event(s) -> Alert(s)
"""
from dataclasses import dataclass, field
from datetime import datetime

# The only severities an alert may have (checked in Alert.__post_init__).
SEVERITIES = ("LOW", "MEDIUM", "HIGH")


@dataclass
class Telemetry:
    """Drone sensor data at one moment in time (simulated)."""
    timestamp: datetime
    zone: str            # named area of the property, e.g. "Main Gate"
    latitude: float
    longitude: float
    altitude_m: float    # metres above ground
    battery_pct: float   # 0-100

    def __post_init__(self):
        # __post_init__ runs right after the auto-generated __init__.
        # We use it to reject impossible values early.
        if not 0 <= self.battery_pct <= 100:
            raise ValueError(f"battery_pct must be 0-100, got {self.battery_pct}")


@dataclass
class Frame:
    """One video frame: what the camera saw + where the drone was."""
    frame_id: int
    description: str          # text of what is in the frame
    telemetry: Telemetry
    source: str = "simulated"  # "simulated" (Mode A) or "vlm" (real video)

    @property
    def timestamp(self) -> datetime:
        # Shortcut so we can write frame.timestamp instead of frame.telemetry.timestamp
        return self.telemetry.timestamp

    @property
    def zone(self) -> str:
        return self.telemetry.zone


@dataclass
class Event:
    """One object detected in a frame, in structured form."""
    frame_id: int
    timestamp: datetime
    zone: str
    object_type: str            # "person", "vehicle" or "animal"
    label: str                  # readable name, e.g. "blue truck", "person"
    color: str | None = None    # e.g. "blue"; None if unknown
    kind: str | None = None     # query category: "truck", "car", "person", "dog"...
    visit_count: int = 1        # filled in later by the context manager

    def log_line(self) -> str:
        """Human-readable log, matching the assignment's sample output."""
        time = self.timestamp.strftime("%H:%M")
        label = self.label[0].upper() + self.label[1:]  # uppercase first letter only
        line = f"{label} spotted at {self.zone}, {time}."
        if self.visit_count > 1:
            line += f" (seen {self.visit_count} times today)"
        return line


@dataclass
class Alert:
    """A security/safety alert raised by a rule."""
    frame_id: int
    timestamp: datetime
    rule_name: str     # which rule fired, e.g. "loitering"
    severity: str      # one of SEVERITIES
    message: str       # e.g. "Person loitering at Main Gate"

    def __post_init__(self):
        if self.severity not in SEVERITIES:
            raise ValueError(f"severity must be one of {SEVERITIES}, got {self.severity}")

    def __str__(self) -> str:
        time = self.timestamp.strftime("%H:%M")
        return f"ALERT [{self.severity}] {self.message}, {time}."