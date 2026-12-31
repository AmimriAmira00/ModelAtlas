"""Database access layer for catalog entities.

Business validation, JSON-array matching, sorting and pagination live in
``app.catalog.services``; this module only builds queries and persists rows.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.enums import (
    AuthenticationType,
    AvailabilityStatus,
    DeploymentType,
    FreeTierType,
    SnapshotEntityType,
)
from app.db.models import Category, Model, Offering, Provider, Snapshot, Source

T = TypeVar("T")


def get_by_id(session: Session, entity: type[T], entity_id: int) -> Optional[T]:
    return session.get(entity, entity_id)


def get_by_slug(session: Session, entity: type[T], slug: str) -> Optional[T]:
    return session.scalars(select(entity).where(entity.slug == slug)).first()


def save(session: Session, obj: T, *, commit: bool = False) -> T:
    session.add(obj)
    session.flush()
    if commit:
        session.commit()
    return obj


def delete(session: Session, obj: Any, *, commit: bool = False) -> None:
    session.delete(obj)
    session.flush()
    if commit:
        session.commit()


def commit(session: Session) -> None:
    session.commit()


def list_categories(session: Session) -> list[Category]:
    return list(session.scalars(select(Category).order_by(Category.name)).all())


def get_category_by_slug(session: Session, slug: str) -> Optional[Category]:
    return session.scalars(select(Category).where(Category.slug == slug)).first()


def _ilike_contains(column: Any, term: str) -> Any:
    return func.lower(column).contains(term.lower())


def provider_query(
    *,
    q: Optional[str] = None,
    name: Optional[str] = None,
    authentication_type: Optional[AuthenticationType] = None,
) -> Select[tuple[Provider]]:
    stmt = select(Provider)
    if q:
        pattern = q.lower()
        stmt = stmt.where(
            func.lower(Provider.name).contains(pattern)
            | func.lower(func.coalesce(Provider.description, "")).contains(pattern)
        )
    if name:
        stmt = stmt.where(_ilike_contains(Provider.name, name))
    if authentication_type:
        stmt = stmt.where(Provider.authentication_type == authentication_type)
    return stmt


def model_query(
    *,
    q: Optional[str] = None,
    name: Optional[str] = None,
    model_family: Optional[str] = None,
    developer: Optional[str] = None,
    category: Optional[list[str]] = None,
    open_weight: Optional[bool] = None,
    license_term: Optional[str] = None,
) -> Select[tuple[Model]]:
    stmt = select(Model).options(joinedload(Model.categories))
    if q:
        pattern = q.lower()
        stmt = stmt.where(
            func.lower(Model.name).contains(pattern)
            | func.lower(func.coalesce(Model.model_family, "")).contains(pattern)
            | func.lower(func.coalesce(Model.developer, "")).contains(pattern)
            | func.lower(func.coalesce(Model.description, "")).contains(pattern)
        )
    if name:
        stmt = stmt.where(_ilike_contains(Model.name, name))
    if model_family:
        stmt = stmt.where(_ilike_contains(Model.model_family, model_family))
    if developer:
        stmt = stmt.where(_ilike_contains(Model.developer, developer))
    if category:
        stmt = stmt.where(Model.categories.any(Category.slug.in_(category)))
    if open_weight is not None:
        stmt = stmt.where(Model.is_open_weight.is_(open_weight))
    if license_term:
        stmt = stmt.where(_ilike_contains(Model.license, license_term))
    return stmt


def offering_query(
    *,
    q: Optional[str] = None,
    model_name: Optional[str] = None,
    provider_name: Optional[str] = None,
    model_id: Optional[int] = None,
    provider_id: Optional[int] = None,
    category: Optional[list[str]] = None,
    deployment_type: Optional[DeploymentType] = None,
    free_tier: Optional[bool] = None,
    free_tier_type: Optional[FreeTierType] = None,
    open_weight: Optional[bool] = None,
    license_term: Optional[str] = None,
    context_window_min: Optional[int] = None,
    context_window_max: Optional[int] = None,
    max_input_price: Optional[Decimal] = None,
    max_output_price: Optional[Decimal] = None,
    tool_calling: Optional[bool] = None,
    structured_output: Optional[bool] = None,
    availability_status: Optional[AvailabilityStatus] = None,
) -> Select[tuple[Offering]]:
    stmt = select(Offering).join(Provider, Offering.provider_id == Provider.id).join(
        Model, Offering.model_id == Model.id
    ).options(joinedload(Offering.provider), joinedload(Offering.model).joinedload(Model.categories))
    if q:
        pattern = q.lower()
        stmt = stmt.where(
            func.lower(Model.name).contains(pattern)
            | func.lower(Provider.name).contains(pattern)
            | func.lower(func.coalesce(Model.model_family, "")).contains(pattern)
            | func.lower(func.coalesce(Offering.model_version, "")).contains(pattern)
        )
    if model_name:
        stmt = stmt.where(_ilike_contains(Model.name, model_name))
    if provider_name:
        stmt = stmt.where(_ilike_contains(Provider.name, provider_name))
    if model_id is not None:
        stmt = stmt.where(Offering.model_id == model_id)
    if provider_id is not None:
        stmt = stmt.where(Offering.provider_id == provider_id)
    if model_id is not None:
        stmt = stmt.where(Offering.model_id == model_id)
    if provider_id is not None:
        stmt = stmt.where(Offering.provider_id == provider_id)
    if category:
        stmt = stmt.where(Model.categories.any(Category.slug.in_(category)))
    if deployment_type:
        stmt = stmt.where(Offering.deployment_type == deployment_type)
    if free_tier is not None:
        stmt = stmt.where(Offering.free_tier_available.is_(free_tier))
    if free_tier_type:
        stmt = stmt.where(Offering.free_tier_type == free_tier_type)
    if open_weight is not None:
        stmt = stmt.where(Model.is_open_weight.is_(open_weight))
    if license_term:
        stmt = stmt.where(_ilike_contains(Model.license, license_term))
    if context_window_min is not None:
        stmt = stmt.where(Offering.context_window >= context_window_min)
    if context_window_max is not None:
        stmt = stmt.where(Offering.context_window <= context_window_max)
    if max_input_price is not None:
        stmt = stmt.where(Offering.input_price <= max_input_price)
    if max_output_price is not None:
        stmt = stmt.where(Offering.output_price <= max_output_price)
    if tool_calling is not None:
        stmt = stmt.where(Offering.tool_calling.is_(tool_calling))
    if structured_output is not None:
        stmt = stmt.where(Offering.structured_output.is_(structured_output))
    if availability_status:
        stmt = stmt.where(Offering.availability_status == availability_status)
    return stmt


def snapshots_for_entity(
    session: Session, entity_type: SnapshotEntityType, entity_id: int
) -> list[Snapshot]:
    stmt = (
        select(Snapshot)
        .where(Snapshot.entity_type == entity_type, Snapshot.entity_id == entity_id)
        .order_by(Snapshot.observed_at.desc(), Snapshot.id.desc())
        .options(joinedload(Snapshot.source))
    )
    return list(session.scalars(stmt).all())


def list_sources(session: Session) -> list[Source]:
    return list(session.scalars(select(Source).order_by(Source.name)).all())
