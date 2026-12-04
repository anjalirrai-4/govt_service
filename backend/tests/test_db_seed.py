"""Tests for DB schema initialization and idempotent placeholder seeding."""

from __future__ import annotations

from pathlib import Path

from app.config import Settings
from app.db.models import Database
from app.db.seed import seed_from_sources
from tests.conftest import FIXTURES_DIR


def test_empty_sources_seed_is_idempotent_and_has_no_invented_data(test_settings: Settings) -> None:
    """Seeding from empty placeholder sources.yaml creates services with NULL/empty department."""
    db = Database(test_settings.database_url)
    db.init_schema()

    n1 = seed_from_sources(db, test_settings.sources_yaml_path)
    n2 = seed_from_sources(db, test_settings.sources_yaml_path)
    assert n1 == 4
    assert n2 == 4

    services = db.list_services()
    assert len(services) == 4
    for svc in services:
        assert svc.department_name is None
        assert svc.department_contact is None
        assert db.get_service_fees(svc.key) == []
        assert db.get_service_links(svc.key) == []


def test_synthetic_seed_loads_departments_and_slots(tmp_path: Path) -> None:
    """Synthetic sources YAML populates department and slots idempotently."""
    db = Database(f"sqlite:///{tmp_path / 'syn.db'}")
    db.init_schema()
    syn_yaml = FIXTURES_DIR / "sources_synthetic.yaml"

    seed_from_sources(db, syn_yaml)
    seed_from_sources(db, syn_yaml)

    svc_a = db.get_service("test_service_a")
    assert svc_a is not None
    assert svc_a.label == "Test Service A"
    assert svc_a.department_name == "Synthetic Licensing Division A"
    assert svc_a.required_slots == ["applicant_category"]
