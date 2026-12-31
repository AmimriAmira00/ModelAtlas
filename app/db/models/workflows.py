"""Private, append-only architecture snapshots. Catalog references are historical IDs."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, ForeignKeyConstraint, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, json_column


class Workflow(Base):
    __tablename__ = "workflows"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))


class WorkflowVersion(Base):
    __tablename__ = "workflow_versions"
    __table_args__ = (UniqueConstraint("workflow_id", "number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    workflow_id: Mapped[int] = mapped_column(ForeignKey("workflows.id", ondelete="CASCADE"))
    number: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    report: Mapped[dict] = mapped_column(json_column())


class WorkflowNode(Base):
    __tablename__ = "workflow_nodes"
    version_id: Mapped[int] = mapped_column(ForeignKey("workflow_versions.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    specification: Mapped[dict] = mapped_column(json_column())
    assignment: Mapped[dict] = mapped_column(json_column())


class WorkflowEdge(Base):
    __tablename__ = "workflow_edges"
    __table_args__ = tuple(
        ForeignKeyConstraint(["version_id", endpoint], ["workflow_nodes.version_id", "workflow_nodes.key"],
                             ondelete="CASCADE") for endpoint in ("source", "target")
    )
    version_id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(40), primary_key=True)
    target: Mapped[str] = mapped_column(String(40), primary_key=True)
    condition: Mapped[str | None] = mapped_column(String(160))
    probability: Mapped[float | None]
