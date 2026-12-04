"""Semantic vector retrieval for approved web chunks."""

from __future__ import annotations

from app.embeddings import Embedder
from app.ingest.vector_store import VectorStore
from app.retrieval.pdf_store import hit_to_chunk
from app.retrieval.types import Chunk


class WebStoreRetriever:
    """Semantic search over web chunks filtered by service."""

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
        """Return top-k web chunks ranked by cosine similarity."""
        q_emb = query_embedding if query_embedding is not None else self.embedder.embed_query(query)
        hits = self.vector_store.query(
            query_embedding=q_emb,
            service=service,
            k=k,
            source_type="web",
        )
        return [hit_to_chunk(h) for h in hits]
