"""Security and safety rules that turn events and telemetry into alerts.

AI-generated component: the initial rule set was drafted with Claude, then
reviewed (thresholds, severities, cooldown) before being used.
"""
from datetime import datetime, timedelta

from src.context import ContextManager
from src.extractor import tokenize
from src.models import Alert, Event, Frame

# --- Tunable settings (one place to change behaviour) ---
NIGHT_START_HOUR = 22
NIGHT_END_HOUR = 5
LOITER_MINUTES = 2
LOW_BATTERY_PCT = 20
SUSPICIOUS_WORDS = {"climbing", "crawling", "jumping", "breaking", "forcing"}
COOLDOWN = timedelta(minutes=10)


def is_night(ts: datetime) -> bool:
    """Night wraps past midnight, so it's an OR, not a 'between'."""
    return ts.hour >= NIGHT_START_HOUR or ts.hour < NIGHT_END_HOUR


def make_alert(frame: Frame, rule_name: str, severity: str, message: str) -> Alert:
    return Alert(frame_id=frame.frame_id, timestamp=frame.timestamp,
                 rule_name=rule_name, severity=severity, message=message)


# --- Event rules: (event, frame, context) -> Alert or None ---

def night_person(event: Event, frame: Frame, context: ContextManager) -> Alert | None:
    if event.object_type == "person" and is_night(event.timestamp):
        return make_alert(frame, "night_person", "MEDIUM", f"Person detected at {event.zone} at night")
    return None


def loitering(event: Event, frame: Frame, context: ContextManager) -> Alert | None:
    if event.object_type != "person":
        return None
    minutes = context.dwell_minutes(event.label)
    if minutes >= LOITER_MINUTES:
        return make_alert(frame, "loitering", "HIGH",
                          f"Person loitering at {event.zone} ({minutes:.0f} min)")
    return None


def intrusion(event: Event, frame: Frame, context: ContextManager) -> Alert | None:
    if event.object_type != "person":
        return None
    found = SUSPICIOUS_WORDS & set(tokenize(frame.description))
    if found:
        action = sorted(found)[0]
        return make_alert(frame, "intrusion", "HIGH",
                          f"Possible intrusion at {event.zone}: person {action}")
    return None


def repeat_vehicle(event: Event, frame: Frame, context: ContextManager) -> Alert | None:
    if event.object_type == "vehicle" and event.visit_count > 1:
        label = event.label[0].upper() + event.label[1:]
        return make_alert(frame, "repeat_vehicle", "LOW",
                          f"{label} returned to {event.zone} (visit {event.visit_count} today)")
    return None


# --- Frame rules: (frame) -> Alert or None ---

def low_battery(frame: Frame) -> Alert | None:
    battery = frame.telemetry.battery_pct
    if battery < LOW_BATTERY_PCT:
        return make_alert(frame, "low_battery", "MEDIUM",
                          f"Drone battery low ({battery:.0f}%), return to dock")
    return None


EVENT_RULES = [night_person, loitering, intrusion, repeat_vehicle]
FRAME_RULES = [low_battery]


class AlertEngine:
    """Runs every rule on each frame and suppresses repeats with a cooldown."""

    def __init__(self, event_rules=EVENT_RULES, frame_rules=FRAME_RULES, cooldown=COOLDOWN):
        self.event_rules = event_rules
        self.frame_rules = frame_rules
        self.cooldown = cooldown
        self.last_fired: dict[tuple[str, str], datetime] = {}  #
    
    def check(self, frame: Frame, events: list[Event], context: ContextManager) -> list[Alert]:
        candidates = [rule(frame) for rule in self.frame_rules]
        for event in events:
            for rule in self.event_rules:
                candidates.append(rule(event, frame, context))

        alerts = []
        for alert in candidates:
            if alert is None:
                continue
            key = (alert.rule_name, frame.zone)
            last = self.last_fired.get(key)
            if last is not None and alert.timestamp - last < self.cooldown:
                continue  # same rule fired in this zone recently: stay quiet
            self.last_fired[key] = alert.timestamp
            alerts.append(alert)
        return alerts