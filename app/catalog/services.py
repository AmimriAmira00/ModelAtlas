"""Catalog business logic: CRUD, validation, search, filtering and serialization."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable, Optional, TypeVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.catalog import repositories as repo
from app.catalog.schemas import (
    ModelCreate,
    ModelOut,
    ModelUpdate,
    OfferingCreate,
    OfferingOut,
    OfferingUpdate,
    ProviderCreate,
    ProviderOut,
    ProviderUpdate,
    SnapshotCreate,
    SnapshotOut,
    SourceCreate,
)
from app.core.enums import (
    AuthenticationType,
    AvailabilityStatus,
    DeploymentType,
    FreeTierType,
    SnapshotEntityType,
)
from app.core.errors import APIError
from app.core.pagination import build_page_response, validate_sort
from app.core.slugs import model_slug, offering_slug, provider_slug
from app.db.models import Category, Model, Offering, Provider, Snapshot, Source

T = TypeVar("T")


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------

def serialize_provider(provider: Provider) -> ProviderOut:
    return ProviderOut.model_validate(provider)


def serialize_model(model: Model) -> ModelOut:
    return ModelOut(
        id=model.id,
        name=model.name,
        slug=model.slug,
        model_family=model.model_family,
        description=model.description,
        developer=model.developer,
        supported_modalities=model.supported_modalities,
        capabilities=model.capabilities,
        license=model.license,
        is_open_weight=model.is_open_weight,
        categories=sorted(category.slug for category in model.categories),
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def serialize_offering(offering: Offering) -> OfferingOut:
    from app.discovery.search import freshness
    return OfferingOut(
        id=offering.id,
        provider_id=offering.provider_id,
        model_id=offering.model_id,
        provider_name=offering.provider.name,
        model_name=offering.model.name,
        slug=offering.slug,
        model_version=offering.model_version,
        api_endpoint=offering.api_endpoint,
        deployment_type=offering.deployment_type.value if offering.deployment_type else None,
        context_window=offering.context_window,
        supported_languages=offering.supported_languages,
        input_price=float(offering.input_price) if offering.input_price is not None else None,
        output_price=float(offering.output_price) if offering.output_price is not None else None,
        pricing_unit=offering.pricing_unit,
        currency=offering.currency,
        free_tier_available=offering.free_tier_available,
        free_tier_type=offering.free_tier_type.value if offering.free_tier_type else None,
        free_tier_conditions=offering.free_tier_conditions,
        requests_per_minute=offering.requests_per_minute,
        tokens_per_minute=offering.tokens_per_minute,
        max_request_tokens=offering.max_request_tokens,
        max_output_tokens=offering.max_output_tokens,
        hardware_requirements=offering.hardware_requirements,
        region_restrictions=offering.region_restrictions,
        tool_calling=offering.tool_calling,
        structured_output=offering.structured_output,
        documentation_url=offering.documentation_url,
        availability_status=offering.availability_status.value if offering.availability_status else None,
        last_verified_at=offering.last_verified_at,
        freshness=freshness(offering.last_verified_at),
        created_at=offering.created_at,
        updated_at=offering.updated_at,
    )


def serialize_snapshot(snapshot: Snapshot) -> SnapshotOut:
    return SnapshotOut(
        id=snapshot.id,
        entity_type=snapshot.entity_type.value,
        entity_id=snapshot.entity_id,
        source_id=snapshot.source_id,
        source_name=snapshot.source.name if snapshot.source else None,
        source_url=snapshot.source.url if snapshot.source else None,
        observed_at=snapshot.observed_at,
        verification_status=snapshot.verification_status.value if snapshot.verification_status else None,
        payload=snapshot.payload,
        notes=snapshot.notes,
    )


def get_snapshots(session: Session, entity_type: SnapshotEntityType, entity_id: int) -> list[SnapshotOut]:
    return [serialize_snapshot(s) for s in repo.snapshots_for_entity(session, entity_type, entity_id)]


# ---------------------------------------------------------------------------
# CRUD (used exclusively by local management commands and tests)
# ---------------------------------------------------------------------------

def _ensure_unique_slug(session: Session, entity: type[T], slug: str, exclude_id: Optional[int] = None) -> None:
    existing = repo.get_by_slug(session, entity, slug)
    if existing is not None and existing.id != exclude_id:
        raise APIError(409, "conflict", f"A {entity.__name__.lower()} with the same natural key already exists.", [{"slug": slug}])


def create_provider(session: Session, data: ProviderCreate, *, commit: bool = True) -> Provider:
    slug = provider_slug(data.name)
    _ensure_unique_slug(session, Provider, slug)
    obj = Provider(
        name=data.name,
        slug=slug,
        description=data.description,
        website_url=data.website_url,
        documentation_url=data.documentation_url,
        signup_url=data.signup_url,
        authentication_type=data.authentication_type,
    )
    repo.save(session, obj, commit=commit)
    return obj


def update_provider(session: Session, provider_id: int, data: ProviderUpdate, *, commit: bool = True) -> Provider:
    provider = repo.get_by_id(session, Provider, provider_id)
    if provider is None:
        raise APIError(404, "not_found", f"Provider {provider_id} was not found.")
    updates = data.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] != provider.name:
        new_slug = provider_slug(updates["name"])
        _ensure_unique_slug(session, Provider, new_slug, exclude_id=provider_id)
        provider.slug = new_slug
    for key, value in updates.items():
        if key != "name":
            setattr(provider, key, value)
    repo.save(session, provider, commit=commit)
    return provider


def delete_provider(session: Session, provider_id: int, *, commit: bool = True) -> dict[str, int]:
    provider = repo.get_by_id(session, Provider, provider_id)
    if provider is None:
        raise APIError(404, "not_found", f"Provider {provider_id} was not found.")
    offering_count = len(provider.offerings)
    from app.discovery.impact import facts, record
    for o in provider.offerings:
        record(session, o, facts(o), removed=True)
    repo.delete(session, provider, commit=commit)
    return {"deleted_providers": 1, "deleted_offerings": offering_count}


def _resolve_categories(session: Session, slugs: Optional[list[str]]) -> Optional[list[Category]]:
    if slugs is None:
        return None
    resolved: list[Category] = []
    for slug in slugs:
        category = repo.get_category_by_slug(session, slug)
        if category is None:
            raise APIError(422, "validation_error", "Unknown category slug.", [{"field": "category_slugs", "value": slug}])
        if category not in resolved:
            resolved.append(category)
    return resolved


def create_model(session: Session, data: ModelCreate, *, commit: bool = True) -> Model:
    slug = model_slug(data.name, data.developer, data.model_family)
    _ensure_unique_slug(session, Model, slug)
    categories = _resolve_categories(session, data.category_slugs)
    obj = Model(
        name=data.name,
        slug=slug,
        model_family=data.model_family,
        description=data.description,
        developer=data.developer,
        supported_modalities=data.supported_modalities,
        capabilities=data.capabilities,
        license=data.license,
        is_open_weight=data.is_open_weight,
        categories=categories or [],
    )
    repo.save(session, obj, commit=commit)
    return obj


def update_model(session: Session, model_id: int, data: ModelUpdate, *, commit: bool = True) -> Model:
    from app.discovery.impact import facts, record
    model = repo.get_by_id(session, Model, model_id)
    if model is None:
        raise APIError(404, "not_found", f"Model {model_id} was not found.")
    updates = data.model_dump(exclude_unset=True)
    before = [(o, facts(o)) for o in model.offerings]
    categories = _resolve_categories(session, updates.pop("category_slugs", None))
    new_slug = model_slug(
        updates.get("name", model.name),
        updates.get("developer", model.developer),
        updates.get("model_family", model.model_family),
    )
    if new_slug != model.slug:
        _ensure_unique_slug(session, Model, new_slug, exclude_id=model_id)
        model.slug = new_slug
    for key, value in updates.items():
        setattr(model, key, value)
    if categories is not None:
        model.categories = categories
    for o, values in before:
        record(session, o, values)
    repo.save(session, model, commit=commit)
    return model


def delete_model(session: Session, model_id: int, *, commit: bool = True) -> dict[str, int]:
    model = repo.get_by_id(session, Model, model_id)
    if model is None:
        raise APIError(404, "not_found", f"Model {model_id} was not found.")
    offering_count = len(model.offerings)
    from app.discovery.impact import facts, record
    for o in model.offerings:
        record(session, o, facts(o), removed=True)
    repo.delete(session, model, commit=commit)
    return {"deleted_models": 1, "deleted_offerings": offering_count}


def _require_provider_and_model(session: Session, provider_id: int, model_id: int) -> tuple[Provider, Model]:
    provider = repo.get_by_id(session, Provider, provider_id)
    if provider is None:
        raise APIError(422, "validation_error", "Unknown provider_id.", [{"field": "provider_id"}])
    model = repo.get_by_id(session, Model, model_id)
    if model is None:
        raise APIError(422, "validation_error", "Unknown model_id.", [{"field": "model_id"}])
    return provider, model


def create_offering(session: Session, data: OfferingCreate, *, commit: bool = True) -> Offering:
    provider, model = _require_provider_and_model(session, data.provider_id, data.model_id)
    slug = offering_slug(provider.slug, model.slug, data.model_version, data.deployment_type)
    _ensure_unique_slug(session, Offering, slug)
    obj = Offering(
        provider_id=provider.id,
        model_id=model.id,
        slug=slug,
        **data.model_dump(exclude={"provider_id", "model_id"}),
    )
    repo.save(session, obj, commit=commit)
    return obj


def update_offering(session: Session, offering_id: int, data: OfferingUpdate, *, commit: bool = True) -> Offering:
    from app.discovery.impact import facts, record
    offering = repo.get_by_id(session, Offering, offering_id)
    if offering is None:
        raise APIError(404, "not_found", f"Offering {offering_id} was not found.")
    updates = data.model_dump(exclude_unset=True)
    before = facts(offering)
    new_slug = offering_slug(
        offering.provider.slug,
        offering.model.slug,
        updates.get("model_version", offering.model_version),
        updates.get("deployment_type", offering.deployment_type),
    )
    if new_slug != offering.slug:
        _ensure_unique_slug(session, Offering, new_slug, exclude_id=offering_id)
        offering.slug = new_slug
    for key, value in updates.items():
        setattr(offering, key, value)
    record(session, offering, before)
    repo.save(session, offering, commit=commit)
    return offering


def delete_offering(session: Session, offering_id: int, *, commit: bool = True) -> dict[str, int]:
    from app.discovery.impact import facts, record
    offering = repo.get_by_id(session, Offering, offering_id)
    if offering is None:
        raise APIError(404, "not_found", f"Offering {offering_id} was not found.")
    record(session, offering, facts(offering), removed=True)
    repo.delete(session, offering, commit=commit)
    return {"deleted_offerings": 1}


def create_source(session: Session, data: SourceCreate, *, commit: bool = True) -> Source:
    existing = session.scalars(select(Source).where(Source.url == data.url)).first()
    if existing is not None:
        raise APIError(409, "conflict", "A source with this URL already exists.", [{"url": data.url}])
    obj = Source(**data.model_dump())
    repo.save(session, obj, commit=commit)
    return obj


def create_snapshot(session: Session, data: SnapshotCreate, *, commit: bool = True) -> Snapshot:
    entity_map = {
        SnapshotEntityType.PROVIDER: Provider,
        SnapshotEntityType.MODEL: Model,
        SnapshotEntityType.OFFERING: Offering,
    }
    entity_cls = entity_map[data.entity_type]
    if repo.get_by_id(session, entity_cls, data.entity_id) is None:
        raise APIError(422, "validation_error", "Snapshot references a missing entity.", [{"field": "entity_id"}])
    if data.source_id is not None and repo.get_by_id(session, Source, data.source_id) is None:
        raise APIError(422, "validation_error", "Snapshot references a missing source.", [{"field": "source_id"}])
    obj = Snapshot(**data.model_dump())
    repo.save(session, obj, commit=commit)
    return obj


# ---------------------------------------------------------------------------
# Search, filtering, sorting and pagination
# ---------------------------------------------------------------------------

@dataclass
class ProviderFilter:
    q: Optional[str] = None
    name: Optional[str] = None
    authentication_type: Optional[AuthenticationType] = None
    sort_by: str = "id"
    sort_order: str = "asc"
    page: int = 1
    page_size: int = 20


@dataclass
class ModelFilter:
    q: Optional[str] = None
    name: Optional[str] = None
    model_family: Optional[str] = None
    developer: Optional[str] = None
    category: Optional[list[str]] = None
    capability: Optional[list[str]] = None
    modality: Optional[list[str]] = None
    open_weight: Optional[bool] = None
    license_term: Optional[str] = None
    sort_by: str = "id"
    sort_order: str = "asc"
    page: int = 1
    page_size: int = 20


@dataclass
class OfferingFilter:
    q: Optional[str] = None
    model_name: Optional[str] = None
    provider_name: Optional[str] = None
    model_id: Optional[int] = None
    provider_id: Optional[int] = None
    category: Optional[list[str]] = None
    capability: Optional[list[str]] = None
    modality: Optional[list[str]] = None
    deployment_type: Optional[DeploymentType] = None
    free_tier: Optional[bool] = None
    free_tier_type: Optional[FreeTierType] = None
    open_weight: Optional[bool] = None
    license_term: Optional[str] = None
    context_window_min: Optional[int] = None
    context_window_max: Optional[int] = None
    language: Optional[list[str]] = None
    max_input_price: Optional[Decimal] = None
    max_output_price: Optional[Decimal] = None
    tool_calling: Optional[bool] = None
    structured_output: Optional[bool] = None
    availability_status: Optional[AvailabilityStatus] = None
    sort_by: str = "id"
    sort_order: str = "asc"
    page: int = 1
    page_size: int = 20


def _sort_rows(rows: list[T], key_fn: Callable[[T], Any], sort_order: str) -> list[T]:
    """Stable sort placing unknown (None) values last in either order."""
    known = [row for row in rows if key_fn(row) is not None]
    unknown = [row for row in rows if key_fn(row) is None]
    known.sort(key=lambda row: row.id)
    known.sort(key=key_fn, reverse=(sort_order == "desc"))
    return known + unknown


def _array_matches(values: Optional[list[str]], candidates: list[str]) -> bool:
    """Case-insensitive overlap between a JSON string array and filter values."""
    if not values:
        return False
    lower_values = {str(v).lower() for v in values}
    return any(candidate.lower() in lower_values for candidate in candidates)


def list_providers(session: Session, filters: ProviderFilter) -> dict[str, Any]:
    validate_sort(filters.sort_by, {"id", "name", "created_at", "updated_at"}, filters.sort_order)  # type: ignore[arg-type]
    stmt = repo.provider_query(
        q=filters.q,
        name=filters.name,
        authentication_type=filters.authentication_type,
    )
    count = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(session.scalars(stmt).all())
    key_map: dict[str, Callable[[Provider], Any]] = {
        "id": lambda r: r.id,
        "name": lambda r: r.name.lower(),
        "created_at": lambda r: r.created_at,
        "updated_at": lambda r: r.updated_at,
    }
    rows = _sort_rows(rows, key_map[filters.sort_by], filters.sort_order)
    start = (filters.page - 1) * filters.page_size
    page_rows = rows[start : start + filters.page_size]
    return build_page_response(
        [serialize_provider(r).model_dump(mode="json") for r in page_rows], count, filters.page, filters.page_size
    )


def list_models(session: Session, filters: ModelFilter) -> dict[str, Any]:
    validate_sort(filters.sort_by, {"id", "name", "model_family", "developer", "created_at", "updated_at"}, filters.sort_order)  # type: ignore[arg-type]
    stmt = repo.model_query(
        q=filters.q,
        name=filters.name,
        model_family=filters.model_family,
        developer=filters.developer,
        category=filters.category,
        open_weight=filters.open_weight,
        license_term=filters.license_term,
    )
    rows = list(session.scalars(stmt).unique().all())
    if filters.capability:
        rows = [r for r in rows if _array_matches(r.capabilities, filters.capability)]
    if filters.modality:
        rows = [r for r in rows if _array_matches(r.supported_modalities, filters.modality)]
    count = len(rows)
    key_map: dict[str, Callable[[Model], Any]] = {
        "id": lambda r: r.id,
        "name": lambda r: r.name.lower(),
        "model_family": lambda r: r.model_family.lower() if r.model_family else None,
        "developer": lambda r: r.developer.lower() if r.developer else None,
        "created_at": lambda r: r.created_at,
        "updated_at": lambda r: r.updated_at,
    }
    rows = _sort_rows(rows, key_map[filters.sort_by], filters.sort_order)
    start = (filters.page - 1) * filters.page_size
    page_rows = rows[start : start + filters.page_size]
    return build_page_response(
        [serialize_model(r).model_dump(mode="json") for r in page_rows], count, filters.page, filters.page_size
    )


def list_offerings(session: Session, filters: OfferingFilter) -> dict[str, Any]:
    validate_sort(
        filters.sort_by,
        {"id", "model_name", "provider_name", "context_window", "input_price", "output_price", "last_verified_at", "created_at"},
        filters.sort_order,  # type: ignore[arg-type]
    )
    stmt = repo.offering_query(
        q=filters.q,
        model_name=filters.model_name,
        provider_name=filters.provider_name,
        model_id=filters.model_id,
        provider_id=filters.provider_id,
        category=filters.category,
        deployment_type=filters.deployment_type,
        free_tier=filters.free_tier,
        free_tier_type=filters.free_tier_type,
        open_weight=filters.open_weight,
        license_term=filters.license_term,
        context_window_min=filters.context_window_min,
        context_window_max=filters.context_window_max,
        max_input_price=filters.max_input_price,
        max_output_price=filters.max_output_price,
        tool_calling=filters.tool_calling,
        structured_output=filters.structured_output,
        availability_status=filters.availability_status,
    )
    if not (filters.capability or filters.modality or filters.language):
        count = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        column = {"provider_name": func.lower(Provider.name), "model_name": func.lower(Model.name)}.get(filters.sort_by)
        if column is None:
            column = getattr(Offering, filters.sort_by)  # allowlisted above
        order = column.desc() if filters.sort_order == "desc" else column.asc()
        stmt = stmt.order_by(order.nulls_last(), Offering.id).offset((filters.page-1)*filters.page_size).limit(filters.page_size)
        return build_page_response([serialize_offering(r).model_dump(mode="json") for r in session.scalars(stmt).unique()],
                                   count, filters.page, filters.page_size)
    rows = list(session.scalars(stmt).unique().all())
    if filters.capability:
        rows = [r for r in rows if _array_matches(r.model.capabilities, filters.capability)]
    if filters.modality:
        rows = [r for r in rows if _array_matches(r.model.supported_modalities, filters.modality)]
    if filters.language:
        rows = [r for r in rows if _array_matches(r.supported_languages, filters.language)]
    count = len(rows)
    key_map: dict[str, Callable[[Offering], Any]] = {
        "id": lambda r: r.id,
        "model_name": lambda r: r.model.name.lower(),
        "provider_name": lambda r: r.provider.name.lower(),
        "context_window": lambda r: r.context_window,
        "input_price": lambda r: float(r.input_price) if r.input_price is not None else None,
        "output_price": lambda r: float(r.output_price) if r.output_price is not None else None,
        "last_verified_at": lambda r: r.last_verified_at,
        "created_at": lambda r: r.created_at,
    }
    rows = _sort_rows(rows, key_map[filters.sort_by], filters.sort_order)
    start = (filters.page - 1) * filters.page_size
    page_rows = rows[start : start + filters.page_size]
    return build_page_response(
        [serialize_offering(r).model_dump(mode="json") for r in page_rows], count, filters.page, filters.page_size
    )


def get_provider_or_404(session: Session, provider_id: int) -> Provider:
    provider = repo.get_by_id(session, Provider, provider_id)
    if provider is None:
        raise APIError(404, "not_found", f"Provider {provider_id} was not found.")
    return provider


def get_model_or_404(session: Session, model_id: int) -> Model:
    model = repo.get_by_id(session, Model, model_id)
    if model is None:
        raise APIError(404, "not_found", f"Model {model_id} was not found.")
    return model


def get_offering_or_404(session: Session, offering_id: int) -> Offering:
    offering = repo.get_by_id(session, Offering, offering_id)
    if offering is None:
        raise APIError(404, "not_found", f"Offering {offering_id} was not found.")
    return offering
