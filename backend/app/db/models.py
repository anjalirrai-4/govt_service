"""Database connection, schema initialization, and structured record queries."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

_SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS departments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  contact_info TEXT,
  source_url TEXT,
  verified_on TEXT
);
CREATE TABLE IF NOT EXISTS services (
  key TEXT PRIMARY KEY,
  label TEXT NOT NULL,
  department_id INTEGER REFERENCES departments(id),
  required_slots TEXT DEFAULT '[]',
  description TEXT
);
CREATE TABLE IF NOT EXISTS service_links (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  service_key TEXT REFERENCES services(key),
  kind TEXT CHECK (kind IN ('form', 'apply', 'info')),
  title TEXT,
  url TEXT NOT NULL,
  source_url TEXT NOT NULL,
  verified_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS service_fees (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  service_key TEXT REFERENCES services(key),
  description TEXT NOT NULL,
  amount_text TEXT NOT NULL,
  source_url TEXT NOT NULL,
  source_doc TEXT,
  page INTEGER,
  verified_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS web_sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  service_key TEXT,
  url TEXT UNIQUE,
  last_fetched TEXT,
  content_hash TEXT,
  stale INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY,
  data TEXT NOT NULL,
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS message_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT,
  role TEXT,
  text TEXT,
  type TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


class ServiceInfo(BaseModel):
    """Service catalog entry."""

    key: str
    label: str
    department_name: str | None = None
    department_contact: str | None = None
    department_source_url: str | None = None
    department_verified_on: str | None = None
    required_slots: list[str] = Field(default_factory=list)
    description: str | None = None


class ServiceLinkRecord(BaseModel):
    """Verified link/form row from service_links."""

    id: int
    service_key: str
    kind: str
    title: str | None = None
    url: str
    source_url: str
    verified_on: str


class ServiceFeeRecord(BaseModel):
    """Verified fee row from service_fees."""

    id: int
    service_key: str
    description: str
    amount_text: str
    source_url: str
    source_doc: str | None = None
    page: int | None = None
    verified_on: str


class WebSourceRecord(BaseModel):
    """Tracked web source row."""

    service_key: str | None = None
    url: str
    last_fetched: datetime | None = None
    content_hash: str | None = None
    stale: bool = False


class Database:
    """Thin database wrapper supporting PostgreSQL (production) and SQLite (unit tests)."""

    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self.is_sqlite = database_url.startswith("sqlite")

    @contextmanager
    def connect(self) -> Iterator[Any]:
        """Yield a DB connection and commit on clean exit."""
        if self.is_sqlite:
            path = self.database_url.removeprefix("sqlite:///")
            if not path:
                path = ":memory:"
            sconn = sqlite3.connect(path, check_same_thread=False)
            sconn.row_factory = sqlite3.Row
            try:
                yield sconn
                sconn.commit()
            finally:
                sconn.close()
        else:
            with psycopg.connect(self.database_url, row_factory=dict_row) as pconn:
                yield pconn

    def placeholder(self) -> str:
        """Return parameter placeholder for the active backend."""
        return "?" if self.is_sqlite else "%s"

    def init_schema(self) -> None:
        """Create tables idempotently from schema.sql (or SQLite equivalent)."""
        if self.is_sqlite:
            with self.connect() as conn:
                conn.executescript(_SQLITE_SCHEMA)
        else:
            sql = SCHEMA_PATH.read_text(encoding="utf-8")
            with self.connect() as conn, conn.cursor() as cur:
                cur.execute(sql)

    def _parse_slots(self, raw: Any) -> list[str]:
        if raw is None:
            return []
        if isinstance(raw, list):
            return [str(x) for x in raw]
        if isinstance(raw, str):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [str(x) for x in parsed]
            except json.JSONDecodeError:
                pass
        return []

    def _fmt_date(self, val: Any) -> str | None:
        if val is None:
            return None
        if isinstance(val, (date, datetime)):
            return val.isoformat()
        return str(val)

    def list_services(self) -> list[ServiceInfo]:
        """Return all configured services ordered by key."""
        query = """
            SELECT s.key, s.label, s.required_slots, s.description,
                   d.name AS department_name, d.contact_info AS department_contact,
                   d.source_url AS department_source_url,
                   d.verified_on AS department_verified_on
            FROM services s
            LEFT JOIN departments d ON s.department_id = d.id
            ORDER BY s.key
        """
        with self.connect() as conn:
            rows = conn.execute(query).fetchall()
        return [
            ServiceInfo(
                key=str(r["key"]),
                label=str(r["label"]),
                department_name=r["department_name"],
                department_contact=r["department_contact"],
                department_source_url=r["department_source_url"],
                department_verified_on=self._fmt_date(r["department_verified_on"]),
                required_slots=self._parse_slots(r["required_slots"]),
                description=r["description"],
            )
            for r in rows
        ]

    def get_service(self, key: str) -> ServiceInfo | None:
        """Return a single service by key, or None."""
        ph = self.placeholder()
        query = f"""
            SELECT s.key, s.label, s.required_slots, s.description,
                   d.name AS department_name, d.contact_info AS department_contact,
                   d.source_url AS department_source_url,
                   d.verified_on AS department_verified_on
            FROM services s
            LEFT JOIN departments d ON s.department_id = d.id
            WHERE s.key = {ph}
        """
        with self.connect() as conn:
            row = conn.execute(query, (key,)).fetchone()
        if not row:
            return None
        return ServiceInfo(
            key=str(row["key"]),
            label=str(row["label"]),
            department_name=row["department_name"],
            department_contact=row["department_contact"],
            department_source_url=row["department_source_url"],
            department_verified_on=self._fmt_date(row["department_verified_on"]),
            required_slots=self._parse_slots(row["required_slots"]),
            description=row["description"],
        )

    def get_service_links(self, service_key: str) -> list[ServiceLinkRecord]:
        """Return verified links/forms for a service."""
        ph = self.placeholder()
        query = f"""
            SELECT id, service_key, kind, title, url, source_url, verified_on
            FROM service_links
            WHERE service_key = {ph}
            ORDER BY id
        """
        with self.connect() as conn:
            rows = conn.execute(query, (service_key,)).fetchall()
        return [
            ServiceLinkRecord(
                id=int(r["id"]),
                service_key=str(r["service_key"]),
                kind=str(r["kind"]),
                title=r["title"],
                url=str(r["url"]),
                source_url=str(r["source_url"]),
                verified_on=self._fmt_date(r["verified_on"]) or "",
            )
            for r in rows
        ]

    def get_service_fees(self, service_key: str) -> list[ServiceFeeRecord]:
        """Return verified fee rows for a service."""
        ph = self.placeholder()
        query = f"""
            SELECT id, service_key, description, amount_text,
                   source_url, source_doc, page, verified_on
            FROM service_fees
            WHERE service_key = {ph}
            ORDER BY id
        """
        with self.connect() as conn:
            rows = conn.execute(query, (service_key,)).fetchall()
        return [
            ServiceFeeRecord(
                id=int(r["id"]),
                service_key=str(r["service_key"]),
                description=str(r["description"]),
                amount_text=str(r["amount_text"]),
                source_url=str(r["source_url"]),
                source_doc=r["source_doc"],
                page=int(r["page"]) if r["page"] is not None else None,
                verified_on=self._fmt_date(r["verified_on"]) or "",
            )
            for r in rows
        ]

    def get_web_source(self, url: str) -> WebSourceRecord | None:
        """Fetch tracked web_sources record by URL."""
        ph = self.placeholder()
        query = (
            "SELECT service_key, url, last_fetched, content_hash, stale "
            f"FROM web_sources WHERE url = {ph}"
        )
        with self.connect() as conn:
            row = conn.execute(query, (url,)).fetchone()
        if not row:
            return None
        lf = row["last_fetched"]
        if isinstance(lf, str):
            lf_dt: datetime | None = datetime.fromisoformat(lf)
        else:
            lf_dt = lf
        return WebSourceRecord(
            service_key=row["service_key"],
            url=str(row["url"]),
            last_fetched=lf_dt,
            content_hash=row["content_hash"],
            stale=bool(row["stale"]),
        )

    def upsert_web_source(
        self,
        service_key: str,
        url: str,
        last_fetched: datetime | None,
        content_hash: str | None,
        stale: bool,
    ) -> None:
        """Insert or update web_sources status."""
        ph = self.placeholder()
        if self.is_sqlite:
            lf_val: Any = last_fetched.isoformat() if last_fetched else None
            stale_val: Any = 1 if stale else 0
        else:
            lf_val = last_fetched
            stale_val = stale
        sql = f"""
            INSERT INTO web_sources (service_key, url, last_fetched, content_hash, stale)
            VALUES ({ph}, {ph}, {ph}, {ph}, {ph})
            ON CONFLICT (url) DO UPDATE SET
              service_key = EXCLUDED.service_key,
              last_fetched = COALESCE(EXCLUDED.last_fetched, web_sources.last_fetched),
              content_hash = COALESCE(EXCLUDED.content_hash, web_sources.content_hash),
              stale = EXCLUDED.stale
        """
        with self.connect() as conn:
            conn.execute(sql, (service_key, url, lf_val, content_hash, stale_val))

    def mark_web_source_stale(self, url: str) -> None:
        """Mark an existing web source as stale without deleting its hash or timestamp."""
        ph = self.placeholder()
        stale_val = 1 if self.is_sqlite else True
        with self.connect() as conn:
            conn.execute(
                f"UPDATE web_sources SET stale = {ph} WHERE url = {ph}",
                (stale_val, url),
            )

    def list_web_sources(self) -> list[WebSourceRecord]:
        """List all web_sources rows."""
        query = (
            "SELECT service_key, url, last_fetched, content_hash, stale "
            "FROM web_sources ORDER BY id"
        )
        with self.connect() as conn:
            rows = conn.execute(query).fetchall()
        out: list[WebSourceRecord] = []
        for r in rows:
            lf = r["last_fetched"]
            lf_dt = datetime.fromisoformat(lf) if isinstance(lf, str) else lf
            out.append(
                WebSourceRecord(
                    service_key=r["service_key"],
                    url=str(r["url"]),
                    last_fetched=lf_dt,
                    content_hash=r["content_hash"],
                    stale=bool(r["stale"]),
                )
            )
        return out
