# Drone Security Analyst Agent

Prototype of an AI agent that processes drone telemetry and video frames,
logs security events, raises rule-based alerts, indexes frames in SQLite,
and answers questions through a LangChain agent.

## Setup (Windows / PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
```

_More sections (architecture, usage, design decisions) coming as the project is built._