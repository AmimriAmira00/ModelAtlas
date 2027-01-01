"""ModelAtlas FastAPI application entry point."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app.admin.routers import router as admin_router
from app.benchmarks.routers import router as benchmarks_router
from app.auth.routers import router as auth_router
from app.catalog.routers import router as catalog_router
from app.community.routers import router as community_router
from app.core.config import get_settings
from app.core.errors import APIError, register_exception_handlers
from app.core.operations import database_ready, metrics, observe, redis_client
from app.projects.routers import router as projects_router
from app.workspace.routers import router as workspace_router
from app.workflows.routers import router as workflow_router
from app.discovery.routers import router as discovery_router

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description=(
        "AI API & Model Directory with a personal workspace, Intelligent Project Advisor, and "
        "community knowledge sharing. Catalog facts remain separately moderated from user submissions."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

register_exception_handlers(app)
app.middleware("http")(observe)
app.add_api_route("/internal/metrics", metrics, methods=["GET"], include_in_schema=False)


@app.get("/live", include_in_schema=False)
def live():
    return {"status": "ok"}


app.include_router(catalog_router)
app.include_router(auth_router)
app.include_router(workspace_router)
app.include_router(admin_router)
app.include_router(projects_router)
app.include_router(community_router)
app.include_router(benchmarks_router)
app.include_router(workflow_router)
app.include_router(discovery_router)


@app.get("/api/v1/health", tags=["health"], summary="Check API and PostgreSQL connectivity")
async def health() -> dict[str, str]:
    try:
        await run_in_threadpool(database_ready)
        if settings.redis_url:
            await redis_client(settings.redis_url).ping()
    except RedisError as exc:
        raise APIError(503, "redis_unavailable", "Rate limiter is not reachable.") from exc
    except SQLAlchemyError as exc:
        raise APIError(503, "database_unavailable", "Database is not reachable.", [{"detail": type(exc).__name__}]) from exc
    return {
        "status": "ok",
        "database": "connected",
        "version": __version__,
    }
