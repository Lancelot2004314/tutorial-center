"""Merge migration heads and fix broken history

Revision ID: e889ebb2827d
Revises: 2ede459734ba, f2385e7c9a4a
Create Date: 2025-07-13 18:05:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e889ebb2827d'
down_revision = ('2ede459734ba', 'f2385e7c9a4a')
branch_labels = None
depends_on = None


def upgrade():
    # This is a placeholder migration to fix the broken history.
    # The original migration that created the teacher_availability table was lost.
    # This migration assumes the database schema is already correct and
    # it only serves to connect the two migration heads.
    pass


def downgrade():
    # This migration cannot be easily reversed.
    pass 