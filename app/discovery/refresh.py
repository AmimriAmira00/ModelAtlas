"""The V5 worker drives scheduled jobs; each source has a durable, expiring claim."""
import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.catalog.schemas import OfferingUpdate
from app.core.config import get_settings
from app.core.errors import APIError
from app.db.models import Observation, Offering, Provider, RefreshJob, Snapshot, Source
from app.discovery.collectors import SOURCES, Throttled, collect
from app.discovery.impact import deliver, facts, record
from app.discovery.index import index


def stage(db, source, rows):
    provider = SOURCES[source][2]
    offers = {}
    for o in db.scalars(select(Offering).join(Provider).where(Provider.name == provider)):
        # Never guess which deployment a duplicate model-version identifier describes.
        offers[o.model_version] = o if o.model_version not in offers else None
    prior = {v.external_id: v for v in db.scalars(select(Observation).where(
        Observation.source == source, Observation.external_id != "!error").order_by(Observation.id).with_for_update())}
    if source == "openrouter":
        for key in prior:
            if key not in rows:
                rows[key] = {"missing_from_listing": True}
    for key, proposed in rows.items():
        o = offers.get(key)
        before = facts(o) if o else {}
        last = prior.get(key)
        if last and last.proposed == proposed and last.offering_id == (o.id if o else None):
            continue
        if last and last.status == "pending":
            last.status = "superseded"
        if "excerpt" in proposed:
            reason = "documentation update"
        elif "missing_from_listing" in proposed or "expiration_date" in proposed:
            reason = "possible deprecation or availability change"
        elif not o:
            reason = "new model / missing metadata"
        elif "pricing_unit" not in proposed:
            reason = "uncertain pricing"
        elif any(before[k] is not None and v != before[k] for k, v in proposed.items() if k in before):
            reason = "conflicting source values"
        else:
            reason = "unverified metadata or free-tier change"
        db.add(Observation(source=source, external_id=key, offering_id=o.id if o else None,
                           status="pending", previous=before, proposed=proposed, reason=reason))


def review(db, event_id, admin, action):
    event = db.scalar(select(Observation).where(Observation.id == event_id).with_for_update())
    if not event or event.status != "pending":
        raise APIError(409, "closed", "Review is missing or already closed.")
    now = datetime.now(timezone.utc)
    event.status, event.reviewer_id, event.reviewed_at = action, admin, now
    if action != "accepted":
        return
    if event.external_id == "!error" or event.source not in SOURCES:
        raise APIError(422, "manual", "Resolve job failures manually.")
    host, path, provider = SOURCES[event.source]
    url = "https://" + host + path
    o = db.scalar(select(Offering).where(Offering.id == event.offering_id).with_for_update())
    if o:
        if facts(o) != event.previous or o.provider.name != provider or o.model_version != event.external_id:
            raise APIError(409, "conflict", "Catalog changed. Reconcile manually before closing.")
        if "pricing_unit" not in event.proposed or "expiration_date" in event.proposed:
            raise APIError(422, "manual", "Verify uncertain fields in the catalog manually, then resolve.")
        update = OfferingUpdate.model_validate({k: v for k, v in event.proposed.items() if k in OfferingUpdate.model_fields})
        for k, value in update.model_dump(exclude_unset=True).items():
            setattr(o, k, value)
        o.last_verified_at = now
        record(db, o, event.previous, observation=event)
        kind, eid = "offering", o.id
    elif "excerpt" in event.proposed:
        kind, eid = "provider", db.scalar(select(Provider.id).where(Provider.name == provider))
        if not eid:
            raise APIError(409, "missing", "No matching provider.")
    else:
        raise APIError(422, "manual", "Create or correct the catalog entry manually, then resolve.")
    src = db.scalar(select(Source).where(Source.url == url))
    if not src:
        src = Source(url=url, name=provider, source_type="official_docs")
        db.add(src)
    src.verification_status, src.retrieved_at = "verified", event.observed_at
    db.flush()
    db.add(Snapshot(entity_type=kind, entity_id=eid, source_id=src.id, observed_at=event.observed_at,
                    verification_status="verified", payload=event.proposed))


def tick(factory):
    cfg = get_settings()
    intervals = {"index": cfg.discovery_index_minutes, **{
        k: min(525600, max(60, v)) for k, v in cfg.discovery_refresh.items() if k in SOURCES and v > 0}}
    now = datetime.now(timezone.utc)
    with factory() as db:
        deliver(db)
        db.commit()
        for name in intervals:
            if not db.get(RefreshJob, name):
                db.add(RefreshJob(source=name, next_at=now))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        job = db.scalar(select(RefreshJob).where(RefreshJob.source.in_(intervals), RefreshJob.next_at <= now)
                        .order_by(RefreshJob.next_at, RefreshJob.source).limit(1).with_for_update(skip_locked=True))
        if not job:
            return
        name, lease = job.source, uuid4().hex
        job.lease, job.next_at = lease, now + timedelta(minutes=10)
        db.commit()
    try:
        rows = collect(name) if name != "index" else None
        with factory() as db:
            job = db.get(RefreshJob, name, with_for_update=True)
            if not job or job.lease != lease:
                return
            if rows is None:
                index(db)
            else:
                stage(db, name, rows)
            job.checked_at = datetime.now(timezone.utc)
            job.next_at = job.checked_at + timedelta(minutes=intervals[name])
            job.error, job.attempts, job.lease = None, 0, None
            db.commit()
    except Exception as exc:
        with factory() as db:
            job = db.get(RefreshJob, name, with_for_update=True)
            if not job or job.lease != lease:
                return
            job.error, job.lease = type(exc).__name__[:80], None
            job.attempts += 1
            delay = [5, 30, intervals[name]][min(job.attempts, 3) - 1]
            if isinstance(exc, Throttled):
                delay = max(intervals[name], int(exc.args[0] / 60) + 1 if exc.args else 1440)
            job.next_at = datetime.now(timezone.utc) + timedelta(minutes=delay)
            if job.attempts == 1:
                db.add(Observation(source=name, external_id="!error", status="pending", previous={},
                                   proposed={}, reason="collection or parsing failure: " + job.error))
            db.commit()


def safe_tick(factory):
    try:
        tick(factory)
    except Exception as exc:
        logging.error("Discovery worker failure: %s", type(exc).__name__)
