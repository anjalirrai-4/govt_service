"""Hybrid retriever combining Chroma PDF/web, BM25 keyword, and DB structured records via RRF."""

from __future__ import annotations

from app.db.models import Database
from app.embeddings import Embedder
from app.ingest.vector_store import VectorStore
from app.retrieval.keyword import KeywordRetriever
from app.retrieval.pdf_store import PdfStoreRetriever
from app.retrieval.structured import StructuredRetriever
from app.retrieval.types import Chunk
from app.retrieval.web_store import WebStoreRetriever


def rrf(ranked_lists: list[list[Chunk]], k: int = 60) -> list[Chunk]:
    """Reciprocal-rank fusion across result lists; preserves cosine .score."""
    fused: dict[str, float] = {}
    best: dict[str, Chunk] = {}
    for lst in ranked_lists:
        for rank, chunk in enumerate(lst):
            fused[chunk.id] = fused.get(chunk.id, 0.0) + 1.0 / (k + rank + 1)
            if chunk.id not in best or chunk.score > best[chunk.id].score:
                best[chunk.id] = chunk
    ordered_ids = sorted(fused, key=lambda cid: fused[cid], reverse=True)
    return [best[cid] for cid in ordered_ids]


class HybridRetriever:
    """Combines semantic PDF, semantic web, BM25 keyword, and structured DB retrieval."""

    def __init__(
        self,
        *,
        db: Database,
        vector_store: VectorStore,
        embedder: Embedder,
    ) -> None:
        self.structured = StructuredRetriever(db)
        self.pdf_store = PdfStoreRetriever(vector_store, embedder)
        self.web_store = WebStoreRetriever(vector_store, embedder)
        self.keyword = KeywordRetriever(vector_store, embedder)
        self.embedder = embedder

    def retrieve(self, query: str, service: str, k: int = 8) -> list[Chunk]:
        """Retrieve top-k RRF-fused chunks strictly scoped to `service`."""
        q_emb = self.embedder.embed_query(query)
        db_hits = self.structured.retrieve(service)
        pdf_hits = self.pdf_store.retrieve(query, service, k=k, query_embedding=q_emb)
        web_hits = self.web_store.retrieve(query, service, k=k, query_embedding=q_emb)
        bm25_hits = self.keyword.retrieve(query, service, k=k, query_embedding=q_emb)

        rag_fused = rrf([pdf_hits, web_hits, bm25_hits])[:k]
        # Structured-first: keep verified DB chunks alongside top RRF RAG chunks
        return rrf([db_hits, rag_fused])[: max(k, len(db_hits) + k)]
