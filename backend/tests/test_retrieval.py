"""Tests for Phase 2 hybrid retrieval (Chroma semantic, BM25, structured DB, RRF)."""

from __future__ import annotations

from pathlib import Path

from app.db.models import Database
from app.db.seed import seed_from_sources
from app.embeddings import FakeEmbedder
from app.ingest.chunking import build_chunks
from app.ingest.vector_store import VectorStore
from app.retrieval.hybrid import HybridRetriever, _diversify_rag, rrf
from app.retrieval.keyword import KeywordRetriever
from app.retrieval.pdf_store import PdfStoreRetriever
from app.retrieval.structured import StructuredRetriever
from app.retrieval.types import Chunk
from app.retrieval.web_store import WebStoreRetriever
from tests.conftest import FIXTURES_DIR


def test_rrf_preserves_cosine_score_and_fuses_ranks() -> None:
    c1 = Chunk(id="c1", text="alpha", score=0.42)
    c2 = Chunk(id="c2", text="beta", score=0.81)
    c3 = Chunk(id="c3", text="gamma", score=0.65)
    # c2 appears in both lists so it should rank first
    fused = rrf([[c1, c2], [c2, c3]])
    assert [c.id for c in fused] == ["c2", "c1", "c3"]
    assert fused[0].score == 0.81


def test_hybrid_retrieval_cosine_bm25_db_and_service_isolation(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{tmp_path / 'ret.db'}")
    db.init_schema()
    seed_from_sources(db, FIXTURES_DIR / "sources_synthetic.yaml")

    # Insert verified fee & link for test_service_a
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO service_fees (service_key, description, amount_text, source_url, "
            "source_doc, page, verified_on) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                "test_service_a",
                "Small Category",
                "TEST-FEE-123",
                "https://synthetic-civic.example.test/fees",
                "fee_schedule.pdf",
                2,
                "2026-01-15",
            ),
        )
        conn.execute(
            "INSERT INTO service_links (service_key, kind, title, url, source_url, verified_on) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                "test_service_a",
                "form",
                "Synthetic Form Alpha",
                "https://synthetic-civic.example.test/forms/alpha",
                "https://synthetic-civic.example.test/service-a",
                "2026-01-15",
            ),
        )

    vs = VectorStore(str(tmp_path / "chroma"))
    emb = FakeEmbedder()

    chunks_a_pdf = build_chunks(
        "Required documents for Test Service A: Synthetic Identity Card and Premises Proof. "
        "Submit at Counter 4.",
        service="test_service_a",
        department="Synthetic Licensing Division A",
        doc="guide_a.pdf",
        page=1,
        source_type="pdf",
    )
    chunks_a_web = build_chunks(
        "Online portal instructions for Test Service A renewal and inspection workflow.",
        service="test_service_a",
        department="Synthetic Licensing Division A",
        doc="Synthetic Service A Portal",
        page=0,
        source_type="web",
        url="https://synthetic-civic.example.test/service-a",
        ingested_at="2026-01-15",
    )
    chunks_b_pdf = build_chunks(
        "Test Service B documents: Synthetic Revenue Receipt and Tax Folio.",
        service="test_service_b",
        department="Synthetic Revenue Division B",
        doc="guide_b.pdf",
        page=1,
        source_type="pdf",
    )
    vs.upsert_chunks(chunks_a_pdf + chunks_a_web + chunks_b_pdf, emb)

    pdf_hits = PdfStoreRetriever(vs, emb).retrieve(
        "documents for Test Service A Counter 4", "test_service_a", k=4
    )
    assert len(pdf_hits) == 1
    assert 0.0 <= pdf_hits[0].score <= 1.0
    assert pdf_hits[0].source_type == "pdf"

    web_hits = WebStoreRetriever(vs, emb).retrieve(
        "online portal renewal workflow", "test_service_a", k=4
    )
    assert len(web_hits) == 1
    assert web_hits[0].source_type == "web"
    assert web_hits[0].url == "https://synthetic-civic.example.test/service-a"

    kw_hits = KeywordRetriever(vs, emb).retrieve("Counter 4 Premises Proof", "test_service_a", k=4)
    assert len(kw_hits) == 1
    assert kw_hits[0].score > 0.0

    db_hits = StructuredRetriever(db).retrieve("test_service_a")
    assert {c.id for c in db_hits} == {"db:dept:test_service_a", "db:fee:1", "db:link:1"}
    assert all(c.source_type == "db" and c.score == 1.0 for c in db_hits)

    hybrid = HybridRetriever(db=db, vector_store=vs, embedder=emb)
    results = hybrid.retrieve("documents and fee for Test Service A", "test_service_a", k=6)
    result_texts = " ".join(c.text for c in results)
    assert "Synthetic Identity Card" in result_texts
    assert "TEST-FEE-123" in result_texts
    # Strict service isolation: never leak test_service_b chunks
    assert "Synthetic Revenue Receipt" not in result_texts


def test_empty_db_returns_no_structured_chunks(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{tmp_path / 'empty.db'}")
    db.init_schema()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO services (key, label, department_id, required_slots) VALUES (?, ?, ?, ?)",
            ("trade_licence", "Trade licence", None, "[]"),
        )
    assert StructuredRetriever(db).retrieve("trade_licence") == []


def test_diversify_rag_skips_toc_and_preserves_summary_doc() -> None:
    chunks = [
        Chunk(
            id="toc1",
            text="7. PROPERTY TAX RECEIPT..................18",
            score=0.95,
            doc="manual.pdf",
        ),
        Chunk(id="m1", text="Click next to proceed in web portal.", score=0.92, doc="manual.pdf"),
        Chunk(id="m2", text="Click login button on portal page.", score=0.91, doc="manual.pdf"),
        Chunk(id="m3", text="Click download receipt button.", score=0.90, doc="manual.pdf"),
        Chunk(
            id="s1",
            text="Required Documents: Mobile, Door Number, Khata.",
            score=0.85,
            doc="summary.pdf",
        ),
    ]
    diversified = _diversify_rag(chunks, limit=3, max_per_doc=2)
    ids = [c.id for c in diversified]
    assert "toc1" not in ids
    assert "s1" in ids
