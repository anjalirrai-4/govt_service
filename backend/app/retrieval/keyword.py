"""BM25 keyword retrieval over service-filtered chunks with cosine score hydration."""

from __future__ import annotations

import re
from typing import Any

from rank_bm25 import BM25Plus

from app.embeddings import Embedder
from app.ingest.vector_store import VectorStore
from app.retrieval.pdf_store import hit_to_chunk
from app.retrieval.types import Chunk

_TOKEN_RE = re.compile(r"[\w\u0C80-\u0CFF]+", re.UNICODE)


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _cosine_dot(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    return max(0.0, min(1.0, float(dot)))


class KeywordRetriever:
    """BM25Okapi keyword retriever scoped strictly to a single service."""

    def __init__(self, vector_store: VectorStore, embedder: Embedder) -> None:
        self.vector_store = vector_store
        self.embedder = embedder
        self._index_cache: dict[
            str, tuple[tuple[int, tuple[str, ...]], list[dict[str, Any]], list[list[str]], BM25Plus]
        ] = {}

    def retrieve(
        self,
        query: str,
        service: str,
        k: int = 8,
        *,
        query_embedding: list[float] | None = None,
    ) -> list[Chunk]:
        """Rank service chunks with BM25 and attach cosine similarity scores."""
        records = self.vector_store.get_all_chunks(service=service)
        if not records:
            return []

        sig = (len(records), tuple(str(r["id"]) for r in records[:5]))
        cached = self._index_cache.get(service)
        if cached is not None and cached[0] == sig:
            records, tokenized_docs, bm25 = cached[1], cached[2], cached[3]
        else:
            tokenized_docs = [_tokenize(r["text"]) for r in records]
            bm25 = BM25Plus(tokenized_docs)
            self._index_cache[service] = (sig, records, tokenized_docs, bm25)

        q_tokens = _tokenize(query)
        if not q_tokens:
            return []
        q_set = set(q_tokens)

        scores = bm25.get_scores(q_tokens)
        ranked_indices = sorted(
            (
                i
                for i, s in enumerate(scores)
                if float(s) > 0.0 and (q_set & set(tokenized_docs[i]))
            ),
            key=lambda i: float(scores[i]),
            reverse=True,
        )[:k]
        if not ranked_indices:
            return []

        selected = [records[i] for i in ranked_indices]
        q_emb = query_embedding if query_embedding is not None else self.embedder.embed_query(query)
        stored_embs = self.vector_store.get_embeddings([r["id"] for r in selected])

        chunks: list[Chunk] = []
        for rec in selected:
            emb = stored_embs.get(rec["id"])
            cos_score = _cosine_dot(q_emb, emb) if emb is not None else 0.0
            chunks.append(
                hit_to_chunk(
                    {
                        "id": rec["id"],
                        "text": rec["text"],
                        "metadata": rec["metadata"],
                        "score": cos_score,
                    }
                )
            )
        return chunks
