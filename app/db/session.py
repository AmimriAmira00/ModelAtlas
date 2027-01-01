"""SQLAlchemy engine and session factory."""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings


def make_engine(database_url: str) -> Engine:
    options = {}
    if database_url.startswith("postgresql"):
        cfg = get_settings()
        options = dict(pool_size=cfg.db_pool_size, max_overflow=cfg.db_pool_overflow,
                       pool_timeout=10, pool_recycle=1800, connect_args={"connect_timeout": 5})
    return create_engine(database_url, pool_pre_ping=True, hide_parameters=True, future=True, **options)


@lru_cache
def _default_engine() -> Engine:
    return make_engine(get_settings().database_url)


def get_engine(settings: Settings | None = None) -> Engine:
    # Settings contains mutable lists and is not a hashable cache key.
    return make_engine(settings.database_url) if settings is not None else _default_engine()


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return make_session_factory(get_engine())


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped session."""
    with get_session_factory()() as session:
        yield session
