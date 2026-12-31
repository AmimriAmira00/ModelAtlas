"""Authenticated administrator catalog write endpoints.

All business logic delegates to app.catalog.services, the same layer used by the local CLI.
Regular users receive 403; unauthenticated requests receive 401.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import get_current_admin
from app.catalog import services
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
    SourceOut,
)
from app.db.models.user import User
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/admin", tags=["admin-catalog"])


@router.post("/providers", response_model=ProviderOut, status_code=201)
def create_provider(payload: ProviderCreate, _admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return services.serialize_provider(services.create_provider(db, payload))


@router.patch("/providers/{provider_id}", response_model=ProviderOut)
def update_provider(provider_id: int, payload: ProviderUpdate, _admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return services.serialize_provider(services.update_provider(db, provider_id, payload))


@router.delete("/providers/{provider_id}")
def delete_provider(provider_id: int, _admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return services.delete_provider(db, provider_id)


@router.post("/models", response_model=ModelOut, status_code=201)
def create_model(payload: ModelCreate, _admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return services.serialize_model(services.create_model(db, payload))


@router.patch("/models/{model_id}", response_model=ModelOut)
def update_model(model_id: int, payload: ModelUpdate, _admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return services.serialize_model(services.update_model(db, model_id, payload))


@router.delete("/models/{model_id}")
def delete_model(model_id: int, _admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return services.delete_model(db, model_id)


@router.post("/offerings", response_model=OfferingOut, status_code=201)
def create_offering(payload: OfferingCreate, _admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return services.serialize_offering(services.create_offering(db, payload))


@router.patch("/offerings/{offering_id}", response_model=OfferingOut)
def update_offering(offering_id: int, payload: OfferingUpdate, _admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return services.serialize_offering(services.update_offering(db, offering_id, payload))


@router.delete("/offerings/{offering_id}")
def delete_offering(offering_id: int, _admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return services.delete_offering(db, offering_id)


@router.post("/sources", response_model=SourceOut, status_code=201)
def create_source(payload: SourceCreate, _admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return SourceOut.model_validate(services.create_source(db, payload))


@router.post("/snapshots", response_model=SnapshotOut, status_code=201)
def create_snapshot(payload: SnapshotCreate, _admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    return services.serialize_snapshot(services.create_snapshot(db, payload))
