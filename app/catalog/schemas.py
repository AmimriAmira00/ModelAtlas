"""Pydantic schemas for catalog inputs and API responses."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.community.security import assert_no_secrets

from app.core.enums import (
    AuthenticationType,
    AvailabilityStatus,
    DeploymentType,
    FreeTierType,
    SnapshotEntityType,
    SourceType,
    VerificationStatus,
)


def validate_http_url(value: Optional[str]) -> Optional[str]:
    if value is None or value == "":
        return None
    if not (value.startswith("https://") or value.startswith("http://")):
        raise ValueError("URL must start with http:// or https://")
    url = urlsplit(value)
    if not url.hostname or url.username is not None or url.password is not None or "\\" in value:
        raise ValueError("Catalog URLs require a hostname and must not include credentials.")
    return value


def validate_string_list(value: Optional[list[str]]) -> Optional[list[str]]:
    if value is None:
        return None
    cleaned = [item.strip() for item in value if isinstance(item, str) and item.strip()]
    return cleaned or None


class BaseWriteSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @model_validator(mode="before")
    @classmethod
    def reject_secret_content(cls, data: Any) -> Any:
        assert_no_secrets(data, label="public catalog")
        return data


class ProviderCreate(BaseWriteSchema):
    name: str = Field(min_length=1, max_length=160)
    description: Optional[str] = None
    website_url: Optional[str] = None
    documentation_url: Optional[str] = None
    signup_url: Optional[str] = None
    authentication_type: Optional[AuthenticationType] = None

    @field_validator("website_url", "documentation_url", "signup_url")
    @classmethod
    def check_url(cls, value: Optional[str]) -> Optional[str]:
        return validate_http_url(value)


class ProviderUpdate(BaseWriteSchema):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = None
    website_url: Optional[str] = None
    documentation_url: Optional[str] = None
    signup_url: Optional[str] = None
    authentication_type: Optional[AuthenticationType] = None

    @field_validator("website_url", "documentation_url", "signup_url")
    @classmethod
    def check_url(cls, value: Optional[str]) -> Optional[str]:
        return validate_http_url(value)


class ModelCreate(BaseWriteSchema):
    name: str = Field(min_length=1, max_length=200)
    model_family: Optional[str] = Field(default=None, max_length=160)
    description: Optional[str] = None
    developer: Optional[str] = Field(default=None, max_length=160)
    supported_modalities: Optional[list[str]] = None
    capabilities: Optional[list[str]] = None
    license: Optional[str] = Field(default=None, max_length=160)
    is_open_weight: Optional[bool] = None
    category_slugs: Optional[list[str]] = None

    @field_validator("supported_modalities", "capabilities", "category_slugs")
    @classmethod
    def check_list(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        return validate_string_list(value)


class ModelUpdate(BaseWriteSchema):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    model_family: Optional[str] = Field(default=None, max_length=160)
    description: Optional[str] = None
    developer: Optional[str] = Field(default=None, max_length=160)
    supported_modalities: Optional[list[str]] = None
    capabilities: Optional[list[str]] = None
    license: Optional[str] = Field(default=None, max_length=160)
    is_open_weight: Optional[bool] = None
    category_slugs: Optional[list[str]] = None

    @field_validator("supported_modalities", "capabilities", "category_slugs")
    @classmethod
    def check_list(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        return validate_string_list(value)


class OfferingCreate(BaseWriteSchema):
    provider_id: int = Field(ge=1)
    model_id: int = Field(ge=1)
    model_version: Optional[str] = Field(default=None, max_length=120)
    api_endpoint: Optional[str] = None
    deployment_type: Optional[DeploymentType] = None
    context_window: Optional[int] = Field(default=None, ge=1)
    supported_languages: Optional[list[str]] = None
    input_price: Optional[Decimal] = Field(default=None, ge=0)
    output_price: Optional[Decimal] = Field(default=None, ge=0)
    pricing_unit: Optional[str] = Field(default=None, max_length=80)
    currency: Optional[str] = Field(default=None, max_length=8)
    free_tier_available: Optional[bool] = None
    free_tier_type: Optional[FreeTierType] = None
    free_tier_conditions: Optional[str] = None
    requests_per_minute: Optional[int] = Field(default=None, ge=0)
    tokens_per_minute: Optional[int] = Field(default=None, ge=0)
    max_request_tokens: Optional[int] = Field(default=None, ge=1)
    max_output_tokens: Optional[int] = Field(default=None, ge=1)
    hardware_requirements: Optional[str] = None
    region_restrictions: Optional[list[str]] = None
    tool_calling: Optional[bool] = None
    structured_output: Optional[bool] = None
    documentation_url: Optional[str] = None
    availability_status: Optional[AvailabilityStatus] = None
    last_verified_at: Optional[datetime] = None

    @field_validator("api_endpoint", "documentation_url")
    @classmethod
    def check_url(cls, value: Optional[str]) -> Optional[str]:
        return validate_http_url(value)

    @field_validator("supported_languages", "region_restrictions")
    @classmethod
    def check_list(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        return validate_string_list(value)


class OfferingUpdate(BaseWriteSchema):
    model_version: Optional[str] = Field(default=None, max_length=120)
    api_endpoint: Optional[str] = None
    deployment_type: Optional[DeploymentType] = None
    context_window: Optional[int] = Field(default=None, ge=1)
    supported_languages: Optional[list[str]] = None
    input_price: Optional[Decimal] = Field(default=None, ge=0)
    output_price: Optional[Decimal] = Field(default=None, ge=0)
    pricing_unit: Optional[str] = Field(default=None, max_length=80)
    currency: Optional[str] = Field(default=None, max_length=8)
    free_tier_available: Optional[bool] = None
    free_tier_type: Optional[FreeTierType] = None
    free_tier_conditions: Optional[str] = None
    requests_per_minute: Optional[int] = Field(default=None, ge=0)
    tokens_per_minute: Optional[int] = Field(default=None, ge=0)
    max_request_tokens: Optional[int] = Field(default=None, ge=1)
    max_output_tokens: Optional[int] = Field(default=None, ge=1)
    hardware_requirements: Optional[str] = None
    region_restrictions: Optional[list[str]] = None
    tool_calling: Optional[bool] = None
    structured_output: Optional[bool] = None
    documentation_url: Optional[str] = None
    availability_status: Optional[AvailabilityStatus] = None
    last_verified_at: Optional[datetime] = None

    @field_validator("api_endpoint", "documentation_url")
    @classmethod
    def check_url(cls, value: Optional[str]) -> Optional[str]:
        return validate_http_url(value)

    @field_validator("supported_languages", "region_restrictions")
    @classmethod
    def check_list(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        return validate_string_list(value)


class SourceCreate(BaseWriteSchema):
    name: str = Field(min_length=1, max_length=200)
    url: str = Field(min_length=1, max_length=500)
    source_type: Optional[SourceType] = None
    description: Optional[str] = None
    retrieved_at: Optional[datetime] = None
    verification_status: Optional[VerificationStatus] = None

    @field_validator("url")
    @classmethod
    def check_url(cls, value: str) -> str:
        return validate_http_url(value) or value


class SnapshotCreate(BaseWriteSchema):
    entity_type: SnapshotEntityType
    entity_id: int = Field(ge=1)
    source_id: Optional[int] = Field(default=None, ge=1)
    observed_at: Optional[datetime] = None
    verification_status: Optional[VerificationStatus] = None
    payload: Optional[dict[str, Any]] = None
    notes: Optional[str] = None


class ProviderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    description: Optional[str] = None
    website_url: Optional[str] = None
    documentation_url: Optional[str] = None
    signup_url: Optional[str] = None
    authentication_type: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    description: Optional[str] = None


class ModelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    model_family: Optional[str] = None
    description: Optional[str] = None
    developer: Optional[str] = None
    supported_modalities: Optional[list[str]] = None
    capabilities: Optional[list[str]] = None
    license: Optional[str] = None
    is_open_weight: Optional[bool] = None
    categories: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class OfferingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    freshness: str = "unknown"

    id: int
    provider_id: int
    model_id: int
    provider_name: str
    model_name: str
    slug: str
    model_version: Optional[str] = None
    api_endpoint: Optional[str] = None
    deployment_type: Optional[str] = None
    context_window: Optional[int] = None
    supported_languages: Optional[list[str]] = None
    input_price: Optional[float] = None
    output_price: Optional[float] = None
    pricing_unit: Optional[str] = None
    currency: Optional[str] = None
    free_tier_available: Optional[bool] = None
    free_tier_type: Optional[str] = None
    free_tier_conditions: Optional[str] = None
    requests_per_minute: Optional[int] = None
    tokens_per_minute: Optional[int] = None
    max_request_tokens: Optional[int] = None
    max_output_tokens: Optional[int] = None
    hardware_requirements: Optional[str] = None
    region_restrictions: Optional[list[str]] = None
    tool_calling: Optional[bool] = None
    structured_output: Optional[bool] = None
    documentation_url: Optional[str] = None
    availability_status: Optional[str] = None
    last_verified_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    url: str
    source_type: Optional[str] = None
    description: Optional[str] = None
    retrieved_at: Optional[datetime] = None
    verification_status: Optional[str] = None


class SnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    entity_type: str
    entity_id: int
    source_id: Optional[int] = None
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    observed_at: Optional[datetime] = None
    verification_status: Optional[str] = None
    payload: Optional[dict[str, Any]] = None
    notes: Optional[str] = None


class ProviderDetailOut(ProviderOut):
    snapshots: list[SnapshotOut] = Field(default_factory=list)


class ModelDetailOut(ModelOut):
    snapshots: list[SnapshotOut] = Field(default_factory=list)


class OfferingDetailOut(OfferingOut):
    snapshots: list[SnapshotOut] = Field(default_factory=list)
