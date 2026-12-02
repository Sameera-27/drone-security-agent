# Testing Documentation

## 1. How to run

```
pytest -v                                        # all automated tests
pytest --cov=src --cov-report=term-missing       # with coverage
python -m src.main data/scenarios/emergency.json --delay 0
python -m src.scale_test                         # performance test
```

Result at submission: **73 passed**, coverage **72%** overall
(alerts.py, models.py, extractor.py: 100%; context.py: 96%).

## 2. Strategy

| Level | What it checks | Where |
|---|---|---|
| Unit | Single functions (models, extractor, context, rules, indexer queries, agent tools, frame sampling) | `tests/test_*.py` |
| Integration | Simulator → extractor → context → alerts → index working together | `test_alerts.py`, `test_indexer.py`, `test_emergency.py` |
| End-to-end | Full scenario files through the pipeline | `test_day_patrol_scenario_end_to_end`, `test_emergency_scenario_raises_all_serious_alerts` |
| Dynamic inputs | 5 × 2,000 random frames, checked against invariants | `test_dynamic_inputs.py` |
| Performance | Ingestion speed and query latency for a full simulated day | `src/scale_test.py` |
| Manual evaluation | LLM answer quality; VLM caption quality | `docs/agent_eval.md`, `docs/experiments.md` |

The LLM and the BLIP model are **not** called in automated tests: the agent's tools are tested directly, and a `FakeCaptioner` replaces BLIP. This keeps tests fast (about 2 seconds), free, offline and repeatable.

## 3. Test inventory (73 tests)

| File | Tests | Covers |
|---|---|---|
| `test_setup.py` | 3 | Environment: Python version, imports, SQLite |
| `test_models.py` | 6 | Data validation (battery, severity), log/alert formats |
| `test_simulator.py` | 7 | Scenario loading, telemetry, battery drain, invalid zones/times |
| `test_extractor.py` | 8 | Objects, colours, models, kinds, plurals |
| `test_context.py` | 5 | Visit counting, dwell time, zone changes, summary |
| `test_alerts.py` | 10 | Every rule, night window, cooldown, scenarios end-to-end |
| `test_indexer.py` | 9 | Storage; queries by time/object/zone/severity/text; thread safety |
| `test_agent_tools.py` | 7 | Agent tools return correct, bounded, error-safe output |
| `test_vlm_captioner.py` | 7 | Frame sampling, tiling, scenario building (fake captioner) |
| `test_dynamic_inputs.py` | 8 | Random-input invariants and edge cases |
| `test_emergency.py` | 3 | Simultaneous emergencies, battery exhaustion |

## 4. Assignment example test cases

| Example in the brief | Test |
|---|---|
| "truck logged correctly" | `test_extractor.py::test_truck_logged_correctly` |
| "alert triggered at midnight" | `test_alerts.py::test_alert_triggered_at_midnight` |
| "show all truck events" | `test_indexer.py::test_show_all_truck_events`, `test_agent_tools.py::test_find_truck_events` |

## 5. Dynamic inputs

`generate_frames()` creates seeded random days (mostly quiet, with people, cars, trucks, dogs and suspicious activity in random zones). For 5 seeds × 2,000 frames, the tests check that:
- every frame is indexed;
- every alert has a valid severity;
- `night_person` alerts occur only between 22:00 and 05:00;
- context memory stays bounded (≤ 20 recent events);
- no rule fires twice in the same zone within the 10-minute cooldown.

Edge cases: empty scenario, messy capitalisation/punctuation, unknown objects, empty descriptions.

## 6. Emergency responses

`data/scenarios/emergency.json`: night intrusion with low battery.

| Time | Frame | Expected alerts | Actual |
|---|---|---|---|
| 22:10 | Person crawling under perimeter fence | night_person (MEDIUM), intrusion (HIGH) | ✅ Both raised |
| 22:12 | Person still crouching near fence | loitering (HIGH); night alert suppressed by cooldown | ✅ Loitering (2 min) only; night alert suppressed |
| 22:15 | Person breaking a window, battery 18% | low_battery (MEDIUM), night_person (MEDIUM), intrusion (HIGH) | ✅ All three raised |
| 22:20 | Black car at main gate | low_battery (MEDIUM) | ✅ Low battery only (no rule covers vehicles at night) |

Total: 7 alerts, all as expected.

Additional emergency tests: intrusions in two zones both alert despite the cooldown; low battery and intrusion in the same frame; battery drained to 0% without crashing.

## 7. Performance (scalability)

Laptop: Windows, 16 GB RAM, Intel CPU with Arc integrated graphics, no NVIDIA GPU.

| Measure | 17,280 frames (1 day at 1 frame / 5 s) | 100,000 frames |
|---|---|---|
| Ingestion speed (full pipeline + SQLite) | 41,826 frames/s (0.41 s) | 40,587 frames/s (2.46 s) |
| Stored | 5,132 events, 957 alerts | 29,973 events, 1,120 alerts |
| "All truck events" (indexed) | 850 rows, 2.64 ms | 4,977 rows, 16.37 ms |
| Events 22:00–23:00 (indexed) | 214 rows, 0.62 ms | 1,289 rows, 3.40 ms |
| HIGH alerts (indexed) | 251 rows, 0.74 ms | 527 rows, 1.59 ms |
| Text search "climbing" (full scan) | 319 rows, 3.93 ms | 1,957 rows, 23.78 ms |
| Database size | 3.2 MB | 17.7 MB |

Observations:
- Throughput stays constant (~41k frames/s) as data grows: ingestion scales linearly.
- `EXPLAIN QUERY PLAN` shows `SEARCH events USING INDEX idx_events_kind (kind=?)`: indexed queries stay in milliseconds.
- Text search is the slowest query at both sizes because `LIKE '%…%'` cannot use an index (full scan). Future improvement: SQLite FTS5 full-text index.
- Context memory stayed bounded: 20 recent events and 12 tracked labels at both sizes.
- 5.8× more frames produced only 1.2× more alerts: the per-zone cooldown bounds alert volume by time rather than frame rate, preventing alert fatigue.
- Note: the bottleneck in real use is the VLM (0.87 s/frame on CPU), not the pipeline or database.

## 8. Agent evaluation

See `docs/agent_eval.md`: **9/9** questions answered correctly with model `openai/gpt-oss-120b`.
Hallucination check ("Was a helicopter seen?"): passed. Every answer used a tool call.
The evaluation found two problems, both fixed and re-tested: a midnight-wrap bug in
night-time queries, and reasoning text leaking into answers.
## 9. VLM evaluation

See `docs/experiments.md`. BLIP-base averaged 0.87 s/frame on CPU over 17 sampled frames of a 34-second 4K aerial clip (Pexels 7409037). Whole-frame captions described the cars but missed the people. Tiling results: 2×2 detected people in <x>/17 frames at <x> s/frame; 3×3 detected people in <x>/17 frames at <x> s/frame.

## 10. Bugs found through testing

| Bug | How it was found | Fix |
|---|---|---|
| `str.capitalize()` turned "Ford F150" into "Ford f150" | Unit test on log format | Uppercase only the first character |
| Agent crashed: SQLite connection used from another thread | Running the real agent (unit tests call tools in the main thread) | `check_same_thread=False` (sqlite3.threadsafety = 3) + regression test |
| Real captions ("cars", "men") produced no events | Running BLIP output through the pipeline (0/17 frames produced events) | Plural normalisation |
| Plural-handling branches had no test | Coverage report showed `extractor.py` lines uncovered | Added `test_plurals_are_normalised`; extractor now 100% |
| BLIP missed small people in 4K aerial video | Comparing captions with the actual clip | Frame tiling experiment: <fill in: "people detected in X/17 frames with 3×3 tiling" OR "only partly helped; remains a limitation; an object detector would help"> |
| Night query 22:00–05:00 returned nothing, so the agent wrongly said "nothing suspicious" | Agent evaluation, question 2 | Midnight-wrap handling in `_add_time_filters` (same bug class as `is_night`) + regression test |
| gpt-oss reasoning text and garbage tokens leaked into answers | Agent evaluation | `reasoning_format="hidden"`, `reasoning_effort="medium"` (or switch model) |

## 11. Not covered / limitations

- LLM answers are non-deterministic, so they are evaluated manually rather than asserted in tests.
- BLIP itself is not run in automated tests (1 GB model); its integration is tested with a fake captioner.
- No live video stream: clips are captioned offline and replayed.
- Uncovered code is mainly command-line `main()` functions, `BlipCaptioner` and `build_agent` (they need the network or large models); these were tested by running them manually.
