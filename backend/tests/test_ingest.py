"""Tests for PDF and web ingestion, chunking metadata, idempotency, and staleness."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import requests

from app.config import Settings
from app.db.models import Database
from app.db.seed import load_sources_config, seed_from_sources
from app.embeddings import FakeEmbedder
from app.ingest.chunking import chunk_section_aware, clean_text, strip_repeated_headers_footers
from app.ingest.pdf_ingest import ingest_pdfs_from_sources
from app.ingest.vector_store import VectorStore
from app.ingest.web_ingest import extract_readable_html, ingest_web_sources, is_domain_allowed
from tests.conftest import FIXTURES_DIR


def _make_pdf(path: Path, pages: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for content in pages:
        page = doc.new_page()
        if content:
            page.insert_text((72, 72), content)
    doc.save(str(path))
    doc.close()


class _FakeResponse:
    def __init__(self, status_code: int, text: str) -> None:
        self.status_code = status_code
        self.text = text

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def test_chunking_strips_headers_and_keeps_table_rows() -> None:
    pages = [
        (
            "SYNTHETIC HEADER\n1. Overview\nLine one-\nwrapped.\n"
            "| Col A | Col B |\n| Row 1 | TEST-FEE-123 |\nPage Footer"
        ),
        "SYNTHETIC HEADER\n2. Documents\nDoc A required.\nPage Footer",
        "SYNTHETIC HEADER\n3. Steps\nStep 1 submit form.\nPage Footer",
    ]
    stripped = strip_repeated_headers_footers(pages)
    for page in stripped:
        assert "SYNTHETIC HEADER" not in page
        assert "Page Footer" not in page
    cleaned = clean_text(stripped[0])
    assert "onewrapped." in cleaned
    chunks = chunk_section_aware(cleaned)
    assert any("| Row 1 | TEST-FEE-123 |" in c for c in chunks)


def test_pdf_ingestion_idempotent_and_scanned_warning(
    test_settings: Settings, tmp_path: Path
) -> None:
    data_dir = tmp_path / "syn_data"
    pdf_a = data_dir / "pdfs" / "test_service_a" / "guide_a.pdf"
    _make_pdf(
        pdf_a,
        [
            (
                "1. Required Documents\nSynthetic Identity Card\n"
                "Synthetic Premises Proof\nFee: TEST-FEE-123"
            ),
            "2. Procedure\nSubmit form at Counter 4 within 7 working days.",
        ],
    )
    scanned_pdf = data_dir / "pdfs" / "test_service_a" / "scanned_empty.pdf"
    _make_pdf(scanned_pdf, [""])

    syn_cfg = load_sources_config(FIXTURES_DIR / "sources_synthetic.yaml")
    vs = VectorStore(str(tmp_path / "chroma"))
    emb = FakeEmbedder()

    r1 = ingest_pdfs_from_sources(syn_cfg, data_dir=data_dir, vector_store=vs, embedder=emb)
    assert r1.files_processed == 1
    assert r1.chunks_upserted >= 2
    assert len(r1.scanned_warnings) == 1
    assert "scanned_empty.pdf" in r1.scanned_warnings[0]

    count_after_first = vs.count()
    stored = vs.get_all_chunks(service="test_service_a")
    assert len(stored) == count_after_first
    for item in stored:
        meta = item["metadata"]
        for req in (
            "service",
            "department",
            "doc",
            "page",
            "source_type",
            "url",
            "language",
            "content_hash",
            "ingested_at",
        ):
            assert req in meta
        assert meta["service"] == "test_service_a"
        assert meta["source_type"] == "pdf"

    # Re-run must be idempotent
    r2 = ingest_pdfs_from_sources(syn_cfg, data_dir=data_dir, vector_store=vs, embedder=emb)
    assert r2.files_processed == 0
    assert r2.files_skipped_unchanged == 1
    assert vs.count() == count_after_first


def test_web_ingestion_allowlist_robots_idempotency_and_stale(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{tmp_path / 'web.db'}")
    db.init_schema()
    syn_yaml = FIXTURES_DIR / "sources_synthetic.yaml"
    seed_from_sources(db, syn_yaml)
    cfg = load_sources_config(syn_yaml)

    assert is_domain_allowed(
        "https://synthetic-civic.example.test/service-a", cfg["allowed_domains"]
    )
    assert not is_domain_allowed(
        "https://unapproved-domain.example.net/blocked", cfg["allowed_domains"]
    )

    html = (FIXTURES_DIR / "service_a_page.html").read_text(encoding="utf-8")
    title, text = extract_readable_html(html)
    assert title == "Synthetic Service A Portal"
    assert "Ignore Nav Noise" not in text
    assert "TEST-FEE-123" in text

    vs = VectorStore(str(tmp_path / "chroma_web"))
    emb = FakeEmbedder()
    fail_mode = {"fail": False}
    slept: list[float] = []
    now_clock = {"t": 0.0}

    def fake_clock() -> float:
        return now_clock["t"]

    def fake_sleep(sec: float) -> None:
        slept.append(sec)
        now_clock["t"] += sec

    def fake_get(url: str) -> requests.Response:
        if url.endswith("/robots.txt"):
            return _FakeResponse(200, "User-agent: *\nAllow: /\n")  # type: ignore[return-value]
        if fail_mode["fail"]:
            raise requests.ConnectionError("upstream down")
        return _FakeResponse(200, html)  # type: ignore[return-value]

    r1 = ingest_web_sources(
        cfg,
        db=db,
        vector_store=vs,
        embedder=emb,
        http_get=fake_get,
        sleep_fn=fake_sleep,
        clock_fn=fake_clock,
    )
    assert r1.urls_rejected_domain == 1
    assert r1.urls_fetched == 1
    assert r1.chunks_upserted >= 1
    assert sum(slept) >= 2.0  # rate-limit enforced between robots.txt and page fetch
    count_initial = vs.count()

    # Re-run unchanged skips re-embedding and keeps count identical
    r2 = ingest_web_sources(
        cfg,
        db=db,
        vector_store=vs,
        embedder=emb,
        http_get=fake_get,
        sleep_fn=fake_sleep,
        clock_fn=fake_clock,
    )
    assert r2.urls_skipped_unchanged == 1
    assert vs.count() == count_initial

    # Fetch failure keeps old chunks and marks them stale
    fail_mode["fail"] = True
    r3 = ingest_web_sources(
        cfg,
        db=db,
        vector_store=vs,
        embedder=emb,
        http_get=fake_get,
        sleep_fn=fake_sleep,
        clock_fn=fake_clock,
    )
    assert r3.urls_failed_marked_stale == 1
    assert vs.count() == count_initial
    ws = db.get_web_source("https://synthetic-civic.example.test/service-a")
    assert ws is not None and ws.stale is True
    assert all(c["metadata"]["stale"] is True for c in vs.get_all_chunks(service="test_service_a"))
