"""Persistent ChromaDB vector store wrapper with cosine similarity."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

import chromadb
from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection
from chromadb.api.shared_system_client import SharedSystemClient
from chromadb.errors import ChromaError

from app.embeddings import Embedder
from app.ingest.chunking import PreparedChunk

COLLECTION_NAME = "mcc_chunks"
_T = TypeVar("_T")


class VectorStore:
    """Persistent ChromaDB store configured for cosine similarity."""

    def __init__(self, chroma_dir: str, collection_name: str = COLLECTION_NAME) -> None:
        self.chroma_dir = Path(chroma_dir)
        self.collection_name = collection_name
        self._client: ClientAPI | None = None
        self._col: Collection | None = None

    def _reset_client(self) -> None:
        """Drop cached Chroma client/system state so external CLI writes are visible."""
        self._client = None
        self._col = None
        SharedSystemClient.clear_system_cache()

    def _with_retry(self, op: Callable[[], _T]) -> _T:
        """Retry once after refreshing Chroma client if an out-of-process write updated HNSW."""
        try:
            return op()
        except ChromaError:
            self._reset_client()
            return op()

    @property
    def collection(self) -> Collection:
        """Lazily initialize Chroma PersistentClient and cosine collection."""
        if self._col is None:
            self.chroma_dir.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(self.chroma_dir))
            self._col = self._client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._col

    def count(self) -> int:
        """Return total number of stored chunks."""
        return self._with_retry(lambda: int(self.collection.count()))

    def has_content_hash(
        self,
        *,
        service: str,
        doc: str,
        source_type: str,
        content_hash: str,
    ) -> bool:
        """Check if chunks with the exact doc + content_hash already exist."""
        res = self.collection.get(
            where={
                "$and": [
                    {"service": service},
                    {"doc": doc},
                    {"source_type": source_type},
                    {"content_hash": content_hash},
                ]
            },
            include=[],
            limit=1,
        )
        return bool(res and res.get("ids"))

    def delete_document_chunks(self, *, service: str, doc: str, source_type: str) -> None:
        """Remove prior chunks for a document when its content changes."""
        res = self.collection.get(
            where={
                "$and": [
                    {"service": service},
                    {"doc": doc},
                    {"source_type": source_type},
                ]
            },
            include=[],
        )
        ids = res.get("ids") or []
        if ids:
            self.collection.delete(ids=ids)

    def upsert_chunks(self, chunks: list[PreparedChunk], embedder: Embedder) -> int:
        """Embed and upsert prepared chunks idempotently."""
        if not chunks:
            return 0
        embeddings = embedder.embed_passages([c.text for c in chunks])
        self.collection.upsert(
            ids=[c.id for c in chunks],
            documents=[c.text for c in chunks],
            metadatas=[c.metadata.to_chroma_dict() for c in chunks],  # type: ignore[arg-type]
            embeddings=embeddings,  # type: ignore[arg-type]
        )
        return len(chunks)

    def mark_url_stale(self, url: str, stale: bool = True) -> int:
        """Update stale flag on all stored chunks matching a URL without deleting them."""
        res = self.collection.get(
            where={"url": url},
            include=["metadatas"],
        )
        ids = res.get("ids") or []
        metas = res.get("metadatas") or []
        if not ids:
            return 0
        updated_metas: list[dict[str, Any]] = []
        for meta in metas:
            m = dict(meta or {})
            m["stale"] = stale
            updated_metas.append(m)
        self.collection.update(ids=ids, metadatas=updated_metas)  # type: ignore[arg-type]
        return len(ids)

    def get_all_chunks(self, service: str | None = None) -> list[dict[str, Any]]:
        """Fetch stored chunks (text + metadata) optionally filtered by service."""
        where: dict[str, Any] | None = {"service": service} if service else None
        res = self._with_retry(
            lambda: self.collection.get(where=where, include=["documents", "metadatas"])
        )
        ids = res.get("ids") or []
        docs = res.get("documents") or []
        metas = res.get("metadatas") or []
        out: list[dict[str, Any]] = []
        for cid, doc_text, meta in zip(ids, docs, metas, strict=False):
            out.append({"id": cid, "text": doc_text or "", "metadata": dict(meta or {})})
        return out

    def get_embeddings(self, ids: list[str]) -> dict[str, list[float]]:
        """Return stored embeddings keyed by chunk id."""
        if not ids:
            return {}
        res = self._with_retry(lambda: self.collection.get(ids=ids, include=["embeddings"]))
        found_ids = res.get("ids") or []
        embs = res.get("embeddings")
        if embs is None:
            return {}
        return {
            str(cid): [float(v) for v in vec]
            for cid, vec in zip(found_ids, embs, strict=False)
        }

    def query(
        self,
        *,
        query_embedding: list[float],
        service: str,
        k: int = 8,
        source_type: str | None = None,
    ) -> list[dict[str, Any]]:
        """Query ChromaDB filtered strictly by service, returning cosine similarity scores."""
        if self.count() == 0:
            return []
        where: dict[str, Any] = (
            {"$and": [{"service": service}, {"source_type": source_type}]}
            if source_type
            else {"service": service}
        )
        res = self._with_retry(
            lambda: self.collection.query(
                query_embeddings=[query_embedding],  # type: ignore[arg-type]
                n_results=k,
                where=where,
                include=["documents", "metadatas", "distances"],
            )
        )
        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        hits: list[dict[str, Any]] = []
        for cid, text, meta, dist in zip(ids, docs, metas, dists, strict=False):
            score = max(0.0, min(1.0, 1.0 - float(dist)))
            hits.append(
                {
                    "id": cid,
                    "text": text or "",
                    "metadata": dict(meta or {}),
                    "score": score,
                }
            )
        return hits
