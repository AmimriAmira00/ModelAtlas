"""Disposable PostgreSQL databases for release checks; never reset an existing DB."""
import os
from contextlib import contextmanager
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app.core.config import get_settings


@contextmanager
def database(migrate=True):
    url = make_url(get_settings().database_url)
    if url.host not in ("localhost", "127.0.0.1", "::1"):
        raise RuntimeError("Release checks require a local disposable PostgreSQL cluster.")
    name = "atlas_lab_" + uuid4().hex
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {name}")
        try:
            target = url.set(database=name).render_as_string(hide_password=False)
            if migrate:
                cfg = Config("alembic.ini")
                cfg.set_main_option("sqlalchemy.url", target.replace("%", "%%"))
                command.upgrade(cfg, "head")
            yield target
        finally:
            conn.exec_driver_sql(f"DROP DATABASE {name} WITH (FORCE)")
    admin.dispose()


def environment(url):
    return dict(os.environ, DATABASE_URL=url, ENVIRONMENT="test", SECRET_KEY=uuid4().hex,
                DISCOVERY_REFRESH="{}", DISCOVERY_EMBEDDINGS="offline", ENABLE_AI_ANALYSIS="false",
                BENCHMARKS_ENABLED="true", DISCOVERY_EMAIL_RECIPIENTS="[]")
