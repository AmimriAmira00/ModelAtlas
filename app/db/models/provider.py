"""Provider entity: an organization or runtime exposing AI APIs/models."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import AuthenticationType
from app.db.base import Base, TimestampMixin, enum_column

if TYPE_CHECKING:
    from app.db.models.offering import Offering


class Provider(Base, TimestampMixin):
    __tablename__ = "providers"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(180), nullable=False, unique=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    website_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    documentation_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    signup_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    authentication_type: Mapped[Optional[AuthenticationType]] = mapped_column(
        enum_column(AuthenticationType, "authentication_type"), nullable=True
    )

    offerings: Mapped[list[Offering]] = relationship(
        "Offering", back_populates="provider", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"Provider(id={self.id!r}, name={self.name!r})"
