import json
from pathlib import Path
import streamlit as st
from agent import execute_approval, process_email
from storage import (
    AUDIT_LOG,
    get_all_processed,
    get_calendar_events,
    get_pending_approvals,
    init_db,
)
from tools import fetch_emails

st.set_page_config(page_title="AI Office Automation Agent", layout="wide")
init_db()

st.title("AI Office Automation Agent")
st.caption("Local LLM (Ollama llama3.2:3b) • Email & Calendar Adapters • Human-in-the-Loop Approvals • Audit Log")

tab_inbox, tab_approvals, tab_calendar, tab_audit = st.tabs(
    ["Inbox & Processing", "Pending Approvals", "Calendar & Memos", "Audit Log"]
)

with tab_inbox:
    emails = fetch_emails()
    st.subheader(f"Incoming Emails ({len(emails)})")
    if st.button("Process All Unprocessed Emails", type="primary"):
        with st.spinner("Running classification, summarization, and extraction..."):
            for em in emails:
                process_email(em)
        st.success("Processing complete. Check Pending Approvals for queued write actions.")

    rows = get_all_processed()
    if rows:
        for r in rows:
            with st.expander(f"[{r['priority']}] {r['category']} — {r['subject']} (from {r['sender']})"):
                st.write("**Summary:**", r["summary"])
                st.json(json.loads(r["extracted_json"]))
    else:
        st.info("No processed emails yet. Click the button above to run the agent.")

with tab_approvals:
    pending = get_pending_approvals()
    st.subheader(f"Pending Human Approvals ({len(pending)})")
    if not pending:
        st.success("No pending actions waiting for review.")
    for item in pending:
        payload = json.loads(item["payload_json"])
        with st.container(border=True):
            st.markdown(f"**Action #{item['id']}:** `{item['action_type']}` (email `{item['email_id']}`)")
            st.json(payload)
            col1, col2 = st.columns(2)
            with col1:
                if st.button("Approve & Execute", key=f"app_{item['id']}", type="primary"):
                    msg = execute_approval(item["id"], "APPROVED")
                    st.success(msg)
                    st.rerun()
            with col2:
                if st.button("Reject", key=f"rej_{item['id']}"):
                    msg = execute_approval(item["id"], "REJECTED")
                    st.warning(msg)
                    st.rerun()

with tab_calendar:
    st.subheader("Created Calendar Events")
    events = get_calendar_events()
    if events:
        for ev in events:
            st.write(f"- **{ev['title']}** — {ev['date']} at {ev['time']} ({ev['duration_minutes']} min) → `{ev['ics_path']}`")
    else:
        st.info("No calendar events created yet.")

    st.subheader("Generated Memos & Outbox (`outputs/`)")
    out_dir = Path("outputs")
    if out_dir.exists():
        files = sorted(out_dir.iterdir())
        if files:
            for f in files:
                st.write(f"- `{f.name}` ({f.stat().st_size} bytes)")
        else:
            st.info("No output files yet.")

with tab_audit:
    st.subheader("Append-Only Audit Log (`logs/audit.jsonl`)")
    if AUDIT_LOG.exists():
        lines = AUDIT_LOG.read_text(encoding="utf-8").strip().splitlines()
        st.metric("Total Audited Events", len(lines))
        for line in reversed(lines[-50:]):
            st.code(line, language="json")
    else:
        st.info("No audit entries yet.")