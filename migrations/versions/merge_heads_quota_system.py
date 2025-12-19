"""Merge heads for quota system

Revision ID: merge_heads_quota
Revises: 02450ede2896, a1b2c3d4e5f6
Create Date: 2025-01-03 15:50:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'merge_heads_quota'
down_revision = ('02450ede2896', 'a1b2c3d4e5f6')
branch_labels = None
depends_on = None


def upgrade():
    # This is a merge migration, no changes needed
    pass


def downgrade():
    # This is a merge migration, no changes needed
    pass
