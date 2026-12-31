"""Catalog CRUD service tests (local management layer)."""

from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.catalog import services
from app.catalog.schemas import (
    ModelCreate, ModelUpdate, OfferingCreate, OfferingUpdate,
    ProviderCreate, ProviderUpdate, SnapshotCreate, SourceCreate,
)
from app.core.enums import AuthenticationType, DeploymentType, SnapshotEntityType, SourceType
from app.core.errors import APIError
from app.db.models import Model, Offering, Provider, Snapshot, Source
from tests.fixtures import build_fixture_catalog


def test_provider_crud(db_session: Session) -> None:
    created = services.create_provider(
        db_session,
        ProviderCreate(
            name="Crud Provider", description="Initial",
            website_url="https://example.org", authentication_type=AuthenticationType.API_KEY,
        ),
    )
    assert created.slug == "crud-provider"

    updated = services.update_provider(
        db_session,
        created.id,
        ProviderUpdate(description=None, authentication_type=AuthenticationType.OAUTH),
    )
    assert updated.description is None
    assert updated.authentication_type == AuthenticationType.OAUTH
    assert db_session.get(Provider, created.id).description is None

    result = services.delete_provider(db_session, created.id)
    assert result == {"deleted_providers": 1, "deleted_offerings": 0}
    assert db_session.get(Provider, created.id) is None


def test_provider_duplicate_slug_conflict(db_session: Session) -> None:
    build_fixture_catalog(db_session)
    with pytest.raises(APIError) as exc:
        services.create_provider(db_session, ProviderCreate(name="Fixture Cloud"))
    assert exc.value.status_code == 409


def test_model_crud_and_category_assignment(db_session: Session) -> None:
    build_fixture_catalog(db_session)
    created = services.create_model(
        db_session,
        ModelCreate(
            name="Delta Reranker", developer="Fixture Labs",
            capabilities=["reranking"], category_slugs=["reranking"],
            is_open_weight=True, license="MIT",
        ),
    )
    assert created.slug == "fixture-labs-delta-reranker"
    assert [c.slug for c in created.categories] == ["reranking"]

    updated = services.update_model(
        db_session, created.id,
        ModelUpdate(is_open_weight=None, category_slugs=["reranking", "embeddings"]),
    )
    assert updated.is_open_weight is None  # explicit unknown
    assert {c.slug for c in updated.categories} == {"reranking", "embeddings"}

    assert services.delete_model(db_session, created.id) == {"deleted_models": 1, "deleted_offerings": 0}


def test_model_unknown_category_rejected(db_session: Session) -> None:
    with pytest.raises(APIError) as exc:
        services.create_model(db_session, ModelCreate(name="X", category_slugs=["does_not_exist"]))
    assert exc.value.status_code == 422


def test_offering_crud_and_foreign_key_validation(db_session: Session) -> None:
    data = build_fixture_catalog(db_session)
    provider_id = data["providers"]["a"].id
    model_id = data["models"]["alpha"].id

    created = services.create_offering(
        db_session,
        OfferingCreate(
            provider_id=provider_id, model_id=model_id,
            model_version="alpha-2", deployment_type=DeploymentType.CLOUD,
            input_price=Decimal("0.75"), currency="USD", pricing_unit="per_1M_tokens",
            context_window=200000, tool_calling=True,
        ),
    )
    assert created.slug.endswith("alpha-2-cloud")

    updated = services.update_offering(
        db_session, created.id, OfferingUpdate(input_price=None, tool_calling=None)
    )
    assert updated.input_price is None and updated.tool_calling is None
    assert services.delete_offering(db_session, created.id) == {"deleted_offerings": 1}

    with pytest.raises(APIError) as exc:
        services.create_offering(db_session, OfferingCreate(provider_id=99999, model_id=model_id))
    assert exc.value.status_code == 422
    with pytest.raises(APIError) as exc2:
        services.create_offering(db_session, OfferingCreate(provider_id=provider_id, model_id=99999))
    assert exc2.value.status_code == 422


def test_source_and_snapshot_crud(db_session: Session) -> None:
    data = build_fixture_catalog(db_session)
    source = services.create_source(
        db_session,
        SourceCreate(name="New Source", url="https://example.org/docs", source_type=SourceType.OFFICIAL_DOCS),
    )
    assert db_session.get(Source, source.id) is not None

    snapshot = services.create_snapshot(
        db_session,
        SnapshotCreate(
            entity_type=SnapshotEntityType.MODEL,
            entity_id=data["models"]["alpha"].id,
            source_id=source.id,
            verification_status=None,
            payload={"note": "observed", "unknown": None},
        ),
    )
    loaded = db_session.get(Snapshot, snapshot.id)
    assert loaded is not None and loaded.verification_status is None
    assert loaded.payload == {"note": "observed", "unknown": None}

    with pytest.raises(APIError) as exc:
        services.create_snapshot(
            db_session,
            SnapshotCreate(entity_type=SnapshotEntityType.OFFERING, entity_id=999999),
        )
    assert exc.value.status_code == 422


def test_delete_missing_entity_raises_404(db_session: Session) -> None:
    with pytest.raises(APIError) as exc:
        services.delete_offering(db_session, 999999)
    assert exc.value.status_code == 404
    assert db_session.get(Offering, 999999) is None
    assert db_session.get(Model, 999999) is None
