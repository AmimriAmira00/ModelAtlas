"""Public-only document projection and interchangeable local encoders."""
import hashlib
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select, text
from sqlalchemy.orm import Session, joinedload

from app.community.security import SECRET_PATTERNS
from app.core.config import get_settings
from app.db.models import Contribution, Model, Offering, Provider, SearchDocument, Snapshot
from app.projects.llm import redact_secrets


def clean(value) -> str:
    value = " ".join(re.sub(r"<[^>]*>", " ", str(value or "")[:16000]).split())
    settings = get_settings()
    secrets = (settings.gemini_api_key, settings.openai_api_key, settings.discovery_smtp_password, settings.secret_key)
    if any(s and s in value for s in secrets) or any(p.search(value) for p in SECRET_PATTERNS):
        return ""
    if re.search(r"(?i)(?:\b(?:password|authorization|api[_ -]?key|token|secret)\s*[:=]|"
                 r"ignore (?:all |any )?(?:previous|prior)|system prompt|://[^ /]+@|bearer\s+\S+)", value):
        return ""
    return redact_secrets(value)[0][:4000]


def public_url(value):
    if not value or not value.startswith("https://") or clean(value) != value or re.search(r"[\s\x00-\x1f]",value):
        return None
    try:
        url = urlsplit(value)
        if (url.query or url.username or url.password or url.port or "\\" in value or
                not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", url.hostname or "")
                or url.hostname.endswith((".local", ".internal", ".localhost"))):
            return None
        return url._replace(fragment="").geturl()
    except ValueError:
        return None


def terms(s):
    return [w for w in re.findall(r"[^\W_]+", s.casefold()) if w not in {
        "i", "a", "an", "and", "or", "the", "that", "to", "me", "can", "which", "for", "is", "with",
        "of", "on", "find", "support", "suitable", "show", "please", "ai", "models", "model", "apis", "api",
    }]


class Embeddings(Protocol):
    version: str

    def encode(self, values: list[str], *, query: bool = False) -> list[list[float]]: ...


def normalize(vector):
    norm = math.hypot(*vector)
    if len(vector) != 768 or not math.isfinite(norm) or not norm:
        raise ValueError("Invalid embedding.")
    return [v / norm for v in vector]


class Offline:
    """Feature hashing with a versioned domain synonym vocabulary; no network or weights."""
    version = "atlas-concepts-v1"
    groups = [
        "embedding embeddings vector vectors semantic similarity retrieval",
        "classification classify categorization categorize labeling labels",
        "local offline selfhosted private device", "free complimentary gratis",
        "cheap cheaper affordable economical inexpensive alternatives alternative expensive cost",
        "hardware lightweight limited compact small memory ram cpu",
        "multilingual languages translation translate", "structured schema json",
        "speech audio transcribe transcription recognition", "coding code programming refactor",
        "document documents pdf ocr", "vision visual image images", "generation generate create",
        "integration example tutorial quickstart instructions", "summarize summary summarization",
    ]

    def encode(self, values, *, query=False):
        aliases = {word: i for i, group in enumerate(self.groups) for word in group.split()}
        result = []
        for value in values:
            vector = [0.] * 768
            for word in set(terms(value) or ["_empty"]):
                feature = int.from_bytes(hashlib.blake2s(word.encode(), digest_size=4).digest(), "big")
                vector[64 + feature % 704] += 1 if feature & 1024 else -1
                if word in aliases:
                    vector[aliases[word]] = 2.0
            result.append(normalize(vector))
        return result


class Nomic:
    """Only an already installed loopback model. Never pulls weights."""
    root = "http://127.0.0.1:11434/api/"

    def __init__(self):
        response = httpx.get(self.root + "tags", timeout=httpx.Timeout(30, connect=2), trust_env=False).raise_for_status()
        model = next((m for m in response.json()["models"] if m["name"] == "nomic-embed-text:latest"), None)
        if not model or not re.fullmatch("[a-f0-9]{64}", model["digest"]):
            raise ValueError("Missing local embedding model.")
        self.version = "nomic-embed-text:" + model["digest"]

    def encode(self, values, *, query=False):
        prefix = "search_query: " if query else "search_document: "
        result = []
        for start in range(0, len(values), 16):
            response = httpx.post(self.root + "embed", trust_env=False, timeout=httpx.Timeout(90, connect=2), json={
                "model": "nomic-embed-text:latest", "input": [prefix + v for v in values[start:start + 16]],
                "options": {"num_gpu": 0},
            }).raise_for_status()
            result.extend(normalize(v) for v in response.json()["embeddings"])
        if len(result) != len(values):
            raise ValueError("Incomplete embedding batch.")
        return result


def encoder() -> Embeddings:
    return Nomic() if get_settings().discovery_embeddings == "ollama" else Offline()


@dataclass(frozen=True)
class Document:
    key: str
    body: str
    kind: str
    ref: int
    url: str | None
    date: datetime | None
    verification: str
    entity: str
    entity_id: int

    @property
    def fingerprint(self):
        return hashlib.sha256(self.body.encode()).hexdigest()


def documents(db):
    """Rebuild authorization from live public rows even when the stored index is stale."""
    for cls, kind in [(Model, "model"), (Provider, "provider"), (Offering, "offering")]:
        stmt = select(cls)
        if cls is Offering:
            stmt = stmt.options(joinedload(Offering.model), joinedload(Offering.provider))
        for obj in db.scalars(stmt):
            if kind == "offering":
                facts = [obj.model.name, obj.provider.name, obj.model_version, obj.deployment_type,
                         obj.hardware_requirements, *(obj.model.capabilities or []), *(obj.supported_languages or [])]
                if obj.free_tier_available:
                    facts.append("free tier")
                if obj.structured_output:
                    facts.append("structured JSON")
                if obj.tool_calling:
                    facts.append("tool calling")
                if len(obj.supported_languages or []) > 1:
                    facts.append("multilingual")
                body = " ".join(clean(f) for f in facts if f)
            else:
                body = clean(obj.name) + " " + clean(obj.description)
            yield Document(f"{kind}:{obj.id}", body, kind, obj.id, public_url(getattr(obj, "documentation_url", None)),
                           getattr(obj, "last_verified_at", None), "catalog", kind, obj.id)
    seen = set()
    for snap in db.scalars(select(Snapshot).options(joinedload(Snapshot.source)).where(Snapshot.verification_status == "verified")
                           .order_by(Snapshot.observed_at.desc().nulls_last(), Snapshot.id.desc())):
        source = snap.source
        if not source or source.source_type not in ("official_docs", "official_pricing", "model_card", "repository"):
            continue
        if source.verification_status != "verified" or not public_url(source.url):
            continue
        identity = snap.entity_type, snap.entity_id, source.id
        if identity in seen:
            continue
        seen.add(identity)
        payload = snap.payload if isinstance(snap.payload, dict) else {}
        body = clean(payload.get("excerpt") or source.description or source.name)
        if body:
            yield Document(f"documentation:{snap.id}", body, "documentation", snap.id, public_url(source.url),
                           snap.observed_at, "verified", snap.entity_type.value, snap.entity_id)
    for c in db.scalars(select(Contribution).where(
            Contribution.status == "approved", Contribution.kind != "catalog_correction",
            Contribution.verification_status.notin_(["stale", "disputed"]))):
        if c.verification_status != "verified" and c.kind != "integration_example":
            continue
        body = clean(" ".join([c.title, c.description, c.integration_instructions or ""]))
        if body:
            entity, eid = next(((k, v) for k, v in [("offering", c.offering_id), ("model", c.model_id),
                                                     ("provider", c.provider_id)] if v), ("community", c.id))
            yield Document(f"community:{c.id}", body, "community", c.id, None, c.published_at,
                           "community observation", entity, eid)


def index(db: Session, full=False, provider: Embeddings | None = None):
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(7241907)"))
    provider = provider or encoder()
    existing = {r.key: r for r in db.scalars(select(SearchDocument))}
    changed = []
    for doc in documents(db):
        row = existing.pop(doc.key, None)
        if full or not row or row.fingerprint != doc.fingerprint or row.model_version != provider.version:
            changed.append((doc, row or SearchDocument(key=doc.key)))
    for row in existing.values():
        db.delete(row)
    vectors = provider.encode([d.body for d, _ in changed]) if changed else []
    for (doc, row), vector in zip(changed, vectors, strict=True):
        row.embedding = normalize(vector)
        row.fingerprint, row.model_version = doc.fingerprint, provider.version
        row.indexed_at = datetime.now(timezone.utc)
        db.add(row)
    db.flush()
    return dict(updated=len(changed), removed=len(existing), version=provider.version)


def similarities(db, docs, query, provider):
    vector = provider.encode([query], query=True)[0]
    column = SearchDocument.embedding
    postgres = db.get_bind().dialect.name == "postgresql"
    value = column.cosine_distance(vector) if postgres else column
    result = {}
    for key, fingerprint, score in db.execute(select(SearchDocument.key, SearchDocument.fingerprint, value)
                                             .where(SearchDocument.model_version == provider.version)):
        if key in docs and fingerprint == docs[key].fingerprint:
            result[key] = 1 - score if postgres else sum(x*y for x, y in zip(vector, score))
    # During initial setup and between refreshes use only current public projections.
    missing = [d for d in docs.values() if d.key not in result]
    if missing and isinstance(provider, Offline):
        for d, v in zip(missing, provider.encode([d.body for d in missing])):
            result[d.key] = sum(x*y for x, y in zip(vector, v))
    return result
