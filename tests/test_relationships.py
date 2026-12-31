"""Database relationship, FK and provenance tests."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.seed import seed_catalog
from app.core.enums import SnapshotEntityType
from app.db.models import Category, Model, Offering, Provider, Snapshot, Source
from tests.fixtures import build_fixture_catalog


def test_provider_model_offering_relationships(db_session: Session) -> None:
    data = build_fixture_catalog(db_session)
    provider = data["providers"]["a"]
    alpha = data["models"]["alpha"]

    assert provider in db_session.scalars(select(Provider)).all()
    db_session.expire_all()
    reloaded_provider = db_session.get(Provider, provider.id)
    reloaded_alpha = db_session.get(Model, alpha.id)
    assert reloaded_provider is not None and reloaded_alpha is not None
    assert {o.slug for o in reloaded_provider.offerings} == {"fixture-cloud-alpha-v1", "fixture-cloud-beta-v1"}
    assert {o.slug for o in reloaded_alpha.offerings} == {
        "fixture-cloud-alpha-v1", "fixture-local-alpha-v1", "fixture-gateway-alpha-v1"
    }
    assert all(o.provider_id == reloaded_provider.id for o in reloaded_provider.offerings)
    assert all(o.model_id == reloaded_alpha.id for o in reloaded_alpha.offerings)


def test_model_categories_many_to_many(db_session: Session) -> None:
    data = build_fixture_catalog(db_session)
    alpha = db_session.get(Model, data["models"]["alpha"].id)
    assert alpha is not None
    assert {c.slug for c in alpha.categories} == {"large_language_models", "coding", "reasoning"}
    category = db_session.get(Category, data["categories"]["coding"].id)
    assert category is not None
    assert alpha in category.models


def test_snapshot_source_provenance(db_session: Session) -> None:
    data = build_fixture_catalog(db_session)
    snapshot = db_session.get(Snapshot, data["snapshot"].id)
    assert snapshot is not None
    assert snapshot.source is not None
    assert snapshot.source.url == "https://example.com/source"
    assert snapshot.entity_type == SnapshotEntityType.OFFERING
    assert snapshot.payload == {"context_window": 128000, "unknown_field": None}


def test_deleting_provider_cascades_offerings_but_keeps_models(db_session: Session) -> None:
    data = build_fixture_catalog(db_session)
    provider_id = data["providers"]["a"].id
    model_id = data["models"]["alpha"].id
    db_session.delete(data["providers"]["a"])
    db_session.commit()

    assert db_session.get(Provider, provider_id) is None
    assert db_session.get(Model, model_id) is not None
    remaining = db_session.scalars(select(Offering)).all()
    assert "fixture-cloud-alpha-v1" not in {o.slug for o in remaining}
    assert len(remaining) == 3


def test_seed_records_provenance_and_is_idempotent(db_session: Session) -> None:
    first = seed_catalog(db_session)
    assert first["providers"] > 0 and first["sources"] > 0 and first["snapshots"] > 0
    second = seed_catalog(db_session)
    assert second == {key: 0 for key in first}

    providers = db_session.scalars(select(Provider)).all()
    models = db_session.scalars(select(Model)).all()
    offerings = db_session.scalars(select(Offering)).all()
    snapshots = db_session.scalars(select(Snapshot)).all()
    sources = db_session.scalars(select(Source)).all()
    assert len(providers) == first["providers"]
    assert len(models) == first["models"]
    assert len(offerings) == first["offerings"]
    assert len(snapshots) == first["snapshots"]
    assert len(sources) == first["sources"]
    assert all(s.source is not None and s.source.url.startswith("https://") for s in snapshots)
    assert all(s.observed_at is not None for s in snapshots)
