from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError
from redis.exceptions import RedisError

from app.core.config import Settings, get_settings
from tests.test_benchmarks import _auth, _payload


def test_logout_revokes_sessions(client):
    auth = _auth(client)
    assert client.post("/api/v1/auth/logout",headers=auth).status_code == 200
    assert client.get("/api/v1/auth/me",headers=auth).status_code == 401
    new = client.post("/api/v1/auth/login",json={"email":"bench@example.com","password":"StrongPass123!"})
    assert client.get("/api/v1/auth/me",headers={"Authorization":"Bearer "+new.json()["access_token"]}).is_success


def test_production_config():
    with pytest.raises(ValidationError):
        Settings(environment="production", secret_key="change-me-in-env")
    assert "private-value" not in repr(Settings(gemini_api_key="private-value",secret_key="private-value"))


def test_observability_and_limits(client,monkeypatch):
    res = client.get("/api/v1/offerings/98989?q=private-marker")
    assert len(res.headers["x-request-id"])==32 and res.headers["cache-control"]=="no-store"
    metrics = client.get("/internal/metrics").text
    for name in ["atlas_request_seconds","atlas_database_up","atlas_provider_failures","atlas_refresh_errors"]:
        assert name in metrics
    assert "private-marker" not in metrics and "98989?" not in metrics
    assert client.post("/api/v1/discovery/ask",headers={"content-length":"99999999"}).status_code==413
    redis = AsyncMock()
    redis.eval.return_value = 13
    monkeypatch.setattr(get_settings(),"redis_url","redis://localhost")
    monkeypatch.setattr("app.core.operations.redis_client",lambda _:redis)
    assert client.post("/api/v1/auth/login",json={}).status_code==429
    redis.eval.side_effect=RedisError()
    assert client.get("/api/v1/models").status_code==503


def test_active_benchmark_ceiling(client,monkeypatch):
    auth = _auth(client)
    definition=client.post("/api/v1/benchmarks",headers=auth,json=_payload()).json()
    monkeypatch.setattr(get_settings(),"benchmark_max_active_per_user",1)
    for status in (202,429):
        r=client.post(f"/api/v1/benchmarks/{definition['id']}/runs",headers=auth,
                      json={"confirm_execution_and_budget":True})
        assert r.status_code==status


def test_config_rejects_credentials_and_active_links(client):
    auth = _auth(client)
    for fields in [{"documentation_url":"javascript:alert(1)"},{"endpoint":"https://example.org?key=x"},
                   {"notes":"api_key=abcdefghijklmnop"}]:
        response=client.post("/api/v1/workspace/api-configs", headers=auth,json={"provider_name":"demo",**fields})
        assert response.status_code in (400,422)
        assert "abcdefghijklmnop" not in response.text


def test_protect_public_source_metadata():
    from app.catalog.schemas import ProviderCreate
    from app.core.errors import APIError

    with pytest.raises(ValidationError):
        ProviderCreate(name="Synthetic",documentation_url="https://account:pass@example.org")
    with pytest.raises(APIError):
        ProviderCreate(name="Synthetic",description="api_key=abcdefghijklmnop")
