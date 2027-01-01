"""Shared fixtures: isolated migrated database, session and FastAPI client."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, delete, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.models import (
    ApiConfiguration, Bookmark, Category, Collection, CollectionContribution, CollectionItem,
    CollectionPublication, CollectionPublicationItem, CommunityComment, CommunityReview,
    Contribution, ContributionReport, ContributionRevision, ContributionVote, ModerationAction,
    ReviewHelpful, ImportedEvidence, Model, Note,
    BenchmarkCase, BenchmarkDefinition, BenchmarkJob, BenchmarkResult, BenchmarkRun,
    Workflow, WorkflowVersion, WorkflowNode, WorkflowEdge,
    SearchDocument, RefreshJob, Observation, AlertPreference, ChangeAlert,
    Offering, OfferingTag, Project, ProjectProfile, Provider, Recommendation,
    RecommendationCandidate, ScoringConfig, Snapshot, Source, User, UserTag, model_categories,
)

ROOT = Path(__file__).resolve().parent.parent


def _alembic_config(url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _clear_data(session: Session) -> None:
    # child tables first
    for table in (
        ChangeAlert, AlertPreference, Observation, RefreshJob, SearchDocument,
        WorkflowEdge, WorkflowNode, WorkflowVersion, Workflow,
        BenchmarkResult, BenchmarkJob, BenchmarkRun, BenchmarkCase, BenchmarkDefinition,
        ModerationAction, ReviewHelpful, ContributionVote, CommunityComment, ContributionReport,
        ContributionRevision, CollectionPublicationItem, CollectionPublication, CollectionContribution,
        CommunityReview, Contribution,
        RecommendationCandidate, Recommendation, ScoringConfig, ProjectProfile, ImportedEvidence, Project,
        OfferingTag, UserTag, Note, Bookmark, CollectionItem, Collection, ApiConfiguration,
        Snapshot, model_categories, Offering, Model, Provider, Source, Category, User,
    ):
        session.execute(delete(table))
    session.commit()


@pytest.fixture(scope="session")
def test_engine(tmp_path_factory: pytest.TempPathFactory) -> Generator[Engine, None, None]:
    """Create a migrated test database (PostgreSQL when TEST_DATABASE_URL is set)."""
    settings = get_settings()
    url = settings.test_database_url or f"sqlite:///{tmp_path_factory.mktemp('db') / 'test.db'}"
    engine = create_engine(url, pool_pre_ping=True, future=True)
    if engine.dialect.name == "postgresql":
        from sqlalchemy.engine import make_url
        main = make_url(settings.database_url)
        if main.database == engine.url.database:
            raise RuntimeError("Use a separately named disposable test database.")
    if engine.dialect.name == "sqlite":
        # Older community migrations use PostgreSQL's now() as a server default.
        from datetime import datetime, timezone

        @event.listens_for(engine, "connect")
        def sqlite_now(connection, _):
            connection.create_function("now", 0, lambda: datetime.now(timezone.utc).isoformat())
    cfg = _alembic_config(url)
    command.upgrade(cfg, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(test_engine: Engine) -> Generator[Session, None, None]:
    factory = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False, future=True)
    with factory() as session:
        _clear_data(session)
        yield session
        session.rollback()
        _clear_data(session)


@pytest.fixture
def client(test_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    import app.main as main_module
    from app.db.session import get_db, make_session_factory

    factory = make_session_factory(test_engine)
    with factory() as session:
        _clear_data(session)

    def override_db() -> Generator[Session, None, None]:
        with factory() as session:
            yield session

    monkeypatch.setattr("app.core.operations.get_session_factory", lambda: factory)
    main_module.app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(main_module.app) as test_client:
            yield test_client
    finally:
        main_module.app.dependency_overrides.clear()


@pytest.fixture
def fresh_migrated_engine(tmp_path: Path) -> Generator[Engine, None, None]:
    """Separate empty database for migration lifecycle tests."""
    url = f"sqlite:///{tmp_path / 'migrations.db'}"
    engine = create_engine(url, future=True)
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    yield engine
    engine.dispose()
