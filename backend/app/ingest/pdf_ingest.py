"""PDF ingestion pipeline using PyMuPDF."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pymupdf

from app.embeddings import Embedder
from app.ingest.chunking import (
    PreparedChunk,
    build_chunks,
    clean_text,
    compute_content_hash,
    strip_repeated_headers_footers,
)
from app.ingest.vector_store import VectorStore

logger = logging.getLogger(__name__)


@dataclass
class PdfIngestReport:
    """Summary of PDF ingestion run."""

    files_processed: int = 0
    files_skipped_unchanged: int = 0
    chunks_upserted: int = 0
    scanned_warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def extract_pdf_pages(pdf_path: Path) -> list[tuple[int, str]]:
    """Extract cleaned text per 1-indexed page from a PDF file."""
    doc = pymupdf.open(str(pdf_path))
    try:
        raw_pages = [str(doc[i].get_text("text") or "") for i in range(len(doc))]
    finally:
        doc.close()

    stripped = strip_repeated_headers_footers(raw_pages)
    return [(idx + 1, clean_text(txt)) for idx, txt in enumerate(stripped)]


def ingest_pdf_file(
    pdf_path: Path,
    *,
    service: str,
    department: str,
    vector_store: VectorStore,
    embedder: Embedder,
    report: PdfIngestReport,
) -> int:
    """Ingest a single PDF file idempotently, warning on scanned/empty PDFs."""
    if not pdf_path.exists():
        msg = f"PDF not found: {pdf_path}"
        logger.warning(msg)
        report.errors.append(msg)
        return 0

    pages = extract_pdf_pages(pdf_path)
    total_chars = sum(len(txt.strip()) for _, txt in pages)
    if total_chars < 30:
        warn = f"Scanned or image-only PDF needs manual OCR: {pdf_path}"
        logger.warning(warn)
        report.scanned_warnings.append(str(pdf_path))
        return 0

    doc_name = pdf_path.name
    doc_hash = compute_content_hash("\n".join(f"[{p}]\n{txt}" for p, txt in pages))

    if vector_store.has_content_hash(
        service=service,
        doc=doc_name,
        source_type="pdf",
        content_hash=doc_hash,
    ):
        report.files_skipped_unchanged += 1
        return 0

    all_chunks: list[PreparedChunk] = []
    for page_num, page_text in pages:
        if not page_text.strip():
            continue
        all_chunks.extend(
            build_chunks(
                page_text,
                service=service,
                department=department,
                doc=doc_name,
                page=page_num,
                source_type="pdf",
                url="",
                content_hash=doc_hash,
            )
        )

    vector_store.delete_document_chunks(service=service, doc=doc_name, source_type="pdf")
    upserted = vector_store.upsert_chunks(all_chunks, embedder)
    report.files_processed += 1
    report.chunks_upserted += upserted
    return upserted


def ingest_pdfs_from_sources(
    sources_cfg: dict[str, Any],
    *,
    data_dir: Path,
    vector_store: VectorStore,
    embedder: Embedder,
) -> PdfIngestReport:
    """Ingest all PDFs configured in sources.yaml and any placed in data/pdfs/<service>/."""
    report = PdfIngestReport()
    services = sources_cfg.get("services") or {}
    for service_key, entry in services.items():
        if not isinstance(entry, dict):
            continue
        department = str(entry.get("department") or "").strip()
        seen_paths: set[Path] = set()

        for rel in entry.get("pdfs") or []:
            rel_str = str(rel).strip()
            if not rel_str:
                continue
            p = Path(rel_str)
            resolved = p if p.is_absolute() else (data_dir / rel_str)
            seen_paths.add(resolved.resolve())
            ingest_pdf_file(
                resolved,
                service=service_key,
                department=department,
                vector_store=vector_store,
                embedder=embedder,
                report=report,
            )

        svc_dir = data_dir / "pdfs" / service_key
        if svc_dir.is_dir():
            for pdf_file in sorted(svc_dir.glob("*.pdf")):
                if pdf_file.resolve() in seen_paths:
                    continue
                ingest_pdf_file(
                    pdf_file,
                    service=service_key,
                    department=department,
                    vector_store=vector_store,
                    embedder=embedder,
                    report=report,
                )
    return report
