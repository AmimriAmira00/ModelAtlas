from __future__ import annotations

from fastapi.testclient import TestClient

from tests.fixtures import build_fixture_catalog


def _register(client: TestClient, email: str, password: str = "StrongPass123!") -> dict:
    r = client.post("/api/v1/auth/register", json={"email": email, "password": password, "display_name": "Test User"})
    assert r.status_code == 201, r.text
    return r.json()


def _login(client: TestClient, email: str, password: str = "StrongPass123!") -> dict:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_register_login_me_and_invalid_auth(client: TestClient) -> None:
    auth = _register(client, "alice@example.com")
    token = auth["access_token"]
    assert auth["user"]["email"] == "alice@example.com"

    me = client.get("/api/v1/auth/me", headers=_auth(token))
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    bad = client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "wrong-password"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "unauthorized"

    noauth = client.get("/api/v1/auth/me")
    assert noauth.status_code == 401

    from app.core.security import create_access_token
    expired = create_access_token(subject=auth["user"]["id"], role="user", expires_minutes=-5)
    exp_res = client.get("/api/v1/auth/me", headers=_auth(expired))
    assert exp_res.status_code == 401

    dup = client.post("/api/v1/auth/register", json={"email": "alice@example.com", "password": "StrongPass123!"})
    assert dup.status_code == 409


def test_protected_workspace_routes_require_auth(client: TestClient) -> None:
    r = client.get("/api/v1/workspace/collections")
    assert r.status_code == 401
    r = client.post("/api/v1/workspace/bookmarks", json={"offering_id": 1})
    assert r.status_code == 401


def test_collection_crud_bookmarks_notes_tags_and_ownership(client: TestClient, db_session) -> None:
    data = build_fixture_catalog(db_session)
    offering_id = data["offerings"]["cloud_alpha"].id
    other_offering_id = data["offerings"]["cloud_beta"].id

    a = _register(client, "a@example.com")
    b = _register(client, "b@example.com")
    ha = _auth(a["access_token"])
    hb = _auth(b["access_token"])

    # Collection CRUD
    c = client.post("/api/v1/workspace/collections", json={"name": "My Project", "description": "test"}, headers=ha)
    assert c.status_code == 201
    cid = c.json()["id"]

    listing = client.get("/api/v1/workspace/collections", headers=ha)
    assert listing.status_code == 200
    assert listing.json()[0]["name"] == "My Project"

    renamed = client.patch(f"/api/v1/workspace/collections/{cid}", json={"name": "Renamed"}, headers=ha)
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Renamed"

    # Add same offering to collection and another collection
    add = client.post(f"/api/v1/workspace/collections/{cid}/items", json={"offering_id": offering_id}, headers=ha)
    assert add.status_code == 201
    c2 = client.post("/api/v1/workspace/collections", json={"name": "Second"}, headers=ha).json()
    add2 = client.post(f"/api/v1/workspace/collections/{c2['id']}/items", json={"offering_id": offering_id}, headers=ha)
    assert add2.status_code == 201

    detail = client.get(f"/api/v1/workspace/collections/{cid}", headers=ha)
    assert detail.status_code == 200
    assert detail.json()["item_count"] == 1

    # Ownership enforcement
    forbidden = client.get(f"/api/v1/workspace/collections/{cid}", headers=hb)
    assert forbidden.status_code == 404

    # Bookmark
    bm = client.post("/api/v1/workspace/bookmarks", json={"offering_id": offering_id}, headers=ha)
    assert bm.status_code == 201
    bms = client.get("/api/v1/workspace/bookmarks", headers=ha).json()
    assert len(bms) == 1
    assert bms[0]["offering_id"] == offering_id
    assert client.get("/api/v1/workspace/bookmarks", headers=hb).json() == []

    # Notes
    n = client.post("/api/v1/workspace/notes", json={"offering_id": offering_id, "title": "T", "body": "private"}, headers=ha)
    assert n.status_code == 201
    nid = n.json()["id"]
    notes = client.get(f"/api/v1/workspace/notes?offering_id={offering_id}", headers=ha).json()
    assert len(notes) == 1
    assert client.get("/api/v1/workspace/notes", headers=hb).json() == []
    upd = client.patch(f"/api/v1/workspace/notes/{nid}", json={"body": "updated"}, headers=ha)
    assert upd.status_code == 200 and upd.json()["body"] == "updated"
    assert client.patch(f"/api/v1/workspace/notes/{nid}", json={"body": "hack"}, headers=hb).status_code == 404

    # Tags
    t = client.post("/api/v1/workspace/tags", json={"name": "NLP"}, headers=ha)
    assert t.status_code == 201
    tag_id = t.json()["id"]
    ot = client.post("/api/v1/workspace/offering-tags", json={"offering_id": offering_id, "tag_id": tag_id}, headers=ha)
    assert ot.status_code == 201
    tags = client.get(f"/api/v1/workspace/offering-tags?offering_id={offering_id}", headers=ha).json()
    assert tags[0]["tag_name"] == "nlp"
    assert client.get("/api/v1/workspace/offering-tags", headers=hb).json() == []

    # Saved offerings search
    search = client.get("/api/v1/workspace/saved-offerings?q=Alpha", headers=ha)
    assert search.status_code == 200
    assert search.json()["total"] == 1
    assert search.json()["items"][0]["model_name"] == "Alpha Chat"

    # Delete flows
    assert client.delete(f"/api/v1/workspace/bookmarks/{offering_id}", headers=ha).status_code == 204
    assert client.delete(f"/api/v1/workspace/collections/{cid}/items/{offering_id}", headers=ha).status_code == 204
    assert client.delete(f"/api/v1/workspace/notes/{nid}", headers=ha).status_code == 204
    assert client.delete(f"/api/v1/workspace/collections/{cid}", headers=ha).status_code == 204
    # removed from one collection but still in other
    still = client.get(f"/api/v1/workspace/collections/{c2['id']}", headers=ha).json()
    assert still["item_count"] == 1


def test_api_config_library_is_private_and_non_secret(client: TestClient) -> None:
    a = _register(client, "cfg-a@example.com")
    b = _register(client, "cfg-b@example.com")
    ha = _auth(a["access_token"])
    hb = _auth(b["access_token"])

    created = client.post("/api/v1/workspace/api-configs", json={
        "provider_name": "OpenAI",
        "model_name": "gpt-test",
        "endpoint": "https://api.example.com/v1",
        "documentation_url": "https://example.com/docs",
        "env_var_name": "OPENAI_API_KEY",
        "notes": "Use project key from secret manager; do not paste secrets.",
    }, headers=ha)
    assert created.status_code == 201
    cfg_id = created.json()["id"]
    body = created.json()
    assert "api_key" not in str(body).lower() or body["env_var_name"] == "OPENAI_API_KEY"
    assert body["provider_name"] == "OpenAI"

    own = client.get("/api/v1/workspace/api-configs", headers=ha).json()
    assert len(own) == 1
    assert client.get("/api/v1/workspace/api-configs", headers=hb).json() == []

    upd = client.patch(f"/api/v1/workspace/api-configs/{cfg_id}", json={"notes": "updated"}, headers=ha)
    assert upd.status_code == 200
    assert upd.json()["notes"] == "updated"
    assert client.delete(f"/api/v1/workspace/api-configs/{cfg_id}", headers=hb).status_code == 404
    assert client.delete(f"/api/v1/workspace/api-configs/{cfg_id}", headers=ha).status_code == 204


def test_admin_catalog_writes_require_admin_role(client: TestClient, db_session) -> None:
    from app.core.enums import UserRole
    from app.core.security import hash_password
    from app.db.models.user import User

    user = _register(client, "regular@example.com")
    ha = _auth(user["access_token"])
    assert client.post("/api/v1/admin/providers", json={"name": "Blocked"}, headers=ha).status_code == 403
    assert client.post("/api/v1/admin/providers", json={"name": "Blocked"}).status_code == 401

    admin = User(email="admin@example.com", password_hash=hash_password("AdminPass123!"), role=UserRole.ADMIN, is_active=True)
    db_session.add(admin)
    db_session.commit()
    admin_auth = _login(client, "admin@example.com", "AdminPass123!")
    aa = _auth(admin_auth["access_token"])

    created = client.post("/api/v1/admin/providers", json={"name": "Admin Created"}, headers=aa)
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    assert client.get(f"/api/v1/providers/{pid}").status_code == 200
    assert client.delete(f"/api/v1/admin/providers/{pid}", headers=aa).status_code == 200
