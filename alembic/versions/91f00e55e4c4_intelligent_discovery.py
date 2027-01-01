"""intelligent discovery

Revision ID: 91f00e55e4c4
Revises: 52d744285190
Create Date: 2027-01-01 00:04:26.691786
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from pgvector.sqlalchemy import Vector

revision: str = '91f00e55e4c4'
down_revision: Union[str, None] = '52d744285190'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def vocabulary(up):
    for table, name, column, old, extra in [
        ("offerings", "availability_status", "availability_status", ["available", "beta", "deprecated", "unknown"], "unavailable"),
        ("community_contributions", "community_verification", "verification_status", ["unverified", "source_linked", "disputed", "stale"], "verified"),
    ]:
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(name, type_="check")
            batch.create_check_constraint(name, f"{column} IN {tuple(old + ([extra] if up else []))}")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    vocabulary(True)
    op.create_table('refresh_jobs',
    sa.Column('source', sa.String(length=80), nullable=False),
    sa.Column('next_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('checked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('error', sa.String(length=80), nullable=True),
    sa.Column('lease', sa.String(length=40), nullable=True),
    sa.PrimaryKeyConstraint('source')
    )
    op.create_index(op.f('ix_refresh_jobs_next_at'), 'refresh_jobs', ['next_at'], unique=False)
    op.create_table('search_documents',
    sa.Column('key', sa.String(length=128), nullable=False),
    sa.Column('fingerprint', sa.String(length=64), nullable=False),
    sa.Column('model_version', sa.String(length=160), nullable=False),
    sa.Column('embedding', Vector(768).with_variant(sa.JSON(), 'sqlite'), nullable=False),
    sa.Column('indexed_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('key')
    )
    op.create_index(op.f('ix_search_documents_model_version'), 'search_documents', ['model_version'], unique=False)
    op.create_table('alert_preferences',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('in_app', sa.Boolean(), nullable=False),
    sa.Column('email', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id')
    )
    op.create_table('catalog_observations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('source', sa.String(length=80), nullable=False),
    sa.Column('external_id', sa.String(length=260), nullable=False),
    sa.Column('offering_id', sa.Integer(), nullable=True),
    sa.Column('observed_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('reviewer_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.String(length=24), nullable=False),
    sa.Column('reason', sa.String(length=100), nullable=False),
    sa.Column('previous', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('proposed', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.ForeignKeyConstraint(['reviewer_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_catalog_observations_external_id'), 'catalog_observations', ['external_id'], unique=False)
    op.create_index(op.f('ix_catalog_observations_offering_id'), 'catalog_observations', ['offering_id'], unique=False)
    op.create_index(op.f('ix_catalog_observations_source'), 'catalog_observations', ['source'], unique=False)
    op.create_index(op.f('ix_catalog_observations_status'), 'catalog_observations', ['status'], unique=False)
    op.create_table('change_alerts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('observation_id', sa.Integer(), nullable=False),
    sa.Column('impact', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('read', sa.Boolean(), nullable=False),
    sa.Column('in_app', sa.Boolean(), nullable=False),
    sa.Column('delivery', sa.String(length=16), nullable=False),
    sa.ForeignKeyConstraint(['observation_id'], ['catalog_observations.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'observation_id')
    )
    op.create_index(op.f('ix_change_alerts_user_id'), 'change_alerts', ['user_id'], unique=False)
    # ### end Alembic commands ###


def downgrade() -> None:
    op.execute("UPDATE offerings SET availability_status='unknown' WHERE availability_status='unavailable'")
    op.execute("UPDATE community_contributions SET verification_status='unverified' WHERE verification_status='verified'")
    vocabulary(False)
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_index(op.f('ix_change_alerts_user_id'), table_name='change_alerts')
    op.drop_table('change_alerts')
    op.drop_index(op.f('ix_catalog_observations_status'), table_name='catalog_observations')
    op.drop_index(op.f('ix_catalog_observations_source'), table_name='catalog_observations')
    op.drop_index(op.f('ix_catalog_observations_offering_id'), table_name='catalog_observations')
    op.drop_index(op.f('ix_catalog_observations_external_id'), table_name='catalog_observations')
    op.drop_table('catalog_observations')
    op.drop_table('alert_preferences')
    op.drop_index(op.f('ix_search_documents_model_version'), table_name='search_documents')
    op.drop_table('search_documents')
    op.drop_index(op.f('ix_refresh_jobs_next_at'), table_name='refresh_jobs')
    op.drop_table('refresh_jobs')
    # ### end Alembic commands ###
