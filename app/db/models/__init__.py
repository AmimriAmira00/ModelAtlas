"""Import all ORM models so Base.metadata is complete for Alembic."""

from app.db.models.category import Category, model_categories
from app.db.models.model import Model
from app.db.models.offering import Offering
from app.db.models.provider import Provider
from app.db.models.snapshot import Snapshot
from app.db.models.source import Source

__all__ = [
    "Base",
    "Category",
    "Model",
    "Offering",
    "Provider",
    "Snapshot",
    "Source",
    "model_categories",
]

from app.db.base import Base  # noqa: E402  (re-export for convenience)
