"""Public read-only REST endpoints under /api/v1."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.catalog import repositories as repo
from app.catalog import services
from app.catalog.schemas import (
    CategoryOut,
    ModelDetailOut,
    OfferingDetailOut,
    ProviderDetailOut,
)
from app.core.enums import (
    AuthenticationType,
    AvailabilityStatus,
    DeploymentType,
    FreeTierType,
    SnapshotEntityType,
)
from app.core.pagination import SortOrder, build_page_response, parse_csv_filter, parse_pagination
from app.db.session import get_db

router = APIRouter(prefix="/api/v1", tags=["catalog"])

PageParams = Annotated[tuple[int, int], Depends(parse_pagination)]


@router.get("/categories", response_model=dict)
def get_categories(db: Session = Depends(get_db)) -> dict:
    categories = [CategoryOut.model_validate(c) for c in repo.list_categories(db)]
    return build_page_response(categories, len(categories), 1, max(len(categories), 1))


@router.get("/providers", response_model=dict)
def get_providers(
    page_params: PageParams,
    q: Optional[str] = Query(default=None, description="Free text in name or description."),
    name: Optional[str] = Query(default=None, description="Case-insensitive partial provider name."),
    authentication_type: Optional[AuthenticationType] = None,
    sort_by: str = Query(default="id"),
    sort_order: SortOrder = SortOrder.ASC,
    db: Session = Depends(get_db),
) -> dict:
    page, page_size = page_params
    return services.list_providers(
        db,
        services.ProviderFilter(
            q=q,
            name=name,
            authentication_type=authentication_type,
            sort_by=sort_by,
            sort_order=sort_order.value,
            page=page,
            page_size=page_size,
        ),
    )


@router.get("/providers/{provider_id}", response_model=ProviderDetailOut)
def get_provider(provider_id: int, db: Session = Depends(get_db)) -> ProviderDetailOut:
    provider = services.get_provider_or_404(db, provider_id)
    return ProviderDetailOut(
        **services.serialize_provider(provider).model_dump(),
        snapshots=services.get_snapshots(db, SnapshotEntityType.PROVIDER, provider.id),
    )


@router.get("/models", response_model=dict)
def get_models(
    page_params: PageParams,
    q: Optional[str] = None,
    name: Optional[str] = None,
    model_family: Optional[str] = None,
    developer: Optional[str] = None,
    category: Optional[str] = Query(default=None, description="Comma-separated category slugs."),
    capability: Optional[str] = Query(default=None, description="Comma-separated capability slugs."),
    modality: Optional[str] = Query(default=None, description="Comma-separated modalities."),
    open_weight: Optional[bool] = None,
    license: Optional[str] = Query(default=None, description="Case-insensitive partial license name."),
    sort_by: str = Query(default="id"),
    sort_order: SortOrder = SortOrder.ASC,
    db: Session = Depends(get_db),
) -> dict:
    page, page_size = page_params
    return services.list_models(
        db,
        services.ModelFilter(
            q=q,
            name=name,
            model_family=model_family,
            developer=developer,
            category=parse_csv_filter(category),
            capability=parse_csv_filter(capability),
            modality=parse_csv_filter(modality),
            open_weight=open_weight,
            license_term=license,
            sort_by=sort_by,
            sort_order=sort_order.value,
            page=page,
            page_size=page_size,
        ),
    )


@router.get("/models/{model_id}", response_model=ModelDetailOut)
def get_model(model_id: int, db: Session = Depends(get_db)) -> ModelDetailOut:
    model = services.get_model_or_404(db, model_id)
    return ModelDetailOut(
        **services.serialize_model(model).model_dump(),
        snapshots=services.get_snapshots(db, SnapshotEntityType.MODEL, model.id),
    )


@router.get("/offerings", response_model=dict)
def get_offerings(
    page_params: PageParams,
    q: Optional[str] = None,
    model_name: Optional[str] = None,
    provider_name: Optional[str] = None,
    model_id: Optional[int] = Query(default=None, ge=1),
    provider_id: Optional[int] = Query(default=None, ge=1),
    category: Optional[str] = Query(default=None, description="Comma-separated category slugs."),
    capability: Optional[str] = Query(default=None, description="Comma-separated capability slugs."),
    modality: Optional[str] = Query(default=None, description="Comma-separated modalities."),
    deployment_type: Optional[DeploymentType] = None,
    free_tier: Optional[bool] = Query(default=None, description="Permanent/usage-limited free API tier."),
    free_tier_type: Optional[FreeTierType] = Query(default=None, description="Distinguishes free tiers, trials, credits and local execution."),
    open_weight: Optional[bool] = None,
    license: Optional[str] = None,
    context_window_min: Optional[int] = Query(default=None, ge=1),
    context_window_max: Optional[int] = Query(default=None, ge=1),
    language: Optional[str] = Query(default=None, description="Comma-separated language codes or names."),
    max_input_price: Optional[Decimal] = Query(default=None, ge=0),
    max_output_price: Optional[Decimal] = Query(default=None, ge=0),
    tool_calling: Optional[bool] = None,
    structured_output: Optional[bool] = None,
    availability_status: Optional[AvailabilityStatus] = None,
    sort_by: str = Query(default="id"),
    sort_order: SortOrder = SortOrder.ASC,
    db: Session = Depends(get_db),
) -> dict:
    page, page_size = page_params
    return services.list_offerings(
        db,
        services.OfferingFilter(
            q=q,
            model_name=model_name,
            provider_name=provider_name,
            model_id=model_id,
            provider_id=provider_id,
            category=parse_csv_filter(category),
            capability=parse_csv_filter(capability),
            modality=parse_csv_filter(modality),
            deployment_type=deployment_type,
            free_tier=free_tier,
            free_tier_type=free_tier_type,
            open_weight=open_weight,
            license_term=license,
            context_window_min=context_window_min,
            context_window_max=context_window_max,
            language=parse_csv_filter(language),
            max_input_price=max_input_price,
            max_output_price=max_output_price,
            tool_calling=tool_calling,
            structured_output=structured_output,
            availability_status=availability_status,
            sort_by=sort_by,
            sort_order=sort_order.value,
            page=page,
            page_size=page_size,
        ),
    )


@router.get("/offerings/{offering_id}", response_model=OfferingDetailOut)
def get_offering(offering_id: int, db: Session = Depends(get_db)) -> OfferingDetailOut:
    offering = services.get_offering_or_404(db, offering_id)
    return OfferingDetailOut(
        **services.serialize_offering(offering).model_dump(),
        snapshots=services.get_snapshots(db, SnapshotEntityType.OFFERING, offering.id),
    )
