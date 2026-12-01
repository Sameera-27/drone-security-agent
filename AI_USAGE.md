# AI Tool Usage Log

| Date | Phase | Tool | What I asked | What it produced | My contribution / learning |
|------|-------|------|--------------|------------------|----------------------------|
| 2026-12-01 | 0 - Setup | Claude | Analyse the assignment PDF, propose architecture and setup steps for a Windows laptop with no NVIDIA GPU | Requirements breakdown, first architecture (YOLO + VLM + web UI), phased plan, setup commands and config files | Judged the first design too complex for a fresher-level prototype; asked for a simpler version. Final scope: no YOLO or web UI, SQLite, one small VLM, one cloud LLM |
| 2026-12-01 | 1 - Spec & models | Claude | Draft feature spec and data models (Frame, Telemetry, Event, Alert) | feature_spec.md, models.py, 6 unit tests | A test failed because `str.capitalize()` lowercased "Ford F150"; Claude explained the cause and I applied the fix. Learned dataclasses, type hints, `__post_init__` validation |
| 2026-12-01 | 2 - Simulator | Claude | Build a telemetry/frame simulator from a JSON scenario | simulator.py, day_patrol.json, 7 tests | Added my own frames to the scenario and updated the test. Learned JSON loading, datetime parsing, generators, argparse, pytest fixtures |
