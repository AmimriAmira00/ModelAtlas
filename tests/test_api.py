"""Public REST API, pagination, validation, health, seed and unknown-metadata tests."""

from fastapi.testclient import TestClient

from app.catalog.seed import seed_catalog
from app.db.session import make_session_factory
from tests.fixtures import build_fixture_catalog


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"] == "connected"


def test_categories_endpoint(client: TestClient, db_session) -> None:
    build_fixture_catalog(db_session)
    response = client.get("/api/v1/categories")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 12
    assert {item["slug"] for item in data["items"]} == {
        "large_language_models", "embeddings", "reranking", "coding", "reasoning",
        "computer_vision", "ocr", "image_generation", "speech_recognition",
        "text_to_speech", "translation", "local_inference",
    }


def test_all_public_read_endpoints(client: TestClient, db_session) -> None:
    data = build_fixture_catalog(db_session)
    for path in ("/api/v1/providers", "/api/v1/models", "/api/v1/offerings", "/api/v1/categories"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.json()["total"] > 0

    assert client.get(f"/api/v1/providers/{data['providers']['a'].id}").json()["name"] == "Fixture Cloud"
    assert client.get(f"/api/v1/models/{data['models']['alpha'].id}").json()["name"] == "Alpha Chat"
    offering = client.get(f"/api/v1/offerings/{data['offerings']['cloud_alpha'].id}").json()
    assert offering["provider_name"] == "Fixture Cloud"
    assert offering["model_name"] == "Alpha Chat"
    assert offering["input_price"] == 0.5
    assert offering["snapshots"][0]["source_url"] == "https://example.com/source"


def test_pagination_and_sorting(client: TestClient, db_session) -> None:
    build_fixture_catalog(db_session)
    page1 = client.get("/api/v1/offerings?page=1&page_size=2&sort_by=id&sort_order=asc").json()
    page2 = client.get("/api/v1/offerings?page=2&page_size=2&sort_by=id&sort_order=asc").json()
    page3 = client.get("/api/v1/offerings?page=3&page_size=2&sort_by=id&sort_order=asc").json()
    assert page1["total"] == 5 and page1["pages"] == 3
    assert len(page1["items"]) == len(page2["items"]) == 2 and len(page3["items"]) == 1
    assert [i["id"] for i in page1["items"] + page2["items"] + page3["items"]] == sorted(
        i["id"] for i in page1["items"] + page2["items"] + page3["items"]
    )

    sorted_price = client.get("/api/v1/offerings?sort_by=input_price&sort_order=desc").json()
    prices = [i["input_price"] for i in sorted_price["items"] if i["input_price"] is not None]
    assert prices == sorted(prices, reverse=True)
    assert sorted_price["items"][-2]["input_price"] is None  # unknown prices last


def test_invalid_requests_return_structured_errors(client: TestClient, db_session) -> None:
    build_fixture_catalog(db_session)
    cases = [
        "/api/v1/offerings?page=0",
        "/api/v1/offerings?page_size=101",
        "/api/v1/offerings?deployment_type=quantum",
        "/api/v1/offerings?sort_by=nonexistent",
        "/api/v1/offerings?context_window_min=0",
        "/api/v1/offerings?max_input_price=-1",
        "/api/v1/offerings?free_tier=maybe",
        "/api/v1/models/999999",
        "/api/v1/providers/999999",
        "/api/v1/offerings/999999",
    ]
    for path in cases:
        response = client.get(path)
        assert response.status_code in (404, 422), path
        payload = response.json()
        assert "error" in payload and payload["error"]["code"] in ("not_found", "validation_error"), path
        assert payload["error"]["message"], path

    not_found = client.get("/api/v1/providers/999999").json()["error"]
    assert not_found["code"] == "not_found"
    invalid = client.get("/api/v1/offerings?page=0").json()["error"]
    assert invalid["code"] == "validation_error" and invalid["details"]


def test_unknown_metadata_never_becomes_zero_or_false(client: TestClient, db_session) -> None:
    build_fixture_catalog(db_session)
    unknown_offering = client.get("/api/v1/offerings?provider_name=Fixture Gateway&model_name=Gamma Vision").json()["items"][0]
    for field in (
        "deployment_type", "context_window", "supported_languages", "input_price", "output_price",
        "pricing_unit", "currency", "free_tier_available", "free_tier_type", "tool_calling",
        "structured_output", "last_verified_at",
    ):
        assert unknown_offering[field] is None, field

    gamma = client.get("/api/v1/models?name=Gamma Vision").json()["items"][0]
    assert gamma["supported_modalities"] is None
    assert gamma["capabilities"] is None
    assert gamma["developer"] is None
    assert gamma["license"] is None
    assert gamma["is_open_weight"] is None


def test_seeded_catalog_is_queryable_and_provenance_exposed(client: TestClient, db_session) -> None:
    counts = seed_catalog(db_session)
    assert counts["providers"] == 9
    assert counts["categories"] == 12
    offerings = client.get("/api/v1/offerings?page_size=100").json()
    assert offerings["total"] == counts["offerings"]
    provider = client.get("/api/v1/providers?name=Google Gemini").json()["items"][0]
    detail = client.get(f"/api/v1/providers/{provider['id']}").json()
    assert detail["snapshots"]
    assert detail["snapshots"][0]["verification_status"] == "verified"
    assert detail["snapshots"][0]["source_url"].startswith("https://")
    assert detail["snapshots"][0]["observed_at"] is not None


def test_openapi_docs_available(client: TestClient) -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert spec["info"]["title"] == "ModelAtlas"
    assert "/api/v1/offerings" in spec["paths"]
    assert set(spec["paths"]["/api/v1/offerings"].keys()) == {"get"}
