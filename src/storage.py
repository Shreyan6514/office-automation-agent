import json
import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path("data/office_agent.db")
AUDIT_LOG = Path("logs/audit.jsonl")


def get_conn():
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS processed_emails (
                email_id TEXT PRIMARY KEY,
                sender TEXT,
                subject TEXT,
                category TEXT,
                priority TEXT,
                summary TEXT,
                extracted_json TEXT,
                processed_at TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS approvals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email_id TEXT,
                action_type TEXT,
                payload_json TEXT,
                status TEXT DEFAULT 'PENDING',
                created_at TEXT,
                decided_at TEXT,
                decided_by TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS calendar_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                date TEXT,
                time TEXT,
                duration_minutes INTEGER,
                ics_path TEXT,
                created_at TEXT
            )
        """)


def log_audit(event: str, details: dict, status: str = "OK"):
    AUDIT_LOG.parent.mkdir(exist_ok=True)
    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "event": event,
        "status": status,
        "details": details,
    }
    with AUDIT_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def is_email_processed(email_id: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM processed_emails WHERE email_id = ?", (email_id,)
        ).fetchone()
        return row is not None


def save_processed_email(email: dict, classification: dict, extracted: dict):
    with get_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO processed_emails
            (email_id, sender, subject, category, priority, summary, extracted_json, processed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            email["id"],
            email["sender"],
            email["subject"],
            classification.get("category", "GENERAL"),
            classification.get("priority", "LOW"),
            extracted.get("summary", ""),
            json.dumps(extracted),
            datetime.now().isoformat(timespec="seconds"),
        ))


def queue_approval(email_id: str, action_type: str, payload: dict) -> int:
    with get_conn() as conn:
        cur = conn.execute("""
            INSERT INTO approvals (email_id, action_type, payload_json, status, created_at)
            VALUES (?, ?, ?, 'PENDING', ?)
        """, (
            email_id,
            action_type,
            json.dumps(payload),
            datetime.now().isoformat(timespec="seconds"),
        ))
        return cur.lastrowid


def get_pending_approvals():
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM approvals WHERE status = 'PENDING' ORDER BY id ASC"
        ).fetchall()


def update_approval(approval_id: int, status: str, decided_by: str = "admin"):
    with get_conn() as conn:
        conn.execute("""
            UPDATE approvals
            SET status = ?, decided_at = ?, decided_by = ?
            WHERE id = ?
        """, (status, datetime.now().isoformat(timespec="seconds"), decided_by, approval_id))


def get_all_processed():
    with get_conn() as conn:
        return conn.execute("SELECT * FROM processed_emails ORDER BY processed_at DESC").fetchall()


def get_calendar_events():
    with get_conn() as conn:
        return conn.execute("SELECT * FROM calendar_events ORDER BY date, time").fetchall()