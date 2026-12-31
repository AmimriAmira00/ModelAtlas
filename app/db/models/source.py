"""Source entity: provenance record for catalog information."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import SourceType, VerificationStatus
from app.db.base import Base, TimestampMixin, enum_column

if TYPE_CHECKING:
    from app.db.models.snapshot import Snapshot


class Source(Base, TimestampMixin):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False, unique=True, index=True)
    source_type: Mapped[Optional[SourceType]] = mapped_column(
        enum_column(SourceType, "source_type"), nullable=True
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retrieved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_status: Mapped[Optional[VerificationStatus]] = mapped_column(
        enum_column(VerificationStatus, "source_verification_status"), nullable=True, index=True
    )

    snapshots: Mapped[list[Snapshot]] = relationship("Snapshot", back_populates="source")

    def __repr__(self) -> str:
        return f"Source(id={self.id!r}, url={self.url!r})"
