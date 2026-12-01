"""Turns a frame's text description into structured Event objects.

Uses simple keyword matching: descriptions are already text (simulated or
written by the VLM), so deterministic rules are fast, free and testable.
"""
import re

from src.models import Event, Frame

PERSON_WORDS = {"person", "man", "woman", "people", "intruder", "pedestrian"}
ANIMAL_WORDS = {"dog", "cat", "cow", "animal"}
# Ordered by priority: "pickup truck" should be labelled "pickup", not "truck".
VEHICLE_WORDS = ["pickup", "truck", "van", "car", "motorcycle", "bike", "vehicle"]
COLOR_WORDS = {"red", "blue", "white", "black", "grey", "gray", "silver", "green", "yellow"}
VEHICLE_MODELS = {"f150": "Ford F150"}  # known models we can name precisely


def tokenize(text: str) -> list[str]:
    """Lowercase the text and split it into words ("F150," -> "f150")."""
    return re.findall(r"[a-z0-9]+", text.lower())


def extract_events(frame: Frame) -> list[Event]:
    """Return one Event per object type found in the frame description."""
    words = tokenize(frame.description)
    word_set = set(words)
    events = []

    def make_event(object_type: str, label: str, color: str | None = None) -> Event:
        return Event(frame_id=frame.frame_id, timestamp=frame.timestamp, zone=frame.zone,
                     object_type=object_type, label=label, color=color)

    if word_set & PERSON_WORDS:            # & = set intersection: any word in common?
        events.append(make_event("person", "person"))

    vehicle = describe_vehicle(words, word_set)
    if vehicle is not None:
        label, color = vehicle
        events.append(make_event("vehicle", label, color))

    animal = next((w for w in words if w in ANIMAL_WORDS), None)
    if animal is not None:
        events.append(make_event("animal", animal))

    return events


def describe_vehicle(words: list[str], word_set: set[str]) -> tuple[str, str | None] | None:
    """Build a vehicle label like 'blue Ford F150' or 'white van', or None if no vehicle."""
    model = next((VEHICLE_MODELS[w] for w in words if w in VEHICLE_MODELS), None)
    kind = next((v for v in VEHICLE_WORDS if v in word_set), None)
    if model is None and kind is None:
        return None
    color = next((w for w in words if w in COLOR_WORDS), None)
    name = model or kind                    # prefer the precise model name if we have it
    label = f"{color} {name}" if color else name
    return label, color