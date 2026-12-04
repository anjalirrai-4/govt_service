"""Idempotent database seeding from data/sources.yaml."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from app.db.models import Database


def load_sources_config(sources_path: Path) -> dict[str, Any]:
    """Load sources.yaml safely, returning a normalized dict."""
    if not sources_path.exists():
        return {"services": {}, "allowed_domains": []}
    data = yaml.safe_load(sources_path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        return {"services": {}, "allowed_domains": []}
    return {
        "services": data.get("services") or {},
        "allowed_domains": data.get("allowed_domains") or [],
    }


def seed_from_sources(db: Database, sources_path: Path) -> int:
    """Seed departments and services from sources.yaml without inventing missing values."""
    cfg = load_sources_config(sources_path)
    services: dict[str, Any] = cfg["services"]
    count = 0
    ph = db.placeholder()

    with db.connect() as conn:
        for key, entry in services.items():
            if not isinstance(entry, dict):
                continue
            label = str(entry.get("label") or key).strip()
            dept_name = str(entry.get("department") or "").strip()
            raw_slots = entry.get("required_slots") or []
            slots = [str(s).strip() for s in raw_slots if str(s).strip()]
            description = entry.get("description")
            desc_val = str(description).strip() if description else None

            dept_id: int | None = None
            if dept_name:
                if db.is_sqlite:
                    conn.execute(
                        "INSERT OR IGNORE INTO departments (name) VALUES (?)",
                        (dept_name,),
                    )
                    row = conn.execute(
                        "SELECT id FROM departments WHERE name = ?",
                        (dept_name,),
                    ).fetchone()
                    dept_id = int(row["id"]) if row else None
                else:
                    row = conn.execute(
                        "INSERT INTO departments (name) VALUES (%s) "
                        "ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name RETURNING id",
                        (dept_name,),
                    ).fetchone()
                    dept_id = int(row["id"]) if row else None

            slots_val: Any = json.dumps(slots) if db.is_sqlite else slots
            sql = f"""
                INSERT INTO services (key, label, department_id, required_slots, description)
                VALUES ({ph}, {ph}, {ph}, {ph}, {ph})
                ON CONFLICT (key) DO UPDATE SET
                  label = EXCLUDED.label,
                  department_id = COALESCE(EXCLUDED.department_id, services.department_id),
                  required_slots = EXCLUDED.required_slots,
                  description = COALESCE(EXCLUDED.description, services.description)
            """
            conn.execute(sql, (key, label, dept_id, slots_val, desc_val))
            count += 1
    return count
