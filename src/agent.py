import json
import re
import time
import ollama
from prompts import CLASSIFY_PROMPT, SUMMARIZE_EXTRACT_PROMPT
from storage import (
    init_db,
    is_email_processed,
    log_audit,
    queue_approval,
    save_processed_email,
    update_approval,
    get_conn,
)
from tools import create_calendar_event, create_document, send_email_reply

LLM_MODEL = "llama3.2:3b"
MAX_RETRIES = 2


def parse_json_safe(text: str) -> dict:
    """Extracts the first JSON object from an LLM response."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("No JSON object found in model output")
    return json.loads(match.group(0))


def call_llm_json(prompt: str, fallback: dict) -> dict:
    """Calls local Ollama with retry + backoff and safe fallback."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = ollama.chat(
                model=LLM_MODEL,
                messages=[{"role": "user", "content": prompt}],
                options={"temperature": 0},
            )
            return parse_json_safe(resp["message"]["content"])
        except Exception as e:
            log_audit("llm_error", {"attempt": attempt, "error": str(e)}, status="ERROR")
            if attempt < MAX_RETRIES:
                time.sleep(0.5 * attempt)
    return fallback


def process_email(email: dict, force: bool = False) -> dict:
    """Runs the full read-only pipeline and queues write actions for human approval."""
    init_db()
    if not force and is_email_processed(email["id"]):
        return {"skipped": True, "email_id": email["id"]}

    # 1. Classify (auto-permitted)
    cls_fallback = {"category": "GENERAL", "priority": "LOW", "reason": "Fallback after error"}
    classification = call_llm_json(
        CLASSIFY_PROMPT.format(**email),
        cls_fallback,
    )

    # 2. Summarize & Extract (auto-permitted)
    ext_fallback = {
        "summary": email["subject"],
        "action_items": [],
        "entities": {"dates": [], "amounts": [], "people": []},
        "needs_reply": False,
        "suggested_reply": "",
        "calendar_event": {"should_create": False, "title": "", "date": "", "time": "", "duration_minutes": 30},
        "needs_document": False,
        "document_title": "",
    }
    extracted = call_llm_json(
        SUMMARIZE_EXTRACT_PROMPT.format(**email),
        ext_fallback,
    )

    save_processed_email(email, classification, extracted)
    log_audit("email_processed", {
        "email_id": email["id"],
        "category": classification.get("category"),
        "priority": classification.get("priority"),
    })

    # 3. Human-in-the-Loop Gate: queue external/write actions
    queued = []
    category = classification.get("category", "GENERAL")

    # Reply draft (LLM-flagged or meeting/invoice default)
    if (extracted.get("needs_reply") and extracted.get("suggested_reply")) or category in ("MEETING_REQUEST", "INVOICE_FINANCE"):
        reply_body = extracted.get("suggested_reply") or f"Hi, thanks for your email regarding '{email['subject']}'. I have logged this and will follow up shortly."
        aid = queue_approval(email["id"], "SEND_EMAIL", {
            "to": email["sender"],
            "subject": email["subject"],
            "body": reply_body,
        })
        queued.append(aid)

    # Calendar event (LLM-flagged or MEETING_REQUEST default)
    cal = extracted.get("calendar_event", {}) or {}
    if (cal.get("should_create") and cal.get("title")) or category == "MEETING_REQUEST":
        aid = queue_approval(email["id"], "CREATE_CALENDAR_EVENT", {
            "title": cal.get("title") or email["subject"],
            "date": cal.get("date") or "2026-12-28",
            "time": cal.get("time") or "14:00",
            "duration_minutes": cal.get("duration_minutes") or 45,
        })
        queued.append(aid)

    # Document creation (LLM-flagged or INVOICE_FINANCE default)
    if extracted.get("needs_document") or category == "INVOICE_FINANCE":
        aid = queue_approval(email["id"], "CREATE_DOCUMENT", {
            "title": extracted.get("document_title") or f"Payment Summary - {email['subject']}",
            "summary": extracted.get("summary") or email["body"],
            "extracted": extracted,
            "source_email": email,
        })
        queued.append(aid)

    return {
        "skipped": False,
        "email_id": email["id"],
        "classification": classification,
        "extracted": extracted,
        "queued_approvals": queued,
    }


def execute_approval(approval_id: int, decision: str, decided_by: str = "admin") -> str:
    """Executes or rejects a queued human-approval action."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
    if not row:
        return "Approval not found."

    if decision == "REJECTED":
        update_approval(approval_id, "REJECTED", decided_by)
        log_audit("approval_rejected", {"id": approval_id, "action_type": row["action_type"]})
        return "Rejected."

    payload = json.loads(row["payload_json"])
    atype = row["action_type"]
    try:
        if atype == "SEND_EMAIL":
            send_email_reply(payload["to"], payload["subject"], payload["body"])
        elif atype == "CREATE_CALENDAR_EVENT":
            create_calendar_event(
                payload["title"], payload["date"], payload["time"], payload.get("duration_minutes", 30)
            )
        elif atype == "CREATE_DOCUMENT":
            create_document(
                payload["title"], payload["summary"], payload["extracted"], payload["source_email"]
            )
        update_approval(approval_id, "APPROVED", decided_by)
        log_audit("approval_executed", {"id": approval_id, "action_type": atype})
        return f"Executed {atype}."
    except Exception as e:
        log_audit("execution_failed", {"id": approval_id, "error": str(e)}, status="ERROR")
        return f"Failed: {e}"