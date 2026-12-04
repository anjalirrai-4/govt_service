"""Tests for Phase 0/1 health and config endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_ok(test_settings: Settings) -> None:
    """Verify /health returns ok status and integer vector_count."""
    with TestClient(create_app(test_settings)) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert isinstance(body["vector_count"], int)
        assert body["vector_count"] == 0
        assert body["llm_provider"] == "fake"
