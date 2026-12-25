import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from agent import parse_json_safe
from tools import create_calendar_event, create_document


def test_parse_json_safe_extracts_embedded_json():
    raw = 'Here is the result:\n{"category": "IT_NOTICE", "priority": "LOW"}\nDone.'
    data = parse_json_safe(raw)
    assert data["category"] == "IT_NOTICE"
    assert data["priority"] == "LOW"


def test_create_calendar_event_writes_ics(tmp_path, monkeypatch):
    import tools
    import storage
    monkeypatch.setattr(tools, "OUTPUTS_DIR", tmp_path)
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(storage, "AUDIT_LOG", tmp_path / "audit.jsonl")
    storage.init_db()
    ics_path = create_calendar_event("Budget Review", "2026-12-28", "14:00", 45)
    assert Path(ics_path).exists()
    assert "SUMMARY:Budget Review" in Path(ics_path).read_text(encoding="utf-8")


def test_create_document_writes_markdown(tmp_path, monkeypatch):
    import tools
    import storage
    monkeypatch.setattr(tools, "OUTPUTS_DIR", tmp_path)
    monkeypatch.setattr(storage, "AUDIT_LOG", tmp_path / "audit.jsonl")
    path = create_document(
        "Invoice Memo",
        "CloudVendor invoice for 1,850 EUR due Jan 10.",
        {"action_items": ["Confirm receipt"], "entities": {"dates": ["2027-01-10"], "amounts": ["1,850.00 EUR"], "people": []}},
        {"sender": "invoice-noreply@cloudvendor.com", "subject": "Invoice #INV-2026-8841"},
    )
    assert Path(path).exists()
    assert "1,850.00 EUR" in Path(path).read_text(encoding="utf-8")