"""Hybrid retriever combining Chroma PDF/web, BM25 keyword, and DB structured records via RRF."""

from __future__ import annotations

import re

from app.db.models import Database
from app.embeddings import Embedder
from app.ingest.vector_store import VectorStore
from app.retrieval.keyword import KeywordRetriever
from app.retrieval.pdf_store import PdfStoreRetriever
from app.retrieval.structured import StructuredRetriever
from app.retrieval.types import Chunk
from app.retrieval.web_store import WebStoreRetriever

_TOC_DOTS_RE = re.compile(r"[.…]{8,}")


def _diversify_rag(chunks: list[Chunk], limit: int, max_per_doc: int = 2) -> list[Chunk]:
    """Ensure large multi-page PDFs do not crowd out citizen summary PDFs or web pages."""
    clean = [c for c in chunks if not _TOC_DOTS_RE.search(c.text)] or chunks
    # Keep citizen summary PDFs near the top so overview sections (Eligibility/Docs/Offline) appear
    summary_first = [c for c in clean if "_summary.pdf" in (c.doc or "").lower()]
    others = [c for c in clean if "_summary.pdf" not in (c.doc or "").lower()]
    ordered = summary_first + others
    selected: list[Chunk] = []
    overflow: list[Chunk] = []
    doc_counts: dict[str, int] = {}
    for ch in ordered:
        doc_key = (ch.doc or ch.id).lower()
        cnt = doc_counts.get(doc_key, 0)
        if cnt < max_per_doc:
            selected.append(ch)
            doc_counts[doc_key] = cnt + 1
        else:
            overflow.append(ch)
    if len(selected) < limit:
        selected.extend(overflow[: limit - len(selected)])
    return selected[:limit]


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
        pool_k = max(k * 2, 16)
        db_hits = self.structured.retrieve(service)
        pdf_hits = self.pdf_store.retrieve(query, service, k=pool_k, query_embedding=q_emb)
        web_hits = self.web_store.retrieve(query, service, k=max(k, 8), query_embedding=q_emb)
        bm25_hits = self.keyword.retrieve(query, service, k=pool_k, query_embedding=q_emb)

        rag_fused = _diversify_rag(rrf([pdf_hits, web_hits, bm25_hits]), limit=min(k, 6))
        # Keep all verified structured DB chunks alongside diverse RAG chunks
        seen_ids = {c.id for c in db_hits}
        merged = list(db_hits) + [c for c in rag_fused if c.id not in seen_ids]
        return merged[: max(k, len(db_hits) + 5)]
