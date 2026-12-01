# Architecture

## 1. System overview

Two input sources produce the **same frame format**, so everything after the
simulator works identically for hand-written scenarios and real video.

```mermaid
flowchart TD
    A[Scenario JSON<br/>hand-written text frames] --> S[Simulator<br/>adds telemetry, replays frames one by one]
    V[Real video clip] --> C[VLM captioner<br/>OpenCV sampling + BLIP-base + optional tiling]
    C --> J[Generated scenario JSON]
    J --> S
    S -->|Frame| P[process_frame in main.py]
    P --> E[Event extractor<br/>keyword matching]
    P --> M[Context manager<br/>visits, dwell time, recent events]
    P --> R[Alert engine<br/>rules + per-zone cooldown]
    R -->|Alerts| O[Console output]
    P --> I[(SQLite index<br/>frames, events, alerts)]
    I --> Q[Query CLI<br/>src.indexer]
    I --> T[Agent tools]
    T <--> L[LangChain agent<br/>Groq LLM + conversation memory]
    U[User] <--> L
```

## 2. What happens to each frame

```mermaid
sequenceDiagram
    participant Sim as Simulator
    participant P as process_frame
    participant Ext as Extractor
    participant Ctx as ContextManager
    participant Rules as AlertEngine
    participant DB as SQLite
    Sim->>P: Frame (time, zone, description, telemetry)
    P->>Ext: extract_events(frame)
    Ext-->>P: events (person / vehicle / animal)
    P->>Ctx: update(event) for each event
    Ctx-->>P: visit_count and dwell time updated
    P->>Rules: check(frame, events, context)
    Rules-->>P: alerts after cooldown filter
    P->>DB: add_frame(frame, events, alerts)
```

Order matters: memory is updated **before** rules run, because rules use visit
counts and dwell time.

## 3. How the agent answers a question

```mermaid
sequenceDiagram
    actor User
    participant Agent as LangChain agent
    participant LLM as Groq LLM
    participant Tools as Agent tools
    participant DB as SQLite
    User->>Agent: Show all truck events
    Agent->>LLM: question + system prompt + tool descriptions
    LLM-->>Agent: call find_events with kind=truck
    Agent->>Tools: find_events(kind=truck)
    Tools->>DB: SELECT ... WHERE kind = ?
    DB-->>Tools: matching rows
    Tools-->>Agent: short text, max 30 rows
    Agent->>LLM: tool result
    LLM-->>Agent: answer + recommendations
    Agent-->>User: The blue Ford F150 was seen at 12:00 and 17:30
```

The LLM never touches the database directly: it **requests** a tool call, our
code runs a parameterised SQL query, and the LLM writes the answer from the result.

## 4. Where context is kept

| Stage | Component | What it remembers | Bounded? |
|---|---|---|---|
| During the patrol | `ContextManager` | Visits per vehicle, dwell time per zone, last 20 events, counts | Yes (deque of 20; one entry per label) |
| Long-term | SQLite index | Every frame, event and alert, with timestamps | Grows on disk; queried via indexes |
| During the chat | LangGraph checkpointer | Conversation history (for follow-up questions) | Per thread |

## 5. Component responsibilities

| File | Responsibility | Uses AI? |
|---|---|---|
| `models.py` | Data shapes: Telemetry, Frame, Event, Alert | No |
| `simulator.py` | Scenario → frames with simulated telemetry; replay as a stream | No |
| `vlm_captioner.py` | Video → sampled frames → BLIP captions → scenario file | **Yes (VLM)** |
| `extractor.py` | Description text → structured events | No (deterministic) |
| `context.py` | Memory across frames | No |
| `alerts.py` | Security/safety rules with cooldown (rule set drafted with AI) | No at runtime |
| `indexer.py` | SQLite storage, indexes, queries, query CLI | No |
| `agent.py` | LangChain agent: tools, system prompt, memory, summary | **Yes (LLM)** |
| `main.py` | Wires the pipeline together | No |
| `scale_test.py` | Performance test on a synthetic full day | No |