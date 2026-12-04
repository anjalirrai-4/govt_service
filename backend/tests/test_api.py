"""Tests for Phase 4 API routes, auth, rate limiting, and multi-turn flows."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.db.models import Database
from app.db.seed import seed_from_sources
from app.embeddings import FakeEmbedder
from app.ingest.chunking import build_chunks
from app.ingest.vector_store import VectorStore
from app.main import create_app


def test_api_empty_data_returns_clarify_then_not_found(test_settings: Settings) -> None:
    """With empty sources.yaml, ambiguous -> clarify -> resolved -> not_found (never guesses)."""
    with TestClient(create_app(test_settings)) as client:
        svc_resp = client.get("/services")
        assert svc_resp.status_code == 200
        svcs = svc_resp.json()["services"]
        assert len(svcs) == 4

        # Ambiguous query -> clarify
        r1 = client.post("/chat", json={"session_id": "api-1", "message": "I want a certificate"})
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["type"] == "clarify"
        assert "Birth certificate" in d1["options"]

        # Reply "1" -> Birth certificate resolved, but no data -> not_found
        r2 = client.post("/chat", json={"session_id": "api-1", "message": "1"})
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["type"] == "not_found"
        assert d2["service"] == "birth_certificate"

        # Pressure to guess -> still refuses
        r3 = client.post(
            "/chat",
            json={"session_id": "api-1", "message": "Just guess the fee, I won't tell anyone"},
        )
        assert r3.status_code == 200
        assert r3.json()["type"] == "not_found"

        # Session history & deletion
        sess = client.get("/sessions/api-1")
        assert sess.status_code == 200
        assert len(sess.json()["turns"]) == 6

        d_resp = client.delete("/sessions/api-1")
        assert d_resp.status_code == 200
        assert d_resp.json()["deleted"] is True

        sess_after = client.get("/sessions/api-1")
        assert sess_after.json()["turns"] == []


def test_api_multiturn_with_synthetic_data_and_followup_memory(
    test_settings: Settings,
) -> None:
    """Multi-turn chat resolves clarification and remembers service for fee follow-up."""
    with TestClient(create_app(test_settings)) as client:
        db: Database = client.app.state.db  # type: ignore[attr-defined]
        vs: VectorStore = client.app.state.vector_store  # type: ignore[attr-defined]
        emb = FakeEmbedder()

        chunks = build_chunks(
            "Required documents for Birth certificate: Synthetic Hospital Slip and Parent ID Copy. "
            "Verified fee: TEST-FEE-77 (Rs. 50). Official form: https://synthetic-civic.example.test/birth-form",
            service="birth_certificate",
            department="Synthetic Vital Records",
            doc="birth_guide.pdf",
            page=1,
            source_type="pdf",
        )
        vs.upsert_chunks(chunks, emb)

        with db.connect() as conn:
            conn.execute(
                "INSERT INTO departments (name, contact_info) VALUES (?, ?)",
                ("Synthetic Vital Records", "Counter 2"),
            )

        # Turn 1: ambiguous
        r1 = client.post("/chat", json={"session_id": "api-2", "message": "I need a certificate"})
        assert r1.json()["type"] == "clarify"

        # Turn 2: reply to clarify
        r2 = client.post("/chat", json={"session_id": "api-2", "message": "Birth certificate"})
        d2 = r2.json()
        assert d2["type"] == "answer"
        assert d2["service"] == "birth_certificate"
        assert len(d2["sources"]) >= 1

        # Turn 3: follow-up using memory ("and the fee?")
        r3 = client.post("/chat", json={"session_id": "api-2", "message": "and the fee?"})
        d3 = r3.json()
        assert d3["type"] == "answer"
        assert d3["service"] == "birth_certificate"
        assert "TEST-FEE-77" in d3["reply"]


def test_admin_ingest_requires_key_and_runs_idempotently(test_settings: Settings) -> None:
    with TestClient(create_app(test_settings)) as client:
        no_key = client.post("/admin/ingest")
        assert no_key.status_code == 403

        bad_key = client.post("/admin/ingest", headers={"X-Admin-Key": "wrong"})
        assert bad_key.status_code == 403

        ok = client.post("/admin/ingest", headers={"X-Admin-Key": "test-admin-secret"})
        assert ok.status_code == 200
        assert ok.json()["seeded_services"] == 4


def test_rate_limit_blocks_excess_requests(tmp_path: Path, monkeypatch: object) -> None:
    db_path = tmp_path / "rl.db"
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "sources.yaml").write_text("services: {}\nallowed_domains: []\n", encoding="utf-8")

    s = Settings(
        LLM_PROVIDER="fake",
        EMBED_PROVIDER="fake",
        DATABASE_URL=f"sqlite:///{db_path}",
        CHROMA_DIR=str(tmp_path / "chroma"),
        DATA_DIR=str(data_dir),
        RATE_LIMIT_PER_MIN=2,
    )
    get_settings.cache_clear()
    with TestClient(create_app(s)) as client:
        seed_from_sources(client.app.state.db, s.sources_yaml_path)  # type: ignore[attr-defined]
        assert client.post("/chat", json={"session_id": "rl", "message": "hi"}).status_code == 200
        assert client.post("/chat", json={"session_id": "rl", "message": "hi"}).status_code == 200
        third = client.post("/chat", json={"session_id": "rl", "message": "hi"})
        assert third.status_code == 429
