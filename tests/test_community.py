from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.enums import UserRole
from app.db.models import (
    Collection, CollectionPublication, CommunityReview, Contribution, Offering,
    Provider, User,
)
from tests.fixtures import build_fixture_catalog


def register(client: TestClient, email: str) -> tuple[dict, dict[str, str]]:
    response = client.post("/api/v1/auth/register", json={
        "email": email, "password": "StrongPass123!", "display_name": email.split("@")[0],
    })
    assert response.status_code == 201, response.text
    result = response.json()
    return result, {"Authorization": f"Bearer {result['access_token']}"}


def make_admin(db_session, auth: dict) -> dict:
    user = db_session.scalar(select(User).where(User.id == auth["user"]["id"]))
    user.role = UserRole.ADMIN
    db_session.commit()
    return {"Authorization": f"Bearer {auth['access_token']}"}


def contribution_payload(**overrides):
    data = {
        "kind": "api_discovery",
        "title": "Useful streaming endpoint",
        "description": "I tested streaming responses for a small document assistant.",
        "official_source_url": "https://docs.example.test/streaming",
        "category_slugs": ["large_language_models"],
        "tags": ["Streaming", "python"],
        "integration_instructions": "<script>alert(1)</script>Use the documented stream option.",
        "observed_limitations": "The trial has a low request limit.",
        "observed_at": "2026-12-30",
    }
    data.update(overrides)
    return data


def approve(client, admin_headers, contribution_id):
    response = client.post(
        f"/api/v1/admin/community/contributions/{contribution_id}/decision",
        headers=admin_headers,
        json={"decision": "approved"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_contribution_pending_publication_sanitization_search_and_revisions(client, db_session):
    data = build_fixture_catalog(db_session)
    owner, owner_headers = register(client, "contributor@example.test")
    other, other_headers = register(client, "reader@example.test")
    admin_auth = register(client, "moderator@example.test")[0]
    admin_headers = make_admin(db_session, admin_auth)

    payload = contribution_payload(
        provider_id=data["providers"]["a"].id,
        model_id=data["models"]["alpha"].id,
        offering_id=data["offerings"]["cloud_alpha"].id,
    )
    created = client.post("/api/v1/community/contributions", headers=owner_headers, json=payload)
    assert created.status_code == 201, created.text
    contribution_id = created.json()["id"]
    assert created.json()["status"] == "pending"
    assert created.json()["verification_status"] == "source_linked"
    assert "<script>" not in created.json()["integration_instructions"]

    # Pending submissions are private to their owner/moderators.
    assert client.get(f"/api/v1/community/contributions/{contribution_id}").status_code == 404
    assert client.get(f"/api/v1/community/contributions/{contribution_id}", headers=other_headers).status_code == 404
    assert client.get(f"/api/v1/community/mine", headers=owner_headers).json()[0]["id"] == contribution_id
    assert client.patch(
        f"/api/v1/community/contributions/{contribution_id}",
        headers=other_headers, json=contribution_payload(title="Hijack contribution"),
    ).status_code == 404

    revisions = client.get(f"/api/v1/community/contributions/{contribution_id}/revisions", headers=owner_headers)
    assert revisions.status_code == 200 and revisions.json()[0]["revision_number"] == 1

    approve(client, admin_headers, contribution_id)
    assert client.get(f"/api/v1/community/contributions/{contribution_id}/revisions", headers=other_headers).status_code == 404
    public = client.get("/api/v1/community/contributions", params={
        "provider_id": data["providers"]["a"].id, "tag": "streaming",
        "category": "large_language_models", "deployment_type": "cloud",
    })
    assert public.status_code == 200, public.text
    assert public.json()["total"] == 1
    row = public.json()["items"][0]
    assert row["provider_name"] == data["providers"]["a"].name
    assert row["score"] == 0
    assert "not a verified provider fact" in row["fact_status_note"]
    assert "not model quality" in row["popularity_note"]

    edited = contribution_payload(title="Updated streaming endpoint")
    update = client.patch(f"/api/v1/community/contributions/{contribution_id}", headers=owner_headers, json=edited)
    assert update.status_code == 200 and update.json()["status"] == "pending"
    revisions = client.get(f"/api/v1/community/contributions/{contribution_id}/revisions", headers=owner_headers)
    assert [r["revision_number"] for r in revisions.json()] == [2, 1]
    assert client.get("/api/v1/community/contributions").json()["total"] == 0


def test_secret_detection_corrections_and_no_automatic_catalog_mutation(client, db_session):
    catalog = build_fixture_catalog(db_session)
    user, headers = register(client, "correction@example.test")
    offering = catalog["offerings"]["cloud_alpha"]
    original_price = offering.input_price
    secret = client.post("/api/v1/community/contributions", headers=headers, json=contribution_payload(
        description="Please use this API key=sk-abcdefghijklmnopqrstuvwxyz123456",
    ))
    assert secret.status_code == 400
    assert secret.json()["error"]["code"] == "secret_detected"

    correction = client.post("/api/v1/community/contributions", headers=headers, json=contribution_payload(
        kind="catalog_correction", title="Possible pricing correction",
        correction_field="input_price_per_million", proposed_correction="The listed price may be stale.",
    ))
    assert correction.status_code == 201, correction.text
    admin_auth = register(client, "admin-correction@example.test")[0]
    admin_headers = make_admin(db_session, admin_auth)
    dashboard = client.get("/api/v1/admin/community/moderation", headers=admin_headers)
    assert dashboard.status_code == 200
    assert len(dashboard.json()["catalog_corrections"]) == 1
    approve(client, admin_headers, correction.json()["id"])
    db_session.refresh(offering)
    assert offering.input_price == original_price


def test_votes_comments_reports_and_admin_moderation_permissions(client, db_session):
    build_fixture_catalog(db_session)
    register(client, "noauth@example.test")
    owner, owner_headers = register(client, "interaction-owner@example.test")
    voter, voter_headers = register(client, "interaction-voter@example.test")
    admin_auth = register(client, "interaction-admin@example.test")[0]
    admin_headers = make_admin(db_session, admin_auth)
    created = client.post("/api/v1/community/contributions", headers=owner_headers, json=contribution_payload())
    contribution_id = created.json()["id"]

    assert client.get("/api/v1/admin/community/moderation").status_code == 401
    assert client.get("/api/v1/admin/community/moderation", headers=voter_headers).status_code == 403
    assert client.post(
        f"/api/v1/admin/community/contributions/{contribution_id}/decision",
        headers=voter_headers, json={"decision": "approved"},
    ).status_code == 403
    approve(client, admin_headers, contribution_id)

    up = client.post(f"/api/v1/community/contributions/{contribution_id}/vote", headers=voter_headers, json={"value": 1})
    assert up.status_code == 200
    down = client.post(f"/api/v1/community/contributions/{contribution_id}/vote", headers=voter_headers, json={"value": -1})
    assert down.status_code == 200
    votes = db_session.scalars(select(Contribution)).all()
    assert len(votes) == 1
    public = client.get(f"/api/v1/community/contributions/{contribution_id}").json()
    assert public["upvotes"] == 0 and public["downvotes"] == 1 and public["score"] == -1
    assert client.post(f"/api/v1/community/contributions/{contribution_id}/vote", headers=owner_headers, json={"value": 1}).status_code == 409

    comment = client.post(
        f"/api/v1/community/contributions/{contribution_id}/comments",
        headers=voter_headers, json={"body": "<b>Helpful note</b> with a reproducible caveat."},
    )
    assert comment.status_code == 201 and "<b>" not in comment.json()["body"]
    assert client.get(f"/api/v1/community/contributions/{contribution_id}/comments").json()[0]["body"].startswith("Helpful")

    report = client.post(
        f"/api/v1/community/contributions/{contribution_id}/reports",
        headers=voter_headers, json={"reason": "stale", "details": "This free tier may have expired."},
    )
    assert report.status_code == 201
    assert client.post(
        f"/api/v1/community/contributions/{contribution_id}/reports",
        headers=voter_headers, json={"reason": "stale"},
    ).status_code == 409
    decision = client.post(
        f"/api/v1/admin/community/reports/{report.json()['id']}/decision",
        headers=admin_headers, json={"decision": "reviewed", "note": "Marked stale for recheck."},
    )
    assert decision.status_code == 200
    history = client.get("/api/v1/admin/community/actions", headers=admin_headers)
    assert history.status_code == 200 and len(history.json()) >= 2


def test_reviews_are_subjective_moderated_and_helpful_votes_are_unique(client, db_session):
    catalog = build_fixture_catalog(db_session)
    reviewer, reviewer_headers = register(client, "reviewer@example.test")
    reader, reader_headers = register(client, "review-reader@example.test")
    admin_auth = register(client, "review-admin@example.test")[0]
    admin_headers = make_admin(db_session, admin_auth)
    target_id = catalog["models"]["alpha"].id
    submitted = client.post("/api/v1/community/reviews", headers=reviewer_headers, json={
        "target_type": "model", "target_id": target_id, "rating": 4,
        "body": "Worked well for my small prototype, with some prompt tuning.",
    })
    assert submitted.status_code == 201 and submitted.json()["subjective"] is True
    review_id = submitted.json()["id"]
    assert client.get("/api/v1/community/reviews", params={"target_type": "model", "target_id": target_id}).json() == []
    assert client.post(
        f"/api/v1/admin/community/reviews/{review_id}/decision",
        headers=admin_headers, json={"decision": "approved"},
    ).status_code == 200
    reviews = client.get("/api/v1/community/reviews", params={"target_type": "model", "target_id": target_id})
    assert reviews.json()[0]["subjective"] is True
    assert "not a verified provider fact" in reviews.json()[0]["note"]
    assert client.post(f"/api/v1/community/reviews/{review_id}/helpful", headers=reader_headers).json()["helpful_count"] == 1
    assert client.post(f"/api/v1/community/reviews/{review_id}/helpful", headers=reader_headers).json()["helpful_count"] == 1


def test_private_discovery_saves_and_explicit_public_collection_projection(client, db_session):
    catalog = build_fixture_catalog(db_session)
    owner, owner_headers = register(client, "collection-owner@example.test")
    other, other_headers = register(client, "collection-other@example.test")
    admin_auth = register(client, "collection-admin@example.test")[0]
    admin_headers = make_admin(db_session, admin_auth)
    discovery = client.post("/api/v1/community/contributions", headers=owner_headers, json=contribution_payload())
    contribution_id = discovery.json()["id"]
    approve(client, admin_headers, contribution_id)

    collection = client.post("/api/v1/workspace/collections", headers=owner_headers, json={
        "name": "My private shortlist", "description": "PRIVATE SOURCE DESCRIPTION",
    }).json()
    offering_id = catalog["offerings"]["cloud_alpha"].id
    assert client.post(f"/api/v1/workspace/collections/{collection['id']}/items", headers=owner_headers, json={"offering_id": offering_id}).status_code in (200, 201)
    save = client.post(
        f"/api/v1/workspace/collections/{collection['id']}/discoveries/{contribution_id}",
        headers=owner_headers,
    )
    assert save.status_code == 201
    assert client.get(f"/api/v1/workspace/collections/{collection['id']}/discoveries", headers=other_headers).status_code == 404
    assert len(client.get(f"/api/v1/workspace/collections/{collection['id']}/discoveries", headers=owner_headers).json()) == 1

    publication = client.post(
        f"/api/v1/workspace/collections/{collection['id']}/publish",
        headers=owner_headers,
        json={
            "title": "Public shortlist",
            "public_description": "Only these selected catalog offerings are shared.",
            "offering_ids": [offering_id],
        },
    )
    assert publication.status_code == 200, publication.text
    public = client.get(f"/api/v1/community/collections/{publication.json()['id']}").json()
    serialized = str(public)
    assert len(public["offerings"]) == 1
    assert "PRIVATE SOURCE DESCRIPTION" not in serialized
    assert "community" not in serialized.lower()
    assert "notes" not in serialized.lower()
    assert "project" not in serialized.lower()
    assert client.delete(f"/api/v1/workspace/collections/{collection['id']}/publish", headers=owner_headers).status_code == 204
    assert client.get(f"/api/v1/community/collections/{publication.json()['id']}").status_code == 404


def test_moderation_removal_and_public_search_visibility(client, db_session):
    build_fixture_catalog(db_session)
    _, headers = register(client, "remove-owner@example.test")
    admin_auth = register(client, "remove-admin@example.test")[0]
    admin_headers = make_admin(db_session, admin_auth)
    response = client.post("/api/v1/community/contributions", headers=headers, json=contribution_payload())
    contribution_id = response.json()["id"]
    approve(client, admin_headers, contribution_id)
    removed = client.post(
        f"/api/v1/admin/community/contributions/{contribution_id}/decision",
        headers=admin_headers, json={"decision": "removed", "note": "Policy removal."},
    )
    assert removed.status_code == 200
    assert client.get("/api/v1/community/contributions").json()["total"] == 0
    assert client.get("/api/v1/admin/community/moderation", headers=admin_headers).status_code == 200
