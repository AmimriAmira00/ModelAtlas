"""Alembic migration execution and schema drift tests."""

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import OperationalError


def _config(engine: Engine) -> Config:
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", engine.url.render_as_string(hide_password=False))
    return cfg


def test_upgrade_downgrade_upgrade_cycle(fresh_migrated_engine: Engine) -> None:
    cfg = _config(fresh_migrated_engine)
    command.upgrade(cfg, "head")

    inspector = inspect(fresh_migrated_engine)
    tables = set(inspector.get_table_names())
    assert {"workflows", "workflow_versions", "workflow_nodes", "workflow_edges"} <= tables
    assert {"search_documents", "refresh_jobs", "catalog_observations", "alert_preferences", "change_alerts"} <= tables
    assert {"providers", "models", "offerings", "categories", "model_categories", "sources", "snapshots"} <= tables

    offering_columns = {c["name"] for c in inspector.get_columns("offerings")}
    assert {
        "provider_id", "model_id", "deployment_type", "context_window",
        "input_price", "output_price", "free_tier_available", "free_tier_type",
        "tool_calling", "structured_output", "last_verified_at",
    } <= offering_columns

    fks = inspector.get_foreign_keys("offerings")
    assert {fk["referred_table"] for fk in fks} == {"providers", "models"}
    assert any(ix["unique"] for ix in inspector.get_indexes("offerings") if ix["name"] == "ix_offerings_slug")

    command.downgrade(cfg, "base")
    assert "offerings" not in inspect(fresh_migrated_engine).get_table_names()

    command.upgrade(cfg, "head")
    with fresh_migrated_engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM providers")).scalar() == 0


def test_no_schema_drift_after_upgrade(fresh_migrated_engine: Engine) -> None:
    cfg = _config(fresh_migrated_engine)
    command.upgrade(cfg, "head")
    command.check(cfg)


def test_check_constraints_reject_invalid_enum_values(fresh_migrated_engine: Engine) -> None:
    cfg = _config(fresh_migrated_engine)
    command.upgrade(cfg, "head")
    with fresh_migrated_engine.begin() as connection:
        try:
            connection.execute(
                text("INSERT INTO providers (name, slug, authentication_type) VALUES ('X', 'x', 'invalid_auth')")
            )
        except OperationalError:
            return
        except Exception as exc:  # noqa: BLE001 - dialect-specific integrity error class
            assert "constraint" in str(exc).lower() or "check" in str(exc).lower()
            return
        raise AssertionError("Invalid authentication_type should be rejected by a CHECK constraint")
