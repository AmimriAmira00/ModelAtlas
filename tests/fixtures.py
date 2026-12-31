"""Synthetic test fixtures, kept strictly separate from the real catalog seed."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.enums import (
    AuthenticationType,
    AvailabilityStatus,
    DeploymentType,
    FreeTierType,
    SnapshotEntityType,
    SourceType,
    VerificationStatus,
)
from app.db.models import Category, Model, Offering, Provider, Snapshot, Source


def build_fixture_catalog(session: Session) -> dict[str, object]:
    """Insert a small deterministic dataset exercising every filter dimension."""
    categories = {
        slug: Category(slug=slug, name=slug.replace("_", " ").title(), description=f"{slug} category")
        for slug in (
            "large_language_models", "embeddings", "reranking", "coding", "reasoning",
            "computer_vision", "ocr", "image_generation", "speech_recognition",
            "text_to_speech", "translation", "local_inference",
        )
    }
    session.add_all(categories.values())

    provider_a = Provider(
        name="Fixture Cloud", slug="fixture-cloud",
        description="Synthetic cloud provider", website_url="https://example.com/cloud",
        documentation_url="https://example.com/cloud/docs", signup_url="https://example.com/cloud/signup",
        authentication_type=AuthenticationType.API_KEY,
    )
    provider_b = Provider(
        name="Fixture Local", slug="fixture-local",
        description="Synthetic local runtime", authentication_type=AuthenticationType.NONE,
    )
    provider_c = Provider(
        name="Fixture Gateway", slug="fixture-gateway",
        description="Synthetic gateway", authentication_type=AuthenticationType.OAUTH,
    )
    session.add_all([provider_a, provider_b, provider_c])

    model_alpha = Model(
        name="Alpha Chat", slug="fixture-alpha-chat", model_family="Alpha",
        developer="Fixture Labs", description="Synthetic multilingual chat model",
        supported_modalities=["text", "image"],
        capabilities=["large_language_models", "coding", "reasoning"],
        license="Apache-2.0", is_open_weight=True,
        categories=[categories["large_language_models"], categories["coding"], categories["reasoning"]],
    )
    model_beta = Model(
        name="Beta Embed", slug="fixture-beta-embed", model_family="Beta",
        developer="Fixture Labs", supported_modalities=["text"],
        capabilities=["embeddings"], license=None, is_open_weight=False,
        categories=[categories["embeddings"]],
    )
    model_gamma = Model(
        name="Gamma Vision", slug="fixture-gamma-vision", model_family="Gamma",
        developer=None, supported_modalities=None, capabilities=None,
        license=None, is_open_weight=None, categories=[categories["computer_vision"]],
    )
    session.add_all([model_alpha, model_beta, model_gamma])
    session.flush()  # assign primary keys before referencing them in offerings

    observed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    offering_1 = Offering(
        provider_id=provider_a.id, model_id=model_alpha.id, slug="fixture-cloud-alpha-v1",
        model_version="alpha-1", api_endpoint="https://api.example.com/v1/chat",
        deployment_type=DeploymentType.CLOUD, context_window=128000,
        supported_languages=["en", "fr"],
        input_price=Decimal("0.50"), output_price=Decimal("1.50"),
        pricing_unit="per_1M_tokens", currency="USD",
        free_tier_available=True, free_tier_type=FreeTierType.PERMANENT_FREE,
        free_tier_conditions="1M free tokens per month",
        requests_per_minute=60, tokens_per_minute=100000,
        tool_calling=True, structured_output=True,
        documentation_url="https://example.com/cloud/docs/alpha",
        availability_status=AvailabilityStatus.AVAILABLE, last_verified_at=observed,
    )
    offering_2 = Offering(
        provider_id=provider_a.id, model_id=model_beta.id, slug="fixture-cloud-beta-v1",
        deployment_type=DeploymentType.CLOUD, context_window=8192,
        supported_languages=["en"],
        input_price=Decimal("0.02"), output_price=None,
        pricing_unit="per_1M_tokens", currency="USD",
        free_tier_available=False, free_tier_type=FreeTierType.TEMPORARY_TRIAL,
        free_tier_conditions="14-day trial with $5 credits",
        tool_calling=False, structured_output=False,
        availability_status=AvailabilityStatus.BETA,
    )
    offering_3 = Offering(
        provider_id=provider_b.id, model_id=model_alpha.id, slug="fixture-local-alpha-v1",
        deployment_type=DeploymentType.LOCAL, context_window=128000,
        supported_languages=["en", "fr"],
        hardware_requirements="16 GB RAM",
        free_tier_type=FreeTierType.LOCAL_EXECUTION,
        tool_calling=True, structured_output=None,
        availability_status=AvailabilityStatus.AVAILABLE,
    )
    offering_4 = Offering(
        provider_id=provider_c.id, model_id=model_alpha.id, slug="fixture-gateway-alpha-v1",
        deployment_type=DeploymentType.HYBRID, context_window=64000,
        supported_languages=["en", "de"],
        input_price=Decimal("1.00"), output_price=Decimal("3.00"),
        pricing_unit="per_1M_tokens", currency="USD",
        free_tier_available=True, free_tier_type=FreeTierType.FREE_CREDITS,
        free_tier_conditions="$5 one-time credits",
        tool_calling=True, structured_output=True,
    )
    offering_5 = Offering(
        provider_id=provider_c.id, model_id=model_gamma.id, slug="fixture-gateway-gamma-unknown",
        deployment_type=None, context_window=None,
        input_price=None, output_price=None, pricing_unit=None, currency=None,
        free_tier_available=None, free_tier_type=None, tool_calling=None,
        structured_output=None, availability_status=AvailabilityStatus.UNKNOWN,
    )
    session.add_all([offering_1, offering_2, offering_3, offering_4, offering_5])

    source = Source(
        name="Synthetic Source", url="https://example.com/source",
        source_type=SourceType.OTHER, description="Fixture provenance source",
        retrieved_at=observed, verification_status=VerificationStatus.UNVERIFIED,
    )
    session.add(source)
    session.flush()
    snapshot = Snapshot(
        entity_type=SnapshotEntityType.OFFERING, entity_id=offering_1.id,
        source_id=source.id, observed_at=observed,
        verification_status=VerificationStatus.UNVERIFIED,
        payload={"context_window": 128000, "unknown_field": None},
        notes="Synthetic metadata snapshot",
    )
    session.add(snapshot)
    session.commit()

    return {
        "categories": categories,
        "providers": {"a": provider_a, "b": provider_b, "c": provider_c},
        "models": {"alpha": model_alpha, "beta": model_beta, "gamma": model_gamma},
        "offerings": {
            "cloud_alpha": offering_1, "cloud_beta": offering_2,
            "local_alpha": offering_3, "gateway_alpha": offering_4,
            "gateway_gamma": offering_5,
        },
        "source": source,
        "snapshot": snapshot,
    }
