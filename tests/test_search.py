"""Search and combined filtering tests using synthetic fixtures."""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.catalog import services
from tests.fixtures import build_fixture_catalog


def _offerings(db_session: Session, **kwargs) -> list[dict]:
    return services.list_offerings(db_session, services.OfferingFilter(**kwargs))["items"]


def test_search_by_model_and_provider_name(db_session: Session) -> None:
    build_fixture_catalog(db_session)
    assert {o["model_name"] for o in _offerings(db_session, model_name="alpha")} == {"Alpha Chat"}
    assert {o["provider_name"] for o in _offerings(db_session, provider_name="fixture cloud")} == {"Fixture Cloud"}
    assert len(_offerings(db_session, q="gateway")) == 2
    assert len(_offerings(db_session, q="alpha-1")) == 1


def test_filter_by_category_capability_modality(db_session: Session) -> None:
    build_fixture_catalog(db_session)
    assert len(_offerings(db_session, category=["coding"])) == 3
    assert len(_offerings(db_session, capability=["reasoning", "embeddings"])) == 4
    assert len(_offerings(db_session, modality=["image"])) == 3
    assert len(_offerings(db_session, category=["embeddings", "computer_vision"])) == 2
    assert len(_offerings(db_session, modality=["audio"])) == 0  # unknown modality is never assumed


def test_filter_by_deployment_and_access_distinctions(db_session: Session) -> None:
    build_fixture_catalog(db_session)
    assert {o["deployment_type"] for o in _offerings(db_session, deployment_type="local")} == {"local"}
    assert {o["free_tier_type"] for o in _offerings(db_session, free_tier=True)} == {
        "permanent_free", "free_credits"
    }
    assert {o["slug"] for o in _offerings(db_session, free_tier_type="temporary_trial")} == {"fixture-cloud-beta-v1"}
    assert {o["slug"] for o in _offerings(db_session, free_tier_type="local_execution")} == {"fixture-local-alpha-v1"}
    assert len(_offerings(db_session, open_weight=True)) == 3
    assert len(_offerings(db_session, open_weight=False)) == 1
    assert len(_offerings(db_session, open_weight=None)) == 5  # omitted filter


def test_filter_by_license_context_language_pricing_and_features(db_session: Session) -> None:
    build_fixture_catalog(db_session)
    assert len(_offerings(db_session, license_term="apache")) == 3
    assert len(_offerings(db_session, context_window_min=100000)) == 2
    assert len(_offerings(db_session, context_window_max=10000)) == 1
    assert len(_offerings(db_session, language=["fr"])) == 2
    assert len(_offerings(db_session, language=["de"])) == 1
    assert {o["slug"] for o in _offerings(db_session, max_input_price=Decimal("0.50"))} == {
        "fixture-cloud-alpha-v1", "fixture-cloud-beta-v1"
    }
    assert len(_offerings(db_session, max_output_price=Decimal("2.00"))) == 1
    assert len(_offerings(db_session, tool_calling=True)) == 3
    assert len(_offerings(db_session, structured_output=False)) == 1


def test_combined_filters(db_session: Session) -> None:
    build_fixture_catalog(db_session)
    items = _offerings(
        db_session,
        category=["coding"],
        capability=["reasoning"],
        open_weight=True,
        deployment_type="cloud",
        free_tier=True,
        tool_calling=True,
        structured_output=True,
        context_window_min=64000,
        language=["en"],
        max_input_price=Decimal("1.00"),
    )
    assert [o["slug"] for o in items] == ["fixture-cloud-alpha-v1"]


def test_models_search_filters(db_session: Session) -> None:
    build_fixture_catalog(db_session)
    models = services.list_models(
        db_session,
        services.ModelFilter(name="alpha", category=["coding"], capability=["reasoning"], open_weight=True),
    )["items"]
    assert [m["name"] for m in models] == ["Alpha Chat"]
    assert models[0]["categories"] == ["coding", "large_language_models", "reasoning"]
    assert services.list_models(db_session, services.ModelFilter(modality=["audio"]))["total"] == 0


def test_providers_search_filters(db_session: Session) -> None:
    build_fixture_catalog(db_session)
    result = services.list_providers(db_session, services.ProviderFilter(q="fixture", authentication_type="api_key"))
    assert result["total"] == 1
    assert result["items"][0]["name"] == "Fixture Cloud"
