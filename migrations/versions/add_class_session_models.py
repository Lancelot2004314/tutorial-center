"""Add ClassSession and ClassSessionStudent models for many-to-many relationship

Revision ID: add_class_session_models
Revises: 5a28eebcdba6
Create Date: 2025-09-05 16:07:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite

# revision identifiers, used by Alembic.
revision = 'add_class_session_models'
down_revision = '5a28eebcdba6'
branch_labels = None
depends_on = None


def upgrade():
    # Create class_sessions table
    op.create_table('class_sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('start_time', sa.DateTime(), nullable=False),
        sa.Column('end_time', sa.DateTime(), nullable=False),
        sa.Column('teacher_id', sa.Integer(), nullable=False),
        sa.Column('classroom_id', sa.Integer(), nullable=False),
        sa.Column('subject_id', sa.Integer(), nullable=False),
        sa.Column('is_repeating', sa.Boolean(), nullable=True),
        sa.Column('repeat_end_date', sa.Date(), nullable=True),
        sa.Column('repeat_days', sa.String(length=20), nullable=True),
        sa.Column('parent_session_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=True),
        sa.Column('priority', sa.Integer(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('max_students', sa.Integer(), nullable=True),
        sa.Column('fee', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.Column('created_by', sa.String(length=100), nullable=True),
        sa.ForeignKeyConstraint(['classroom_id'], ['classrooms.id'], ),
        sa.ForeignKeyConstraint(['parent_session_id'], ['class_sessions.id'], ),
        sa.ForeignKeyConstraint(['subject_id'], ['subjects.id'], ),
        sa.ForeignKeyConstraint(['teacher_id'], ['teachers.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('teacher_id', 'classroom_id', 'start_time', 'end_time', name='unique_session_time_slot')
    )

    # Create class_session_students table
    op.create_table('class_session_students',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('student_id', sa.Integer(), nullable=False),
        sa.Column('attendance_status', sa.String(length=20), nullable=True),
        sa.Column('attendance_notes', sa.Text(), nullable=True),
        sa.Column('attendance_marked_at', sa.DateTime(), nullable=True),
        sa.Column('attendance_marked_by', sa.String(length=100), nullable=True),
        sa.Column('fee_charged', sa.Float(), nullable=True),
        sa.Column('fee_paid', sa.Boolean(), nullable=True),
        sa.Column('fee_payment_date', sa.DateTime(), nullable=True),
        sa.Column('quota_consumed', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['session_id'], ['class_sessions.id'], ),
        sa.ForeignKeyConstraint(['student_id'], ['students.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('session_id', 'student_id', name='unique_session_student')
    )

    # Create indexes for better performance
    op.create_index(op.f('ix_class_sessions_start_time'), 'class_sessions', ['start_time'], unique=False)
    op.create_index(op.f('ix_class_sessions_end_time'), 'class_sessions', ['end_time'], unique=False)
    op.create_index(op.f('ix_class_sessions_teacher_id'), 'class_sessions', ['teacher_id'], unique=False)
    op.create_index(op.f('ix_class_sessions_classroom_id'), 'class_sessions', ['classroom_id'], unique=False)
    op.create_index(op.f('ix_class_sessions_subject_id'), 'class_sessions', ['subject_id'], unique=False)
    op.create_index(op.f('ix_class_session_students_session_id'), 'class_session_students', ['session_id'], unique=False)
    op.create_index(op.f('ix_class_session_students_student_id'), 'class_session_students', ['student_id'], unique=False)


def downgrade():
    # Drop indexes
    op.drop_index(op.f('ix_class_session_students_student_id'), table_name='class_session_students')
    op.drop_index(op.f('ix_class_session_students_session_id'), table_name='class_session_students')
    op.drop_index(op.f('ix_class_sessions_subject_id'), table_name='class_sessions')
    op.drop_index(op.f('ix_class_sessions_classroom_id'), table_name='class_sessions')
    op.drop_index(op.f('ix_class_sessions_teacher_id'), table_name='class_sessions')
    op.drop_index(op.f('ix_class_sessions_end_time'), table_name='class_sessions')
    op.drop_index(op.f('ix_class_sessions_start_time'), table_name='class_sessions')

    # Drop tables
    op.drop_table('class_session_students')
    op.drop_table('class_sessions')
