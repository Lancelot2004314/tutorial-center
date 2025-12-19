"""empty message

Revision ID: 5a28eebcdba6
Revises: f9e8d7c6b5a4, merge_heads_quota
Create Date: 2025-09-05 15:45:24.677030

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '5a28eebcdba6'
down_revision = ('f9e8d7c6b5a4', 'merge_heads_quota')
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
