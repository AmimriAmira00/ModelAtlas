"""Canonical controlled vocabularies for the V1 catalog.

Values are stored as strings (VARCHAR + CHECK constraints) to keep migrations
portable between PostgreSQL and SQLite while preserving validation in the API.
"""

from enum import StrEnum


class DeploymentType(StrEnum):
    CLOUD = "cloud"
    LOCAL = "local"
    HYBRID = "hybrid"


class AuthenticationType(StrEnum):
    API_KEY = "api_key"
    OAUTH = "oauth"
    NONE = "none"


class AvailabilityStatus(StrEnum):
    UNAVAILABLE = "unavailable"
    AVAILABLE = "available"
    BETA = "beta"
    DEPRECATED = "deprecated"
    UNKNOWN = "unknown"


class FreeTierType(StrEnum):
    PERMANENT_FREE = "permanent_free"
    TEMPORARY_TRIAL = "temporary_trial"
    FREE_CREDITS = "free_credits"
    LOCAL_EXECUTION = "local_execution"
    NONE = "none"


class SourceType(StrEnum):
    OFFICIAL_DOCS = "official_docs"
    OFFICIAL_PRICING = "official_pricing"
    MODEL_CARD = "model_card"
    REPOSITORY = "repository"
    COMMUNITY = "community"
    OTHER = "other"


class VerificationStatus(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    STALE = "stale"
    CONFLICTING = "conflicting"


class SnapshotEntityType(StrEnum):
    PROVIDER = "provider"
    MODEL = "model"
    OFFERING = "offering"


class UserRole(StrEnum):
    USER = "user"
    ADMIN = "admin"


class ContributionKind(StrEnum):
    API_DISCOVERY = "api_discovery"
    FREE_TIER = "free_tier"
    LOCAL_MODEL = "local_model"
    INTEGRATION_EXAMPLE = "integration_example"
    PROJECT_EXPERIENCE = "project_experience"
    CATALOG_CORRECTION = "catalog_correction"


class CommunityStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REMOVED = "removed"


class CommunityVerification(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    SOURCE_LINKED = "source_linked"
    DISPUTED = "disputed"
    STALE = "stale"


class ReportReason(StrEnum):
    SPAM = "spam"
    INACCURATE = "inaccurate"
    STALE = "stale"
    SECRET = "secret"
    ABUSE = "abuse"
    OTHER = "other"


class ReportStatus(StrEnum):
    OPEN = "open"
    REVIEWED = "reviewed"
    DISMISSED = "dismissed"


class BenchmarkTask(StrEnum):
    TEXT_CLASSIFICATION = "text_classification"
    STRUCTURED_JSON_EXTRACTION = "structured_json_extraction"
    INFORMATION_EXTRACTION = "information_extraction"
    CODING_CORRECTNESS = "coding_correctness"


class BenchmarkEvaluation(StrEnum):
    CLASSIFICATION = "classification"
    STRUCTURED_JSON = "structured_json"
    INFORMATION_EXTRACTION = "information_extraction"
    SAFE_CODE_CHECKS = "safe_code_checks"


class BenchmarkRunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ReviewTargetType(StrEnum):
    PROVIDER = "provider"
    MODEL = "model"
    OFFERING = "offering"


class ProjectStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class RequirementOrigin(StrEnum):
    EXPLICIT = "explicit"
    INFERRED = "inferred"
    USER = "user"
    AI_ASSISTED = "ai_assisted"


class RecommendationMode(StrEnum):
    ZERO_API_BUDGET = "zero_api_budget"
    BALANCED = "balanced"
    QUALITY_FIRST = "quality_first"
    SPEED_FIRST = "speed_first"
    PRIVACY_FIRST = "privacy_first"
    LOCAL_ONLY = "local_only"
    HYBRID = "hybrid"
    PRODUCTION_RELIABILITY = "production_reliability"


class ScoringCriterion(StrEnum):
    QUALITY = "quality"
    COST = "cost"
    LATENCY = "latency"
    RELIABILITY = "reliability"
    INTEGRATION_EFFORT = "integration_effort"


SCORING_VERSION = "v3.0.0"
EXTRACTION_VERSION = "deterministic-v3.0.0"
CATALOG_SNAPSHOT_VERSION = "v3.0.0"


class CategorySlug(StrEnum):
    LARGE_LANGUAGE_MODELS = "large_language_models"
    EMBEDDINGS = "embeddings"
    RERANKING = "reranking"
    CODING = "coding"
    REASONING = "reasoning"
    COMPUTER_VISION = "computer_vision"
    OCR = "ocr"
    IMAGE_GENERATION = "image_generation"
    SPEECH_RECOGNITION = "speech_recognition"
    TEXT_TO_SPEECH = "text_to_speech"
    TRANSLATION = "translation"
    LOCAL_INFERENCE = "local_inference"


CATEGORY_DEFINITIONS: tuple[tuple[str, str, str], ...] = (
    (CategorySlug.LARGE_LANGUAGE_MODELS, "Large language models", "Text generation, chat and general-purpose language models."),
    (CategorySlug.EMBEDDINGS, "Embeddings", "Models producing vector representations for semantic search and retrieval."),
    (CategorySlug.RERANKING, "Reranking", "Models scoring and reordering candidate search results."),
    (CategorySlug.CODING, "Coding", "Models specialized in generating, reviewing and editing code."),
    (CategorySlug.REASONING, "Reasoning", "Models optimized for multi-step reasoning and problem solving."),
    (CategorySlug.COMPUTER_VISION, "Computer vision", "Models for image and video understanding."),
    (CategorySlug.OCR, "OCR", "Models for optical character recognition and document extraction."),
    (CategorySlug.IMAGE_GENERATION, "Image generation", "Models for creating or editing images."),
    (CategorySlug.SPEECH_RECOGNITION, "Speech recognition", "Models for transcribing speech to text."),
    (CategorySlug.TEXT_TO_SPEECH, "Text-to-speech", "Models for synthesizing speech from text."),
    (CategorySlug.TRANSLATION, "Translation", "Models specialized in translating between languages."),
    (CategorySlug.LOCAL_INFERENCE, "Local inference", "Models and deployments intended for local execution."),
)
