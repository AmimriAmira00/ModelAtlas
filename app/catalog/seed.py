"""Extensible, idempotent seed system grounded in official sources.

Rules enforced here:
- Only facts observed in official documentation/pricing pages are populated.
- Unknown values stay NULL (never 0 or False as a placeholder).
- Every seeded entity gets a Snapshot with its Source URL, observation date and
  verification status so provenance is preserved over time.
- Re-running the seed never overwrites existing user edits or deletes user data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import repositories as repo
from app.core.enums import (
    AuthenticationType,
    AvailabilityStatus,
    CATEGORY_DEFINITIONS,
    DeploymentType,
    FreeTierType,
    SnapshotEntityType,
    SourceType,
    VerificationStatus,
)
from app.core.slugs import model_slug, offering_slug, provider_slug
from app.db.models import Category, Model, Offering, Provider, Snapshot, Source

# Date on which the official sources listed below were observed for V1 seeding.
OBSERVED_AT = datetime(2026, 12, 31, tzinfo=timezone.utc)


@dataclass(frozen=True)
class SourceSpec:
    key: str
    name: str
    url: str
    source_type: SourceType
    description: str
    verification_status: VerificationStatus = VerificationStatus.VERIFIED


@dataclass(frozen=True)
class ProviderSpec:
    key: str
    name: str
    description: str
    website_url: str
    documentation_url: str
    authentication_type: AuthenticationType
    source_key: str
    signup_url: Optional[str] = None


@dataclass(frozen=True)
class ModelSpec:
    key: str
    name: str
    model_family: Optional[str]
    developer: Optional[str]
    capabilities: list[str]
    categories: list[str]
    source_key: str
    description: Optional[str] = None
    supported_modalities: Optional[list[str]] = None
    is_open_weight: Optional[bool] = None
    license: Optional[str] = None


@dataclass(frozen=True)
class OfferingSpec:
    key: str
    provider_key: str
    model_key: str
    source_key: str
    model_version: Optional[str] = None
    api_endpoint: Optional[str] = None
    deployment_type: Optional[DeploymentType] = None
    context_window: Optional[int] = None
    supported_languages: Optional[list[str]] = None
    input_price: Optional[Decimal] = None
    output_price: Optional[Decimal] = None
    pricing_unit: Optional[str] = None
    currency: Optional[str] = None
    free_tier_available: Optional[bool] = None
    free_tier_type: Optional[FreeTierType] = None
    free_tier_conditions: Optional[str] = None
    requests_per_minute: Optional[int] = None
    tokens_per_minute: Optional[int] = None
    max_output_tokens: Optional[int] = None
    hardware_requirements: Optional[str] = None
    tool_calling: Optional[bool] = None
    structured_output: Optional[bool] = None
    documentation_url: Optional[str] = None
    availability_status: Optional[AvailabilityStatus] = AvailabilityStatus.AVAILABLE
    notes: Optional[str] = None
    extra_payload: dict = field(default_factory=dict)


SOURCES: tuple[SourceSpec, ...] = (
    SourceSpec("gemini_docs", "Gemini API Documentation", "https://ai.google.dev/gemini-api/docs", SourceType.OFFICIAL_DOCS, "Official Google Gemini API documentation, models and capabilities."),
    SourceSpec("gemini_pricing", "Gemini Developer API Pricing", "https://ai.google.dev/gemini-api/docs/pricing", SourceType.OFFICIAL_PRICING, "Official Google Gemini API pricing and free tier conditions."),
    SourceSpec("openai_docs", "OpenAI API Documentation", "https://developers.openai.com/api/docs", SourceType.OFFICIAL_DOCS, "Official OpenAI API documentation index."),
    SourceSpec("anthropic_docs", "Claude Platform Documentation", "https://platform.claude.com/docs/en/home", SourceType.OFFICIAL_DOCS, "Official Anthropic Claude API documentation, models and prices."),
    SourceSpec("groq_quickstart", "Groq Quickstart", "https://console.groq.com/docs/quickstart", SourceType.OFFICIAL_DOCS, "Official GroqCloud quickstart and API key setup."),
    SourceSpec("groq_models", "Groq Supported Models", "https://console.groq.com/docs/models", SourceType.OFFICIAL_DOCS, "Official GroqCloud model list with prices, rate limits and context windows."),
    SourceSpec("openrouter_docs", "OpenRouter Quickstart", "https://openrouter.ai/docs/quick-start", SourceType.OFFICIAL_DOCS, "Official OpenRouter API quickstart."),
    SourceSpec("huggingface_docs", "Hugging Face Hub Documentation", "https://huggingface.co/docs/hub/en/index", SourceType.OFFICIAL_DOCS, "Official Hugging Face Hub documentation."),
    SourceSpec("mistral_docs", "Mistral Documentation", "https://docs.mistral.ai/getting-started/quickstart/", SourceType.OFFICIAL_DOCS, "Official Mistral AI documentation and model announcements."),
    SourceSpec("together_docs", "Together AI Overview", "https://docs.together.ai/docs/introduction", SourceType.OFFICIAL_DOCS, "Official Together AI inference overview."),
    SourceSpec("ollama_repo", "Ollama GitHub Repository", "https://github.com/ollama/ollama", SourceType.REPOSITORY, "Official Ollama source repository and README (MIT license, local REST API)."),
    SourceSpec("ollama_site", "Ollama Website", "https://ollama.com/", SourceType.OFFICIAL_DOCS, "Official Ollama site describing local execution and plans."),
)

PROVIDERS: tuple[ProviderSpec, ...] = (
    ProviderSpec("google_gemini", "Google Gemini", "Google's Gemini API and AI Studio developer platform.", "https://ai.google.dev", "https://ai.google.dev/gemini-api/docs", AuthenticationType.API_KEY, "gemini_docs", signup_url="https://aistudio.google.com/apikey"),
    ProviderSpec("openai", "OpenAI", "OpenAI API platform.", "https://openai.com", "https://developers.openai.com/api/docs", AuthenticationType.API_KEY, "openai_docs"),
    ProviderSpec("anthropic", "Anthropic", "Anthropic Claude API platform.", "https://www.anthropic.com", "https://platform.claude.com/docs/en/home", AuthenticationType.API_KEY, "anthropic_docs", signup_url="https://platform.claude.com/keys/api-keys"),
    ProviderSpec("groq", "Groq", "GroqCloud inference API.", "https://groq.com", "https://console.groq.com/docs/quickstart", AuthenticationType.API_KEY, "groq_quickstart"),
    ProviderSpec("openrouter", "OpenRouter", "Unified API gateway exposing hundreds of AI models.", "https://openrouter.ai", "https://openrouter.ai/docs/quick-start", AuthenticationType.API_KEY, "openrouter_docs"),
    ProviderSpec("hugging_face", "Hugging Face", "Open AI model hub with Inference Providers.", "https://huggingface.co", "https://huggingface.co/docs/hub/en/index", AuthenticationType.API_KEY, "huggingface_docs"),
    ProviderSpec("mistral_ai", "Mistral AI", "Mistral API and model platform.", "https://mistral.ai", "https://docs.mistral.ai/getting-started/quickstart/", AuthenticationType.API_KEY, "mistral_docs"),
    ProviderSpec("together_ai", "Together AI", "Open-weight model inference and GPU cloud.", "https://www.together.ai", "https://docs.together.ai/docs/introduction", AuthenticationType.API_KEY, "together_docs", signup_url="https://api.together.ai/settings/projects/~current/api-keys"),
    ProviderSpec("ollama", "Ollama", "Local runtime for open models with a REST API.", "https://ollama.com", "https://github.com/ollama/ollama#readme", AuthenticationType.NONE, "ollama_repo"),
)

MODELS: tuple[ModelSpec, ...] = (
    ModelSpec(
        "gemini_carbon", "Gemini Carbon", "Gemini 4", "Google",
        ["large_language_models", "reasoning", "coding"],
        ["large_language_models", "reasoning", "coding"],
        "gemini_docs",
        description="Google's strongest reasoning model for complex software engineering, multimodal knowledge work, science and cybersecurity defense.",
        supported_modalities=["text", "image", "audio", "video", "document"],
    ),
    ModelSpec(
        "gemini_embedding", "Gemini Embedding", "Gemini Embedding", "Google",
        ["embeddings"], ["embeddings"], "gemini_pricing",
        description="Google's first Gemini Embeddings model for text-only use cases (model code gemini-embedding-001).",
        supported_modalities=["text"],
    ),
    ModelSpec(
        "gemma_4", "Gemma 4", "Gemma", "Google",
        ["large_language_models", "local_inference"],
        ["large_language_models", "local_inference"],
        "gemini_pricing",
        description="Lightweight open model from Google, also runnable locally with Ollama (ollama run gemma4).",
        is_open_weight=True,
    ),
    ModelSpec(
        "claude_sonnet_5_6", "Claude Sonnet 5.6", "Claude", "Anthropic",
        ["large_language_models", "coding"],
        ["large_language_models", "coding"],
        "anthropic_docs",
        description="Anthropic's everyday Claude model balancing speed and intelligence.",
        supported_modalities=["text", "image"],
    ),
    ModelSpec(
        "claude_opus_5_6", "Claude Opus 5.6", "Claude", "Anthropic",
        ["large_language_models", "coding"],
        ["large_language_models", "coding"],
        "anthropic_docs",
        description="Claude model for long-running agentic coding and knowledge work.",
        supported_modalities=["text", "image"],
    ),
    ModelSpec(
        "gpt_oss_120b", "GPT-OSS 120B", "GPT-OSS", "OpenAI",
        ["large_language_models", "reasoning"],
        ["large_language_models", "reasoning"],
        "groq_models",
        description="OpenAI's flagship open-weight 120B language model with built-in browser search, code execution and reasoning capabilities.",
        supported_modalities=["text"],
        is_open_weight=True,
    ),
    ModelSpec(
        "whisper_large_v3_turbo", "Whisper Large V3 Turbo", "Whisper", None,
        ["speech_recognition"], ["speech_recognition"], "groq_models",
        supported_modalities=["audio"],
    ),
    ModelSpec(
        "llama_3_3_70b_versatile", "Llama 3.3 70B Versatile", "Llama 3.3", None,
        ["large_language_models"], ["large_language_models"], "groq_models",
        supported_modalities=["text"],
    ),
    ModelSpec(
        "mistral_5_nano", "Mistral 5 Nano", "Mistral 5", "Mistral AI",
        ["large_language_models", "reasoning"],
        ["large_language_models", "reasoning"],
        "mistral_docs",
        description="Compact open-weight MoE model built for high-volume, latency- and cost-sensitive reasoning and agentic tasks.",
        is_open_weight=True,
    ),
    ModelSpec(
        "nano_banana_3", "Nano Banana 3", "Nano Banana", "Google",
        ["image_generation"], ["image_generation"], "gemini_docs",
        description="High-efficiency image generation and editing model with native alpha transparency and segmentation.",
        supported_modalities=["text", "image", "video"],
    ),
)

OFFERINGS: tuple[OfferingSpec, ...] = (
    OfferingSpec(
        "google_gemini_carbon", "google_gemini", "gemini_carbon", "gemini_pricing",
        model_version="gemini-4-carbon",
        api_endpoint="https://generativelanguage.googleapis.com/v1beta/interactions",
        deployment_type=DeploymentType.CLOUD,
        context_window=1000000,
        input_price=Decimal("4.00"), output_price=Decimal("20.00"),
        pricing_unit="per_1M_tokens", currency="USD",
        free_tier_available=False, free_tier_type=FreeTierType.NONE,
        free_tier_conditions="Gemini Carbon is not available on the Free tier.",
        documentation_url="https://ai.google.dev/gemini-api/docs/pricing",
    ),
    OfferingSpec(
        "google_gemini_embedding", "google_gemini", "gemini_embedding", "gemini_pricing",
        model_version="gemini-embedding-001",
        deployment_type=DeploymentType.CLOUD,
        input_price=Decimal("0.15"),
        pricing_unit="per_1M_tokens", currency="USD",
        free_tier_available=True, free_tier_type=FreeTierType.PERMANENT_FREE,
        free_tier_conditions="Free input tokens on the Gemini API Free tier; content may be used to improve Google products.",
        documentation_url="https://ai.google.dev/gemini-api/docs/pricing",
    ),
    OfferingSpec(
        "google_gemini_gemma4", "google_gemini", "gemma_4", "gemini_pricing",
        deployment_type=DeploymentType.CLOUD,
        input_price=Decimal("0.00"), output_price=Decimal("0.00"),
        pricing_unit="per_1M_tokens", currency="USD",
        free_tier_available=True, free_tier_type=FreeTierType.PERMANENT_FREE,
        free_tier_conditions="Listed as free of charge on the Gemini API Free tier; paid tier not available on the official pricing page.",
        documentation_url="https://ai.google.dev/gemini-api/docs/pricing",
    ),
    OfferingSpec(
        "anthropic_sonnet_5_6", "anthropic", "claude_sonnet_5_6", "anthropic_docs",
        model_version="claude-sonnet-5-6",
        api_endpoint="https://api.anthropic.com/v1/messages",
        deployment_type=DeploymentType.CLOUD,
        input_price=Decimal("2.00"), output_price=Decimal("10.00"),
        pricing_unit="per_1M_tokens", currency="USD",
        tool_calling=True, structured_output=True,
        documentation_url="https://platform.claude.com/docs/en/home",
    ),
    OfferingSpec(
        "anthropic_opus_5_6", "anthropic", "claude_opus_5_6", "anthropic_docs",
        model_version="claude-opus-5-6",
        api_endpoint="https://api.anthropic.com/v1/messages",
        deployment_type=DeploymentType.CLOUD,
        input_price=Decimal("4.00"), output_price=Decimal("20.00"),
        pricing_unit="per_1M_tokens", currency="USD",
        tool_calling=True, structured_output=True,
        documentation_url="https://platform.claude.com/docs/en/home",
    ),
    OfferingSpec(
        "groq_gpt_oss_120b", "groq", "gpt_oss_120b", "groq_models",
        model_version="openai/gpt-oss-120b",
        api_endpoint="https://api.groq.com/openai/v1",
        deployment_type=DeploymentType.CLOUD,
        context_window=131072,
        input_price=Decimal("0.33"), output_price=Decimal("0.71"),
        pricing_unit="per_1M_tokens", currency="USD",
        requests_per_minute=1000, tokens_per_minute=250000, max_output_tokens=65536,
        documentation_url="https://console.groq.com/docs/models",
        notes="Rate limits shown on official docs are for the Developer Plan.",
    ),
    OfferingSpec(
        "groq_whisper_large_v3_turbo", "groq", "whisper_large_v3_turbo", "groq_models",
        model_version="whisper-large-v3-turbo",
        api_endpoint="https://api.groq.com/openai/v1",
        deployment_type=DeploymentType.CLOUD,
        requests_per_minute=400,
        documentation_url="https://console.groq.com/docs/models",
        notes="Official price is quoted per hour of audio ($0.04/hour), not per token; token pricing left unknown.",
    ),
    OfferingSpec(
        "groq_llama_3_3_70b", "groq", "llama_3_3_70b_versatile", "groq_models",
        model_version="llama-3.3-70b-versatile",
        api_endpoint="https://api.groq.com/openai/v1",
        deployment_type=DeploymentType.CLOUD,
        context_window=131072, max_output_tokens=32768,
        documentation_url="https://console.groq.com/docs/models",
        notes="Pricing listed as Contact Sales on official docs; left unknown.",
    ),
    OfferingSpec(
        "mistral_5_nano", "mistral_ai", "mistral_5_nano", "mistral_docs",
        deployment_type=DeploymentType.CLOUD,
        documentation_url="https://docs.mistral.ai/getting-started/quickstart/",
    ),
    OfferingSpec(
        "ollama_gemma4_local", "ollama", "gemma_4", "ollama_repo",
        model_version="gemma4",
        api_endpoint="http://localhost:11434/api/chat",
        deployment_type=DeploymentType.LOCAL,
        free_tier_type=FreeTierType.LOCAL_EXECUTION,
        free_tier_conditions="Runs locally on your own hardware; Ollama software is MIT-licensed with no subscription required for local execution.",
        documentation_url="https://github.com/ollama/ollama#readme",
    ),
    OfferingSpec(
        "google_gemini_nano_banana_3", "google_gemini", "nano_banana_3", "gemini_docs",
        model_version="gemini-nano-banana-3",
        deployment_type=DeploymentType.CLOUD,
        context_window=128000,
        documentation_url="https://ai.google.dev/gemini-api/docs",
    ),
)


def _record_snapshot(
    session: Session,
    entity_type: SnapshotEntityType,
    entity_id: int,
    source_id: int,
    payload: dict,
    notes: Optional[str] = None,
) -> bool:
    existing = session.scalars(
        select(Snapshot).where(
            Snapshot.entity_type == entity_type,
            Snapshot.entity_id == entity_id,
            Snapshot.source_id == source_id,
        )
    ).first()
    if existing is not None:
        return False
    session.add(
        Snapshot(
            entity_type=entity_type,
            entity_id=entity_id,
            source_id=source_id,
            observed_at=OBSERVED_AT,
            verification_status=VerificationStatus.VERIFIED,
            payload=payload,
            notes=notes,
        )
    )
    session.flush()
    return True


def seed_catalog(session: Session) -> dict[str, int]:
    """Idempotently populate the initial verified catalog. Returns created counts."""
    counts = {
        "categories": 0, "sources": 0, "providers": 0, "models": 0,
        "offerings": 0, "snapshots": 0,
    }

    categories_by_slug: dict[str, Category] = {}
    for slug, name, description in CATEGORY_DEFINITIONS:
        category = repo.get_category_by_slug(session, slug)
        if category is None:
            category = Category(slug=slug, name=name, description=description)
            repo.save(session, category)
            counts["categories"] += 1
        categories_by_slug[slug] = category

    sources_by_key: dict[str, Source] = {}
    for spec in SOURCES:
        source = session.scalars(select(Source).where(Source.url == spec.url)).first()
        if source is None:
            source = Source(
                name=spec.name,
                url=spec.url,
                source_type=spec.source_type,
                description=spec.description,
                retrieved_at=OBSERVED_AT,
                verification_status=spec.verification_status,
            )
            repo.save(session, source)
            counts["sources"] += 1
        sources_by_key[spec.key] = source

    providers_by_key: dict[str, Provider] = {}
    for spec in PROVIDERS:
        slug = provider_slug(spec.name)
        provider = repo.get_by_slug(session, Provider, slug)
        if provider is None:
            provider = Provider(
                name=spec.name,
                slug=slug,
                description=spec.description,
                website_url=spec.website_url,
                documentation_url=spec.documentation_url,
                signup_url=spec.signup_url,
                authentication_type=spec.authentication_type,
            )
            repo.save(session, provider)
            counts["providers"] += 1
        providers_by_key[spec.key] = provider
        if _record_snapshot(
            session, SnapshotEntityType.PROVIDER, provider.id, sources_by_key[spec.source_key].id,
            {
                "name": provider.name,
                "description": provider.description,
                "website_url": provider.website_url,
                "documentation_url": provider.documentation_url,
                "signup_url": provider.signup_url,
                "authentication_type": provider.authentication_type.value if provider.authentication_type else None,
            },
        ):
            counts["snapshots"] += 1

    models_by_key: dict[str, Model] = {}
    for spec in MODELS:
        slug = model_slug(spec.name, spec.developer, spec.model_family)
        model = repo.get_by_slug(session, Model, slug)
        if model is None:
            model = Model(
                name=spec.name,
                slug=slug,
                model_family=spec.model_family,
                description=spec.description,
                developer=spec.developer,
                supported_modalities=spec.supported_modalities,
                capabilities=spec.capabilities,
                license=spec.license,
                is_open_weight=spec.is_open_weight,
                categories=[categories_by_slug[s] for s in spec.categories],
            )
            repo.save(session, model)
            counts["models"] += 1
        models_by_key[spec.key] = model
        if _record_snapshot(
            session, SnapshotEntityType.MODEL, model.id, sources_by_key[spec.source_key].id,
            {
                "name": model.name,
                "model_family": model.model_family,
                "developer": model.developer,
                "supported_modalities": model.supported_modalities,
                "capabilities": model.capabilities,
                "license": model.license,
                "is_open_weight": model.is_open_weight,
                "categories": spec.categories,
            },
        ):
            counts["snapshots"] += 1

    for spec in OFFERINGS:
        provider = providers_by_key[spec.provider_key]
        model = models_by_key[spec.model_key]
        slug = offering_slug(provider.slug, model.slug, spec.model_version, spec.deployment_type)
        offering = repo.get_by_slug(session, Offering, slug)
        if offering is None:
            offering = Offering(
                provider_id=provider.id,
                model_id=model.id,
                slug=slug,
                model_version=spec.model_version,
                api_endpoint=spec.api_endpoint,
                deployment_type=spec.deployment_type,
                context_window=spec.context_window,
                supported_languages=spec.supported_languages,
                input_price=spec.input_price,
                output_price=spec.output_price,
                pricing_unit=spec.pricing_unit,
                currency=spec.currency,
                free_tier_available=spec.free_tier_available,
                free_tier_type=spec.free_tier_type,
                free_tier_conditions=spec.free_tier_conditions,
                requests_per_minute=spec.requests_per_minute,
                tokens_per_minute=spec.tokens_per_minute,
                max_output_tokens=spec.max_output_tokens,
                hardware_requirements=spec.hardware_requirements,
                tool_calling=spec.tool_calling,
                structured_output=spec.structured_output,
                documentation_url=spec.documentation_url,
                availability_status=spec.availability_status,
                last_verified_at=OBSERVED_AT,
            )
            repo.save(session, offering)
            counts["offerings"] += 1
        payload = {
            "provider": provider.name,
            "model": model.name,
            "model_version": spec.model_version,
            "api_endpoint": spec.api_endpoint,
            "deployment_type": spec.deployment_type.value if spec.deployment_type else None,
            "context_window": spec.context_window,
            "input_price": str(spec.input_price) if spec.input_price is not None else None,
            "output_price": str(spec.output_price) if spec.output_price is not None else None,
            "pricing_unit": spec.pricing_unit,
            "currency": spec.currency,
            "free_tier_available": spec.free_tier_available,
            "free_tier_type": spec.free_tier_type.value if spec.free_tier_type else None,
            "free_tier_conditions": spec.free_tier_conditions,
            "requests_per_minute": spec.requests_per_minute,
            "tokens_per_minute": spec.tokens_per_minute,
            "max_output_tokens": spec.max_output_tokens,
            "tool_calling": spec.tool_calling,
            "structured_output": spec.structured_output,
            **spec.extra_payload,
        }
        if _record_snapshot(
            session, SnapshotEntityType.OFFERING, offering.id, sources_by_key[spec.source_key].id,
            payload, notes=spec.notes,
        ):
            counts["snapshots"] += 1

    repo.commit(session)
    return counts
