# Feature Spec: Drone Security Analyst Agent

## Problem
A docked drone patrols a fixed property every day and records video.
No one has time to watch hours of footage, so important events
(an unknown vehicle, a person at the gate at night) can be missed.

## Value to property owners
- **Automated monitoring:** every frame is analysed and logged, so nothing
  depends on a human watching a screen.
- **Immediate alerts:** suspicious activity (e.g. loitering at night)
  is flagged the moment it is seen.
- **Searchable history:** owners can ask "show all truck events today" or
  "what happened last night?" in plain English instead of scrubbing video.

## Key requirements
1. **Event logging with context:** detect objects (people, vehicles) in each
   frame and log them with time, location (zone) and history
   (e.g. "Blue truck at Garage, 12:00 - visit #2 today").
2. **Rule-based real-time alerts:** check every event against predefined
   security rules (e.g. person in any zone between 22:00 and 05:00,
   person staying in one zone for too long) and raise an alert with a severity.
3. **Queryable frame index + AI agent:** store every frame, event and alert in
   a database with timestamps, queryable by time, object or zone, and let an
   AI agent answer questions, summarise the patrol and recommend actions.

## Property zones (assumed layout)
Main Gate, Driveway, Garage, Back Yard, Perimeter Fence

## Assumptions
- Video frames are simulated as text descriptions; one short real clip is
  captioned by a small vision-language model (BLIP) to show the real path.
- Telemetry (time, position, altitude, battery, zone) is simulated.
- Video is replayed frame by frame to imitate a live feed.
- "Same vehicle" is matched by type + colour, not true vehicle re-identification.

## Out of scope
Live drone connection, flight control, face recognition, number-plate reading,
production deployment.