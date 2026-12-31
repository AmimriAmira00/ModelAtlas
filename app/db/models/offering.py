"""Offering entity: a specific model made available by a provider/deployment."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import AvailabilityStatus, DeploymentType, FreeTierType
from app.db.base import Base, TimestampMixin, enum_column, json_column

if TYPE_CHECKING:
    from app.db.models.model import Model
    from app.db.models.provider import Provider


class Offering(Base, TimestampMixin):
    __tablename__ = "offerings"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("providers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_id: Mapped[int] = mapped_column(
        ForeignKey("models.id", ondelete="CASCADE"), nullable=False, index=True
    )
    slug: Mapped[str] = mapped_column(String(260), nullable=False, unique=True, index=True)
    model_version: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    api_endpoint: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    deployment_type: Mapped[Optional[DeploymentType]] = mapped_column(
        enum_column(DeploymentType, "deployment_type"), nullable=True, index=True
    )

    context_window: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    supported_languages: Mapped[Optional[Any]] = mapped_column(json_column(), nullable=True)

    input_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 8), nullable=True)
    output_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 8), nullable=True)
    pricing_unit: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    currency: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)

    # NULL means unknown; True/False only when explicitly verified.
    free_tier_available: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True, index=True)
    free_tier_type: Mapped[Optional[FreeTierType]] = mapped_column(
        enum_column(FreeTierType, "free_tier_type"), nullable=True, index=True
    )
    free_tier_conditions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    requests_per_minute: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    tokens_per_minute: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_request_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_output_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    hardware_requirements: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    region_restrictions: Mapped[Optional[Any]] = mapped_column(json_column(), nullable=True)

    tool_calling: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    structured_output: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    documentation_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    availability_status: Mapped[Optional[AvailabilityStatus]] = mapped_column(
        enum_column(AvailabilityStatus, "availability_status"), nullable=True, index=True
    )
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    provider: Mapped[Provider] = relationship("Provider", back_populates="offerings")
    model: Mapped[Model] = relationship("Model", back_populates="offerings")

    def __repr__(self) -> str:
        return f"Offering(id={self.id!r}, provider_id={self.provider_id!r}, model_id={self.model_id!r})"
