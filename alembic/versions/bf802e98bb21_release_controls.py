"""Session invalidation and queue indexes."""
from alembic import op
import sqlalchemy as sa

revision = "bf802e98bb21"
down_revision = "91f00e55e4c4"


def upgrade():
    op.add_column("users", sa.Column("session_version", sa.Integer(), nullable=False, server_default="0"))
    op.create_index("ix_runs_owner_status", "benchmark_runs", ["owner_id", "status"])
    op.create_index("ix_jobs_claim", "benchmark_jobs", ["status", "available_at", "created_at"])


def downgrade():
    op.drop_index("ix_jobs_claim", table_name="benchmark_jobs")
    op.drop_index("ix_runs_owner_status", table_name="benchmark_runs")
    op.drop_column("users", "session_version")
