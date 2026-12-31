"""ModelAtlas FastAPI application entry point (V1)."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app.catalog.routers import router as catalog_router
from app.core.config import get_settings
from app.core.errors import APIError, register_exception_handlers
from app.db.session import get_engine

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description=(
        "AI API & Model Directory. Read-only public REST API; catalog writes are performed "
        "exclusively through local management commands."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

register_exception_handlers(app)
app.include_router(catalog_router)


@app.get("/api/v1/health", tags=["health"], summary="Check API and PostgreSQL connectivity")
def health() -> dict[str, str]:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise APIError(503, "database_unavailable", "Database is not reachable.", [{"detail": type(exc).__name__}]) from exc
    return {
        "status": "ok",
        "database": "connected",
        "version": __version__,
    }
