"""APScheduler background job to refresh approved official web sources."""

from __future__ import annotations

import logging
from collections.abc import Callable

import requests
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import Settings
from app.db.models import Database
from app.db.seed import load_sources_config
from app.embeddings import Embedder, get_embedder
from app.ingest.vector_store import VectorStore
from app.ingest.web_ingest import WebIngestReport, ingest_web_sources

logger = logging.getLogger(__name__)


def refresh_web_job(
    settings: Settings,
    *,
    db: Database | None = None,
    vector_store: VectorStore | None = None,
    embedder: Embedder | None = None,
    http_get: Callable[[str], requests.Response] | None = None,
) -> WebIngestReport:
    """Refresh all approved web sources from sources.yaml, keeping/marking stale on failure."""
    cfg = load_sources_config(settings.sources_yaml_path)
    target_db = db or Database(settings.database_url)
    target_vs = vector_store or VectorStore(settings.chroma_dir)
    target_emb = embedder or get_embedder(settings)

    report = ingest_web_sources(
        cfg,
        db=target_db,
        vector_store=target_vs,
        embedder=target_emb,
        http_get=http_get,
    )
    logger.info(
        "Scheduled web refresh finished: fetched=%d skipped=%d stale=%d",
        report.urls_fetched,
        report.urls_skipped_unchanged,
        report.urls_failed_marked_stale,
    )
    return report


def create_scheduler(
    settings: Settings,
    *,
    db: Database | None = None,
    vector_store: VectorStore | None = None,
    embedder: Embedder | None = None,
) -> BackgroundScheduler:
    """Create configured APScheduler instance using WEB_REFRESH_CRON."""
    scheduler = BackgroundScheduler(timezone="UTC")
    trigger = CronTrigger.from_crontab(settings.web_refresh_cron, timezone="UTC")
    scheduler.add_job(
        refresh_web_job,
        trigger=trigger,
        kwargs={
            "settings": settings,
            "db": db,
            "vector_store": vector_store,
            "embedder": embedder,
        },
        id="web_refresh",
        replace_existing=True,
        max_instances=1,
    )
    return scheduler
