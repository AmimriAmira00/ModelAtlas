"""add candidate display fields

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import Text
from sqlalchemy.dialects import postgresql

revision: str = 'e5f6a7b8c9d0'
down_revision: Union[str, None] = 'd4e5f6a7b8c9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    json_col = sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql')
    with op.batch_alter_table('recommendation_candidates') as batch:
        batch.add_column(sa.Column('provider_name', sa.String(length=160), nullable=True))
        batch.add_column(sa.Column('model_name', sa.String(length=200), nullable=True))
        batch.add_column(sa.Column('deployment_type', sa.String(length=40), nullable=True))
        batch.add_column(sa.Column('pricing_json', json_col, nullable=True))
        batch.add_column(sa.Column('documentation_url', sa.String(length=500), nullable=True))
        batch.add_column(sa.Column('pricing_url', sa.String(length=500), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('recommendation_candidates') as batch:
        for name in (
            'pricing_url', 'documentation_url', 'pricing_json',
            'deployment_type', 'model_name', 'provider_name',
        ):
            batch.drop_column(name)
