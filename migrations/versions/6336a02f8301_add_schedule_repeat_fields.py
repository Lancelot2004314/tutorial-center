"""add_schedule_repeat_fields

Revision ID: 6336a02f8301
Revises: c6ce58858db5
Create Date: 2024-07-09 18:25:17.123456

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '6336a02f8301'
down_revision = 'c6ce58858db5'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('schedule', schema=None) as batch_op:
        batch_op.add_column(sa.Column('repeat_end_date', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('repeat_days', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('parent_schedule_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('status', sa.String(length=20), nullable=True))
        batch_op.create_foreign_key('fk_schedule_parent', 'schedule', ['parent_schedule_id'], ['id'])


def downgrade():
    with op.batch_alter_table('schedule', schema=None) as batch_op:
        batch_op.drop_constraint('fk_schedule_parent', type_='foreignkey')
        batch_op.drop_column('status')
        batch_op.drop_column('parent_schedule_id')
        batch_op.drop_column('repeat_days')
        batch_op.drop_column('repeat_end_date')
