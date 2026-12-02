"""LangChain agent that answers questions about an indexed patrol.

Usage:
    python -m src.agent                                 # interactive chat
    python -m src.agent --ask "Show all truck events"   # single question
    python -m src.agent --show-tools                    # also print which tools it calls
"""
import argparse
import os
from datetime import datetime

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_groq import ChatGroq
from langgraph.checkpoint.memory import InMemorySaver

from src.indexer import Indexer

load_dotenv()  # reads GROQ_API_KEY and GROQ_MODEL from .env

DEFAULT_MODEL = "openai/gpt-oss-120b"
MAX_ROWS = 30   # cap tool output so we stay within the free tier's token limits

SYSTEM_PROMPT = """You are a security analyst for a property monitored by a docked drone.
Property zones: Main Gate, Driveway, Garage, Back Yard, Perimeter Fence.
Night hours are 22:00-05:00.

Rules:
- Answer ONLY from tool results. Never invent events, times or objects.
- Always call a tool before answering a question about what happened.
- Mention the time (HH:MM) and zone for every event you report.
- If the tools return nothing, say so plainly.
- Keep answers short and clear.
- When there are security concerns, end with "Recommendations:" and 1-3
  concrete actions (e.g. review gate footage, inspect the back yard fence,
  add lighting at the gate).
- Vehicles are matched only by colour and model, and people cannot be told
  apart. Never claim two sightings were the same person.
"""

SUMMARY_QUESTION = ("Summarise the whole patrol in ONE sentence, "
                    "mentioning the most important security events.")


def build_tools(indexer: Indexer) -> list:
    """Create the agent's tools. They are closures: each one can use `indexer`."""
    first_ts, _ = indexer.time_range()
    patrol_date = first_ts[:10] if first_ts else datetime.now().strftime("%Y-%m-%d")

    def at(hhmm: str | None) -> str | None:
        """'22:00' -> '2026-12-01 22:00'. Raises ValueError on a bad format."""
        if not hhmm:
            return None
        datetime.strptime(hhmm, "%H:%M")       # validates the format
        return f"{patrol_date} {hhmm}"

    def fmt(rows: list[dict], line) -> str:
        if not rows:
            return "No results."
        text = "\n".join(line(r) for r in rows[:MAX_ROWS])
        if len(rows) > MAX_ROWS:
            text += f"\n... and {len(rows) - MAX_ROWS} more (narrow the time range)"
        return text

    @tool
    def find_events(kind: str | None = None, object_type: str | None = None,
                    zone: str | None = None, start_time: str | None = None,
                    end_time: str | None = None) -> str:
        """Find detected objects on the patrol day. All filters are optional.
        kind: truck, car, van, motorcycle, person, dog or cat.
        object_type: person, vehicle or animal.
        zone: Main Gate, Driveway, Garage, Back Yard or Perimeter Fence.
        start_time / end_time: 'HH:MM' (24-hour)."""
        try:
            rows = indexer.get_events(object_type=object_type, kind=kind, zone=zone,
                                      start=at(start_time), end=at(end_time), limit=500)
        except ValueError:
            return "Error: times must be in HH:MM 24-hour format, e.g. 22:00."
        return fmt(rows, lambda r: f"{r['timestamp'][11:16]} | {r['zone']} | "
                                   f"{r['label']} (visit {r['visit_count']})")

    @tool
    def find_alerts(severity: str | None = None, start_time: str | None = None,
                    end_time: str | None = None) -> str:
        """Find security/safety alerts. severity: LOW, MEDIUM or HIGH.
        start_time / end_time: 'HH:MM' (24-hour). All filters are optional."""
        try:
            rows = indexer.get_alerts(severity=severity, start=at(start_time),
                                      end=at(end_time), limit=500)
        except ValueError:
            return "Error: times must be in HH:MM 24-hour format, e.g. 22:00."
        return fmt(rows, lambda r: f"{r['timestamp'][11:16]} | {r['severity']} | "
                                   f"{r['zone']} | {r['message']}")

    @tool
    def search_descriptions(text: str) -> str:
        """Free-text search in the original frame descriptions, e.g. 'fence', 'package'."""
        rows = indexer.search_frames(text, limit=500)
        return fmt(rows, lambda r: f"{r['timestamp'][11:16]} | {r['zone']} | {r['description']}")

    @tool
    def get_timeline(start_time: str | None = None, end_time: str | None = None) -> str:
        """Frame-by-frame descriptions in time order. start_time / end_time: 'HH:MM'."""
        try:
            rows = indexer.get_frames(start=at(start_time), end=at(end_time), limit=500)
        except ValueError:
            return "Error: times must be in HH:MM 24-hour format, e.g. 22:00."
        return fmt(rows, lambda r: f"{r['timestamp'][11:16]} | {r['zone']} | {r['description']}")

    @tool
    def patrol_overview() -> str:
        """Overall patrol statistics: time range, counts, alerts by severity and
        repeat vehicles. Use this first for summaries or general questions."""
        first, last = indexer.time_range()
        if first is None:
            return "No patrol data indexed."
        s = indexer.stats()
        repeats = ", ".join(f"{r['label']} ({r['visits']} visits)"
                            for r in indexer.repeat_vehicles()) or "none"
        return (f"Patrol {first[11:16]}-{last[11:16]} on {first[:10]}. "
                f"{s['frames']} frames, {s['events']} events {s['events_by_type']}, "
                f"{s['alerts']} alerts {s['alerts_by_severity']}. Repeat vehicles: {repeats}.")

    return [find_events, find_alerts, search_descriptions, get_timeline, patrol_overview]


def build_agent(indexer: Indexer):
    if not os.getenv("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is missing. Copy .env.example to .env and add your key.")
    model = ChatGroq(
        model=os.getenv("GROQ_MODEL", DEFAULT_MODEL),
        temperature=0,
        reasoning_format="hidden",   # don't mix the model's internal reasoning into the answer
        reasoning_effort="medium",   # less over-thinking = shorter, cleaner, fewer tokens
    )
    return create_agent(
        model=model,
        tools=build_tools(indexer),
        system_prompt=SYSTEM_PROMPT,
        checkpointer=InMemorySaver(),   # remembers the conversation -> follow-up questions
    )


def ask(agent, question: str, thread_id: str = "patrol-chat", show_tools: bool = False) -> str:
    """Send one question; the same thread_id keeps the conversation history."""
    result = agent.invoke({"messages": [{"role": "user", "content": question}]},
                          config={"configurable": {"thread_id": thread_id}})
    messages = result["messages"]
    if show_tools:
        last_human = max(i for i, m in enumerate(messages) if m.type == "human")
        for m in messages[last_human + 1:]:
            for call in getattr(m, "tool_calls", None) or []:
                print(f"   [tool] {call['name']}({call['args']})")
    return messages[-1].content


def main():
    p = argparse.ArgumentParser(description="Chat with the drone security agent.")
    p.add_argument("--db", default="patrol.db")
    p.add_argument("--ask", help="ask one question and exit")
    p.add_argument("--show-tools", action="store_true", help="print the tools the agent calls")
    args = p.parse_args()

    indexer = Indexer(args.db)
    agent = build_agent(indexer)

    if args.ask:
        print(ask(agent, args.ask, show_tools=args.show_tools))
        return

    print("Drone Security Agent. Type a question, 'summary', or 'exit'.")
    while True:
        question = input("\nYou: ").strip()
        if question.lower() in {"exit", "quit"}:
            break
        if not question:
            continue
        if question.lower() == "summary":
            question = SUMMARY_QUESTION
        try:
            print(f"\nAgent: {ask(agent, question, show_tools=args.show_tools)}")
        except Exception as e:   # e.g. rate limit (HTTP 429) or network problem
            print(f"\nAgent error: {e}")
    indexer.close()


if __name__ == "__main__":
    main()