# Drone Security Analyst Agent

A prototype AI agent for a docked drone that monitors a fixed property. It processes
(simulated) drone telemetry and video frames, logs objects and events with context,
raises real-time rule-based security alerts, indexes every frame in a database, and
answers questions through a LangChain agent, including summaries, recommendations
and follow-up questions.

Built for the FlytBase AI Engineer assignment.

## What it does

Pipeline output (simulated day patrol):

```
[Frame 3] 00:03 Main Gate: Person in dark clothes standing at the main gate
   LOG: Person spotted at Main Gate, 00:03.
   >>> ALERT [HIGH] Person loitering at Main Gate (3 min), 00:03.

[Frame 10] 17:30 Garage: Blue Ford F150 entering the garage
   LOG: Blue Ford F150 spotted at Garage, 17:30. (seen 2 times today)
   >>> ALERT [LOW] Blue Ford F150 returned to Garage (visit 2 today), 17:30.
```

Agent output (real run):

```
You: summary
   [tool] patrol_overview({})
   [tool] find_alerts({'severity': 'HIGH'})
Agent: At 00:03 a person loitered for three minutes at the Main Gate (HIGH alert) and at 23:40 a possible intrusion was detected with a person climbing in the Back Yard (HIGH alert).
```

| Assignment requirement | Where |
|---|---|
| Simulated telemetry + text video frames | `src/simulator.py`, `data/scenarios/*.json` |
| Real video analysis with a VLM | `src/vlm_captioner.py` (BLIP-base, CPU) |
| Identify and log objects with context | `src/extractor.py`, `src/context.py` |
| Real-time rule-based alerts | `src/alerts.py` |
| AI-generated component | Alert rule set in `src/alerts.py` (drafted with Claude, reviewed by me) |
| Frame-by-frame indexing, queryable by time/object | `src/indexer.py` (SQLite + indexes) |
| LangChain agent with recommendations | `src/agent.py` |
| Bonus: one-sentence summary | `summary` command in the agent |
| Bonus: follow-up questions | Conversation memory (LangGraph checkpointer) |
| Tests | `tests/` (73 tests), `docs/testing.md` |
| Design artifacts | `docs/architecture.md`, `docs/feature_spec.md` |

## Demo videos

| Video | Shows | Link |
|---|---|---|
| 1 | Simulated patrol, alerts, indexing queries | https://drive.google.com/file/d/1A6MwpNoR_qqDjLY5AGGlzxoi1kew_CQA/view?usp=drive_link |
| 2 | Real video → BLIP captions → tiling → pipeline | https://drive.google.com/file/d/1MhGjmE3Sst_jec223_ols5cTpjNDM09E/view?usp=drive_link |
| 3 | Agent Q&A, follow-up, summary, recommendations | https://drive.google.com/file/d/1tSONfzr5wSCkubcG9gAKZBaQ1zuk3QzN/view?usp=drive_link |
| 4 | Tests, emergency scenario, scalability test | https://drive.google.com/file/d/1LjpzpPD1DK0B9QPFM3mkC4xy7AH_PR4Z/view?usp=drive_link |

## Setup (Windows, PowerShell)

Requirements: Python 3.11 or 3.12, git, a free Groq API key (console.groq.com).
No GPU needed: everything runs on CPU.

```powershell
git clone https://github.com/Sameera-27/drone-security-agent.git
cd drone-security-agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env        # then open .env and paste your Groq API key
pytest                              # should print: 73 passed
```

Exact package versions I tested with are in `requirements-lock.txt`.

On macOS/Linux, activate with `source .venv/bin/activate` and copy with `cp .env.example .env`.

If PowerShell blocks activation: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Usage

**1. Run a patrol** (simulated frames → events → alerts → SQLite index):
```powershell
python -m src.main data/scenarios/day_patrol.json --delay 0.3
python -m src.main data/scenarios/emergency.json --delay 0.5
```

**2. Query the index directly:**
```powershell
python -m src.indexer --kind truck
python -m src.indexer --start "2026-12-01 22:00" --end "2026-12-01 23:59"
python -m src.indexer --alerts --severity HIGH
python -m src.indexer --search fence
```

**3. Chat with the agent:**
```powershell
python -m src.agent --show-tools
```
Try: `Show all truck events`, `Was there anything suspicious at night?`,
`What time did the second one happen?`, `summary`, `exit`.

Note: each `src.main` run replaces `patrol.db`, so the agent always answers about
the most recent scenario you ran.

**4. Real video with the VLM** (first run downloads BLIP-base, about 1 GB):
```powershell
python -m src.vlm_captioner data/videos/clip.mp4 --zone "Main Gate" --start 12:00 --tiles 3 --save-frames
python -m src.main data/scenarios/vlm_clip.json --delay 0.3
```
The video file is not included in the repo (size and licence). I used
[Pexels video 7409037](https://www.pexels.com/video/aerial-footage-of-a-parking-area-7409037/)
(34 s, 4K aerial footage of a crowded parking area with people and cars). Any short clip works.

**5. Scalability test:**
```powershell
python -m src.scale_test                  # 17,280 frames = one day at 1 frame / 5 s
python -m src.scale_test --frames 100000
```

## How it works

Full diagrams: [`docs/architecture.md`](docs/architecture.md).

```
Scenario JSON ─┐
               ├─> Simulator ─> Extractor ─> Context ─> Alert rules ─> SQLite ─> LangChain agent
Video ─> BLIP ─┘
```

Both inputs produce the **same frame format**, so the rest of the pipeline does not
care whether a description was hand-written or produced by the VLM.

## Design decisions

| Decision | Why |
|---|---|
| Alerts are **deterministic rules**, not LLM decisions | Alerts must be reliable, instant and testable. The LLM explains and recommends; it never decides whether an alarm fires. |
| **Keyword extraction** instead of sending every frame to an LLM | Descriptions are already text; rules are free, fast, predictable and unit-testable. |
| **BLIP-base** for captions (not CLIP) | We need *descriptions*. CLIP only scores an image against labels you already wrote; BLIP generates a caption. Base size runs on CPU (0.87 s/frame). |
| **Frame tiling** for aerial video | BLIP resizes frames to ~384 px, so people in 4K drone footage shrink to a few pixels. Captioning tiles makes small objects larger. |
| **SQLite** with indexes | Built into Python, single file, no server. Indexes on time/kind/severity keep queries in milliseconds at 100k frames. |
| **Agent uses tools**, not the whole database in its prompt | A full day is too large for an LLM prompt. Tools fetch only what is needed, with output capped at 30 rows. |
| **Groq** cloud LLM (`openai/gpt-oss-120b`) | The laptop has no NVIDIA GPU; local LLMs were too slow for tool calling. Groq's free tier has enough requests per day for an agent. |
| Bounded **context memory** (deque of 20) | Memory stays constant no matter how long the video is. |
| **Per-zone cooldown** on alerts | Prevents alert floods; a second zone is never silenced by the first. |
| Visit counts only for **vehicles** | Vehicles have colour/model; people in our data cannot be told apart, so we don't claim "the same person returned". |

## Results

| What | Result |
|---|---|
| Automated tests | 73 passed, 72% coverage (rules, models, extractor: 100%) |
| Emergency scenario | All 7 expected alerts raised, cooldown behaved correctly |
| Pipeline throughput | ~41,000 frames/s (17,280 and 100,000 frames) |
| Indexed query, 100k frames | 1.6–16 ms |
| BLIP-base on CPU | 0.87 s/frame |
| Tiling experiment (real 4K video) | People detected in 0/17 frames (whole frame) → 13/17 (2×2 tiles) → 16/17 (3×3 tiles) |
| Real video alerts | 0 alerts: correct for a 34-second daytime scene with no suspicious activity |
| Agent evaluation | 9/9 correct (docs/agent_eval.md) |

Details: [`docs/testing.md`](docs/testing.md), [`docs/experiments.md`](docs/experiments.md),
[`docs/agent_eval.md`](docs/agent_eval.md).

## Limitations (honest scope)

- No live drone connection: frames are replayed from files to simulate a live feed.
- Telemetry is simulated; for real video, the zone and start time are supplied by the user.
- BLIP-base gives short, generic captions; it cannot read number plates or recognise car models.
- Detections are counted per frame, not per individual: "16 person detections" means a person was mentioned in 16 frames.
- "Same vehicle" is matched by colour + model only (no true re-identification).
- Keyword extraction misses words outside its vocabulary.
- Text search uses `LIKE` (full scan); an FTS5 full-text index would be faster.

## AI tools used and their impact

| Tool | How I used it | Impact |
|---|---|---|
| Claude (Anthropic) | Mentor and code assistant: analysed the brief, proposed an architecture that I then asked to simplify, generated the initial code for each phase, explained each concept, and helped me debug errors | As a beginner in AI engineering, it let me build a complete, tested pipeline in two days while learning how each part works (dataclasses, SQL indexes, tool calling, VLMs) instead of just copying code |
| Groq LLM (`openai/gpt-oss-120b`) | Runtime LLM inside the agent | Natural-language Q&A, summaries, recommendations |
| BLIP-base (Hugging Face) | Runtime VLM for frame captions | Real video → text descriptions on CPU |

What I did myself:
- **Scoped the project:** rejected the first, more complex design (YOLO, web UI) and asked for a fresher-level architecture that I could fully understand and explain.
- **Chose the dataset and questioned the results:** picked the Pexels clip, noticed that BLIP described only the cars although the video contains people, and ran the 1×1 / 2×2 / 3×3 tiling experiment that raised person detection from 0/17 to 16/17 frames.
- **Ran and debugged every phase:** traced errors such as a SQLite "same thread" crash in the agent, a missing method caused by a truncated paste, a test saved in the wrong file, and a video with a malformed file name.
- **Wrote and fixed tests:** completed the plural-normalisation test by reading the assertion errors, after the coverage report showed that code was untested.
- **Collected all results:** ran the emergency scenario, the scalability tests (17,280 and 100,000 frames) and the agent evaluation, and documented them.

Phase-by-phase log: [`AI_USAGE.md`](AI_USAGE.md).

Note: I was new to LangChain and vision-language models before this assignment; I learned them while building this project.

## Project structure

```
src/
  models.py          data models
  simulator.py       scenario → frames + telemetry
  vlm_captioner.py   video → BLIP captions (optional tiling) → scenario
  extractor.py       description → events
  context.py         memory across frames
  alerts.py          rules + cooldown
  indexer.py         SQLite index + query CLI
  agent.py           LangChain agent
  main.py            pipeline runner
  scale_test.py      performance test
data/scenarios/      day_patrol, emergency, VLM-generated scenarios
tests/               73 pytest tests
docs/                architecture, feature spec, testing, experiments, agent evaluation
```

## Future improvements

- Add an object detector (e.g. YOLO) alongside the VLM to count small objects reliably.
- Event-triggered captioning: run the VLM only when something changes, to save compute.
- Full-text search index (SQLite FTS5) and semantic search over descriptions.
- Video summarisation across multiple patrols; a simple web dashboard.
- Live stream input (RTSP) with a message queue between ingestion and analysis.