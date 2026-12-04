"""Pytest fixtures providing isolated temp DB, Chroma dir, and synthetic data."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config import Settings, get_settings

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"


@pytest.fixture()
def test_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Provide isolated offline Settings for unit/integration tests."""
    db_path = tmp_path / "test.db"
    chroma_dir = tmp_path / "chroma"
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    # Empty placeholder sources.yaml by default
    (data_dir / "sources.yaml").write_text(
        "services:\n"
        "  trade_licence: {label: Trade licence, department: '', pdfs: [], web: []}\n"
        "  birth_certificate: {label: Birth certificate, department: '', pdfs: [], web: []}\n"
        "  death_certificate: {label: Death certificate, department: '', pdfs: [], web: []}\n"
        "  property_tax: {label: Property tax, department: '', pdfs: [], web: []}\n"
        "allowed_domains: []\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("EMBED_PROVIDER", "fake")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("CHROMA_DIR", str(chroma_dir))
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("ADMIN_KEY", "test-admin-secret")
    get_settings.cache_clear()
    return get_settings()
