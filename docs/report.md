# Drone Security Analyst Agent: Project Report

**Candidate:** Sameera Gummidipudi · **Role:** AI Engineer · **Date:** 2 December 2026

**Repository:** https://github.com/Sameera-27/drone-security-agent (private, shared with assignments@flytbase.com)

**Demo videos:** https://drive.google.com/drive/folders/185mt5KAcSuBRf7nam7E4lnNY92iyALwe?usp=drive_link)

---

## 1. Summary

I built a prototype security analyst agent for a docked drone that patrols a fixed
property. It replays drone telemetry and video frames, turns each frame into structured
events, remembers what it has seen across frames, raises rule-based alerts in real time,
indexes every frame in SQLite, and lets the owner ask questions in plain English through
a LangChain agent, which also produces one-sentence summaries, recommendations and answers
to follow-up questions.

The system has two input paths that produce the same frame format:
1. **Simulated frames**: hand-written text descriptions with simulated telemetry,
   as the brief asks.
2. **Real video**: a short 4K aerial clip, sampled with OpenCV and captioned on CPU by
   the BLIP-base vision-language model.

Key results: 74 automated tests passing (72% coverage, 100% on rules, models and
extraction); ~41,000 frames/s pipeline throughput with millisecond indexed queries at
100,000 frames; all 7 expected alerts in the emergency scenario; 9/9 correct answers in
the agent evaluation; and a frame-tiling technique that raised person detection on real
aerial video from 0/17 to 16/17 frames.

## 2. Problem and feature spec

A drone records hours of footage every day, and nobody can watch all of it. The agent's
value to property owners:
- **Automated monitoring**: every frame is analysed and logged.
- **Immediate alerts**: suspicious activity (e.g. loitering at night) is flagged at once.
- **Searchable history**: "show all truck events" or "what happened last night?"
  instead of scrubbing video.

Key requirements (full spec: `docs/feature_spec.md`):
1. Event logging with context (time, zone, repeat visits).
2. Rule-based real-time alerts with severity.
3. A queryable frame index plus an AI agent for questions, summaries and recommendations.



## 3. Architecture

![Architecture](images/architecture.png)

Each frame passes through one function, `process_frame`:
1. **Extractor**: keyword matching turns the description into events
   (`person`, `vehicle` with colour/model/kind, `animal`).
2. **Context manager**: updates memory: vehicle visit counts, how long a person has
   stayed in one zone (dwell time), the last 20 events, and counts.
3. **Alert engine**: runs every rule on the frame and suppresses repeats with a
   10-minute cooldown per (rule, zone).
4. **Indexer**: stores the frame, its events and alerts in SQLite with timestamps.

The **agent** never sees the whole database. It has five tools (find events, find alerts,
search descriptions, timeline, overview), each running a parameterised SQL query and
returning at most 30 rows of short text. The LLM decides which tools to call, and writes
the answer from their results.

**Context management** happens at three levels:

| Level | Where | Purpose |
|---|---|---|
| Across frames | `ContextManager` (bounded: 20 recent events) | Repeat vehicles, loitering, running summary |
| Whole patrol | SQLite index | Any question about any time, at any scale |
| Conversation | LangGraph checkpointer | Follow-up questions ("what time was the second one?") |

More diagrams (per-frame sequence, agent tool-calling sequence): `docs/architecture.md`.

## 4. Assumptions

- **Simulation**: the brief asks for simulated frames and telemetry. Scenarios are JSON
  files; telemetry (GPS per zone, 30 m altitude, battery draining 0.5% per frame) is
  generated deterministically so tests can check exact values.
- **Property layout**: five zones: Main Gate, Driveway, Garage, Back Yard, Perimeter Fence.
- **"Live" feed**: frames are replayed one at a time from files. There is no connection
  to a real drone.
- **Dataset**: two hand-written scenarios (a normal day with night incidents; a night
  emergency with low battery), a synthetic generator for scale tests, and one real clip:
  Pexels video 7409037 (34 s, 4K aerial footage of a crowded parking area with people
  and cars), chosen because it looks like drone footage and contains both people and vehicles.
- **Real-video telemetry**: the clip has none, so I supply the zone and start time.
- **Thresholds**: night = 22:00–05:00; loitering = 2+ minutes in one zone; low battery
  below 20%; a vehicle seen again after more than 10 minutes counts as a new visit.
- **Identity**: vehicles are matched by colour + model only. People cannot be told apart,
  so the system never claims "the same person returned".
- **Hardware**: Windows laptop, 16 GB RAM, Intel CPU with Arc integrated graphics, no
  NVIDIA GPU. Everything had to run on CPU.

## 5. Tool choices and justification

**Why BLIP and not CLIP?** CLIP *matches* an image against text labels I would have to
write in advance ("a truck", "a person") and returns similarity scores; it cannot describe
a scene by itself. BLIP *generates* a caption. The pipeline needs open-ended descriptions
(the same input as the simulated frames), so BLIP fits. I chose **BLIP-base** because it
runs on CPU at 0.87 s/frame; larger VLMs (e.g. 7B-parameter models) need a GPU.

**Frame tiling.** On the 4K aerial clip, BLIP-base described every frame as "a parking lot
full of cars", even though people are clearly visible. The reason: BLIP resizes every image
to about 384×384 px, so a person in a 4K drone frame shrinks to a few pixels. I split each
frame into a grid and captioned each tile, which made people large enough to be described:

| Setting | Seconds/frame | Frames with person | Frames with vehicle |
|---|---|---|---|
| Whole frame | 0.87 | 0/17 | 17/17 |
| 2×2 tiles | 2.76 | 13/17 | 17/17 |
| 3×3 tiles | 5.95 | 16/17 | 17/17 |

Trade-off: 2×2 tiling is about 3× slower and 3×3 about 7× slower than whole-frame captioning
(5.95 vs 0.87 s/frame). That is acceptable for offline processing but not for real time on a CPU.

**Why keyword extraction instead of an LLM per frame?** Descriptions are already text.
Keyword rules are free, instant, deterministic and unit-testable. Real BLIP captions
exposed a vocabulary gap (plurals like "cars", "men": 0/17 frames produced events), which
I fixed with plural normalisation.

**Why deterministic alert rules?** Alerts must be reliable, fast and testable. The LLM is
used where language helps (explaining, summarising, recommending), never to decide whether
an alarm fires.

**Why SQLite?** Built into Python, a single file, no server, real indexes. At 100,000
frames, indexed queries took 1.6–16 ms, and `EXPLAIN QUERY PLAN` confirmed the indexes
are used.

**Why this agent design?** LangChain's `create_agent` runs a tool-calling loop: the LLM
requests a tool, my code executes it, and the result goes back to the LLM. Design choices:
- Few, clearly documented tools, because tool docstrings act as the LLM's instructions.
- Output capped at 30 rows to stay within free-tier token limits.
- Tools return errors as text (e.g. a bad time format) so the LLM can retry rather than crash.
- System prompt rule: "answer ONLY from tool results", plus a test that guards this rule.
- Temperature 0 for consistent answers; checkpointer memory for follow-up questions.
- `reasoning_format="hidden"`: gpt-oss is a reasoning model, and without this its internal
  reasoning text leaked into the answers.

**Why Groq?** There is no GPU for a local LLM, and small local models are slow and weaker
at tool calling. Groq's free tier allows enough requests per day for an agent, which needs
2–4 LLM calls per question. Model: `openai/gpt-oss-120b`.

## 6. Results

**Simulated patrol** (`day_patrol.json`, 12 frames):
```
[Frame 3] 00:03 Main Gate: Person in dark clothes standing at the main gate
   >>> ALERT [HIGH] Person loitering at Main Gate (3 min), 00:03.
[Frame 10] 17:30 Garage: Blue Ford F150 entering the garage
   LOG: Blue Ford F150 spotted at Garage, 17:30. (seen 2 times today)
[Frame 12] 23:40 Back Yard: Person climbing over the back yard fence
   >>> ALERT [HIGH] Possible intrusion at Back Yard: person climbing, 23:40.
```

**Query by object** ("show all truck events"): `python -m src.indexer --kind truck`
returns the blue Ford F150 at 12:00 and 17:30 (visit 2).

**Agent** (real output):
```
You: summary
   [tool] patrol_overview({})
   [tool] find_alerts({'severity': 'HIGH'})
Agent: At 00:03 a person loitered for three minutes at the Main Gate (HIGH alert)
and at 23:40 a possible intrusion was detected with a person climbing in the
Back Yard (HIGH alert).
```
Agent evaluation: 9/9 questions correct (`docs/agent_eval.md`), including the
follow-up question and a hallucination check ("Was a helicopter seen?").

**Real video (VLM)**:

![Sampled frame](images/vlm_frame.jpg)

Caption (3×3 tiles): "a parking lot filled with cars and people; a parking lot full of cars;
a woman is standing in front of a car; a parking lot with many cars parked in it; a crowd of
people standing around a parking lot; a car is parked in a parking lot; a group of people
standing in a parking; a group of cars parked in a parking lot"

Each part separated by ";" is one tile's caption. With the whole frame, BLIP only produced
"a parking lot full of cars"; the tiles reveal the people.

The real clip produced 0 alerts, which is correct: it is a 34-second daytime scene with no
suspicious actions, so no rule applies.

**Emergency scenario**: all 7 expected alerts raised, including a night alert correctly
suppressed by the cooldown (`docs/testing.md`, section 6).

**Scalability**:

| Frames | Throughput | Truck query | Text search (full scan) | DB size |
|---|---|---|---|---|
| 17,280 (1 day) | 41,826 frames/s | 2.64 ms | 3.93 ms | 3.2 MB |
| 100,000 | 40,587 frames/s | 16.37 ms | 23.78 ms | 17.7 MB |

Context memory stayed at 20 events at both sizes. 5.8× more frames produced only 1.2× more
alerts, because the cooldown bounds alerts by time rather than frame rate. The real
bottleneck is the VLM (0.87 s/frame on CPU), not the pipeline.

**Testing**: 74 automated tests (unit, integration, end-to-end, random-input invariants,
emergency scenarios), 72% coverage. The LLM and BLIP are not called in tests: tools are
tested directly and a fake captioner replaces BLIP. Full details: `docs/testing.md`.

Videos: [1. Patrol and alerts] https://drive.google.com/file/d/1A6MwpNoR_qqDjLY5AGGlzxoi1kew_CQA/view?usp=drive_link · 
[2. VLM and tiling] https://drive.google.com/file/d/1MhGjmE3Sst_jec223_ols5cTpjNDM09E/view?usp=drive_link ·
[3. Agent] https://drive.google.com/file/d/1tSONfzr5wSCkubcG9gAKZBaQ1zuk3QzN/view?usp=drive_link · 
[4. Tests and scalability] https://drive.google.com/file/d/1LjpzpPD1DK0B9QPFM3mkC4xy7AH_PR4Z/view?usp=drive_link

## 7. What I would improve with more time

- **Better vision**: add an object detector (e.g. YOLO) to count small objects and track
  individuals across frames, enabling real loitering detection on video; try a stronger
  VLM on a GPU.
- **Event-triggered captioning**: only caption frames where something changes, to cut compute.
- **Video summarisation** across multiple patrols and days ("what changed this week?").
- **Search**: SQLite FTS5 full-text index and semantic search over descriptions.
- **Live input**: an RTSP stream with a queue between ingestion and analysis.
- **Agent evaluation**: a larger automated evaluation set instead of manual checks.
- **A simple web dashboard** for owners.

## 8. How AI tools assisted my work

I used **Claude** (claude.ai) as a mentor and coding assistant throughout. The full
phase-by-phase log is in `AI_USAGE.md`. Examples:

- **Architecture**: Claude analysed the brief and proposed a first design with YOLO, a
  VLM and a web UI. I judged it too complex to finish and fully understand as a fresher,
  and asked for a simpler version; the final design uses one small VLM, SQLite and one
  cloud LLM.
- **AI-generated component**: Claude drafted the alert rule set (`alerts.py`). I reviewed
  the thresholds and severities and verified them with tests.
- **Code generation**: Claude generated the initial code for each phase. I ran every
  phase, read the code, and debugged the problems that came up, such as:
  - a SQLite "objects created in a thread" crash when the agent ran tools in worker threads
    (fixed with `check_same_thread=False` plus a regression test);
  - a method missing because of a truncated paste;
  - a test accidentally saved in the source file, which the coverage report revealed.
  - the agent answered "nothing suspicious at night" because the 22:00–05:00 query
    returned no rows: a midnight-wrap bug in the time filter. The agent had reported the
    empty result faithfully, so the bug was in my tool, not the LLM. I fixed the filter,
    added a regression test, and re-ran the evaluation (9/9);
  - the model's internal reasoning and garbage tokens appeared in answers, fixed with
    `reasoning_format="hidden"`.
- **Experimentation**: I noticed that BLIP missed the people in my chosen video. Claude
  explained the cause (384 px resizing); I ran the tiling experiment and recorded the results.
- **Testing**: Claude generated most tests; I completed the plural-normalisation test by
  reading assertion errors, and filled all result tables from my own runs.
- **Learning**: I asked for each concept (venv, dataclasses, SQL indexes, tool calling,
  VLMs, coverage) to be explained before implementing it, so that I can explain the code.

At runtime the system uses two AI models: **BLIP-base** (frame captions) and a **Groq-hosted
LLM** (the agent).

## 9. Note on experience

I was new to LangChain, vision-language models and agent design before this assignment.
I learned them while building the project, one component at a time, and kept the design
simple so that I understand every part of it.

## 10. Conclusion

The prototype meets the brief: it processes simulated telemetry and frames, identifies and
logs events with context, raises real-time rule-based alerts, indexes frames for queries
by time and object, and provides a LangChain agent with recommendations, a one-sentence
summary and follow-up questions. It also includes a real-video path with a CPU-friendly
VLM, and a tiling experiment that addresses a real limitation of small VLMs on aerial footage.