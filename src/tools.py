import json
from datetime import datetime, timedelta
from pathlib import Path
from storage import get_conn, log_audit

EMAILS_FILE = Path("data/sample_emails.json")
OUTPUTS_DIR = Path("outputs")


def fetch_emails() -> list[dict]:
    """External Service 1 (Email Adapter): reads inbox messages."""
    if not EMAILS_FILE.exists():
        return []
    return json.loads(EMAILS_FILE.read_text(encoding="utf-8"))


def send_email_reply(recipient: str, subject: str, body: str) -> dict:
    """Writes an approved reply to outputs/sent_emails.jsonl (safe local outbox)."""
    OUTPUTS_DIR.mkdir(exist_ok=True)
    outbox = OUTPUTS_DIR / "sent_emails.jsonl"
    record = {
        "sent_at": datetime.now().isoformat(timespec="seconds"),
        "to": recipient,
        "subject": f"Re: {subject}",
        "body": body,
    }
    with outbox.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    log_audit("email_sent", {"to": recipient, "subject": subject})
    return record


def create_calendar_event(title: str, date_str: str, time_str: str, duration_minutes: int = 30) -> str:
    """External Service 2 (Calendar Adapter): saves event to SQLite and exports a standard .ics file."""
    OUTPUTS_DIR.mkdir(exist_ok=True)
    try:
        start_dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
    except ValueError:
        start_dt = datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(days=1)
    end_dt = start_dt + timedelta(minutes=int(duration_minutes or 30))

    safe_title = "".join(c if c.isalnum() or c in "-_" else "_" for c in title)[:40]
    ics_path = OUTPUTS_DIR / f"{start_dt:%Y%m%d_%H%M}_{safe_title}.ics"
    ics_content = (
        "BEGIN:VCALENDAR\n"
        "VERSION:2.0\n"
        "PRODID:-//Nova Tech//Office Automation Agent//EN\n"
        "BEGIN:VEVENT\n"
        f"DTSTART:{start_dt:%Y%m%dT%H%M%S}\n"
        f"DTEND:{end_dt:%Y%m%dT%H%M%S}\n"
        f"SUMMARY:{title}\n"
        "END:VEVENT\n"
        "END:VCALENDAR\n"
    )
    ics_path.write_text(ics_content, encoding="utf-8")

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO calendar_events (title, date, time, duration_minutes, ics_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (title, start_dt.strftime("%Y-%m-%d"), start_dt.strftime("%H:%M"),
             int(duration_minutes or 30), str(ics_path), datetime.now().isoformat(timespec="seconds")),
        )
    log_audit("calendar_event_created", {"title": title, "ics_path": str(ics_path)})
    return str(ics_path)


def create_document(title: str, summary: str, extracted: dict, source_email: dict) -> str:
    """Document Creation Tool: generates a structured Markdown memo in outputs/."""
    OUTPUTS_DIR.mkdir(exist_ok=True)
    safe_title = "".join(c if c.isalnum() or c in "-_" else "_" for c in title)[:40]
    doc_path = OUTPUTS_DIR / f"memo_{safe_title}.md"
    entities = extracted.get("entities", {})
    actions = extracted.get("action_items", [])
    action_lines = "\n".join(f"- {a}" for a in actions) if actions else "- None"

    content = (
        f"# {title}\n\n"
        f"**Source:** {source_email['sender']}  \n"
        f"**Subject:** {source_email['subject']}  \n"
        f"**Generated:** {datetime.now():%Y-%m-%d %H:%M}\n\n"
        f"## Summary\n{summary}\n\n"
        f"## Action Items\n{action_lines}\n\n"
        f"## Extracted Entities\n"
        f"- **Dates:** {', '.join(entities.get('dates', [])) or 'None'}\n"
        f"- **Amounts:** {', '.join(entities.get('amounts', [])) or 'None'}\n"
        f"- **People:** {', '.join(entities.get('people', [])) or 'None'}\n"
    )
    doc_path.write_text(content, encoding="utf-8")
    log_audit("document_created", {"title": title, "path": str(doc_path)})
    return str(doc_path)