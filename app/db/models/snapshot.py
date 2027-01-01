"""Snapshot entity: historical metadata observations with source provenance."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import SnapshotEntityType, VerificationStatus
from app.db.base import Base, TimestampMixin, enum_column, json_column

if TYPE_CHECKING:
    from app.db.models.source import Source


class Snapshot(Base, TimestampMixin):
    __tablename__ = "snapshots"
    __table_args__ = (
        Index("ix_snapshots_entity", "entity_type", "entity_id", "observed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    entity_type: Mapped[SnapshotEntityType] = mapped_column(
        enum_column(SnapshotEntityType, "snapshot_entity_type", nullable=False), nullable=False
    )
    # Polymorphic reference to providers.id, models.id or offerings.id.
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    source_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    observed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_status: Mapped[Optional[VerificationStatus]] = mapped_column(
        enum_column(VerificationStatus, "snapshot_verification_status"), nullable=True, index=True
    )
    payload: Mapped[Optional[Any]] = mapped_column(json_column(), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    source: Mapped[Optional[Source]] = relationship("Source", back_populates="snapshots")

    def __repr__(self) -> str:
        return f"Snapshot(id={self.id!r}, entity={self.entity_type}:{self.entity_id})"
