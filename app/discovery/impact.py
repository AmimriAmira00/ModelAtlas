"""Record catalog edits and coalesce all affected references per subscriber."""
import smtplib
import ssl
from datetime import datetime, timezone
from decimal import Decimal
from email.message import EmailMessage

from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import (AlertPreference, Bookmark, ChangeAlert, Observation, Offering, Project,
                           Recommendation, RecommendationCandidate, User, Workflow, WorkflowNode, WorkflowVersion)
from app.discovery.index import clean


def facts(o):
    fields = ("model_version deployment_type context_window supported_languages input_price output_price "
              "pricing_unit currency free_tier_available free_tier_type free_tier_conditions requests_per_minute "
              "tokens_per_minute max_request_tokens max_output_tokens hardware_requirements region_restrictions "
              "tool_calling structured_output documentation_url availability_status")
    values = {key: getattr(o, key) for key in fields.split()}
    values.update(capabilities=o.model.capabilities, license=o.model.license, modalities=o.model.supported_modalities)
    return {k: str(v.normalize()) if isinstance(v, Decimal) else v for k, v in values.items()}


def mail_enabled(address):
    s = get_settings()
    return bool(s.discovery_smtp_host and s.discovery_smtp_user and s.discovery_smtp_password
                and address in s.discovery_email_recipients)


def impacts(db, oid):
    refs = {}

    def add(uid, key, value):
        data = refs.setdefault(uid, dict(bookmarks=[], projects=[], recommendations=[], workflows=[]))
        if value not in data[key]:
            data[key].append(value)

    for b in db.scalars(select(Bookmark).where(Bookmark.offering_id == oid)):
        add(b.user_id, "bookmarks", b.id)
    for uid, pid, rid in db.execute(select(Project.user_id, Project.id, Recommendation.id)
            .join(Recommendation, Recommendation.project_id == Project.id)
            .join(RecommendationCandidate, RecommendationCandidate.recommendation_id == Recommendation.id)
            .where(RecommendationCandidate.offering_id == oid, RecommendationCandidate.included.is_(True))):
        add(uid, "projects", pid)
        add(uid, "recommendations", rid)
    for uid, wid, number, assignment in db.execute(select(
            Workflow.owner_id, Workflow.id, WorkflowVersion.number, WorkflowNode.assignment)
            .join(WorkflowVersion, Workflow.id == WorkflowVersion.workflow_id)
            .join(WorkflowNode, WorkflowVersion.id == WorkflowNode.version_id)):
        if any((assignment.get(k) or {}).get("id") == oid for k in ("primary", "fallback")):
            add(uid, "workflows", f"{wid} v{number}")
    return refs


def record(db, o, previous, *, removed=False, observation=None):
    current = facts(o) if not removed else {**previous, "availability_status": "removed"}
    changes = [k for k in current if current[k] != previous.get(k)]
    if not changes and not removed:
        return
    event = observation or Observation(source="catalog", external_id=o.slug, offering_id=o.id,
                                       previous=previous, proposed=current, reason="catalog edit",
                                       status="accepted", reviewed_at=datetime.now(timezone.utc))
    db.add(event)
    db.flush()
    refs = impacts(db, o.id)
    if not refs:
        return
    issues = []
    if current["availability_status"] in ("removed", "unavailable", "deprecated"):
        issues.append("Check availability")
    if previous["free_tier_available"] and not current["free_tier_available"]:
        issues.append("Free tier lost or uncertain")
    for key in ("input_price", "output_price"):
        if previous[key] and current[key] and Decimal(current[key]) > Decimal(previous[key]):
            issues.append(key.replace("_", " ") + " increased")
    if set(previous["capabilities"] or []) - set(current["capabilities"] or []) or any(
            previous[k] and not current[k] for k in ("structured_output", "tool_calling")):
        issues.append("Capability removed")
    if "hardware_requirements" in changes:
        issues.append("Recheck hardware requirements")
    candidates = [x.id for x in db.scalars(select(Offering).where(
        Offering.id != o.id, Offering.availability_status == "available",
        Offering.deployment_type == previous["deployment_type"]).order_by(Offering.id))
        if previous["capabilities"] and set(previous["capabilities"]) <= set(x.model.capabilities or [])
        and all(not previous[k] or getattr(x, k) for k in ("structured_output", "tool_calling", "free_tier_available"))
        and (not previous["license"] or previous["license"] == x.model.license)][:3]
    for pref in db.scalars(select(AlertPreference).where(AlertPreference.user_id.in_(refs))):
        if not (pref.in_app or pref.email):
            continue
        data = dict(**refs[pref.user_id], offering_id=o.id, name=clean(o.model.name), changes=changes,
                    issues=issues, alternatives=candidates)
        db.add(ChangeAlert(user_id=pref.user_id, observation_id=event.id, impact=data, in_app=pref.in_app,
                           delivery="pending" if pref.email else "disabled"))


def deliver(db):
    row = db.scalar(select(ChangeAlert).where(ChangeAlert.delivery == "pending")
                    .order_by(ChangeAlert.id).limit(1).with_for_update(skip_locked=True))
    if not row:
        return
    user = db.get(User, row.user_id)
    pref = db.get(AlertPreference, row.user_id)
    if not (user and user.is_active and pref and pref.email and mail_enabled(user.email)):
        row.delivery = "disabled"
        return
    settings = get_settings()
    message = EmailMessage()
    message["From"], message["To"] = settings.discovery_smtp_user, user.email
    message["Subject"] = "ModelAtlas catalog change"
    message.set_content("A saved offering changed. Sign in to ModelAtlas to review your saved choices.")
    try:
        with smtplib.SMTP_SSL(settings.discovery_smtp_host, 465, timeout=10, context=ssl.create_default_context()) as smtp:
            smtp.login(settings.discovery_smtp_user, settings.discovery_smtp_password)
            smtp.send_message(message)
        row.delivery = "sent"
    except (OSError, smtplib.SMTPException):
        row.delivery = "failed"
