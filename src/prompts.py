CLASSIFY_PROMPT = """You are an office automation assistant.
Classify the following email into EXACTLY one category:
- MEETING_REQUEST
- INVOICE_FINANCE
- IT_NOTICE
- SPAM_PROMO
- GENERAL

Also assign priority: HIGH, MEDIUM, or LOW.

Return ONLY valid JSON:
{{"category": "...", "priority": "...", "reason": "short one-line reason"}}

Email:
From: {sender}
Subject: {subject}
Body: {body}
"""

SUMMARIZE_EXTRACT_PROMPT = """Summarize this email in 1-2 sentences and extract structured details.
Return ONLY valid JSON:
{{
  "summary": "...",
  "action_items": ["..."],
  "entities": {{
    "dates": ["YYYY-MM-DD or text"],
    "amounts": ["..."],
    "people": ["..."]
  }},
  "needs_reply": true,
  "suggested_reply": "short polite reply draft if needs_reply is true, else empty string",
  "calendar_event": {{
    "should_create": false,
    "title": "",
    "date": "YYYY-MM-DD",
    "time": "HH:MM",
    "duration_minutes": 30
  }},
  "needs_document": false,
  "document_title": ""
}}

Email:
From: {sender}
Subject: {subject}
Body: {body}
"""