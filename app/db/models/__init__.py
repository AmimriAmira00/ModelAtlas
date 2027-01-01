"""Import all ORM models so Base.metadata is complete for Alembic."""

from app.db.models.category import Category, model_categories
from app.db.models.benchmarks import BenchmarkCase, BenchmarkDefinition, BenchmarkJob, BenchmarkResult, BenchmarkRun
from app.db.models.community import (
    CollectionContribution, CollectionPublication, CollectionPublicationItem,
    CommunityComment, CommunityReview, Contribution, ContributionReport,
    ContributionRevision, ContributionVote, ModerationAction, ReviewHelpful,
)
from app.db.models.model import Model
from app.db.models.offering import Offering
from app.db.models.projects import (
    ImportedEvidence, Project, ProjectProfile, Recommendation, RecommendationCandidate, ScoringConfig,
)
from app.db.models.provider import Provider
from app.db.models.snapshot import Snapshot
from app.db.models.source import Source
from app.db.models.user import User
from app.db.models.discovery import SearchDocument, RefreshJob, Observation, AlertPreference, ChangeAlert
from app.db.models.workflows import Workflow, WorkflowVersion, WorkflowNode, WorkflowEdge
from app.db.models.workspace import ApiConfiguration, Bookmark, Collection, CollectionItem, Note, OfferingTag, UserTag

__all__ = [
    "Base",
    "Category",
    "Model",
    "Offering",
    "Provider",
    "Snapshot",
    "Source",
    "User",
    "Collection",
    "CollectionItem",
    "Bookmark",
    "Note",
    "UserTag",
    "OfferingTag",
    "ApiConfiguration",
    "Project",
    "ProjectProfile",
    "ImportedEvidence",
    "ScoringConfig",
    "Recommendation",
    "RecommendationCandidate",
    "model_categories",
    "Contribution",
    "ContributionRevision",
    "ContributionVote",
    "CommunityComment",
    "CommunityReview",
    "ReviewHelpful",
    "ContributionReport",
    "ModerationAction",
    "CollectionPublication",
    "CollectionPublicationItem",
    "CollectionContribution",
    "BenchmarkDefinition",
    "BenchmarkCase",
    "BenchmarkRun",
    "BenchmarkJob",
    "BenchmarkResult",
    "Workflow", "WorkflowVersion", "WorkflowNode", "WorkflowEdge",
    "SearchDocument", "RefreshJob", "Observation", "AlertPreference", "ChangeAlert",
]

from app.db.base import Base  # noqa: E402  (re-export for convenience)
