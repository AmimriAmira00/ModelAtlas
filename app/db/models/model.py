"""Model entity: a distinct AI model independent of any provider."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, json_column
from app.db.models.category import model_categories

if TYPE_CHECKING:
    from app.db.models.category import Category
    from app.db.models.offering import Offering


class Model(Base, TimestampMixin):
    __tablename__ = "models"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(220), nullable=False, unique=True, index=True)
    model_family: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    developer: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    supported_modalities: Mapped[Optional[Any]] = mapped_column(json_column(), nullable=True)
    capabilities: Mapped[Optional[Any]] = mapped_column(json_column(), nullable=True)
    license: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    # NULL means unknown; never coerce unknown to False.
    is_open_weight: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)

    categories: Mapped[list[Category]] = relationship(
        "Category", secondary=model_categories, back_populates="models"
    )
    offerings: Mapped[list[Offering]] = relationship(
        "Offering", back_populates="model", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"Model(id={self.id!r}, name={self.name!r})"
