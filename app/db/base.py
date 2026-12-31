"""Declarative base and portable DB type helpers."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, Enum, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def json_column() -> JSON:
    """JSONB on PostgreSQL, plain JSON on SQLite (used for local testing)."""
    return JSON().with_variant(JSONB(), "postgresql")


def enum_column(enum_type: type, name: str, nullable: bool = True):
    """Portable string-backed enum with a database CHECK constraint."""
    return Enum(
        enum_type,
        name=name,
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        nullable=nullable,
        length=40,
        values_callable=lambda enum: [member.value for member in enum],
    )


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
