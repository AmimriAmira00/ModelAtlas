"""Verify no unrestricted public write endpoints are exposed in V1."""

import pytest
from fastapi.testclient import TestClient

from tests.fixtures import build_fixture_catalog


@pytest.mark.parametrize(
    "path,method,payload",
    [
        ("/api/v1/providers", "POST", {"name": "Unauthorized"}),
        ("/api/v1/providers/1", "PUT", {"name": "Unauthorized"}),
        ("/api/v1/providers/1", "PATCH", {"name": "Unauthorized"}),
        ("/api/v1/providers/1", "DELETE", None),
        ("/api/v1/models", "POST", {"name": "Unauthorized"}),
        ("/api/v1/models/1", "DELETE", None),
        ("/api/v1/offerings", "POST", {"provider_id": 1, "model_id": 1}),
        ("/api/v1/offerings/1", "PATCH", {"context_window": 1000}),
        ("/api/v1/offerings/1", "DELETE", None),
        ("/api/v1/categories", "POST", {"slug": "unauthorized", "name": "Unauthorized"}),
    ],
)
def test_public_write_methods_are_blocked(
    client: TestClient, db_session, path: str, method: str, payload: dict | None
) -> None:
    data = build_fixture_catalog(db_session)
    resolved_path = path.replace("/1", f"/{data['offerings']['cloud_alpha'].id}")
    response = client.request(method, resolved_path, json=payload)
    assert response.status_code == 405, (method, resolved_path, response.text)
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_openapi_contains_no_public_catalog_write_endpoints(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    write_methods = {"post", "put", "patch", "delete"}
    for path, operations in spec["paths"].items():
        # Auth/workspace/projects/advisor/admin endpoints are intentionally writable for
        # authenticated users. The public catalog surface must remain read-only.
        if path.startswith((
            "/api/v1/auth", "/api/v1/workspace", "/api/v1/admin",
            "/api/v1/projects", "/api/v1/advisor", "/api/v1/community", "/api/v1/benchmarks",
            "/api/v1/workflows", "/api/v1/discovery/",
        )):
            continue
        assert not (set(operations.keys()) & write_methods), path
