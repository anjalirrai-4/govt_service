"""Idempotently load synthetic demo DB records (contacts, links, fees) for demo mode.

Reads /data/db_records_mock.json (or local data/db_records_mock.json).
Never run in production without mock data.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

if "/app" not in sys.path:
    sys.path.insert(0, "/app")
try:
    _backend_dir = Path(__file__).resolve().parents[1] / "backend"
    if _backend_dir.is_dir() and str(_backend_dir) not in sys.path:
        sys.path.insert(0, str(_backend_dir))
except NameError:
    pass

from app.config import get_settings
from app.db.models import Database


def main() -> None:
    settings = get_settings()
    records_path = Path(settings.data_dir) / "db_records_mock.json"
    if not records_path.exists():
        raise FileNotFoundError(f"Missing {records_path}. Run scripts/use_mock_demo.sh first.")

    data = json.loads(records_path.read_text(encoding="utf-8"))
    db = Database(settings.database_url)
    db.init_schema()
    today = date.today().isoformat()

    with db.connect() as conn:
        for svc_key, entry in data.items():
            dept_name = entry["department"]
            contact = entry["contact"]
            ph = db.placeholder()

            conn.execute(
                f"UPDATE departments SET contact_info = {ph}, verified_on = {ph} WHERE name = {ph}",
                (contact, today, dept_name),
            )
            # Clear prior demo rows for idempotency
            conn.execute(f"DELETE FROM service_fees WHERE service_key = {ph}", (svc_key,))
            conn.execute(f"DELETE FROM service_links WHERE service_key = {ph}", (svc_key,))

            for fee in entry.get("fees") or []:
                conn.execute(
                    f"INSERT INTO service_fees "
                    f"(service_key, description, amount_text, source_url, source_doc, page, verified_on) "
                    f"VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph})",
                    (
                        svc_key,
                        fee["description"],
                        fee["amount_text"],
                        f"http://host.docker.internal:8090/{svc_key}.html",
                        fee.get("source_doc"),
                        fee.get("page"),
                        today,
                    ),
                )

            for link in entry.get("links") or []:
                conn.execute(
                    f"INSERT INTO service_links "
                    f"(service_key, kind, title, url, source_url, verified_on) "
                    f"VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph})",
                    (
                        svc_key,
                        link["kind"],
                        link["title"],
                        link["url"],
                        link["url"],
                        today,
                    ),
                )

    print("Loaded demo DB department contacts, fees, and links.")


if __name__ == "__main__":
    main()
