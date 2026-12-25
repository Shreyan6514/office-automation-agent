# AI Office Automation Agent

A local-first office automation agent that classifies, summarizes, and extracts structured details from incoming emails, then queues external/write actions (email replies, `.ics` calendar invites, and Markdown memos) behind a **Human-in-the-Loop (HITL)** approval gate with full audit logging.

## Key Features
- **Local LLM Engine:** Ollama (`llama3.2:3b`, `temperature=0`) with strict JSON parsing, retry/backoff, and safe fallbacks.
- **External Service Adapters:** Email adapter (`data/sample_emails.json` → `outputs/sent_emails.jsonl`) and Calendar adapter (SQLite + RFC-compliant `.ics` export).
- **Document Creation:** Generates structured Markdown memos in `outputs/`.
- **Human-in-the-Loop Governance:** Read-only tasks run automatically; write/external actions require explicit approval in the Streamlit dashboard.
- **Memory & Auditing:** SQLite persistence (`data/office_agent.db`) prevents duplicate processing; append-only `logs/audit.jsonl` records every event, approval, and error.

## Quick Start
```bash
python3 -m venv venv
source venv/bin/activate
pip install streamlit pydantic pytest requests ollama
brew services start ollama && ollama pull llama3.2:3b

# Run automated tests (3/3 passed)
pytest

# Launch the dashboard
streamlit run src/app.py