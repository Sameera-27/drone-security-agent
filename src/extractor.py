"""Turns a frame's text description into structured Event objects.

Uses simple keyword matching: descriptions are already text (simulated or
written by the VLM), so deterministic rules are fast, free and testable.
"""
import re

from src.models import Event, Frame

PERSON_WORDS = {"person", "man", "woman","child", "people", "intruder", "pedestrian"}
ANIMAL_WORDS = {"dog", "cat", "cow", "animal"}
# Vehicle word -> query category. Dict order = priority ("pickup truck" -> "pickup").
VEHICLE_KINDS = {
    "pickup": "truck", "truck": "truck", "van": "van", "car": "car",
    "motorcycle": "motorcycle", "bike": "motorcycle", "vehicle": "vehicle",
}
COLOR_WORDS = {"red", "blue", "white", "black", "grey", "gray", "silver", "green", "yellow"}
# Known models: token -> (display name, category)
VEHICLE_MODELS = {"f150": ("Ford F150", "truck")}

# Irregular plurals BLIP commonly uses.
IRREGULAR_PLURALS = {"men": "man", "women": "woman", "children": "child"}
KNOWN_WORDS = PERSON_WORDS | ANIMAL_WORDS | set(VEHICLE_KINDS)


def normalize(word: str) -> str:
    """Turn simple plurals into singular: 'cars' -> 'car', 'men' -> 'man'."""
    if word in IRREGULAR_PLURALS:
        return IRREGULAR_PLURALS[word]
    if word.endswith("s") and word[:-1] in KNOWN_WORDS:
        return word[:-1]
    return word

def tokenize(text: str) -> list[str]:
    """Lowercase the text and split it into words ("F150," -> "f150")."""
    return re.findall(r"[a-z0-9]+", text.lower())


def extract_events(frame: Frame) -> list[Event]:
    """Return one Event per object type found in the frame description."""
    words = [normalize(w) for w in tokenize(frame.description)]
    word_set = set(words)
    events = []

    def make_event(object_type: str, label: str, kind: str, color: str | None = None) -> Event:
        return Event(frame_id=frame.frame_id, timestamp=frame.timestamp, zone=frame.zone,
                     object_type=object_type, label=label, color=color, kind=kind)

    if word_set & PERSON_WORDS:
        events.append(make_event("person", "person", "person"))

    vehicle = describe_vehicle(words, word_set)
    if vehicle is not None:
        label, kind, color = vehicle
        events.append(make_event("vehicle", label, kind, color))

    animal = next((w for w in words if w in ANIMAL_WORDS), None)
    if animal is not None:
        events.append(make_event("animal", animal, animal))

    return events


def describe_vehicle(words: list[str], word_set: set[str]) -> tuple[str, str, str | None] | None:
    """Return (label, kind, color) e.g. ('blue Ford F150', 'truck', 'blue'), or None."""
    model = next((VEHICLE_MODELS[w] for w in words if w in VEHICLE_MODELS), None)
    word = next((v for v in VEHICLE_KINDS if v in word_set), None)
    if model is None and word is None:
        return None
    color = next((w for w in words if w in COLOR_WORDS), None)
    if model is not None:
        name, kind = model
    else:
        name, kind = word, VEHICLE_KINDS[word]
    label = f"{color} {name}" if color else name
    return label, kind, color

