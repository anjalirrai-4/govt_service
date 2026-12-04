"""Shared Chunk and Retriever types."""

from __future__ import annotations

from typing import Literal, Protocol

from pydantic import BaseModel


class Chunk(BaseModel):
    """Retrieved evidence unit from PDF, web, or structured DB."""

    id: str
    text: str
    score: float
    doc: str = ""
    page: int | None = None
    url: str | None = None
    source_type: Literal["pdf", "web", "db"] = "pdf"
    fetched_at: str | None = None
    stale: bool = False


class Retriever(Protocol):
    """Protocol implemented by HybridRetriever and test stubs."""

    def retrieve(self, query: str, service: str, k: int = 8) -> list[Chunk]:
        """Retrieve ranked chunks strictly for the specified service."""
        ...
