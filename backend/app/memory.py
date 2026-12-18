"""Conversation memory, PII redaction, PostgreSQL/SQLite persistence, and summarization."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from app.db.models import Database
from app.llm import LLMClient

PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"), "[ID]"),
    (re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)"), "[PHONE]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[EMAIL]"),
]


def redact(text: str) -> str:
    """Redact Aadhaar-like IDs, Indian mobile numbers, and emails before persistence (Rule R8)."""
    out = text
    for pattern, replacement in PII_PATTERNS:
        out = pattern.sub(replacement, out)
    return out


class Session(BaseModel):
    """Per-session conversational state (Rule R6: never a source of government facts)."""

    id: str
    turns: list[dict[str, str]] = Field(default_factory=list)
    summary: str = ""
    active_service: str | None = None
    slots: dict[str, str] = Field(default_factory=dict)
    clarify_count: int = 0
    pending: dict[str, Any] | None = None
    pending_assist_offer: str | None = None
    assist_state: dict[str, Any] | None = None


class SessionStore:
    """Persistent session store backed by PostgreSQL (JSONB) or SQLite."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def load(self, session_id: str) -> Session:
        """Load session from DB or return a fresh Session."""
        ph = self.db.placeholder()
        with self.db.connect() as conn:
            row = conn.execute(
                f"SELECT data FROM sessions WHERE id = {ph}",
                (session_id,),
            ).fetchone()
        if not row:
            return Session(id=session_id)
        raw = row["data"]
        if isinstance(raw, dict):
            return Session.model_validate(raw)
        return Session.model_validate_json(str(raw))

    def save(self, session: Session) -> None:
        """Persist session JSON cleanly."""
        ph = self.db.placeholder()
        payload = session.model_dump_json()
        with self.db.connect() as conn:
            if self.db.is_sqlite:
                conn.execute(
                    f"""
                    INSERT INTO sessions (id, data, updated_at)
                    VALUES ({ph}, {ph}, CURRENT_TIMESTAMP)
                    ON CONFLICT (id) DO UPDATE SET
                      data = EXCLUDED.data,
                      updated_at = CURRENT_TIMESTAMP
                    """,
                    (session.id, payload),
                )
            else:
                conn.execute(
                    f"""
                    INSERT INTO sessions (id, data, updated_at)
                    VALUES ({ph}, {ph}::jsonb, now())
                    ON CONFLICT (id) DO UPDATE SET
                      data = EXCLUDED.data,
                      updated_at = now()
                    """,
                    (session.id, payload),
                )

    def delete(self, session_id: str) -> bool:
        """Delete session state and redacted message_log entries."""
        ph = self.db.placeholder()
        with self.db.connect() as conn:
            cur = conn.execute(f"DELETE FROM sessions WHERE id = {ph}", (session_id,))
            conn.execute(f"DELETE FROM message_log WHERE session_id = {ph}", (session_id,))
            deleted = (cur.rowcount or 0) > 0
        return deleted

    def log_message(self, session_id: str, role: str, text: str, msg_type: str) -> None:
        """Append redacted message to message_log for audit/evaluation."""
        ph = self.db.placeholder()
        clean_text = redact(text)
        with self.db.connect() as conn:
            conn.execute(
                f"INSERT INTO message_log (session_id, role, text, type) "
                f"VALUES ({ph}, {ph}, {ph}, {ph})",
                (session_id, role, clean_text, msg_type),
            )


def maybe_summarise(
    session: Session,
    llm: LLMClient,
    *,
    window: int,
    summarise_after: int,
) -> None:
    """Fold turns older than WINDOW into a <=80-word citizen-intent summary."""
    if len(session.turns) <= summarise_after:
        return
    old = session.turns[:-window]
    session.turns = session.turns[-window:]
    prompt = (
        f"Previous summary:\n{session.summary or '(none)'}\n\n"
        f"Older turns:\n{json.dumps(old, ensure_ascii=False)}"
    )
    system = (
        "Summarise in <=80 words what the CITIZEN wants and has already told us "
        "(service, situation, details). Do NOT include any government facts, fees, "
        "rules or procedures."
    )
    summary = llm.llm_text(prompt, system)
    words = summary.split()
    session.summary = " ".join(words[:80])
