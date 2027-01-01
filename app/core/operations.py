"""Bounded request metadata and operational signals. Never record bodies or raw URLs."""
import hashlib
import json
import logging
import time
from functools import lru_cache
from uuid import uuid4

from fastapi import Request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import Response

from app.core.config import get_settings
from app.core.errors import error_response
from app.db.models import BenchmarkJob, BenchmarkResult, RefreshJob
from app.db.session import get_session_factory

log = logging.getLogger("modelatlas")
log.setLevel(logging.INFO)
log.propagate = False
if not log.handlers:
    log.addHandler(logging.StreamHandler())
logging.getLogger("httpx").setLevel(logging.WARNING)
latency = Histogram("atlas_request_seconds", "End-to-header latency", ["route", "method", "status"])
errors = Counter("atlas_errors", "Unexpected failures", ["route"])
db_up = Gauge("atlas_database_up", "Database reachable")
jobs = Gauge("atlas_benchmark_jobs", "Persisted jobs by status", ["status"])
failed = Gauge("atlas_provider_failures", "Persisted failed samples")
by_provider = Gauge("atlas_failed_samples", "Persisted failures by adapter", ["adapter"])
refresh_errors = Gauge("atlas_refresh_errors", "Refresh jobs reporting errors")


@lru_cache
def redis_client(url: str) -> Redis:
    return Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2)


async def throttle(request: Request):
    url = get_settings().redis_url
    path = request.url.path.rstrip("/")
    if not url or path in ("/api/v1/health", "/internal/metrics", "/live"):
        return None
    group, limit = "general", 240
    if path in ("/api/v1/auth/login", "/api/v1/auth/register"):
        group, limit = "auth", 12
    elif path.startswith("/api/v1/discovery/") or request.method not in ("GET", "HEAD", "OPTIONS"):
        group, limit = "work", 60
    peer = request.client.host if request.client else "unknown"
    key = hashlib.sha256(peer.encode()).hexdigest()
    try:
        count = await redis_client(url).eval(
            "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return n",
            1, f"atlas:{group}:{key}")
    except RedisError:
        return error_response(503, "limiter_unavailable", "Request protection unavailable.")
    if count > limit:
        result = error_response(429, "rate_limit", "Too many requests. Retry in one minute.")
        result.headers["Retry-After"] = "60"
        return result
    return None


async def observe(request: Request, call_next):
    request_id = uuid4().hex
    start = time.perf_counter()
    exception = None
    try:
        size = request.headers.get("content-length", "0")
        if not size.isdigit() or len(size) > 10 or int(size) > 8*1024*1024:
            response = error_response(413, "too_large", "Request exceeds the 8 MiB limit.")
        else:
            response = await throttle(request) or await call_next(request)
    except Exception as exc:
        exception = type(exc).__name__
        response = error_response(500, "internal_error", "Request failed. Contact support with your request ID.")
    route = getattr(request.scope.get("route"), "path", "unmatched")
    method = request.method if request.method in {"GET","POST","PUT","PATCH","DELETE","HEAD","OPTIONS"} else "other"
    duration = time.perf_counter()-start
    latency.labels(route, method, str(response.status_code)).observe(duration)
    if exception:
        errors.labels(route).inc()
    log.info(json.dumps(dict(event="request", request_id=request_id, route=route, method=method,
                             status=response.status_code, elapsed_ms=round(duration*1000, 2), error=exception)))
    response.headers.update({"X-Request-ID": request_id, "Cache-Control":"no-store",
                             "X-Content-Type-Options":"nosniff", "Referrer-Policy":"no-referrer"})
    return response


def metrics():
    try:
        with get_session_factory()() as db:
            counts = db.execute(select(BenchmarkJob.status, func.count()).group_by(BenchmarkJob.status)).all()
            jobs.clear()
            for status, n in counts:
                jobs.labels(status.value).set(n)
            from sqlalchemy import case
            adapter = case(*[(BenchmarkResult.model_key.startswith(name + ":"), name)
                            for name in ("gemini","openai_compatible","ollama","mock")],else_="other")
            failure_counts = db.execute(select(adapter,func.count()).select_from(BenchmarkResult)
                                        .where(BenchmarkResult.error_code.is_not(None)).group_by(adapter)).all()
            by_provider.clear()
            for name, count in failure_counts:
                by_provider.labels(name).set(count)
            failed.set(sum(count for _, count in failure_counts))
            refresh_errors.set(db.scalar(select(func.count()).select_from(RefreshJob)
                                         .where(RefreshJob.error.is_not(None))) or 0)
            db_up.set(1)
    except SQLAlchemyError:
        db_up.set(0)
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


def database_ready():
    with get_session_factory()() as db:
        db.execute(text("SELECT session_version FROM users LIMIT 1"))
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SELECT '[1]'::vector"))
