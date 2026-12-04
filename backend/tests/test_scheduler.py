"""Tests for Phase 6 APScheduler web refresh and staleness tracking."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import requests

from app.config import Settings
from app.db.models import Database
from app.db.seed import seed_from_sources
from app.embeddings import FakeEmbedder
from app.ingest.scheduler import create_scheduler, refresh_web_job
from app.ingest.vector_store import VectorStore
from app.render import is_chunk_stale
from app.retrieval.types import Chunk
from tests.conftest import FIXTURES_DIR


class _Resp:
    def __init__(self, status_code: int, text: str) -> None:
        self.status_code = status_code
        self.text = text

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def test_scheduler_cron_job_and_stale_refresh(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    syn_yaml = (FIXTURES_DIR / "sources_synthetic.yaml").read_text(encoding="utf-8")
    (data_dir / "sources.yaml").write_text(syn_yaml, encoding="utf-8")

    settings = Settings(
        LLM_PROVIDER="fake",
        EMBED_PROVIDER="fake",
        DATABASE_URL=f"sqlite:///{tmp_path / 'sched.db'}",
        CHROMA_DIR=str(tmp_path / "chroma"),
        DATA_DIR=str(data_dir),
        WEB_REFRESH_CRON="0 3 * * 0",
    )
    db = Database(settings.database_url)
    db.init_schema()
    seed_from_sources(db, settings.sources_yaml_path)
    vs = VectorStore(settings.chroma_dir)
    emb = FakeEmbedder()

    sched = create_scheduler(settings, db=db, vector_store=vs, embedder=emb)
    job = sched.get_job("web_refresh")
    assert job is not None

    html = (FIXTURES_DIR / "service_a_page.html").read_text(encoding="utf-8")
    fail_mode = {"fail": False}

    def fake_get(url: str) -> requests.Response:
        if url.endswith("/robots.txt"):
            return _Resp(200, "User-agent: *\nAllow: /\n")  # type: ignore[return-value]
        if fail_mode["fail"]:
            raise requests.Timeout("timed out")
        return _Resp(200, html)  # type: ignore[return-value]

    r1 = refresh_web_job(settings, db=db, vector_store=vs, embedder=emb, http_get=fake_get)
    assert r1.urls_fetched == 1
    assert vs.count() >= 1

    fail_mode["fail"] = True
    r2 = refresh_web_job(settings, db=db, vector_store=vs, embedder=emb, http_get=fake_get)
    assert r2.urls_failed_marked_stale == 1
    ws = db.get_web_source("https://synthetic-civic.example.test/service-a")
    assert ws is not None and ws.stale is True


def test_age_based_staleness_threshold() -> None:
    fresh_date = (datetime.now(UTC) - timedelta(days=5)).date().isoformat()
    old_date = (datetime.now(UTC) - timedelta(days=35)).date().isoformat()

    fresh_chunk = Chunk(
        id="c-fresh",
        text="ok",
        score=0.9,
        source_type="web",
        fetched_at=fresh_date,
        stale=False,
    )
    old_chunk = Chunk(
        id="c-old",
        text="ok",
        score=0.9,
        source_type="web",
        fetched_at=old_date,
        stale=False,
    )
    assert is_chunk_stale(fresh_chunk, stale_days=30) is False
    assert is_chunk_stale(old_chunk, stale_days=30) is True
