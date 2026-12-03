"""0001 initial_progress_schema

Revision ID: 0001_initial
Revises: 
Create Date: 2026-12-01 00:00:00
"""
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE IF NOT EXISTS progress_entries (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(50) NOT NULL,
    course_id INTEGER NOT NULL,
    lesson_id INTEGER NOT NULL,
    completed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_user_lesson UNIQUE (user_id, lesson_id)
);""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_progress_user ON progress_entries(user_id);""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_progress_course ON progress_entries(course_id);""")


def downgrade() -> None:
    pass
