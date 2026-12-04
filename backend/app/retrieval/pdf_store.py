"""Semantic vector retrieval for PDF chunks."""

from __future__ import annotations

from typing import Any

from app.embeddings import Embedder
from app.ingest.vector_store import VectorStore
from app.retrieval.types import Chunk


def hit_to_chunk(hit: dict[str, Any]) -> Chunk:
    """Convert a VectorStore hit dict into a typed Chunk."""
    meta = hit.get("metadata") or {}
    raw_page = meta.get("page")
    page = int(raw_page) if isinstance(raw_page, int) and raw_page > 0 else None
    raw_url = str(meta.get("url") or "").strip()
    source_type = str(meta.get("source_type") or "pdf")
    if source_type not in {"pdf", "web", "db"}:
        source_type = "pdf"
    return Chunk(
        id=str(hit["id"]),
        text=str(hit["text"]),
        score=float(hit["score"]),
        doc=str(meta.get("doc") or ""),
        page=page,
        url=raw_url or None,
        source_type=source_type,  # type: ignore[arg-type]
        fetched_at=str(meta.get("ingested_at") or "") or None,
        stale=bool(meta.get("stale", False)),
    )


class PdfStoreRetriever:
    """Semantic search over PDF chunks filtered by service."""

    def __init__(self, vector_store: VectorStore, embedder: Embedder) -> None:
        self.vector_store = vector_store
        self.embedder = embedder

    def retrieve(
        self,
        query: str,
        service: str,
        k: int = 8,
        *,
        query_embedding: list[float] | None = None,
    ) -> list[Chunk]:
        """Return top-k PDF chunks ranked by cosine similarity."""
        q_emb = query_embedding if query_embedding is not None else self.embedder.embed_query(query)
        hits = self.vector_store.query(
            query_embedding=q_emb,
            service=service,
            k=k,
            source_type="pdf",
        )
        return [hit_to_chunk(h) for h in hits]
