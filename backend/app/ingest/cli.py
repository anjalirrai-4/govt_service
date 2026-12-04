"""CLI entrypoint for seeding DB and running PDF + web ingestion."""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.db.models import Database
from app.db.seed import load_sources_config, seed_from_sources
from app.embeddings import Embedder, get_embedder
from app.ingest.pdf_ingest import ingest_pdfs_from_sources
from app.ingest.vector_store import VectorStore
from app.ingest.web_ingest import ingest_web_sources


def run_ingestion(
    settings: Settings,
    *,
    sources_path: Path | None = None,
    skip_pdfs: bool = False,
    skip_web: bool = False,
    db: Database | None = None,
    vector_store: VectorStore | None = None,
    embedder: Embedder | None = None,
) -> dict[str, Any]:
    """Run schema init, YAML seed, PDF ingestion, and web ingestion."""
    src_path = sources_path or settings.sources_yaml_path
    data_dir = src_path.parent if sources_path else Path(settings.data_dir)

    target_db = db or Database(settings.database_url)
    target_db.init_schema()
    seeded_services = seed_from_sources(target_db, src_path)

    cfg = load_sources_config(src_path)
    target_vs = vector_store or VectorStore(settings.chroma_dir)
    target_emb = embedder or get_embedder(settings)

    pdf_report = (
        None
        if skip_pdfs
        else ingest_pdfs_from_sources(
            cfg,
            data_dir=data_dir,
            vector_store=target_vs,
            embedder=target_emb,
        )
    )
    web_report = (
        None
        if skip_web
        else ingest_web_sources(
            cfg,
            db=target_db,
            vector_store=target_vs,
            embedder=target_emb,
        )
    )

    return {
        "seeded_services": seeded_services,
        "vector_count": target_vs.count(),
        "pdf": asdict(pdf_report) if pdf_report else None,
        "web": asdict(web_report) if web_report else None,
    }


def main() -> None:
    """CLI entrypoint."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Ingest MCC official PDFs and web sources.")
    parser.add_argument("--sources", type=Path, default=None, help="Path to sources.yaml")
    parser.add_argument("--skip-pdfs", action="store_true", help="Skip PDF ingestion")
    parser.add_argument("--skip-web", action="store_true", help="Skip web ingestion")
    args = parser.parse_args()

    settings = get_settings()
    summary = run_ingestion(
        settings,
        sources_path=args.sources,
        skip_pdfs=args.skip_pdfs,
        skip_web=args.skip_web,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
