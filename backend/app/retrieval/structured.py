"""Structured PostgreSQL/SQLite retrieval converted into verifiable db Chunks."""

from __future__ import annotations

from app.db.models import Database
from app.retrieval.types import Chunk


class StructuredRetriever:
    """Fetches verified department, fee, and official link records for a service."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def retrieve(self, service: str) -> list[Chunk]:
        """Return verified structured records as Chunk(source_type='db')."""
        svc = self.db.get_service(service)
        if svc is None:
            return []

        chunks: list[Chunk] = []

        if svc.department_name:
            parts = [f"Concerned department for {svc.label}: {svc.department_name}."]
            if svc.department_contact:
                parts.append(f"Contact: {svc.department_contact}.")
            chunks.append(
                Chunk(
                    id=f"db:dept:{svc.key}",
                    text=" ".join(parts),
                    score=1.0,
                    doc=f"{svc.label} — Department record",
                    url=svc.department_source_url,
                    source_type="db",
                    fetched_at=svc.department_verified_on,
                    stale=False,
                )
            )

        for fee in self.db.get_service_fees(service):
            chunks.append(
                Chunk(
                    id=f"db:fee:{fee.id}",
                    text=f"Verified fee for {fee.description}: {fee.amount_text}.",
                    score=1.0,
                    doc=fee.source_doc or f"{svc.label} — Verified fee schedule",
                    page=fee.page,
                    url=fee.source_url,
                    source_type="db",
                    fetched_at=fee.verified_on,
                    stale=False,
                )
            )

        for link in self.db.get_service_links(service):
            title = link.title or link.kind
            chunks.append(
                Chunk(
                    id=f"db:link:{link.id}",
                    text=f"Official {link.kind} ({title}): {link.url}",
                    score=1.0,
                    doc=title,
                    url=link.url or link.source_url,
                    source_type="db",
                    fetched_at=link.verified_on,
                    stale=False,
                )
            )

        return chunks
