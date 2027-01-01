"""Public retrieval index, durable collection state and private alert delivery."""
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, JSON, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, json_column


class SearchDocument(Base):
    __tablename__ = "search_documents"
    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    model_version: Mapped[str] = mapped_column(String(160), index=True)
    embedding: Mapped[list] = mapped_column(Vector(768).with_variant(JSON(), "sqlite"))
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RefreshJob(Base):
    __tablename__ = "refresh_jobs"
    source: Mapped[str] = mapped_column(String(80), primary_key=True)
    next_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(String(80))
    lease: Mapped[str | None] = mapped_column(String(40))


class Observation(Base):
    __tablename__ = "catalog_observations"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(80), index=True)
    external_id: Mapped[str] = mapped_column(String(260), index=True)
    offering_id: Mapped[int | None] = mapped_column(index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(24), index=True)
    reason: Mapped[str] = mapped_column(String(100))
    previous: Mapped[dict] = mapped_column(json_column())
    proposed: Mapped[dict] = mapped_column(json_column())


class AlertPreference(Base):
    __tablename__ = "alert_preferences"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    in_app: Mapped[bool] = mapped_column(default=False)
    email: Mapped[bool] = mapped_column(default=False)


class ChangeAlert(Base):
    __tablename__ = "change_alerts"
    __table_args__ = (UniqueConstraint("user_id", "observation_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    observation_id: Mapped[int] = mapped_column(ForeignKey("catalog_observations.id", ondelete="CASCADE"))
    impact: Mapped[dict] = mapped_column(json_column())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    read: Mapped[bool] = mapped_column(default=False)
    in_app: Mapped[bool]
    delivery: Mapped[str] = mapped_column(String(16))
